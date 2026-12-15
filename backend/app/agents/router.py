"""Router agent: classifies the user's message into new_app / edit / question."""

from langchain_core.messages import HumanMessage
from langchain_core.runnables import RunnableConfig

from ..llm.parsing import extract_json
from ..runtime.workspace import Workspace
from .common import agent_model, get_emit, history_messages, load_prompt, run_llm, system
from .state import BuildState

TEMPLATE_MARKER = "Your app will appear here"


def project_is_fresh(ws: Workspace) -> bool:
    """True if the project still only contains the starter template."""
    try:
        return TEMPLATE_MARKER in ws.read("src/App.tsx") and len(ws.source_files()) <= 3
    except (OSError, ValueError):  # missing or unreadable App.tsx; WorkspaceError is a ValueError
        return True


async def router_node(state: BuildState, config: RunnableConfig) -> dict:
    emit = get_emit(config)
    await emit({"type": "agent_start", "agent": "router", "label": "Understanding your request"})
    ws = Workspace(state["project_id"])

    if project_is_fresh(ws):
        intent = "new_app"  # nothing built yet: skip the LLM call
    else:
        prompt = load_prompt("router").format(
            project_state="contains an app with files: " + ", ".join(ws.source_files()[:40])
        )
        msgs = [
            system(prompt),
            *history_messages(state.get("history", []), 4),
            HumanMessage(state["user_message"]),
        ]
        text = await run_llm(agent_model(config, "router", temperature=0), msgs, emit, "router")
        try:
            intent = extract_json(text).get("intent", "edit")  # type: ignore[union-attr]
        except (ValueError, AttributeError):
            intent = "edit"
        if intent not in ("new_app", "edit", "question"):
            intent = "edit"

    await emit({"type": "agent_end", "agent": "router", "detail": intent.replace("_", " ")})
    return {
        "intent": intent,
        "fix_round": 0,
        "build_errors": [],
        "written_files": [],
        "dependencies": [],
        "deletes": [],
    }
