"""Authenticated, local-only speech endpoints used by the chat voice controls."""

from __future__ import annotations

import contextlib
import logging
import time
from typing import Annotated

from fastapi import APIRouter, File, Request, UploadFile, WebSocket
from fastapi.responses import Response
from pydantic import BaseModel, Field

from app.dependencies import CurrentAuth
from app.exceptions import InvalidInputError, JarvisError
from app.voice import VoiceService

router = APIRouter(prefix="/api/voice", tags=["voice"])
ws_router = APIRouter()
logger = logging.getLogger(__name__)


class VoiceSynthesisRequest(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    voice_id: str | None = None
    speed: float = Field(default=1.0, ge=0.5, le=2.0)


def _service(request: Request | WebSocket) -> VoiceService:
    return request.app.state.voice


@router.get("/status")
async def voice_status(_: CurrentAuth, request: Request) -> dict[str, object]:
    return _service(request).status()


@router.post("/transcribe")
async def transcribe_audio(
    _: CurrentAuth, request: Request, audio: Annotated[UploadFile, File()]
) -> dict[str, str]:
    settings = request.app.state.settings
    limit = settings.voice_max_audio_mb * 1024 * 1024
    content = await audio.read(limit + 1)
    if len(content) > limit:
        raise InvalidInputError(f"Audio must be no larger than {settings.voice_max_audio_mb} MB.")
    suffix = ".wav" if audio.content_type == "audio/wav" else ".webm"
    text = await _service(request).transcribe(content, suffix)
    return {"text": text}


@router.post("/synthesize")
async def synthesize_speech(
    _: CurrentAuth, request: Request, body: VoiceSynthesisRequest
) -> Response:
    text = body.text.strip()
    if not text:
        raise InvalidInputError("Speech text must contain at least one non-space character.")
    audio = await _service(request).synthesize(text, body.voice_id, body.speed)
    return Response(audio, media_type="audio/wav", headers={"Cache-Control": "no-store"})


@ws_router.websocket("/ws/voice/wake")
async def wake_socket(websocket: WebSocket) -> None:
    """Score audio frames locally inside an authenticated, user-started voice session."""
    from app.api.ws import TRY_AGAIN_LATER, authenticate_websocket

    state = websocket.app.state
    identity = await authenticate_websocket(
        websocket,
        settings=state.settings,
        tickets=state.ws_tickets,
        db=state.db,
    )
    if identity is None:
        return
    connections = state.connections
    if not connections.add(identity.user_id, websocket):
        await websocket.close(code=TRY_AGAIN_LATER)
        return
    await websocket.accept()
    service = _service(websocket)
    previous_wake = 0.0
    try:
        await websocket.send_json({"type": "ready", "user": identity.username})
        while True:
            message = await websocket.receive()
            if message["type"] == "websocket.disconnect":
                return
            frame = message.get("bytes")
            if frame is None:
                await websocket.send_json(
                    {"type": "error", "message": "Audio frames are required."}
                )
                continue
            if len(frame) != 2560:
                await websocket.close(code=1003, reason="Expected one 16 kHz PCM frame.")
                return
            if await service.wake_detected(frame):
                now = time.monotonic()
                if now - previous_wake >= 2.5:
                    previous_wake = now
                    await websocket.send_json({"type": "wake"})
    except JarvisError as exc:
        with contextlib.suppress(Exception):
            await websocket.send_json({"type": "error", "message": exc.message})
            await websocket.close(code=1011)
    except Exception:
        logger.exception("Wake listener failed for user %s", identity.user_id)
        with contextlib.suppress(Exception):
            await websocket.send_json({"type": "error", "message": "Local wake listening stopped."})
            await websocket.close(code=1011)
    finally:
        connections.remove(identity.user_id, websocket)
