"""The query layer. Services and routes call these methods and never write SQL themselves.

Rules every repository follows:
- Repositories flush (so new rows get IDs) but never commit; the caller decides when a unit
  of work is complete.
- Anything belonging to a user is looked up *with* the user's ID, so one user can never read
  another's data. A missing or foreign row both read as "not found".
"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any, cast

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.engine import CursorResult
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.fts import SearchHit, search_messages
from app.database.models import (
    MESSAGE_ROLES,
    ActionApproval,
    AnswerTrace,
    AuditLog,
    AuthSession,
    ChatSession,
    Conversation,
    Document,
    Feedback,
    Message,
    Setting,
    User,
    utcnow,
)
from app.exceptions import ConflictError, InvalidInputError, NotFoundError
from app.monitoring.logger import sanitize
from app.security.validation import normalize_username


def _dump_json(value: Any | None) -> str | None:
    return None if value is None else json.dumps(value, ensure_ascii=False, default=str)


class UserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(self, username: str, password_hash: str, role: str = "user") -> User:
        name = normalize_username(username)
        if not 1 <= len(name) <= 64:
            raise InvalidInputError("Username must be between 1 and 64 characters.")
        if await self.get_by_username(name) is not None:
            raise ConflictError("That username is already taken.")
        user = User(username=name, password_hash=password_hash, role=role)
        self.session.add(user)
        try:
            await self.session.flush()
        except IntegrityError as exc:  # two requests raced for the same name
            await self.session.rollback()
            raise ConflictError("That username is already taken.") from exc
        return user

    async def get_by_id(self, user_id: int) -> User | None:
        return await self.session.get(User, user_id)

    async def get_by_username(self, username: str) -> User | None:
        result = await self.session.execute(
            select(User).where(User.username == normalize_username(username))
        )
        return result.scalar_one_or_none()

    async def count(self) -> int:
        return await self.session.scalar(select(func.count()).select_from(User)) or 0

    async def record_login(self, user: User) -> None:
        user.last_login_at = utcnow()
        await self.session.flush()

    async def set_password_hash(self, user: User, password_hash: str) -> None:
        user.password_hash = password_hash
        await self.session.flush()


class AuthSessionRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(
        self,
        user_id: int,
        token_hash: str,
        expires_at: datetime,
        *,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> AuthSession:
        auth_session = AuthSession(
            user_id=user_id,
            token_hash=token_hash,
            expires_at=expires_at,
            ip_address=ip_address,
            user_agent=(user_agent or "")[:255] or None,
        )
        self.session.add(auth_session)
        await self.session.flush()
        return auth_session

    async def find_active(self, token_hash: str, now: datetime) -> tuple[AuthSession, User] | None:
        """The login and its user, if the token is known, not revoked, not expired, user active."""
        result = await self.session.execute(
            select(AuthSession, User)
            .join(User, AuthSession.user_id == User.id)
            .where(
                AuthSession.token_hash == token_hash,
                AuthSession.revoked_at.is_(None),
                AuthSession.expires_at > now,
                User.is_active.is_(True),
            )
        )
        row = result.first()
        return None if row is None else (row[0], row[1])

    async def find_active_by_id(
        self, auth_session_id: int, now: datetime
    ) -> tuple[AuthSession, User] | None:
        """Is this login (looked up by ID, for long-lived connections) still valid?"""
        result = await self.session.execute(
            select(AuthSession, User)
            .join(User, AuthSession.user_id == User.id)
            .where(
                AuthSession.id == auth_session_id,
                AuthSession.revoked_at.is_(None),
                AuthSession.expires_at > now,
                User.is_active.is_(True),
            )
        )
        row = result.first()
        return None if row is None else (row[0], row[1])

    async def revoke(self, auth_session: AuthSession) -> None:
        auth_session.revoked_at = utcnow()
        await self.session.flush()

    async def revoke_all_for_user(self, user_id: int, except_id: int | None = None) -> None:
        stmt = update(AuthSession).where(
            AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None)
        )
        if except_id is not None:
            stmt = stmt.where(AuthSession.id != except_id)
        await self.session.execute(stmt.values(revoked_at=utcnow()))

    async def touch(self, auth_session: AuthSession) -> None:
        auth_session.last_seen_at = utcnow()
        await self.session.flush()

    async def delete_stale(self, before: datetime) -> None:
        """Remove logins that expired or were revoked before `before`."""
        await self.session.execute(
            delete(AuthSession).where(
                or_(AuthSession.expires_at < before, AuthSession.revoked_at < before)
            )
        )


class ChatRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    # --- sessions -------------------------------------------------------------------------

    async def create_session(self, user_id: int, name: str = "Default") -> ChatSession:
        chat_session = ChatSession(user_id=user_id, session_name=name)
        self.session.add(chat_session)
        await self.session.flush()
        return chat_session

    async def get_or_create_default_session(self, user_id: int) -> ChatSession:
        result = await self.session.execute(
            select(ChatSession)
            .where(ChatSession.user_id == user_id)
            .order_by(ChatSession.last_active_at.desc(), ChatSession.id.desc())
            .limit(1)
        )
        existing = result.scalar_one_or_none()
        return existing if existing is not None else await self.create_session(user_id)

    # --- conversations --------------------------------------------------------------------

    async def create_conversation(
        self, user_id: int, title: str = "New conversation", session_id: int | None = None
    ) -> Conversation:
        if session_id is None:
            chat_session = await self.get_or_create_default_session(user_id)
        else:
            owned = await self.session.get(ChatSession, session_id)
            if owned is None or owned.user_id != user_id:
                raise NotFoundError("Session not found.")
            chat_session = owned
        conversation = Conversation(session_id=chat_session.id, title=title.strip()[:200] or "New")
        self.session.add(conversation)
        await self.session.flush()
        return conversation

    async def get_conversation(self, user_id: int, conversation_id: int) -> Conversation | None:
        result = await self.session.execute(
            select(Conversation)
            .join(ChatSession, Conversation.session_id == ChatSession.id)
            .where(Conversation.id == conversation_id, ChatSession.user_id == user_id)
        )
        return result.scalar_one_or_none()

    async def require_conversation(self, user_id: int, conversation_id: int) -> Conversation:
        conversation = await self.get_conversation(user_id, conversation_id)
        if conversation is None:
            raise NotFoundError("Conversation not found.")
        return conversation

    async def list_conversations(
        self, user_id: int, limit: int = 50, offset: int = 0
    ) -> list[Conversation]:
        result = await self.session.execute(
            select(Conversation)
            .join(ChatSession, Conversation.session_id == ChatSession.id)
            .where(ChatSession.user_id == user_id)
            .order_by(Conversation.updated_at.desc(), Conversation.id.desc())
            .limit(max(1, min(limit, 200)))
            .offset(max(0, offset))
        )
        return list(result.scalars())

    async def rename_conversation(
        self, user_id: int, conversation_id: int, title: str
    ) -> Conversation:
        conversation = await self.require_conversation(user_id, conversation_id)
        new_title = title.strip()
        if not new_title:
            raise InvalidInputError("Title cannot be empty.")
        conversation.title = new_title[:200]
        await self.session.flush()
        return conversation

    async def delete_conversation(self, user_id: int, conversation_id: int) -> bool:
        conversation = await self.get_conversation(user_id, conversation_id)
        if conversation is None:
            return False
        # Delete messages explicitly so the search-index triggers fire for every row.
        await self.session.execute(
            delete(Message).where(Message.conversation_id == conversation.id)
        )
        await self.session.execute(delete(Conversation).where(Conversation.id == conversation.id))
        return True

    # --- messages -------------------------------------------------------------------------

    async def add_message(
        self,
        user_id: int,
        conversation_id: int,
        role: str,
        content: str,
        *,
        token_count: int | None = None,
        persona_id: int | None = None,
        agent_name: str | None = None,
        metadata: dict[str, Any] | None = None,
        sources: list[Any] | None = None,
    ) -> Message:
        if role not in MESSAGE_ROLES:
            raise InvalidInputError(f"Role must be one of: {', '.join(MESSAGE_ROLES)}.")
        if not content.strip():
            raise InvalidInputError("Message content cannot be empty.")
        conversation = await self.require_conversation(user_id, conversation_id)
        message = Message(
            conversation_id=conversation.id,
            role=role,
            content=content,
            token_count=token_count,
            persona_id=persona_id,
            agent_name=agent_name,
            metadata_json=_dump_json(metadata),
            sources_json=_dump_json(sources),
        )
        self.session.add(message)
        now = utcnow()
        conversation.updated_at = now
        chat_session = await self.session.get(ChatSession, conversation.session_id)
        if chat_session is not None:
            chat_session.last_active_at = now
        await self.session.flush()
        return message

    async def list_messages(
        self, user_id: int, conversation_id: int, limit: int = 100, before_id: int | None = None
    ) -> list[Message]:
        """The newest `limit` messages (older than `before_id` if given), oldest first."""
        await self.require_conversation(user_id, conversation_id)
        stmt = select(Message).where(Message.conversation_id == conversation_id)
        if before_id is not None:
            stmt = stmt.where(Message.id < before_id)
        stmt = stmt.order_by(Message.id.desc()).limit(max(1, min(limit, 500)))
        result = await self.session.execute(stmt)
        return list(reversed(list(result.scalars())))

    async def get_message(self, user_id: int, message_id: int) -> Message | None:
        """A message, only if it belongs to one of this user's conversations."""
        result = await self.session.execute(
            select(Message)
            .join(Conversation, Message.conversation_id == Conversation.id)
            .join(ChatSession, Conversation.session_id == ChatSession.id)
            .where(Message.id == message_id, ChatSession.user_id == user_id)
        )
        return result.scalar_one_or_none()

    async def search(self, user_id: int, query: str, limit: int = 20) -> list[SearchHit]:
        return await search_messages(self.session, user_id, query, limit)


class SettingsRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    @staticmethod
    def _owner(user_id: int | None) -> Any:
        return Setting.user_id.is_(None) if user_id is None else Setting.user_id == user_id

    async def _find(self, key: str, user_id: int | None) -> Setting | None:
        result = await self.session.execute(
            select(Setting).where(Setting.key == key, self._owner(user_id))
        )
        return result.scalar_one_or_none()

    async def get(self, key: str, user_id: int | None = None) -> str | None:
        setting = await self._find(key, user_id)
        return None if setting is None else setting.value

    async def set(self, key: str, value: str, user_id: int | None = None) -> None:
        setting = await self._find(key, user_id)
        if setting is None:
            self.session.add(Setting(user_id=user_id, key=key, value=value))
        else:
            setting.value = value
            setting.updated_at = utcnow()
        await self.session.flush()

    async def all(self, user_id: int | None = None) -> dict[str, str]:
        result = await self.session.execute(select(Setting).where(self._owner(user_id)))
        return {s.key: s.value for s in result.scalars()}


class AuditRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def record(
        self,
        event_type: str,
        *,
        user_id: int | None = None,
        details: dict[str, Any] | None = None,
        ip_address: str | None = None,
    ) -> AuditLog:
        """Write one audit event. Secrets inside `details` are masked before storing."""
        entry = AuditLog(
            event_type=event_type,
            user_id=user_id,
            details_json=_dump_json(sanitize(details)) if details else None,
            ip_address=ip_address,
        )
        self.session.add(entry)
        await self.session.flush()
        return entry

    async def list_recent(self, user_id: int | None = None, limit: int = 50) -> list[AuditLog]:
        stmt = select(AuditLog)
        if user_id is not None:
            stmt = stmt.where(AuditLog.user_id == user_id)
        result = await self.session.execute(
            stmt.order_by(AuditLog.id.desc()).limit(max(1, min(limit, 500)))
        )
        return list(result.scalars())


class FeedbackRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, user_id: int, message_id: int) -> Feedback | None:
        result = await self.session.execute(
            select(Feedback).where(Feedback.user_id == user_id, Feedback.message_id == message_id)
        )
        return result.scalar_one_or_none()

    async def upsert(
        self,
        user_id: int,
        message: Message,
        rating: str,
        *,
        reason: str | None = None,
        comment: str | None = None,
        model: str | None = None,
    ) -> Feedback:
        """Rate a message; rating it again replaces the earlier rating."""
        feedback = await self.get(user_id, message.id)
        if feedback is None:
            feedback = Feedback(user_id=user_id, message_id=message.id)
            self.session.add(feedback)
        feedback.rating = rating
        feedback.reason = reason
        feedback.comment = comment
        feedback.model = model
        feedback.persona_id = message.persona_id
        feedback.created_at = utcnow()
        await self.session.flush()
        return feedback

    async def delete(self, user_id: int, message_id: int) -> bool:
        feedback = await self.get(user_id, message_id)
        if feedback is None:
            return False
        await self.session.delete(feedback)
        await self.session.flush()
        return True


class TraceRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(
        self,
        message_id: int,
        *,
        agents: list[str],
        tools: list[Any] | None = None,
        chunks: list[Any] | None = None,
        memories: list[Any] | None = None,
        model: str | None = None,
        persona_id: int | None = None,
        latency_ms: float | None = None,
        first_token_ms: float | None = None,
    ) -> AnswerTrace:
        trace = AnswerTrace(
            message_id=message_id,
            agents_json=json.dumps(agents),
            tools_json=json.dumps(tools or [], default=str),
            chunks_json=json.dumps(chunks or [], default=str),
            memories_json=json.dumps(memories or [], default=str),
            model=model,
            persona_id=persona_id,
            latency_ms=latency_ms,
            first_token_ms=first_token_ms,
        )
        self.session.add(trace)
        await self.session.flush()
        return trace

    async def get_for_message(self, message_id: int) -> AnswerTrace | None:
        result = await self.session.execute(
            select(AnswerTrace).where(AnswerTrace.message_id == message_id)
        )
        return result.scalar_one_or_none()


class ApprovalRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(
        self,
        user_id: int,
        tool_name: str,
        arguments_json: str,
        action_hash: str,
        expires_at: datetime,
    ) -> ActionApproval:
        approval = ActionApproval(
            user_id=user_id,
            tool_name=tool_name,
            arguments_json=arguments_json,
            action_hash=action_hash,
            status="pending",
            expires_at=expires_at,
        )
        self.session.add(approval)
        await self.session.flush()
        return approval

    async def get(self, user_id: int, approval_id: int) -> ActionApproval | None:
        result = await self.session.execute(
            select(ActionApproval).where(
                ActionApproval.user_id == user_id, ActionApproval.id == approval_id
            )
        )
        return result.scalar_one_or_none()

    async def consume(
        self, user_id: int, approval_id: int, expected_hash: str, now: datetime
    ) -> bool:
        """Atomically spend a matching, approved request once and before its expiry."""
        result = cast(
            CursorResult[Any],
            await self.session.execute(
                update(ActionApproval)
                .where(
                    ActionApproval.id == approval_id,
                    ActionApproval.user_id == user_id,
                    ActionApproval.action_hash == expected_hash,
                    ActionApproval.status == "approved",
                    ActionApproval.expires_at > now,
                )
                .values(status="consumed", resolved_at=now)
            ),
        )
        return result.rowcount == 1


class DocumentRepository:
    """Look up indexed files only in the authenticated user's namespace."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(self, **values: Any) -> Document:
        document = Document(**values)
        self.session.add(document)
        await self.session.flush()
        return document

    async def get(self, user_id: int, document_id: int) -> Document | None:
        result = await self.session.execute(
            select(Document).where(Document.user_id == user_id, Document.id == document_id)
        )
        return result.scalar_one_or_none()

    async def get_by_hash(self, user_id: int, content_hash: str) -> Document | None:
        result = await self.session.execute(
            select(Document).where(
                Document.user_id == user_id, Document.content_hash == content_hash
            )
        )
        return result.scalar_one_or_none()

    async def list(self, user_id: int) -> list[Document]:
        result = await self.session.execute(
            select(Document)
            .where(Document.user_id == user_id)
            .order_by(Document.created_at.desc(), Document.id.desc())
        )
        return list(result.scalars())

    async def delete(self, document: Document) -> None:
        await self.session.delete(document)
        await self.session.flush()
