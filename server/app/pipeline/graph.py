"""The order of the steps.

suggest_stuck_points → write_plan → check_rules → approve_plan → make_voice → write_shots
                           ↑             │              │                          ↓
                           ├─ broken ────┘              │                     make_assets
                           └─ sent back ────────────────┘                          ↓
                                                         render_video ← assemble_video

Everything that costs money comes after a person has approved the plan.
"""

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from app.pipeline import steps
from app.pipeline.state import PipelineContext, PipelineState

# After this many tries the plan goes to a person with the rules it still breaks.
MAX_WRITES = 3


def build_graph(checkpointer: BaseCheckpointSaver | None = None) -> CompiledStateGraph:
    """Without a checkpointer the graph can be looked at, but it can't wait for a person."""
    graph = StateGraph(PipelineState, context_schema=PipelineContext)
    for step in (
        steps.suggest_stuck_points,
        steps.write_plan,
        steps.check_rules,
        steps.approve_plan,
        steps.make_voice,
        steps.write_shots,
        steps.make_assets,
        steps.assemble_video,
        steps.render_video,
    ):
        graph.add_node(step.__name__, steps.recorded(step.__name__, step))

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
