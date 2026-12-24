"""SQLite-backed tasks, priority ordering and one-shot reminder delivery."""

from datetime import UTC, datetime

from sqlalchemy import select

from app.algorithms.priority_queue import PriorityQueue
from app.database.database import Database
from app.database.models import Task, utcnow


class TaskService:
    def __init__(self, db: Database) -> None:
        self.db = db

    async def list_tasks(self, user_id: int, *, today_only: bool = False) -> list[Task]:
        async with self.db.session_scope() as session:
            rows = list(
                await session.scalars(
                    select(Task).where(Task.user_id == user_id, Task.completed.is_(False))
                )
            )
        if today_only:
            today = datetime.now(UTC).date()
            rows = [
                row
                for row in rows
                if row.due_at is None or row.due_at.astimezone(UTC).date() <= today
            ]
        queue: PriorityQueue[Task] = PriorityQueue()
        for row in rows:
            queue.push(row, priority=row.priority)
        ordered: list[Task] = []
        while queue:
            ordered.append(queue.pop())
        return ordered

    async def create(
        self, user_id: int, title: str, due_at: datetime | None, priority: int
    ) -> Task:
        async with self.db.session_scope() as session:
            task = Task(user_id=user_id, title=title.strip(), due_at=due_at, priority=priority)
            session.add(task)
            await session.commit()
            await session.refresh(task)
            return task

    async def update(self, user_id: int, task_id: int, *, completed: bool) -> Task | None:
        async with self.db.session_scope() as session:
            task = await session.scalar(
                select(Task).where(Task.id == task_id, Task.user_id == user_id)
            )
            if task is None:
                return None
            task.completed = completed
            await session.commit()
            return task

    async def due_reminders(self) -> list[Task]:
        async with self.db.session_scope() as session:
            rows = list(
                await session.scalars(
                    select(Task).where(
                        Task.completed.is_(False),
                        Task.due_at.is_not(None),
                        Task.due_at <= utcnow(),
                        Task.reminded_at.is_(None),
                    )
                )
            )
            return rows

    async def mark_reminded(self, task_id: int) -> None:
        async with self.db.session_scope() as session:
            task = await session.get(Task, task_id)
            if task is not None and task.reminded_at is None:
                task.reminded_at = utcnow()
                await session.commit()

    async def today_summary(self, user_id: int) -> str:
        tasks = await self.list_tasks(user_id, today_only=True)
        if not tasks:
            return "No open tasks are scheduled for today."
        return "Today's open tasks:\n" + "\n".join(f"- {task.title}" for task in tasks)
