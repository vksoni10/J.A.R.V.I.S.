"""The agent graph: a small state machine built with LangGraph.

    START -> classify -> (needs a multi-step plan?) -> plan -> END
                      \\-> (simple request) ---------------> END

`classify` asks the Supervisor what the request is about. `plan` is a placeholder until Step 11.
Simple requests skip it entirely, so ordinary chat costs nothing extra.

The graph decides *what to do*. Streaming the final answer to the browser stays in ChatService,
which keeps token-by-token delivery simple and independent of LangGraph.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from langgraph.graph import END, START, StateGraph

from app.agents.planner import PlannerBackend, make_plan
from app.agents.state import AgentRegistry, AgentState, initial_state
from app.agents.supervisor import Supervisor
from app.llm.types import ChatMessage

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RouteResult:
    intent: str
    confidence: float
    source: str  # rules | llm | fallback
    selected_agent: str
    needs_plan: bool
    capability_notice: str | None
    trace: tuple[str, ...]
    execution_plan: tuple[dict[str, Any], ...] | None = None

    def as_event(self) -> dict[str, Any]:
        """The summary sent to the browser."""
        return {
            "type": "route",
            "intent": self.intent,
            "agent": self.selected_agent,
            "confidence": round(self.confidence, 2),
            "source": self.source,
            "needs_plan": self.needs_plan,
            "plan": list(self.execution_plan) if self.execution_plan is not None else None,
        }


FALLBACK_ROUTE = RouteResult("chat", 0.0, "fallback", "chat", False, None, ("route:failed",))


def build_graph(
    supervisor: Supervisor,
    registry: AgentRegistry,
    checkpointer: Any = None,
    planner_backend: PlannerBackend | None = None,
    tool_names: set[str] | None = None,
) -> Any:
    async def classify(state: AgentState) -> dict[str, Any]:
        history = [ChatMessage(m["role"], m["content"]) for m in state["conversation_history"]]
        decision = await supervisor.decide(state["user_message"], history)
        agent, notice = registry.resolve(decision.intent)
        label = f"classify:{decision.source}:{decision.intent}:{decision.confidence:.2f}"
        return {
            "detected_intent": decision.intent,
            "intent_confidence": decision.confidence,
            "route_source": decision.source,
            "needs_plan": decision.needs_plan,
            "selected_agent": agent,
            "capability_notice": notice,
            "execution_status": "routed",
            "trace": [*state["trace"], label],
        }

    async def plan(state: AgentState) -> dict[str, Any]:
        if planner_backend is None or not tool_names:
            return {
                "execution_plan": None,
                "trace": [*state["trace"], "plan:unavailable"],
            }
        try:
            proposed = await make_plan(planner_backend, state["user_message"], tool_names)
        except Exception:
            logger.exception("Plan generation failed")
            return {"execution_plan": None, "trace": [*state["trace"], "plan:rejected"]}
        return {
            "execution_plan": [step.model_dump(mode="json") for step in proposed.steps],
            "trace": [*state["trace"], f"plan:validated:{len(proposed.steps)}"],
        }

    def after_classify(state: AgentState) -> str:
        return "plan" if state["needs_plan"] else "done"

    graph = StateGraph(AgentState)
    graph.add_node("classify", classify)
    graph.add_node("plan", plan)
    graph.add_edge(START, "classify")
    graph.add_conditional_edges("classify", after_classify, {"plan": "plan", "done": END})
    graph.add_edge("plan", END)
    return graph.compile(checkpointer=checkpointer)


class Orchestrator:
    def __init__(
        self,
        supervisor: Supervisor | None = None,
        registry: AgentRegistry | None = None,
        checkpointer: Any = None,
        planner_backend: PlannerBackend | None = None,
        tool_names: set[str] | None = None,
    ) -> None:
        self.supervisor = supervisor or Supervisor()
        self.registry = registry or AgentRegistry()
        self.planner_backend = planner_backend
        self.tool_names = tool_names or set()
        self.graph = build_graph(
            self.supervisor, self.registry, checkpointer, self.planner_backend, self.tool_names
        )

    def attach_checkpointer(self, checkpointer: Any) -> None:
        """Start saving progress. The graph is rebuilt, since it is compiled around the saver."""
        self.graph = build_graph(
            self.supervisor, self.registry, checkpointer, self.planner_backend, self.tool_names
        )

    @staticmethod
    def thread_id(user_id: int, conversation_id: int | None) -> str:
        # One saved thread per conversation; a request with no conversation yet gets its own.
        suffix = (
            f"conv{conversation_id}"
            if conversation_id is not None
            else f"new-{uuid.uuid4().hex[:8]}"
        )
        return f"user{user_id}-{suffix}"

    async def route(
        self,
        *,
        user_id: int,
        conversation_id: int | None,
        text: str,
        history: Sequence[ChatMessage] = (),
    ) -> RouteResult:
        state = initial_state(
            user_id=user_id,
            conversation_id=conversation_id,
            text=text,
            history=[{"role": m.role, "content": m.content} for m in history][-6:],
        )
        config = {"configurable": {"thread_id": self.thread_id(user_id, conversation_id)}}
        final = await self.graph.ainvoke(state, config)
        return RouteResult(
            intent=final["detected_intent"],
            confidence=final["intent_confidence"],
            source=final["route_source"],
            selected_agent=final["selected_agent"],
            needs_plan=final["needs_plan"],
            capability_notice=final["capability_notice"],
            trace=tuple(final["trace"]),
            execution_plan=(
                tuple(final["execution_plan"]) if final.get("execution_plan") is not None else None
            ),
        )
