"""Tests for the query layer: users, conversations, messages, search, settings, audit log."""

import json

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import AuditLog, Conversation, Message, User
from app.database.repositories import (
    AuditRepository,
    ChatRepository,
    SettingsRepository,
    UserRepository,
)
from app.exceptions import ConflictError, InvalidInputError, NotFoundError


async def test_create_and_find_users(session: AsyncSession) -> None:
    repo = UserRepository(session)
    user = await repo.create("  Ada  ", "hash")
    assert user.id is not None
    assert user.username == "ada"  # trimmed and lower-cased
    assert user.created_at.tzinfo is not None
    assert user.is_active is True
    found = await repo.get_by_username("ADA")
    assert found is not None and found.id == user.id
    assert await repo.get_by_username("nobody") is None
    assert await repo.count() == 1


async def test_duplicate_usernames_are_rejected_case_insensitively(session: AsyncSession) -> None:
    repo = UserRepository(session)
    await repo.create("ada", "hash")
    with pytest.raises(ConflictError):
        await repo.create("ADA", "hash")


async def test_invalid_usernames_are_rejected(session: AsyncSession) -> None:
    repo = UserRepository(session)
    for bad in ("", "   ", "x" * 65):
        with pytest.raises(InvalidInputError):
            await repo.create(bad, "hash")


async def test_record_login_sets_the_timestamp(session: AsyncSession) -> None:
    repo = UserRepository(session)
    user = await repo.create("ada", "hash")
    assert user.last_login_at is None
    await repo.record_login(user)
    assert user.last_login_at is not None and user.last_login_at.tzinfo is not None


async def test_messages_are_saved_and_listed_oldest_first(session: AsyncSession, make_user) -> None:
    ada = await make_user("ada")
    chat = ChatRepository(session)
    conversation = await chat.create_conversation(ada.id, "Hello")
    await chat.add_message(ada.id, conversation.id, "user", "first")
    await chat.add_message(ada.id, conversation.id, "assistant", "second", agent_name="supervisor")
    await chat.add_message(ada.id, conversation.id, "user", "third")
    messages = await chat.list_messages(ada.id, conversation.id)
    assert [m.content for m in messages] == ["first", "second", "third"]
    assert messages[1].agent_name == "supervisor"


async def test_message_pagination(session: AsyncSession, make_user) -> None:
    ada = await make_user("ada")
    chat = ChatRepository(session)
    conversation = await chat.create_conversation(ada.id)
    for n in range(1, 6):
        await chat.add_message(ada.id, conversation.id, "user", f"m{n}")
    newest = await chat.list_messages(ada.id, conversation.id, limit=2)
    assert [m.content for m in newest] == ["m4", "m5"]
    older = await chat.list_messages(ada.id, conversation.id, limit=2, before_id=newest[0].id)
    assert [m.content for m in older] == ["m2", "m3"]


async def test_metadata_and_sources_are_stored_as_json(session: AsyncSession, make_user) -> None:
    ada = await make_user("ada")
    chat = ChatRepository(session)
    conversation = await chat.create_conversation(ada.id)
    message = await chat.add_message(
        ada.id,
        conversation.id,
        "assistant",
        "answer",
        metadata={"model": "qwen2.5:3b"},
        sources=[{"doc": "notes.pdf", "page": 3}],
    )
    assert json.loads(message.metadata_json or "") == {"model": "qwen2.5:3b"}
    assert json.loads(message.sources_json or "") == [{"doc": "notes.pdf", "page": 3}]


async def test_invalid_messages_are_rejected(session: AsyncSession, make_user) -> None:
    ada = await make_user("ada")
    chat = ChatRepository(session)
    conversation = await chat.create_conversation(ada.id)
    with pytest.raises(InvalidInputError):
        await chat.add_message(ada.id, conversation.id, "robot", "hi")
    with pytest.raises(InvalidInputError):
        await chat.add_message(ada.id, conversation.id, "user", "   ")


async def test_recently_active_conversations_come_first(session: AsyncSession, make_user) -> None:
    ada = await make_user("ada")
    chat = ChatRepository(session)
    older = await chat.create_conversation(ada.id, "older")
    newer = await chat.create_conversation(ada.id, "newer")
    assert [c.title for c in await chat.list_conversations(ada.id)] == ["newer", "older"]
    await chat.add_message(ada.id, older.id, "user", "bump")
    assert [c.title for c in await chat.list_conversations(ada.id)] == ["older", "newer"]
    assert newer.id != older.id


async def test_users_cannot_touch_each_others_conversations(
    session: AsyncSession, make_user
) -> None:
    ada, bob = await make_user("ada"), await make_user("bob")
    chat = ChatRepository(session)
    conversation = await chat.create_conversation(ada.id, "private")
    await chat.add_message(ada.id, conversation.id, "user", "secret plans")

    assert await chat.get_conversation(bob.id, conversation.id) is None
    assert await chat.list_conversations(bob.id) == []
    with pytest.raises(NotFoundError):
        await chat.list_messages(bob.id, conversation.id)
    with pytest.raises(NotFoundError):
        await chat.add_message(bob.id, conversation.id, "user", "intruder")
    with pytest.raises(NotFoundError):
        await chat.rename_conversation(bob.id, conversation.id, "mine now")
    assert await chat.delete_conversation(bob.id, conversation.id) is False
    with pytest.raises(NotFoundError):
        await chat.create_conversation(bob.id, "x", session_id=conversation.session_id)
    # Ada's data is untouched.
    assert len(await chat.list_messages(ada.id, conversation.id)) == 1


