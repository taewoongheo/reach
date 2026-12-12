from collections import Counter
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator


class StrictModel(BaseModel):
    # strict: no type coercion, so "400" or true is rejected where the spec says number.
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, strict=True)


# PostgreSQL jsonb can't store U+0000. Reject it here (422) instead of failing on save (500).
NO_NUL = r"^[^\x00]*$"

# Shared value types: reusable constraints, used as field types below.
Id = Annotated[str, Field(min_length=1, pattern=NO_NUL)]
Color = Annotated[str, Field(pattern=r"^#[0-9a-fA-F]{6}$")]
Pixels = Annotated[float, Field(ge=0, le=100)]
Offset = Annotated[float, Field(ge=-200, le=200)]


class Frame(StrictModel):
    x: float = Field(ge=-10, le=10)
    y: float = Field(ge=-10, le=10)
    width: float = Field(gt=0, le=20)
    height: float = Field(gt=0, le=20)


class Border(StrictModel):
    color: Color
    width: Pixels


class Shadow(StrictModel):
    color: Color = "#000000"
    opacity: float = Field(default=0.25, ge=0, le=1)
    blur: Pixels = 12
    offset_x: Offset = 0
    offset_y: Offset = 6


# Styles: every field is optional. None means "not set"; "none" means "turned off".
class BoxStyle(StrictModel):
    rotation: Annotated[float, Field(ge=-360, le=360)] | None = None
    fill: Color | Literal["none"] | None = None
    corner_radius: Pixels | None = None
    border: Border | Literal["none"] | None = None
    shadow: Shadow | Literal["none"] | None = None


class TextStyle(BoxStyle):
    color: Color | None = None
    font_family: Literal["oswald", "jetbrains-mono", "inter"] | None = None
    font_size: Annotated[float, Field(ge=8, le=200)] | None = None
    font_weight: Annotated[int, Field(ge=100, le=900)] | None = None
    italic: bool | None = None
    line_height: Annotated[float, Field(ge=0.8, le=3)] | None = None
    align: Literal["left", "center", "right"] | None = None


class ImageStyle(BoxStyle):
    fit: Literal["cover", "contain"] | None = None


class ShapeStyle(BoxStyle):
    pass


# Elements: defined once per document. Slides place them by id.
ShapeKind = Literal["rectangle", "circle", "triangle"]


class ElementBase(StrictModel):
    id: Id
    name: Id  # what the element is for, e.g. "제목"
    frame: Frame


class TextElement(ElementBase):
    kind: Literal["text"]
    style: TextStyle = Field(default_factory=TextStyle)


class ImageElement(ElementBase):
    kind: Literal["image"]
    style: ImageStyle = Field(default_factory=ImageStyle)


class ShapeElement(ElementBase):
    kind: ShapeKind
    style: ShapeStyle = Field(default_factory=ShapeStyle)


Element = Annotated[TextElement | ImageElement | ShapeElement, Field(discriminator="kind")]


# Placements: an element on one slide, with that slide's content and overrides.
class PlacementBase(StrictModel):
    id: Id
    element_id: Id
    frame_override: Frame | None = None  # replaces the element's frame on this slide


class TextPlacement(PlacementBase):
    kind: Literal["text"]
    text: Annotated[str, Field(pattern=NO_NUL)] = ""
    style_override: TextStyle | None = None


class ImagePlacement(PlacementBase):
    kind: Literal["image"]
    asset_id: Id | None = None  # None until an image is chosen
    style_override: ImageStyle | None = None


class ShapePlacement(PlacementBase):
    kind: ShapeKind
    style_override: ShapeStyle | None = None


Placement = Annotated[TextPlacement | ImagePlacement | ShapePlacement, Field(discriminator="kind")]


# Document
class Slide(StrictModel):
    id: Id
    role: Literal["hook", "body", "cta"]
    background_color: Color = "#FFFFFF"
    placements: list[Placement] = Field(default_factory=list)  # drawn in order, first at bottom

    @model_validator(mode="after")
    def check_placement_ids(self) -> Self:
        repeated = _repeated([placement.id for placement in self.placements])
        if repeated:
            raise ValueError(f"placement ids must be unique within a slide: {repeated}")
        return self


class SlideDocument(StrictModel):
    version: Literal[1] = 1  # bump when the shape changes, and migrate stored documents
    aspect_ratio: Literal["4:5", "1:1", "9:16"] = "4:5"
    elements: list[Element] = Field(default_factory=list)
    slides: list[Slide] = Field(min_length=1, max_length=20)

    @model_validator(mode="after")
    def check_references(self) -> Self:
        # Collect every problem first, so whoever wrote the document can fix them at once.
        errors: list[str] = []
        if repeated := _repeated([element.id for element in self.elements]):
            errors.append(f"element ids must be unique: {repeated}")
        if repeated := _repeated([slide.id for slide in self.slides]):
            errors.append(f"slide ids must be unique: {repeated}")

        elements = {element.id: element for element in self.elements}
        for slide in self.slides:
            for placement in slide.placements:
                where = f"slide {slide.id}, placement {placement.id}"
                element = elements.get(placement.element_id)
                if element is None:
                    errors.append(f"{where}: no element with id {placement.element_id}")
                elif element.kind != placement.kind:
                    errors.append(
                        f"{where}: kind is {placement.kind}, "
                        f"but element {element.id} is {element.kind}"
                    )

        if errors:
            raise ValueError("; ".join(errors))
        return self


def _repeated(ids: list[str]) -> str:
    """The ids that appear more than once, as "a, b"; empty when all are unique."""
    return ", ".join(id_ for id_, count in Counter(ids).items() if count > 1)


# Resolving what to draw: the kind's defaults, then the element's style, then the slide's.
_BOX_DEFAULTS = {
    "rotation": 0,
    "fill": "none",
    "corner_radius": 0,
    "border": "none",
    "shadow": "none",
}
_SHAPE_DEFAULTS = ShapeStyle(**{**_BOX_DEFAULTS, "fill": "#D9D9D9"})
_DEFAULT_STYLES: dict[str, BoxStyle] = {
    "text": TextStyle(
        **_BOX_DEFAULTS,
        color="#111111",
        font_family="inter",
        font_size=36,
        font_weight=400,
        italic=False,
        line_height=1.2,
        align="center",
    ),
    "image": ImageStyle(**_BOX_DEFAULTS, fit="cover"),
    "rectangle": _SHAPE_DEFAULTS,
    "circle": _SHAPE_DEFAULTS,
    "triangle": _SHAPE_DEFAULTS,
}


def resolved_frame(element: Element, placement: Placement) -> Frame:
    if placement.frame_override is not None:
        return placement.frame_override
    return element.frame


def resolved_style(element: Element, placement: Placement) -> BoxStyle:
    merged: dict = {}
    for layer in (_DEFAULT_STYLES[element.kind], element.style, placement.style_override):
        if layer is not None:
            merged |= layer.model_dump(exclude_none=True)  # a layer replaces only what it sets
    return type(element.style).model_validate(merged)
