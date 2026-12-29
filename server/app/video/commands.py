"""Changes to a document as data, so the assistant names what to change and rewrites nothing."""

import uuid
from typing import Annotated, Any, Literal

from pydantic import Field, ValidationError

from app.video.document import Color, Layer, Strict, VideoDocument

LayerIds = Annotated[list[uuid.UUID], Field(min_length=1)]


class CommandError(Exception):
    pass


class SetBackground(Strict):
    type: Literal["set_background"]
    color: Color


class AddLayer(Strict):
    """Add a layer in front of all others."""

    type: Literal["add_layer"]
    layer: Layer


class UpdateLayers(Strict):
    """Give one or more layers new values. Fields that aren't named keep theirs."""

    type: Literal["update_layers"]
    layer_ids: LayerIds
    changes: dict[str, Any] = Field(
        description='The new values, by the names read_layers shows, such as {"font_size": 80}'
    )


class ShiftLayers(Strict):
    """Move layers in time, for example to make room before them."""

    type: Literal["shift_layers"]
    layer_ids: LayerIds
    frames: int = Field(description="Positive is later, negative is earlier")


class RemoveLayers(Strict):
    type: Literal["remove_layers"]
    layer_ids: LayerIds


class PlaceLayer(Strict):
    """Change what covers what. Position 0 is behind everything."""

    type: Literal["place_layer"]
    layer_id: uuid.UUID
    position: int = Field(ge=0)


Command = Annotated[
    SetBackground | AddLayer | UpdateLayers | ShiftLayers | RemoveLayers | PlaceLayer,
    Field(discriminator="type"),
]


def apply(document: VideoDocument, commands: list[Command]) -> VideoDocument:
    """Return the changed document. When one command is wrong, none of them count."""
    changed = document.model_copy(deep=True)
    for number, command in enumerate(commands, start=1):
        try:
            _apply_one(changed, command)
        except (CommandError, ValidationError) as error:
            raise CommandError(f"command {number} ({command.type}): {explain(error)}") from error
    try:
        # Some rules are about all layers together, so check the whole document once more.
        return VideoDocument.model_validate(changed.model_dump())
    except ValidationError as error:
        raise CommandError(explain(error)) from error


def _apply_one(document: VideoDocument, command: Command) -> None:
    layers = document.layers
    match command:
        case SetBackground():
            document.background_color = command.color
        case AddLayer():
            layers.append(command.layer)
        case UpdateLayers():
            for index in _find(layers, command.layer_ids):
                layers[index] = _changed(layers[index], command.changes)
        case ShiftLayers():
            for index in _find(layers, command.layer_ids):
                layer = layers[index]
                layers[index] = _changed(layer, {"start": layer.start + command.frames})
        case RemoveLayers():
            gone = _find(layers, command.layer_ids)
            document.layers = [layer for index, layer in enumerate(layers) if index not in gone]
        case PlaceLayer():
            [index] = _find(layers, [command.layer_id])
            layers.insert(command.position, layers.pop(index))


def _find(layers: list[Layer], ids: list[uuid.UUID]) -> set[int]:
    positions = {layer.id: index for index, layer in enumerate(layers)}
    missing = [str(id) for id in ids if id not in positions]
    if missing:
        raise CommandError(f"there is no layer {', '.join(missing)}")
    return {positions[id] for id in ids}


def _changed(layer: Layer, changes: dict[str, Any]) -> Layer:
    if fixed := {"id", "kind"} & changes.keys():
        raise CommandError(f"{' and '.join(sorted(fixed))} can't be changed")
    return type(layer).model_validate(layer.model_dump() | changes)


def explain(error: Exception) -> str:
    if not isinstance(error, ValidationError):
        return str(error)
    return "; ".join(
        f"{'.'.join(map(str, problem['loc']))}: {problem['msg']}" for problem in error.errors()
    )
