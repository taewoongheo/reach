import pytest
from pydantic import ValidationError

from app.making.slideshow.document import (
    Shadow,
    ShapePlacement,
    SlideDocument,
    TextElement,
    TextStyle,
    resolved_style,
)


def example_document() -> dict:
    """The example in docs/slide-document.md. A new dict each call, so tests don't share edits."""
    return {
        "elements": [
            {
                "id": "title",
                "kind": "text",
                "name": "제목",
                "frame": {"x": 0.1, "y": 0.1, "width": 0.8, "height": 0.2},
                "style": {"font_size": 64, "color": "#FFFFFF", "shadow": {}},
            },
            {
                "id": "box",
                "kind": "rectangle",
                "name": "강조 상자",
                "frame": {"x": 0, "y": 0.6, "width": 1, "height": 0.4},
                "style": {"fill": "#FF5A00"},
            },
        ],
        "slides": [
            {
                "id": "s1",
                "role": "hook",
                "placements": [
                    {"id": "s1-box", "kind": "rectangle", "element_id": "box"},
                    {"id": "s1-title", "kind": "text", "element_id": "title", "text": "3일 만에"},
                ],
            },
            {
                "id": "s2",
                "role": "cta",
                "background_color": "#111111",
                "placements": [
                    {
                        "id": "s2-title",
                        "kind": "text",
                        "element_id": "title",
                        "text": "LiftCode로 기록하기",
                        "style_override": {"font_size": 80, "shadow": "none"},
                    }
                ],
            },
        ],
    }


# ---- Valid documents ----


def test_example_document_validates_into_the_right_classes():
    document = SlideDocument.model_validate(example_document())

    assert isinstance(document.elements[0], TextElement)
    assert isinstance(document.slides[0].placements[0], ShapePlacement)


def test_dumping_and_reading_back_gives_the_same_document():
    document = SlideDocument.model_validate(example_document())

    assert SlideDocument.model_validate(document.model_dump(mode="json")) == document


def test_style_layers_apply_defaults_then_element_then_slide():
    document = SlideDocument.model_validate(example_document())
    title = document.elements[0]
    on_s1 = resolved_style(title, document.slides[0].placements[1])
    on_s2 = resolved_style(title, document.slides[1].placements[0])

    assert isinstance(on_s1, TextStyle) and isinstance(on_s2, TextStyle)
    assert on_s1.font_family == "inter"  # kind default
    assert on_s1.font_size == 64  # element
    assert on_s1.shadow == Shadow()  # element turned the shadow on
    assert on_s2.font_size == 80  # slide override
    assert on_s2.shadow == "none"  # slide override turned it off
    assert on_s2.color == "#FFFFFF"  # not overridden, so still the element's


# ---- Field rules ----


def test_style_field_from_another_kind_is_rejected():
    data = example_document()
    data["slides"][0]["placements"][0]["style_override"] = {"font_size": 40}

    with pytest.raises(ValidationError, match="font_size"):
        SlideDocument.model_validate(data)


def test_slide_count_must_be_between_1_and_20():
    data = example_document()
    one_slide = data["slides"][0]

    with pytest.raises(ValidationError, match="at least 1"):
        SlideDocument.model_validate({**data, "slides": []})
    with pytest.raises(ValidationError, match="at most 20"):
        SlideDocument.model_validate({**data, "slides": [one_slide] * 21})


def test_unknown_version_is_rejected():
    with pytest.raises(ValidationError, match="version"):
        SlideDocument.model_validate({**example_document(), "version": 2})


@pytest.mark.parametrize(
    ("field", "value"),
    [("font_size", True), ("font_weight", "400"), ("italic", "false")],
)
def test_values_of_the_wrong_json_type_are_not_coerced(field, value):
    data = example_document()
    data["elements"][0]["style"][field] = value

    with pytest.raises(ValidationError, match=field):
        SlideDocument.model_validate(data)


def test_an_integer_is_accepted_as_a_number():
    data = example_document()
    data["elements"][0]["frame"]["x"] = 1

    assert SlideDocument.model_validate(data).elements[0].frame.x == 1.0


@pytest.mark.parametrize("field", ["text", "id"])
def test_strings_with_u0000_are_rejected(field):
    # jsonb can't store U+0000, so saving such a document would fail with a 500.
    data = example_document()
    data["slides"][0]["placements"][1][field] = "a\x00b"

    with pytest.raises(ValidationError, match=field):
        SlideDocument.model_validate(data)


# ---- Rules across models ----


def test_placement_kind_must_match_its_element():
    data = example_document()
    data["slides"][0]["placements"][0]["kind"] = "circle"

    with pytest.raises(ValidationError, match="kind is circle, but element box is rectangle"):
        SlideDocument.model_validate(data)


def test_unknown_element_is_rejected():
    data = example_document()
    data["slides"][1]["placements"][0]["element_id"] = "missing"

    with pytest.raises(ValidationError, match="no element with id missing"):
        SlideDocument.model_validate(data)


def test_placement_ids_must_be_unique_within_a_slide():
    data = example_document()
    data["slides"][0]["placements"][1]["id"] = "s1-box"

    with pytest.raises(ValidationError, match="placement ids must be unique within a slide"):
        SlideDocument.model_validate(data)


def test_problems_across_slides_are_reported_together():
    data = example_document()
    data["slides"][0]["placements"][0]["kind"] = "circle"
    data["slides"][1]["placements"][0]["element_id"] = "missing"

    with pytest.raises(ValidationError) as error:
        SlideDocument.model_validate(data)

    message = str(error.value)
    assert "kind is circle" in message
    assert "no element with id missing" in message
