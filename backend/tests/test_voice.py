from pathlib import Path
from types import SimpleNamespace

import pytest
from starlette.websockets import WebSocketDisconnect

from app.config import Settings
from app.voice import VoiceService, VoiceUnavailableError


def test_voice_status_discloses_local_features_and_missing_tts_model(tmp_path: Path) -> None:
    service = VoiceService(Settings(voice_model_path=str(tmp_path / "missing.onnx")))

    status = service.status()
    assert status["enabled"] and status["speech_to_text"]
    assert not status["text_to_speech"] and not status["voice_model_configured"]
    assert isinstance(status["wake_word_available"], bool)
    assert status["whisper_model"] == "base" and status["local_only"]


@pytest.mark.asyncio
async def test_transcribe_rejects_empty_audio() -> None:
    with pytest.raises(VoiceUnavailableError, match="empty"):
        await VoiceService(Settings()).transcribe(b"")


@pytest.mark.asyncio
async def test_transcribe_uses_local_whisper_and_vad(monkeypatch) -> None:
    class FakeWhisper:
        def __init__(self, model: str, **kwargs) -> None:
            assert model == "base"
            assert kwargs == {"device": "cpu", "compute_type": "int8"}

        def transcribe(self, path: str, *, vad_filter: bool):
            assert Path(path).is_file()
            assert vad_filter
            return [SimpleNamespace(text=" hello "), SimpleNamespace(text="world")], None

    monkeypatch.setitem(
        __import__("sys").modules,
        "faster_whisper",
        SimpleNamespace(WhisperModel=FakeWhisper),
    )
    assert await VoiceService(Settings()).transcribe(b"audio") == "hello world"


@pytest.mark.asyncio
async def test_synthesis_requires_a_local_voice_model(tmp_path: Path) -> None:
    service = VoiceService(Settings(voice_model_path=str(tmp_path / "missing.onnx")))
    with pytest.raises(VoiceUnavailableError, match="already installed"):
        await service.synthesize("Hello")


@pytest.mark.asyncio
async def test_synthesis_runs_the_local_piper_command(monkeypatch, tmp_path: Path) -> None:
    model = tmp_path / "voice.onnx"
    model.touch()
    model.with_suffix(".onnx.json").write_text("{}", encoding="utf-8")
    process_args = []

    class FakeProcess:
        returncode = 0

        def __init__(self, args) -> None:
            self.args = args
            process_args.extend(args)

        async def communicate(self, text: bytes):
            assert text == b"Hello locally"
            output_path = Path(self.args[self.args.index("--output_file") + 1])
            output_path.write_bytes(b"wav-data")
            return b"", b""

    async def fake_create_process(*args, **kwargs):
        assert args[0] == "piper-test"
        assert args[1:3] == ("--model", str(model))
        return FakeProcess(args)

    monkeypatch.setattr("app.voice.shutil.which", lambda _: "piper-test")
    monkeypatch.setattr("app.voice.asyncio.create_subprocess_exec", fake_create_process)
    result = await VoiceService(Settings(voice_model_path=str(model))).synthesize(
        "Hello locally", speed=1.25
    )

    assert result == b"wav-data"
    assert process_args[process_args.index("--length_scale") + 1] == str(1 / 1.25)


@pytest.mark.asyncio
async def test_wake_detection_uses_local_hey_jarvis_model(monkeypatch) -> None:
    class FakeModel:
        def __init__(self, **kwargs) -> None:
            assert kwargs == {"wakeword_models": ["hey_jarvis"], "inference_framework": "onnx"}

        def predict(self, samples):
            assert samples.shape == (1280,)
            return {"hey_jarvis_v0.1": 0.8}

    monkeypatch.setitem(
        __import__("sys").modules,
        "openwakeword.model",
        SimpleNamespace(Model=FakeModel),
    )
    assert await VoiceService(Settings()).wake_detected(bytes(2560))


def test_voice_status_requires_authentication(client) -> None:
    response = client.get("/api/voice/status")
    assert response.status_code == 401


def test_wake_socket_rejects_a_missing_or_invalid_login_ticket(client) -> None:
    with (
        pytest.raises(WebSocketDisconnect) as info,
        client.websocket_connect("/ws/voice/wake?ticket=not-a-real-ticket"),
    ):
        pass
    assert info.value.code == 1008
