"""The multi-agent LangGraph pipeline.

router ──new_app──▶ planner ──▶ architect ──▶ coder ──▶ reviewer ──ok──▶ responder ──▶ END
   │                               ▲                       │  ▲
   ├──edit─────────────────────────┘                errors ▼  │
   └──question──────────────────────────────▶ responder   fixer
"""

from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, StateGraph

from .architect import architect_node
from .coder import coder_node
from .common import Emit
from .fixer import fixer_node
from .planner import planner_node
from .responder import responder_node
from .reviewer import reviewer_node, should_fix
from .router import router_node
from .state import BuildState


def route_intent(state: BuildState) -> str:
    return {"new_app": "planner", "edit": "architect", "question": "responder"}.get(
        state.get("intent", "edit"), "architect"
    )


def build_graph():
    g = StateGraph(BuildState)
    g.add_node("router", router_node)
    g.add_node("planner", planner_node)
    g.add_node("architect", architect_node)
    g.add_node("coder", coder_node)
    g.add_node("reviewer", reviewer_node)
    g.add_node("fixer", fixer_node)
    g.add_node("responder", responder_node)

    g.add_edge(START, "router")
    g.add_conditional_edges(
        "router",
        route_intent,
        {"planner": "planner", "architect": "architect", "responder": "responder"},
    )
    g.add_edge("planner", "architect")
    g.add_edge("architect", "coder")
    g.add_edge("coder", "reviewer")
    g.add_conditional_edges("reviewer", should_fix, {"fixer": "fixer", "responder": "responder"})
    g.add_edge("fixer", "reviewer")
    g.add_edge("responder", END)
    return g.compile()


_graph = None


def get_graph():
    global _graph
    if _graph is None:
        _graph = build_graph()
    return _graph


async def run_build(
    project_id: str,
    message: str,
    history: list[dict],
    emit: Emit,
    runtime: dict[str, str],
    models: dict | None = None,
    *,
    project_context: str = "",
    human_imitation: bool = True,
) -> BuildState:
    """Run the full agent pipeline for one user message.

    `human_imitation` is the project's setting as read when the run started; the whole run
    keeps it (see `common.human_imitation`)."""
    config: RunnableConfig = {
        "configurable": {
            "emit": emit,
            "runtime": runtime,
            "models": models or {},
            "human_imitation": human_imitation,
        },
        "recursion_limit": 40,
    }
    state: BuildState = {
        "project_id": project_id,
        "user_message": message,
        "history": history,
        "project_context": project_context,
    }
    return await get_graph().ainvoke(state, config)
