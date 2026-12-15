"""Planner agent: turns a request into a product spec."""

from langchain_core.messages import HumanMessage
from langchain_core.runnables import RunnableConfig

from .common import agent_model, get_emit, history_messages, load_prompt, run_llm, system
from .state import BuildState


async def planner_node(state: BuildState, config: RunnableConfig) -> dict:
    emit = get_emit(config)
    await emit({"type": "agent_start", "agent": "planner", "label": "Planning the product"})
    msgs = [
        system(load_prompt("planner")),
        *history_messages(state.get("history", []), 4),
        HumanMessage(state["user_message"]),
    ]
    spec = await run_llm(agent_model(config, "planner", temperature=0.4), msgs, emit, "planner")
    await emit({"type": "agent_end", "agent": "planner", "detail": "Spec ready", "content": spec})
    return {"spec": spec}
