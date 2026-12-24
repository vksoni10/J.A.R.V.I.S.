"""User-scoped persona selection for local prompt, model and speech settings."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Persona, utcnow
from app.database.repositories import SettingsRepository
from app.exceptions import InvalidInputError, ModelNotFoundError, NotFoundError
from app.llm.model_manager import ModelManager

ACTIVE_PERSONA_KEY = "persona.active"


class PersonaService:
    def __init__(self, session: AsyncSession, manager: ModelManager) -> None:
        self.session = session
        self.manager = manager

    async def list_for_user(self, user_id: int) -> tuple[list[Persona], Persona]:
        personas = list(
            (
                await self.session.scalars(
                    select(Persona).where(Persona.user_id == user_id).order_by(Persona.id)
                )
            ).all()
        )
        if not personas:
            default = Persona(
                user_id=user_id,
                name="JARVIS",
                instructions="Be concise, direct and friendly.",
                model_name=await self.manager.current_model(),
                voice_speed=1.0,
            )
            self.session.add(default)
            await self.session.flush()
            personas = [default]

        settings = SettingsRepository(self.session)
        active_id = await settings.get(ACTIVE_PERSONA_KEY, user_id)
        active = next((persona for persona in personas if str(persona.id) == active_id), None)
        if active is None:
            active = personas[0]
            await settings.set(ACTIVE_PERSONA_KEY, str(active.id), user_id)
        return personas, active

    async def active_for_user(self, user_id: int) -> Persona:
        _, active = await self.list_for_user(user_id)
        return active

    async def create(
        self,
        user_id: int,
        *,
        name: str,
        instructions: str,
        model_name: str,
        voice_id: str | None,
        voice_speed: float,
    ) -> Persona:
        clean_name = name.strip()
        if not clean_name:
            raise InvalidInputError("Persona name cannot be blank.")
        installed = {item.name for item in await self.manager.client.list_models()}
        if model_name not in installed:
            raise ModelNotFoundError(model_name)
        duplicate = await self.session.scalar(
            select(Persona.id).where(Persona.user_id == user_id, Persona.name == clean_name)
        )
        if duplicate is not None:
            raise InvalidInputError("A persona with that name already exists.")
        persona = Persona(
            user_id=user_id,
            name=clean_name,
            instructions=instructions.strip(),
            model_name=model_name,
            voice_id=voice_id,
            voice_speed=voice_speed,
            created_at=utcnow(),
            updated_at=utcnow(),
        )
        self.session.add(persona)
        await self.session.flush()
        return persona

    async def activate(self, user_id: int, persona_id: int) -> Persona:
        persona = await self.session.scalar(
            select(Persona).where(Persona.id == persona_id, Persona.user_id == user_id)
        )
        if persona is None:
            raise NotFoundError("Persona not found.")
        await SettingsRepository(self.session).set(ACTIVE_PERSONA_KEY, str(persona.id), user_id)
        return persona
