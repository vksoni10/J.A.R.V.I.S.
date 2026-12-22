"""What the agent graph knows about one request, and which agents exist.

The state is a plain dictionary that every node in the graph reads and updates. It is kept
simple (text, numbers, lists of dictionaries) so the checkpointer can save it to disk.
"""

from __future__ import annotations

from typing import Any, TypedDict

from app.agents.router import INTENTS


class AgentState(TypedDict, total=False):
    # who and what
    user_id: int
    session_id: int | None  # the conversation this request belongs to
    user_message: str
    conversation_history: list[dict[str, str]]  # recent messages, oldest first
    # what the router decided
    detected_intent: str
    intent_confidence: float
    route_source: str  # rules | llm | fallback
    needs_plan: bool
    selected_agent: str
    capability_notice: str | None
    # filled in by later steps
    execution_plan: list[dict[str, Any]] | None
    tool_results: list[dict[str, Any]]
    retrieved_documents: list[dict[str, Any]]
    memory_context: list[dict[str, Any]]
    internet_results: list[dict[str, Any]]
    approval_status: str | None
    execution_status: str
    error_details: str | None
    final_response: str | None
    trace: list[str]  # a readable record of every decision, for the explainability view


AGENT_FOR_INTENT: dict[str, str] = {
    "chat": "chat",
    "research": "research_agent",
    "documents": "rag_agent",
    "tasks": "productivity_agent",
    "computer": "computer_agent",
    "coding": "coding_agent",
    "memory": "memory_agent",
}

# When a request needs an agent that is not built yet, the chat model answers instead, but is told
# honestly what it cannot do so it never pretends to have set a reminder or read a file.
CAPABILITY_NOTICES: dict[str, str] = {
    "research": (
        "The user wants information from the internet. JARVIS cannot browse the web yet, so you "
        "cannot know recent events. Say so, and share only what you reliably know."
    ),
    "documents": (
        "The user is asking about their own documents. JARVIS cannot read uploaded documents "
        "yet. Say so; do not guess what a document contains."
    ),
    "tasks": (
        "The user is asking about tasks or reminders. JARVIS cannot create, change or list "
        "tasks and reminders yet. Say so clearly; never claim a reminder was set."
    ),
    "computer": (
        "The user wants something done on their computer. JARVIS cannot control the computer "
        "yet. Say so; do not claim an action was performed."
    ),
    "memory": (
        "The user is asking JARVIS to remember or recall something. Long-term memory is not "
        "available yet. Say so; do not claim anything was saved."
    ),
}
# Intents with no entry above (chat, coding) are answered well by the chat model alone.


class AgentRegistry:
    """Which agents exist right now. Each later step registers the agent it builds."""

    def __init__(self, available: set[str] | None = None) -> None:
        self._available: set[str] = set(available) if available is not None else {"chat"}

    def register(self, agent: str) -> None:
        self._available.add(agent)

    def is_available(self, agent: str) -> bool:
        return agent in self._available

    def has_alternatives(self) -> bool:
        """Is any agent other than the chat model available? Until one is, choosing between
        intents cannot change what happens, so there is no point spending a model call on it."""
        return any(agent != "chat" for agent in self._available)

    def resolve(self, intent: str) -> tuple[str, str | None]:
        """(agent that will handle this intent now, notice for the chat model or None)."""
        agent = AGENT_FOR_INTENT.get(intent, "chat")
        if self.is_available(agent):
            return agent, None
        return "chat", CAPABILITY_NOTICES.get(intent)


def initial_state(
    *, user_id: int, conversation_id: int | None, text: str, history: list[dict[str, str]]
) -> AgentState:
    """A complete starting state. Every key is set so nothing stale survives from an earlier
    request on the same conversation."""
    assert set(AGENT_FOR_INTENT) == set(INTENTS)
    return {
        "user_id": user_id,
        "session_id": conversation_id,
        "user_message": text,
        "conversation_history": history,
        "detected_intent": "chat",
        "intent_confidence": 0.0,
        "route_source": "none",
        "needs_plan": False,
        "selected_agent": "chat",
        "capability_notice": None,
        "execution_plan": None,
        "tool_results": [],
        "retrieved_documents": [],
        "memory_context": [],
        "internet_results": [],
        "approval_status": None,
        "execution_status": "received",
        "error_details": None,
        "final_response": None,
        "trace": [],
    }
