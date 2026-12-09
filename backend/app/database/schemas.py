"""Pydantic models describing what the API accepts and returns.

They are separate from the database tables on purpose: a table has columns the outside world
must never see (for example `password_hash`), so responses are built from these models only.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class UserRead(ORMModel):
    id: int
    username: str
    role: str
    is_active: bool
    created_at: datetime
    last_login_at: datetime | None = None


class ConversationCreate(BaseModel):
    title: str = Field(default="New conversation", min_length=1, max_length=200)


class ConversationRead(ORMModel):
    id: int
    session_id: int
    title: str
    created_at: datetime
    updated_at: datetime


class MessageCreate(BaseModel):
    content: str = Field(min_length=1, max_length=20000)


class MessageRead(ORMModel):
    id: int
    conversation_id: int
    role: Literal["user", "assistant", "system", "tool"]
    content: str
    created_at: datetime
    token_count: int | None = None
    agent_name: str | None = None


class SearchHitRead(BaseModel):
    message_id: int
    conversation_id: int
    role: str
    snippet: str
    score: float
