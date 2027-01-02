"""What the model answers when it is asked how to draw the deadlift episode."""

from app.making.production.pictures.shots import LIT, EpisodeDraft, ShotDraft


def shot(slot: str, **changes) -> ShotDraft:
    return ShotDraft(
        **{
            "ratio": "1:1",
            "framing": "Full body, head to feet, with empty background on all sides.",
            "cut_edges": [],
            "camera": "Exact side view at hip height, facing the right edge of the frame.",
            "action": f"The {slot} pose.",
            "lit_muscles": "the two long columns of muscle beside the spine" if slot in LIT else "",
        }
        | changes
    )


SLOTS = [name for name in EpisodeDraft.model_fields if name != "equipment"]
CLOSE_UP = {"cut_edges": ["top", "bottom", "left", "right"]}

EPISODE = EpisodeDraft(
    equipment="Barbell: silver bar, black grip, one large black plate on each side.",
    **{slot: shot(slot, **(CLOSE_UP if slot == "day6_muscle" else {})) for slot in SLOTS},
)
