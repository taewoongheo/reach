"""The edited video as data. The editor changes it, and the renderer turns it into an mp4.

Positions are pixels and times are frames. A later layer is drawn over an earlier one.
"""

import uuid
from collections.abc import Iterator
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

MAX_FRAMES = 108_000  # one hour at 30 fps
MAX_LAYERS = 200

# PostgreSQL can't store U+0000 in JSON, so it is refused here instead of failing on save.
Text = Annotated[str, Field(pattern=r"^[^\x00]*$")]
Color = Annotated[str, Field(pattern=r"^#[0-9a-fA-F]{6}$")]
Frame = Annotated[int, Field(ge=0, le=MAX_FRAMES)]
FrameCount = Annotated[int, Field(ge=1, le=MAX_FRAMES)]
Position = Annotated[float, Field(ge=-7680, le=7680)]
Length = Annotated[float, Field(ge=1, le=7680)]
Ratio = Annotated[float, Field(ge=0, le=1)]
Percent = Annotated[float, Field(ge=0, le=100)]


class Strict(BaseModel):
    # A misspelled field must be an error, not a change that silently does nothing.
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class LayerBase(Strict):
    id: uuid.UUID = Field(default_factory=uuid.uuid4)
    name: Text = Field(min_length=1, max_length=120)
    start: Frame = 0
    duration: FrameCount
    x: Position = 0
    y: Position = 0
    width: Length
    height: Length
    rotation: float = Field(default=0, ge=-360, le=360)
    opacity: Ratio = 1
    # Layers with the same one are copies of each other (see elements.py).
    element_id: uuid.UUID | None = None

    @property
    def end(self) -> int:
        return self.start + self.duration


class MediaBase(LayerBase):
    """A layer that plays a file, so it can only show frames the file has."""

    asset_id: uuid.UUID
    source_frames: FrameCount
    trim_start: Frame = 0
    volume: Ratio = 1
    loop: bool = False

    @model_validator(mode="after")
    def stays_inside_the_file(self):
        if self.trim_start >= self.source_frames:
            raise ValueError("trim_start is after the end of the file")
        if not self.loop and self.trim_start + self.duration > self.source_frames:
            raise ValueError("the layer is longer than the rest of the file and doesn't loop")
        return self


class VideoLayer(MediaBase):
    kind: Literal["video"] = "video"
    fit: Literal["cover", "contain"] = "cover"
    # Which part stays visible when "cover" cuts the picture, in percent from the left and top.
    crop_x: Percent = 50
    crop_y: Percent = 50


class AudioLayer(MediaBase):
    kind: Literal["audio"] = "audio"
    # Sound has no place on the screen. These keep every layer the same shape.
    width: Length = 1
    height: Length = 1


class ImageLayer(LayerBase):
    kind: Literal["image"] = "image"
    asset_id: uuid.UUID
    fit: Literal["cover", "contain"] = "cover"


class TextLayer(LayerBase):
    kind: Literal["text"] = "text"
    text: Text = Field(max_length=10_000)
    font_family: Literal["Inter", "Oswald"] = "Inter"
    font_size: float = Field(default=64, ge=8, le=400)
    font_weight: int = Field(default=700, ge=100, le=900)
    italic: bool = False
    align: Literal["left", "center", "right"] = "center"
    line_height: float = Field(default=1.15, ge=0.5, le=3)
    color: Color = "#111111"
    background_color: Color = "#000000"
    background_opacity: Ratio = 0
    border_radius: Percent = 0
    padding_x: float = Field(default=16, ge=0, le=400)
    padding_y: float = Field(default=8, ge=0, le=400)
    fade_in: Frame = 0
    # Show one word at a time: the frame, counted from the layer's start, at which each word
    # appears. The last one stands for all words that are left. Empty shows the whole text.
    word_starts: list[Frame] = Field(default=[], max_length=200)


class ShapeLayer(LayerBase):
    kind: Literal["shape"] = "shape"
    shape: Literal["rectangle", "ellipse", "triangle", "line"] = "rectangle"
    color: Color = "#111111"
    stroke_color: Color = "#111111"
    stroke_width: Percent = 0
    border_radius: Percent = 0


Layer = Annotated[
    VideoLayer | AudioLayer | ImageLayer | TextLayer | ShapeLayer, Field(discriminator="kind")
]


class VideoDocument(Strict):
    width: int = Field(default=1080, ge=64, le=3840, multiple_of=2)
    height: int = Field(default=1920, ge=64, le=3840, multiple_of=2)
    fps: Literal[24, 25, 30, 60] = 30
    background_color: Color = "#FFFFFF"
    layers: list[Layer] = Field(default=[], max_length=MAX_LAYERS)

    @property
    def duration(self) -> int:
        """The video ends with its last layer. An empty one lasts a second, so it can be shown."""
        return max((layer.end for layer in self.layers), default=self.fps)

    @property
    def files(self) -> set[tuple[uuid.UUID, str]]:
        """The uploaded files the layers use, each with what it is used as, such as "image"."""
        return {
            (layer.asset_id, layer.kind)
            for layer in self.layers
            if isinstance(layer, MediaBase | ImageLayer)
        }

    @model_validator(mode="after")
    def layers_are_consistent(self):
        errors = list(self._layer_errors())
        if errors:
            raise ValueError("; ".join(errors))
        return self

    def _layer_errors(self) -> Iterator[str]:
        seen: set[uuid.UUID] = set()
        for layer in self.layers:
            if layer.id in seen:
                yield f"two layers share the id {layer.id}"
            seen.add(layer.id)
            if layer.end > MAX_FRAMES:
                yield f"{layer.name} ends after the longest allowed video"
