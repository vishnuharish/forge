"""Router agent: classifies the user's message into new_app / edit / question."""

from langchain_core.messages import HumanMessage
from langchain_core.runnables import RunnableConfig

from ..llm.parsing import extract_json
from ..runtime.workspace import Workspace
from .common import agent_model, get_emit, history_messages, load_prompt, run_llm, system
from .state import BuildState

TEMPLATE_MARKER = "Your app will appear here"  # text in the starter template's App.tsx
INTENTS = ("new_app", "edit", "question")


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

    # Nothing built yet: it is a new app, no need to ask the model.
    intent = "new_app" if project_is_fresh(ws) else await _classify(state, ws, config)
    await emit({"type": "agent_end", "agent": "router", "detail": intent.replace("_", " ")})
    return {
        "intent": intent,
        "fix_round": 0,
        "build_errors": [],
        "written_files": [],
        "dependencies": [],
        "deletes": [],
    }


async def _classify(state: BuildState, ws: Workspace, config: RunnableConfig) -> str:
    """Ask the model what the message is; "edit" when its answer is unclear."""
    prompt = load_prompt("router").format(
        project_state="contains an app with files: " + ", ".join(ws.source_files()[:40])
    )
    msgs = [
        system(prompt),
        *history_messages(state.get("history", []), 4),
        HumanMessage(state["user_message"]),
    ]
    llm = agent_model(config, "router", temperature=0)
    text = await run_llm(llm, msgs, get_emit(config), "router")
    try:
        intent = extract_json(text).get("intent", "edit")  # type: ignore[union-attr]
    except (ValueError, AttributeError):
        return "edit"
    return intent if intent in INTENTS else "edit"
