"""Responder agent: summarises what was built, or answers questions about the project."""

from langchain_core.messages import HumanMessage
from langchain_core.runnables import RunnableConfig

from ..runtime.workspace import Workspace
from .common import agent_model, get_emit, history_messages, load_prompt, run_llm, system
from .state import BuildState


async def responder_node(state: BuildState, config: RunnableConfig) -> dict:
    emit = get_emit(config)
    await emit({"type": "agent_start", "agent": "responder", "label": "Writing reply"})
    ws = Workspace(state["project_id"])

    if state.get("intent") == "question":
        task, context = _answer_question(ws)
    else:
        task, context = _report_build(state)
    msgs = [
        system(load_prompt("responder").format(task=task)),
        *history_messages(state.get("history", []), 4),
        HumanMessage(f"{context}\n\nUser message: {state['user_message']}"),
    ]
    reply = await run_llm(
        agent_model(config, "responder", temperature=0.5),
        msgs,
        emit,
        "responder",
        stream_tokens=True,
    )
    await emit({"type": "agent_end", "agent": "responder", "detail": "Done"})
    return {"reply": reply}


def _answer_question(ws: Workspace) -> tuple[str, str]:
    """The task and context for a question about the app: its files."""
    task = "Answer the user's question about their app, using the project files below."
    return task, f"Project files:\n\n{ws.snapshot(max_chars=40_000)}"


def _report_build(state: BuildState) -> tuple[str, str]:
    """The task and context for the reply after a build: what was written and whether it builds."""
    errors = state.get("build_errors", [])
    status = (
        "The project builds cleanly."
        if not errors
        else f"The project still has {len(errors)} build error(s) after automatic fixing: "
        + "; ".join(f"{e['file']}:{e['line']} {e['message'][:120]}" for e in errors[:3])
    )
    task = (
        "Tell the user what was just built or changed (it is now visible in the preview), "
        "then suggest 2-3 short next steps they could ask for. If build errors remain, "
        "say so honestly and suggest how to proceed."
    )
    context = (
        f"Spec: {state.get('spec') or '(edit, no new spec)'}\n\n"
        f"Files written: {', '.join(state.get('written_files', [])) or 'none'}\n\n"
        f"Build status: {status}"
    )
    return task, context
