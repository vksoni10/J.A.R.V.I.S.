"""Approval records are scoped to an account and can be consumed only once."""

from datetime import timedelta

from app.database.models import utcnow
from app.database.repositories import ApprovalRepository
from app.security.approval import action_hash


async def test_approval_is_persisted_scoped_and_one_time(session, make_user) -> None:
    owner = await make_user("owner")
    other = await make_user("other")
    args = {"path": "notes/a.txt", "content": "hello"}
    fingerprint = action_hash(owner.id, "write_text_file", args)
    repository = ApprovalRepository(session)
    approval = await repository.create(
        owner.id,
        "write_text_file",
        '{"content":"hello","path":"notes/a.txt"}',
        fingerprint,
        utcnow() + timedelta(minutes=5),
    )
    approval_id = approval.id
    approval.status = "approved"
    await session.commit()

    assert await repository.get(other.id, approval_id) is None
    assert await repository.consume(owner.id, approval_id, "0" * 64, utcnow()) is False
    assert await repository.consume(owner.id, approval_id, fingerprint, utcnow()) is True
    await session.commit()
    assert await repository.consume(owner.id, approval_id, fingerprint, utcnow()) is False
