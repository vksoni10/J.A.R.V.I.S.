"""Local speech recognition and synthesis adapters."""

from __future__ import annotations

import asyncio
import importlib.util
import os
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any

from app.config import Settings
from app.exceptions import JarvisError


class VoiceUnavailableError(JarvisError):
    """A local speech model or executable is not configured or installed."""

    code = "voice_unavailable"
    status_code = 503


class VoiceService:
    """Load local speech models only when voice is first used."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._whisper: Any | None = None
        self._lock = asyncio.Lock()
        self._wake_model: Any | None = None
        self._wake_lock = asyncio.Lock()

    def status(self) -> dict[str, object]:
        model_path = self._voice_path()
        wake_word_available = False
        spec = importlib.util.find_spec("openwakeword")
        if spec is not None and spec.origin:
            wake_model = Path(spec.origin).parent / "resources" / "models" / "hey_jarvis_v0.1.onnx"
            wake_word_available = wake_model.is_file()
        return {
            "enabled": self.settings.enable_voice,
            "speech_to_text": self.settings.enable_voice,
            "text_to_speech": bool(model_path and model_path.is_file()),
            "whisper_model": self.settings.whisper_model,
            "voice_model_configured": bool(model_path and model_path.is_file()),
            "wake_word_available": wake_word_available,
            "voices": self.available_voices(),
            "local_only": True,
        }

    def _voice_path(self) -> Path | None:
        if not self.settings.voice_model_path:
            return None
        path = Path(self.settings.voice_model_path)
        return (
            path
            if path.is_absolute()
            else self.settings.resolve_path(self.settings.voice_model_path)
        )

    def available_voices(self) -> list[dict[str, str]]:
        """List local Piper voices only when their model and config are both present."""
        default = self._voice_path()
        if default is None or not default.parent.is_dir():
            return []
        voices = []
        for model in sorted(default.parent.glob("*.onnx")):
            if model.with_suffix(model.suffix + ".json").is_file():
                language, _, name = model.stem.partition("-")
                voices.append({"id": model.stem, "language": language, "name": name})
        return voices

    async def transcribe(self, audio: bytes, suffix: str = ".webm") -> str:
        """Transcribe browser-recorded audio with faster-whisper on the local CPU."""
        if not self.settings.enable_voice:
            raise VoiceUnavailableError("Voice features are disabled in settings.")
        if not audio:
            raise VoiceUnavailableError("The audio recording is empty.")
        async with self._lock:
            try:
                from faster_whisper import WhisperModel

                if self._whisper is None:
                    self._whisper = await asyncio.to_thread(
                        WhisperModel,
                        self.settings.whisper_model,
                        device="cpu",
                        compute_type="int8",
                    )
                return await asyncio.to_thread(self._transcribe_bytes, audio, suffix)
            except ImportError as exc:
                raise VoiceUnavailableError(
                    "Install the local voice dependencies from backend/requirements.txt."
                ) from exc

    async def wake_detected(self, audio_frame: bytes) -> bool:
        """Score one 80 ms, 16 kHz mono PCM frame with the local Hey JARVIS model."""
        if not self.settings.enable_voice:
            raise VoiceUnavailableError("Voice features are disabled in settings.")
        if len(audio_frame) != 1280 * 2:
            raise VoiceUnavailableError("Wake listener audio frames must be 16 kHz mono PCM.")
        async with self._wake_lock:
            try:
                if self._wake_model is None:
                    from openwakeword.model import Model

                    self._wake_model = await asyncio.to_thread(
                        Model, wakeword_models=["hey_jarvis"], inference_framework="onnx"
                    )
                model = self._wake_model
                assert model is not None
                import numpy as np

                pcm = np.frombuffer(audio_frame, dtype=np.int16)
                scores = await asyncio.to_thread(model.predict, pcm)
                return max(scores.values(), default=0.0) >= 0.5
            except ImportError as exc:
                raise VoiceUnavailableError(
                    "Install openwakeword from backend/requirements.txt to enable wake listening."
                ) from exc
            except (FileNotFoundError, ValueError) as exc:
                raise VoiceUnavailableError(
                    "Download the local Hey JARVIS model with "
                    'python -c "from openwakeword.utils import download_models; '
                    "download_models(model_names=['hey_jarvis'])\"."
                ) from exc

    def _transcribe_bytes(self, audio: bytes, suffix: str) -> str:
        assert self._whisper is not None
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as temp:
            temp.write(audio)
            path = temp.name
        try:
            segments, _ = self._whisper.transcribe(path, vad_filter=True)
            return " ".join(segment.text.strip() for segment in segments).strip()
        finally:
            Path(path).unlink(missing_ok=True)

    async def synthesize(self, text: str, voice_id: str | None = None, speed: float = 1.0) -> bytes:
        """Use the local Piper executable and configured ONNX voice file."""
        if not self.settings.enable_voice:
            raise VoiceUnavailableError("Voice features are disabled in settings.")
        voices = self.available_voices()
        selected = next(
            (voice for voice in voices if voice["id"] == voice_id),
            voices[0] if voice_id is None and voices else None,
        )
        default = self._voice_path()
        if selected is None or default is None:
            raise VoiceUnavailableError("Choose a Piper voice already installed on this computer.")
        if not 0.5 <= speed <= 2.0:
            raise VoiceUnavailableError("Speech speed must be between 0.5 and 2.0.")
        model_path = default.parent / f"{selected['id']}.onnx"
        executable = shutil.which("piper")
        if executable is None:
            local_executable = Path(sys.executable).with_name(
                "piper.exe" if os.name == "nt" else "piper"
            )
            if local_executable.is_file():
                executable = str(local_executable)
        if executable is None:
            raise VoiceUnavailableError("The local Piper executable is not installed.")
        try:
            with tempfile.TemporaryDirectory() as directory:
                output_path = Path(directory) / "speech.wav"
                process = await asyncio.create_subprocess_exec(
                    executable,
                    "--model",
                    str(model_path),
                    "--output_file",
                    str(output_path),
                    "--length_scale",
                    str(1 / speed),
                    stdin=asyncio.subprocess.PIPE,
                    stdout=asyncio.subprocess.DEVNULL,
                    stderr=asyncio.subprocess.PIPE,
                )
                _, error = await process.communicate(text.encode("utf-8"))
                if process.returncode != 0:
                    raise VoiceUnavailableError(
                        "Piper could not synthesize speech: " + error.decode(errors="replace")[:300]
                    )
                return output_path.read_bytes()
        except FileNotFoundError as exc:
            raise VoiceUnavailableError("The local Piper executable is not installed.") from exc
