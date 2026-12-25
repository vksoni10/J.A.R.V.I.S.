"""Persistent, bounded suggestions; this service never executes their proposed actions."""

import json
from datetime import UTC, datetime, time

from sqlalchemy import func, select

from app.config import Settings
from app.database.database import Database
from app.database.models import Suggestion, Task, utcnow
from app.database.repositories import SettingsRepository
from app.exceptions import NotFoundError


class SuggestionService:
    def __init__(self, db: Database, settings: Settings) -> None:
        self.db = db
        self.settings = settings

    @staticmethod
    def _quiet(now: datetime, quiet_hours: str) -> bool:
        if not quiet_hours:
            return False
        start, end = (time.fromisoformat(part) for part in quiet_hours.split("-"))
        current = now.time().replace(tzinfo=None)
        return start <= current < end if start < end else current >= start or current < end

    async def settings_for(self, user_id: int) -> dict[str, object]:
        async with self.db.session_scope() as session:
            values = await SettingsRepository(session).all(user_id)
        kinds = json.loads(
            values.get(
                "suggestions.kinds",
                '["task_due","daily_summary","report_finished","indexing_finished"]',
            )
        )
        return {"enabled": values.get("suggestions.enabled", "true") == "true", "kinds": kinds}

    async def update_settings(
        self, user_id: int, enabled: bool, kinds: list[str]
    ) -> dict[str, object]:
        allowed = {"task_due", "daily_summary", "report_finished", "indexing_finished"}
        kinds = sorted(set(kinds) & allowed)
        async with self.db.session_scope() as session:
            repo = SettingsRepository(session)
            await repo.set("suggestions.enabled", str(enabled).lower(), user_id)
            await repo.set("suggestions.kinds", json.dumps(kinds), user_id)
        return {"enabled": enabled, "kinds": kinds}

    async def emit(self, user_id: int, kind: str, key: str, title: str, body: str) -> None:
        prefs = await self.settings_for(user_id)
        kinds = prefs["kinds"]
        if (
            not self.settings.enable_proactive_suggestions
            or not prefs["enabled"]
            or not isinstance(kinds, list)
            or kind not in kinds
        ):
            return
        now = utcnow()
        if (
            self._quiet(now, self.settings.suggestion_quiet_hours)
            or self.settings.max_suggestions_per_day == 0
        ):
            return
        async with self.db.session_scope() as session:
            existing = await session.scalar(
                select(Suggestion.id).where(
                    Suggestion.user_id == user_id, Suggestion.dedupe_key == key
                )
            )
            if existing is not None:
                return
            count = (
                await session.scalar(
                    select(func.count())
                    .select_from(Suggestion)
                    .where(
                        Suggestion.user_id == user_id,
                        Suggestion.created_at >= datetime.combine(now.date(), time.min, tzinfo=UTC),
                    )
                )
                or 0
            )
            if count >= self.settings.max_suggestions_per_day:
                return
            session.add(
                Suggestion(
                    user_id=user_id,
                    kind=kind,
                    dedupe_key=key,
                    title=title[:200],
                    body=body,
                    status="new",
                )
            )

    async def list(self, user_id: int) -> list[Suggestion]:
        # Task dates are the source of truth; dedupe keys keep repeated refreshes harmless.
        now = utcnow()
        async with self.db.session_scope() as session:
            tasks = list(
                (
                    await session.scalars(
                        select(Task).where(
                            Task.user_id == user_id,
                            Task.completed.is_(False),
                            Task.due_at.is_not(None),
                            Task.due_at <= now,
                        )
                    )
                ).all()
            )
        for task in tasks:
            await self.emit(
                user_id,
                "task_due",
                f"task:{task.id}",
                "Task is due" if task.due_at and task.due_at >= now else "Task is overdue",
                task.title,
            )
        if await self.settings_for(user_id) and self.settings.enable_proactive_suggestions:
            today = now.date().isoformat()
            async with self.db.session_scope() as session:
                tasks_today = list(
                    (
                        await session.scalars(
                            select(Task).where(
                                Task.user_id == user_id,
                                Task.completed.is_(False),
                                Task.due_at.is_not(None),
                                Task.due_at < datetime.combine(now.date(), time.max, tzinfo=UTC),
                            )
                        )
                    ).all()
                )
            if tasks_today:
                await self.emit(
                    user_id,
                    "daily_summary",
                    f"daily:{today}",
                    "Today's tasks",
                    f"You have {len(tasks_today)} open task(s) due today or earlier.",
                )
        async with self.db.session_scope() as session:
            return list(
                (
                    await session.scalars(
                        select(Suggestion)
                        .where(Suggestion.user_id == user_id)
                        .order_by(Suggestion.created_at.desc())
                        .limit(100)
                    )
                ).all()
            )

    async def set_status(self, user_id: int, suggestion_id: int, status: str) -> Suggestion:
        async with self.db.session_scope() as session:
            row = await session.scalar(
                select(Suggestion).where(
                    Suggestion.id == suggestion_id, Suggestion.user_id == user_id
                )
            )
            if row is None:
                raise NotFoundError("Suggestion not found.")
            row.status = status
            row.updated_at = utcnow()
            await session.flush()
            return row
