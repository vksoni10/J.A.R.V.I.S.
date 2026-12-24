"""Tests for the LangGraph agent graph (needs langgraph installed)."""

from app.agents.graph import Orchestrator
from app.agents.state import AgentRegistry
from app.agents.supervisor import Supervisor


async def route(orchestrator: Orchestrator, text: str, conversation_id: int | None = None):
    return await orchestrator.route(user_id=1, conversation_id=conversation_id, text=text)


async def test_simple_chat_skips_the_planner() -> None:
    result = await route(Orchestrator(), "Hi JARVIS, how are you today?")
    assert result.intent == "chat" and result.selected_agent == "chat"
    assert not result.needs_plan and result.capability_notice is None
    assert len(result.trace) == 1 and result.trace[0].startswith("classify:rules:chat")
    assert not any(step.startswith("plan") for step in result.trace)


async def test_multi_step_requests_go_through_the_planner() -> None:
    result = await route(
        Orchestrator(),
        "Research LangGraph, summarize its architecture and save the report as a Markdown file",
    )
    assert result.needs_plan and result.intent == "research"
    assert result.trace[-1] == "plan:unavailable"
    assert result.execution_plan is None


async def test_requests_for_missing_agents_are_answered_by_chat_with_an_honest_notice() -> None:
    result = await route(Orchestrator(), "Remind me to call mum tomorrow at 6pm")
    assert result.intent == "tasks" and result.selected_agent == "chat"
    assert result.capability_notice is not None and "cannot create" in result.capability_notice


async def test_a_registered_agent_takes_over_with_no_notice() -> None:
    registry = AgentRegistry()
    registry.register("productivity_agent")
    result = await route(Orchestrator(Supervisor(), registry), "Remind me to call mum tomorrow")
    assert result.selected_agent == "productivity_agent" and result.capability_notice is None


async def test_coding_questions_need_no_notice() -> None:
    result = await route(Orchestrator(), "Write a Python function that reverses a linked list")
    assert result.intent == "coding" and result.capability_notice is None


async def test_each_request_starts_clean_even_in_the_same_conversation() -> None:
    orchestrator = Orchestrator()
    first = await route(orchestrator, "Remind me to call mum", conversation_id=5)
    second = await route(orchestrator, "Tell me a joke", conversation_id=5)
    assert first.intent == "tasks" and second.intent == "chat"
    assert second.capability_notice is None and len(second.trace) == 1


async def test_the_result_summary_for_the_browser() -> None:
    result = await route(Orchestrator(), "Search the web for cheap flights")
    event = result.as_event()
    assert event["type"] == "route" and event["intent"] == "research"
    assert event["agent"] == "chat" and event["source"] == "rules"
    assert set(event) == {"type", "intent", "agent", "confidence", "source", "needs_plan", "plan"}


def test_thread_ids_are_per_conversation() -> None:
    assert Orchestrator.thread_id(1, 7) == "user1-conv7"
    first, second = Orchestrator.thread_id(1, None), Orchestrator.thread_id(1, None)
    assert first != second and first.startswith("user1-new-")
