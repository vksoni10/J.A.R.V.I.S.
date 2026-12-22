"""Saving the agent graph's progress to disk, so a run can be paused and resumed.

Step 11 uses this for approvals: a plan pauses before a risky action, the person decides, and
the run carries on from where it stopped, even if the server restarted in between.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver


@asynccontextmanager
async def open_checkpointer(path: Path) -> AsyncIterator[AsyncSqliteSaver]:
    """Open (creating if needed) the checkpoint database. Use as `async with ... as saver`."""
    path.parent.mkdir(parents=True, exist_ok=True)
    async with AsyncSqliteSaver.from_conn_string(str(path)) as saver:
        yield saver
