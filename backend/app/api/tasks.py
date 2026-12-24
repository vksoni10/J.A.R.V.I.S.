"""Authenticated tasks, reminders and daily summary."""

from datetime import datetime

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from app.database.models import Task
from app.dependencies import CurrentAuth
from app.exceptions import InvalidInputError, NotFoundError

router = APIRouter(prefix="/api/tasks", tags=["tasks"])


class TaskCreate(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    due_at: datetime | None = None
    priority: int = Field(default=3, ge=1, le=5)


class TaskUpdate(BaseModel):
    completed: bool


class TaskRead(BaseModel):
    id: int
    title: str
    due_at: datetime | None
    priority: int
    completed: bool

    @classmethod
    def from_task(cls, task: Task) -> "TaskRead":
        return cls(
            id=task.id,
            title=task.title,
            due_at=task.due_at,
            priority=task.priority,
            completed=task.completed,
        )


@router.get("", response_model=list[TaskRead])
async def list_tasks(context: CurrentAuth, request: Request) -> list[TaskRead]:
    return [
        TaskRead.from_task(row) for row in await request.app.state.tasks.list_tasks(context.user.id)
    ]


@router.get("/today")
async def daily_summary(context: CurrentAuth, request: Request) -> dict[str, str]:
    return {"summary": await request.app.state.tasks.today_summary(context.user.id)}


@router.post("", response_model=TaskRead, status_code=201)
async def create_task(body: TaskCreate, context: CurrentAuth, request: Request) -> TaskRead:
    title = body.title.strip()
    if not title:
        raise InvalidInputError("Task title cannot be blank.")
    if body.due_at is not None and body.due_at.tzinfo is None:
        raise InvalidInputError("Reminder time must include a timezone.")
    task = await request.app.state.tasks.create(context.user.id, title, body.due_at, body.priority)
    return TaskRead.from_task(task)


@router.patch("/{task_id}", response_model=TaskRead)
async def update_task(
    task_id: int, body: TaskUpdate, context: CurrentAuth, request: Request
) -> TaskRead:
    task = await request.app.state.tasks.update(context.user.id, task_id, completed=body.completed)
    if task is None:
        raise NotFoundError("Task not found.")
    return TaskRead.from_task(task)
