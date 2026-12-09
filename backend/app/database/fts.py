"""Full-text search over messages, using SQLite's FTS5 engine.

The virtual table `messages_fts` and the triggers that keep it in sync are created by the
first migration. This module only searches it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

_WORD = re.compile(r"\w+", re.UNICODE)

_SEARCH_SQL = text(
    """
    SELECT m.id AS message_id,
           m.conversation_id AS conversation_id,
           m.role AS role,
           snippet(messages_fts, 0, '[', ']', '...', 12) AS snippet,
           bm25(messages_fts) AS score
    FROM messages_fts
    JOIN messages AS m ON m.id = messages_fts.rowid
    JOIN conversations AS c ON c.id = m.conversation_id
    JOIN sessions AS s ON s.id = c.session_id
    WHERE messages_fts MATCH :match AND s.user_id = :user_id
    ORDER BY score
    LIMIT :limit
    """
)


@dataclass(frozen=True)
class SearchHit:
    message_id: int
    conversation_id: int
    role: str
    snippet: str
    score: float


def to_fts_query(user_text: str) -> str | None:
    """Turn what a person typed into a safe FTS5 query (all words must match).

    FTS5 has its own query syntax (quotes, AND, OR, NEAR, *). Passing raw user input to it
    can raise errors or change the meaning, so we keep only word characters and quote each.
    """
    words = _WORD.findall(user_text)
    if not words:
        return None
    return " ".join(f'"{word}"' for word in words)


async def search_messages(
    session: AsyncSession, user_id: int, query: str, limit: int = 20
) -> list[SearchHit]:
    """Search one user's messages. Results are best-first and never include other users' data."""
    match = to_fts_query(query)
    if match is None:
        return []
    limit = max(1, min(limit, 100))
    result = await session.execute(
        _SEARCH_SQL, {"match": match, "user_id": user_id, "limit": limit}
    )
    return [
        SearchHit(
            message_id=row.message_id,
            conversation_id=row.conversation_id,
            role=row.role,
            snippet=row.snippet,
            score=float(row.score),
        )
        for row in result
    ]
