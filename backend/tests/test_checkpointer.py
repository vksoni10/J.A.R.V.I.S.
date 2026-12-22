"""Tests that agent progress can be saved to disk (needs langgraph and its SQLite saver)."""

from app.agents.checkpointer import open_checkpointer
from app.agents.graph import Orchestrator


async def test_progress_is_saved_per_conversation(tmp_path) -> None:
    path = tmp_path / "data" / "checkpoints.db"
    async with open_checkpointer(path) as saver:
        orchestrator = Orchestrator(checkpointer=saver)
        await orchestrator.route(
            user_id=1, conversation_id=5, text="Remind me to call mum tomorrow"
        )
        config = {"configurable": {"thread_id": Orchestrator.thread_id(1, 5)}}
        snapshot = await orchestrator.graph.aget_state(config)
        assert snapshot.values["detected_intent"] == "tasks"
        assert snapshot.values["user_message"] == "Remind me to call mum tomorrow"
    assert path.exists() and path.stat().st_size > 0


async def test_a_new_request_replaces_the_old_one_in_the_saved_state(tmp_path) -> None:
    async with open_checkpointer(tmp_path / "cp.db") as saver:
        orchestrator = Orchestrator(checkpointer=saver)
        await orchestrator.route(user_id=1, conversation_id=5, text="Remind me to call mum")
        await orchestrator.route(user_id=1, conversation_id=5, text="Tell me a joke")
        config = {"configurable": {"thread_id": Orchestrator.thread_id(1, 5)}}
        values = (await orchestrator.graph.aget_state(config)).values
        assert values["detected_intent"] == "chat" and len(values["trace"]) == 1


async def test_attaching_a_checkpointer_later_works(tmp_path) -> None:
    orchestrator = Orchestrator()
    async with open_checkpointer(tmp_path / "cp.db") as saver:
        orchestrator.attach_checkpointer(saver)
        result = await orchestrator.route(user_id=2, conversation_id=9, text="Open the calculator")
        assert result.intent == "computer"
        config = {"configurable": {"thread_id": Orchestrator.thread_id(2, 9)}}
        assert (await orchestrator.graph.aget_state(config)).values["detected_intent"] == "computer"


async def test_separate_conversations_have_separate_saved_state(tmp_path) -> None:
    async with open_checkpointer(tmp_path / "cp.db") as saver:
        orchestrator = Orchestrator(checkpointer=saver)
        await orchestrator.route(user_id=1, conversation_id=1, text="Remind me to call mum")
        await orchestrator.route(user_id=1, conversation_id=2, text="Open the calculator")
        for conversation_id, expected in ((1, "tasks"), (2, "computer")):
            config = {"configurable": {"thread_id": Orchestrator.thread_id(1, conversation_id)}}
            assert (await orchestrator.graph.aget_state(config)).values[
                "detected_intent"
            ] == expected
