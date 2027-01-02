"""The order of the steps, from an empty page to an approved script.

pick_format → draw_materials → propose_topics → find_studies → judge_topics → pick_topic
→ write_queries → find_evidence → write_script → check_script → approve_script → save_plan

The ways back:

propose_topics   no topic                     → draw_materials
judge_topics     none that can be made        → draw_materials
check_script     a mistake that can be fixed  → write_script
approve_script   a person wants it different  → write_script
either of them   the topic has to go          → pick_topic, or draw_materials when none is left
"""

# The state fills up step by step, so the type calls every key optional. By the time one of the
# functions below looks at a key, the step before it has set it.
# pyright: reportTypedDictNotRequiredAccess=false

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph

from app.engine.runs.step import RunContext, RunGraph, node_of
from app.planning.draft.state import PlanState
from app.planning.draft.steps import STEPS

# A script that is still wrong after this many tries won't get better. Its topic has to go.
MAX_WRITES = 3


def build_plan_graph(checkpointer: BaseCheckpointSaver | None = None) -> RunGraph:
    """Without a checkpointer the graph can be looked at, but it can't wait for a person."""
    graph = StateGraph(PlanState, context_schema=RunContext)
    for name in STEPS:
        graph.add_node(name, node_of(STEPS, name))

    graph.add_edge(START, "pick_format")
    graph.add_edge("pick_format", "draw_materials")
    graph.add_edge("draw_materials", "propose_topics")
    graph.add_conditional_edges("propose_topics", after_topics, ["find_studies", "draw_materials"])
    graph.add_edge("find_studies", "judge_topics")
    graph.add_conditional_edges("judge_topics", next_topic, ["pick_topic", "draw_materials"])
    graph.add_edge("pick_topic", "write_queries")
    graph.add_edge("write_queries", "find_evidence")
    graph.add_edge("find_evidence", "write_script")
    graph.add_edge("write_script", "check_script")
    graph.add_conditional_edges(
        "check_script",
        after_check,
        ["approve_script", "write_script", "pick_topic", "draw_materials"],
    )
    graph.add_conditional_edges(
        "approve_script",
        after_approval,
        ["save_plan", "write_script", "pick_topic", "draw_materials"],
    )
    graph.add_edge("save_plan", END)
    return graph.compile(checkpointer=checkpointer)


def after_topics(state: PlanState) -> str:
    return "find_studies" if state["candidates"] else "draw_materials"


def after_check(state: PlanState) -> str:
    problem = state["problem"]
    if problem is None:
        return "approve_script"
    if problem["can_be_fixed"] and state["writes"] < MAX_WRITES:
        return "write_script"
    return next_topic(state)


def after_approval(state: PlanState) -> str:
    match state["action"]:
        case "approve":
            return "save_plan"
        case "revise":
            return "write_script"
        case "another":
            return next_topic(state)


def next_topic(state: PlanState) -> str:
    """Take the best topic that is left, or begin again when there is none."""
    return "pick_topic" if state["waiting"] else "draw_materials"
