"""Authenticated per-user persona profiles for prompts, local models and Piper voices."""

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from app.database.models import Persona
from app.dependencies import CurrentAuth, ModelManagerDep, SessionDep
from app.exceptions import InvalidInputError
from app.services.persona_service import PersonaService

router = APIRouter(prefix="/api/personas", tags=["personas"])


class PersonaCreate(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    instructions: str = Field(default="", max_length=2000)
    model_name: str = Field(min_length=1, max_length=100)
    voice_id: str | None = Field(default=None, max_length=128)
    voice_speed: float = Field(default=1.0, ge=0.5, le=2.0)


class PersonaRead(BaseModel):
    id: int
    name: str
    instructions: str
    model_name: str
    voice_id: str | None
    voice_speed: float

    @classmethod
    def from_persona(cls, persona: Persona) -> "PersonaRead":
        return cls(
            id=persona.id,
            name=persona.name,
            instructions=persona.instructions,
            model_name=persona.model_name,
            voice_id=persona.voice_id,
            voice_speed=persona.voice_speed,
        )


class PersonaList(BaseModel):
    personas: list[PersonaRead]
    active_id: int


class PersonaActivation(BaseModel):
    persona_id: int = Field(gt=0)


def _voice_ids(request: Request) -> set[str]:
    voices = request.app.state.voice.status().get("voices", [])
    return {str(voice["id"]) for voice in voices if isinstance(voice, dict) and voice.get("id")}


@router.get("", response_model=PersonaList)
async def list_personas(
    context: CurrentAuth, session: SessionDep, manager: ModelManagerDep
) -> PersonaList:
    personas, active = await PersonaService(session, manager).list_for_user(context.user.id)
    await session.commit()
    return PersonaList(
        personas=[PersonaRead.from_persona(item) for item in personas], active_id=active.id
    )


@router.post("", response_model=PersonaRead, status_code=201)
async def create_persona(
    body: PersonaCreate,
    context: CurrentAuth,
    request: Request,
    session: SessionDep,
    manager: ModelManagerDep,
) -> PersonaRead:
    if body.voice_id is not None and body.voice_id not in _voice_ids(request):
        raise InvalidInputError("Choose an installed local voice or leave the voice unset.")
    persona = await PersonaService(session, manager).create(
        context.user.id,
        name=body.name,
        instructions=body.instructions,
        model_name=body.model_name,
        voice_id=body.voice_id,
        voice_speed=body.voice_speed,
    )
    await session.commit()
    return PersonaRead.from_persona(persona)


@router.put("/active", response_model=PersonaRead)
async def activate_persona(
    body: PersonaActivation,
    context: CurrentAuth,
    session: SessionDep,
    manager: ModelManagerDep,
) -> PersonaRead:
    persona = await PersonaService(session, manager).activate(context.user.id, body.persona_id)
    await session.commit()
    return PersonaRead.from_persona(persona)
