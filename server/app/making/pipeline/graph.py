"""The order of the steps.

suggest_stuck_points → write_plan → check_rules → approve_plan → make_voice → write_shots
                           ↑             │              │                          ↓
                           ├─ broken ────┘              │                     make_assets
                           └─ sent back ────────────────┘                          ↓
                                                         render_video ← assemble_video

Everything that costs money comes after a person has approved the plan.
"""

# The state fills up step by step, so the type calls every key optional. By the time one of the
# functions below looks at a key, the step before it has set it.
# pyright: reportTypedDictNotRequiredAccess=false

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph

from app.engine.runs.step import RunContext, RunGraph, node_of
from app.making.pipeline.state import PipelineState
from app.making.pipeline.steps import STEPS

# After this many tries the plan goes to a person with the rules it still breaks.
MAX_WRITES = 3


def build_graph(checkpointer: BaseCheckpointSaver | None = None) -> RunGraph:
    """Without a checkpointer the graph can be looked at, but it can't wait for a person."""
    graph = StateGraph(PipelineState, context_schema=RunContext)
    for name in STEPS:
        graph.add_node(name, node_of(STEPS, name))

    graph.add_edge(START, "suggest_stuck_points")
    graph.add_edge("suggest_stuck_points", "write_plan")
    graph.add_edge("write_plan", "check_rules")
    graph.add_conditional_edges("check_rules", after_check, ["write_plan", "approve_plan"])
    graph.add_conditional_edges("approve_plan", after_approval, ["write_plan", "make_voice"])
    graph.add_edge("make_voice", "write_shots")
    graph.add_edge("write_shots", "make_assets")
    graph.add_edge("make_assets", "assemble_video")
    graph.add_edge("assemble_video", "render_video")
    graph.add_edge("render_video", END)
    return graph.compile(checkpointer=checkpointer)


def after_check(state: PipelineState) -> str:
    if state["violations"] and state["writes"] < MAX_WRITES:
        return "write_plan"
    return "approve_plan"


def after_approval(state: PipelineState) -> str:
    return "make_voice" if state["approved"] else "write_plan"