async def test_rename_conversation(session: AsyncSession, make_user) -> None:
    ada = await make_user("ada")
    chat = ChatRepository(session)
    conversation = await chat.create_conversation(ada.id, "old")
    renamed = await chat.rename_conversation(ada.id, conversation.id, "  new title ")
    assert renamed.title == "new title"
    with pytest.raises(InvalidInputError):
        await chat.rename_conversation(ada.id, conversation.id, "  ")


async def test_search_finds_only_the_users_own_messages(session: AsyncSession, make_user) -> None:
    ada, bob = await make_user("ada"), await make_user("bob")
    chat = ChatRepository(session)
    ada_chat = await chat.create_conversation(ada.id)
    bob_chat = await chat.create_conversation(bob.id)
    await chat.add_message(ada.id, ada_chat.id, "user", "I prefer Python for backend work")
    await chat.add_message(bob.id, bob_chat.id, "user", "Python is also my favourite")

    hits = await chat.search(ada.id, "python backend")
    assert [h.conversation_id for h in hits] == [ada_chat.id]
    assert "[Python]" in hits[0].snippet or "[backend]" in hits[0].snippet
    assert await chat.search(ada.id, "favourite") == []  # that word only appears in Bob's chat


async def test_search_survives_hostile_input(session: AsyncSession, make_user) -> None:
    ada = await make_user("ada")
    chat = ChatRepository(session)
    conversation = await chat.create_conversation(ada.id)
    await chat.add_message(ada.id, conversation.id, "user", "plain words here")
    for query in (
        '"unbalanced',
        "AND OR NOT",
        "a*b NEAR(c)",
        "'; DROP TABLE messages; --",
        "   ",
        "",
    ):
        await chat.search(ada.id, query)  # must not raise
    assert len(await chat.list_messages(ada.id, conversation.id)) == 1


async def test_deleting_a_conversation_removes_messages_and_search_hits(
    session: AsyncSession, make_user
) -> None:
    ada = await make_user("ada")
    chat = ChatRepository(session)
    conversation = await chat.create_conversation(ada.id)
    await chat.add_message(ada.id, conversation.id, "user", "temporary pineapple note")
    assert len(await chat.search(ada.id, "pineapple")) == 1
    assert await chat.delete_conversation(ada.id, conversation.id) is True
    assert await chat.search(ada.id, "pineapple") == []
    assert await session.scalar(select(func.count()).select_from(Message)) == 0
    assert await session.scalar(select(func.count()).select_from(Conversation)) == 0


async def test_deleting_a_user_removes_their_data_but_keeps_audit_rows(
    session: AsyncSession, make_user
) -> None:
    ada = await make_user("ada")
    chat = ChatRepository(session)
    conversation = await chat.create_conversation(ada.id)
    await chat.add_message(ada.id, conversation.id, "user", "hello")
    await AuditRepository(session).record("login", user_id=ada.id)
    await session.commit()

    await session.execute(delete(User).where(User.id == ada.id))
    await session.commit()
    session.expire_all()

    assert await session.scalar(select(func.count()).select_from(Conversation)) == 0
    audit_rows = (await session.execute(select(AuditLog))).scalars().all()
    assert len(audit_rows) == 1 and audit_rows[0].user_id is None


async def test_settings_are_stored_per_user_and_globally(session: AsyncSession, make_user) -> None:
    ada = await make_user("ada")
    settings_repo = SettingsRepository(session)
    assert await settings_repo.get("theme", ada.id) is None
    await settings_repo.set("theme", "dark", ada.id)
    await settings_repo.set("theme", "light")  # global
    await settings_repo.set("theme", "dark-blue", ada.id)  # update, not duplicate
    assert await settings_repo.get("theme", ada.id) == "dark-blue"
    assert await settings_repo.get("theme") == "light"
    await settings_repo.set("language", "en", ada.id)
    assert await settings_repo.all(ada.id) == {"theme": "dark-blue", "language": "en"}
    assert await settings_repo.all() == {"theme": "light"}


async def test_audit_log_masks_secrets_and_lists_newest_first(
    session: AsyncSession, make_user
) -> None:
    ada = await make_user("ada")
    audit = AuditRepository(session)
    await audit.record("login", user_id=ada.id, details={"user": "ada", "password": "hunter2"})
    await audit.record("logout", user_id=ada.id, ip_address="127.0.0.1")
    entries = await audit.list_recent(ada.id)
    assert [e.event_type for e in entries] == ["logout", "login"]
    stored = json.loads(entries[1].details_json or "{}")
    assert stored == {"user": "ada", "password": "[REDACTED]"}
    assert "hunter2" not in (entries[1].details_json or "")
