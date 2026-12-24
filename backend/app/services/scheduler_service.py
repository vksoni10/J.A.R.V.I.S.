"""Runs pending SQLite reminders after startup and on a short local interval."""

import asyncio
import logging

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from app.services.notification_service import notify
from app.services.task_service import TaskService

logger = logging.getLogger(__name__)


class ReminderScheduler:
    def __init__(self, tasks: TaskService) -> None:
        self.tasks = tasks
        self.scheduler = AsyncIOScheduler(timezone="UTC")
        self.scheduler.add_job(
            self.check, "interval", seconds=15, id="jarvis-reminders", max_instances=1
        )

    async def check(self) -> None:
        try:
            for task in await self.tasks.due_reminders():
                delivered = await asyncio.to_thread(notify, "JARVIS reminder", task.title)
                if delivered:
                    await self.tasks.mark_reminded(task.id)
        except Exception:
            logger.exception("Reminder check failed; pending reminders will be retried")

    async def start(self) -> None:
        await self.check()
        self.scheduler.start()

    def stop(self) -> None:
        if self.scheduler.running:
            self.scheduler.shutdown(wait=False)
