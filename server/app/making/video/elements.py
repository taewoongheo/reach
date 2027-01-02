"""Copies of one element look alike: when the look of one changes, the others change with it.

Where a copy is, when it is shown and what it says stay its own. So all captions of a video can be
one element, and still each says its own line.
"""

from typing import Any

from app.making.video.document import Layer

# The same lists as in web/src/features/editor/elements.ts
EVERY_KIND = {"width", "height", "opacity"}
LOOK: dict[str, set[str]] = {
    "text": EVERY_KIND
    | {"font_family", "font_size", "font_weight", "italic", "align", "line_height", "color"}
    | {"background_color", "background_opacity", "border_radius", "padding_x", "padding_y"},
    "shape": EVERY_KIND | {"shape", "color", "stroke_color", "stroke_width", "border_radius"},
    "image": EVERY_KIND | {"fit"},
    "video": EVERY_KIND | {"fit", "crop_x", "crop_y", "volume"},
    "audio": {"volume"},
}


def are_copies(layer: Layer, other: Layer) -> bool:
    return (
        layer.element_id is not None
        and layer.element_id == other.element_id
        and layer.kind == other.kind
    )


def shared_changes(layer: Layer, changes: dict[str, Any]) -> dict[str, Any]:
    """The part of a change to `layer` that its copies take over."""
    return {name: value for name, value in changes.items() if name in LOOK[layer.kind]}
