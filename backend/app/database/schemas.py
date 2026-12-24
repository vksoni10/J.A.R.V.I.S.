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


class ConversationUpdate(BaseModel):
    title: str = Field(min_length=1, max_length=200)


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
    citations: list[dict[str, object]] = Field(default_factory=list)


class SearchHitRead(BaseModel):
    message_id: int
    conversation_id: int
    role: str
    snippet: str
    score: float


class RegisterRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=1, max_length=128)


class TokenResponse(BaseModel):
    token: str
    token_type: Literal["bearer"] = "bearer"
    expires_at: datetime
    user: UserRead


class AuthStatus(BaseModel):
    has_users: bool
    registration_open: bool


class WsTicketResponse(BaseModel):
    ticket: str
    expires_in_seconds: int


class PermissionsResponse(BaseModel):
    role: str
    permissions: list[str]


class ModelInfoRead(BaseModel):
    name: str
    size_mb: float
    family: str | None = None
    parameter_size: str | None = None
    quantization: str | None = None


class ModelsResponse(BaseModel):
    available: bool  # is Ollama reachable?
    version: str | None = None
    current: str
    current_installed: bool
    models: list[ModelInfoRead]


class SetModelRequest(BaseModel):
    model: str = Field(min_length=1, max_length=100)


class ModelTestRequest(BaseModel):
    prompt: str = Field(default="Say hello in one short sentence.", min_length=1, max_length=500)


class ModelTestResponse(BaseModel):
    model: str
    reply: str
    first_token_ms: float | None
    total_ms: float
    tokens_per_second: float
    completion_tokens: int


class FeedbackRequest(BaseModel):
    rating: Literal["up", "down"]
    reason: Literal["wrong", "unhelpful", "slow", "unsafe", "other"] | None = None
    comment: str | None = Field(default=None, max_length=1000)


class FeedbackRead(ORMModel):
    message_id: int
    rating: Literal["up", "down"]
    reason: str | None = None
    comment: str | None = None
    created_at: datetime


class ApprovalCreate(BaseModel):
    tool_name: str = Field(min_length=1, max_length=100)
    arguments: dict[str, object]


class ApprovalDecision(BaseModel):
    decision: Literal["approved", "rejected"]


class ApprovalRead(ORMModel):
    id: int
    tool_name: str
    arguments_json: str
    action_hash: str
    status: str
    expires_at: datetime
    created_at: datetime
    resolved_at: datetime | None = None


class DocumentRead(ORMModel):
    id: int
    filename: str
    content_type: str
    status: Literal["indexed", "failed"]
    page_count: int
    chunk_count: int
    created_at: datetime
    updated_at: datetime


class ToolExecutionRequest(BaseModel):
    tool: str = Field(min_length=1, max_length=100)
    arguments: dict[str, object]
    approval_id: int | None = Field(default=None, gt=0)
