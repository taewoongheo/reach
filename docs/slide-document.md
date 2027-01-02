# Slide document

The one JSON contract shared by the AI pipeline, the renderer, and the editor. It is defined with Pydantic in `server/app/making/slideshow/document.py`; the frontend's TS types are generated from it.

A document defines each element once (`elements`). Slides place elements by id and carry only what differs on that slide: the content and any overrides (`placements`).

## Shape

```
SlideDocument
├─ version          1
├─ aspect_ratio     "4:5" | "1:1" | "9:16"
├─ elements[]       TextElement | ImageElement | ShapeElement      (tagged by kind)
│   ├─ id, name, kind
│   ├─ frame        Frame
│   └─ style        TextStyle | ImageStyle | ShapeStyle            (matches kind)
└─ slides[]         Slide
    ├─ id, role, background_color
    └─ placements[] TextPlacement | ImagePlacement | ShapePlacement (tagged by kind)
        ├─ id, kind, element_id
        ├─ content  text (text) / asset_id (image) / none (shapes)
        ├─ frame_override   Frame | None
        └─ style_override   same style class as the element's kind | None
```

## Units

- Frames are fractions of the canvas: 0 to 1 is inside the slide.
- Sizes in styles (font size, corner radius, border, shadow) are pixels on a canvas 1080 wide. The height follows the aspect ratio: 4:5 is 1350, 1:1 is 1080, 9:16 is 1920.

## Fields

Every class rejects unknown fields, infinite or NaN numbers, and values of the wrong JSON type. Nothing is coerced: `"400"` is not an integer and `true` is not a number. An integer is accepted where a number is expected.

No string may contain U+0000, because PostgreSQL `jsonb` can't store it.

Types are written in JSON terms. In Python, string is `str`, number is `float`, integer is `int`, boolean is `bool`, and "X or None" is `X | None`.

Shared value types are not classes. They are named, reusable constraints, used as field types in the classes below (for example, `color: Color`).

| Name | Type | Rule |
| --- | --- | --- |
| Id | string | at least 1 character |
| Color | string | `#RRGGBB` |
| Pixels | number | 0 to 100 |
| Offset | number | -200 to 200 |

### Frame, Border, Shadow

| Class | Field | Type | Rule / default |
| --- | --- | --- | --- |
| Frame | x, y | number | -10 to 10 (may sit outside the slide) |
| | width, height | number | greater than 0, at most 20 |
| Border | color | Color | required |
| | width | Pixels | required |
| Shadow | color | Color | `#000000` |
| | opacity | number | 0 to 1, default 0.25 |
| | blur | Pixels | 12 |
| | offset_x | Offset | 0 |
| | offset_y | Offset | 6 |

### Styles

Every style field is optional. `None` means "not set" (keep the layer below). `"none"` means "turned off".

| Class | Field | Type | Rule |
| --- | --- | --- | --- |
| BoxStyle (every kind) | rotation | number | -360 to 360, clockwise degrees |
| | fill | Color or `"none"` | a shape's color, or the box behind text and images |
| | corner_radius | Pixels | |
| | border | Border or `"none"` | |
| | shadow | Shadow or `"none"` | |
| TextStyle = BoxStyle + | color | Color | text color |
| | font_family | `"oswald"`, `"jetbrains-mono"`, `"inter"` | |
| | font_size | number | 8 to 200 |
| | font_weight | integer | 100 to 900 |
| | italic | boolean | |
| | line_height | number | 0.8 to 3 |
| | align | `"left"`, `"center"`, `"right"` | |
| ImageStyle = BoxStyle + | fit | `"cover"`, `"contain"` | |
| ShapeStyle = BoxStyle | | | no shape-only fields yet |

### Elements

All elements have `id` (Id), `name` (Id, what the element is for, e.g. "제목"), and `frame` (Frame).

| Class | kind | style (default: empty) |
| --- | --- | --- |
| TextElement | `"text"` | TextStyle |
| ImageElement | `"image"` | ImageStyle |
| ShapeElement | `"rectangle"`, `"circle"`, `"triangle"` | ShapeStyle |

### Placements

All placements have `id` (Id), `element_id` (Id), and `frame_override` (Frame or None, replaces the element's frame on this slide).

| Class | kind | Content | style_override |
| --- | --- | --- | --- |
| TextPlacement | `"text"` | `text`: string, default `""` | TextStyle or None |
| ImagePlacement | `"image"` | `asset_id`: Id or None (None until an image is chosen) | ImageStyle or None |
| ShapePlacement | `"rectangle"`, `"circle"`, `"triangle"` | none | ShapeStyle or None |

### Slide, SlideDocument

| Class | Field | Type | Rule / default |
| --- | --- | --- | --- |
| Slide | id | Id | |
| | role | `"hook"`, `"body"`, `"cta"` | |
| | background_color | Color | `#FFFFFF` |
| | placements | list of placements | default empty; drawn in order, first at the bottom |
| SlideDocument | version | `1` | default 1; bump when the shape changes and migrate stored documents |
| | aspect_ratio | `"4:5"`, `"1:1"`, `"9:16"` | `"4:5"` |
| | elements | list of elements | default empty |
| | slides | list of Slide | 1 to 20 |

## Rules across fields

Each rule lives on the smallest class that sees all the data it needs. Rules run after that class's fields are valid, and each class reports all of its problems together in one error, so whoever wrote the document (often a model) can fix them at once.

On Slide:

1. Placement ids are unique within the slide.

On SlideDocument, because these need both `elements` and `slides`:

2. Element ids are unique.
3. Slide ids are unique.
4. Every `element_id` names an element in `elements`.
5. A placement's `kind` equals its element's `kind`.

A document-level rule runs only when every slide is valid, so a duplicate placement id is reported before any reference problem.

## Resolving what to draw

- Frame: `frame_override` if set, otherwise the element's `frame`.
- Style: start from the kind's defaults, then apply the element's `style`, then the placement's `style_override`. Each layer replaces only the fields it sets. `border` and `shadow` are replaced whole, not merged field by field.

Defaults:

| Kind | Defaults |
| --- | --- |
| every kind | rotation 0, fill `"none"`, corner_radius 0, border `"none"`, shadow `"none"` |
| text | color `#111111`, font_family `inter`, font_size 36, font_weight 400, italic false, line_height 1.2, align `center` |
| image | fit `cover` |
| shapes | fill `#D9D9D9` |

## Example

```json
{
  "elements": [
    {
      "id": "title", "kind": "text", "name": "제목",
      "frame": {"x": 0.1, "y": 0.1, "width": 0.8, "height": 0.2},
      "style": {"font_size": 64, "color": "#FFFFFF", "shadow": {}}
    },
    {
      "id": "box", "kind": "rectangle", "name": "강조 상자",
      "frame": {"x": 0, "y": 0.6, "width": 1, "height": 0.4},
      "style": {"fill": "#FF5A00"}
    }
  ],
  "slides": [
    {
      "id": "s1", "role": "hook",
      "placements": [
        {"id": "s1-box", "kind": "rectangle", "element_id": "box"},
        {"id": "s1-title", "kind": "text", "element_id": "title", "text": "3일 만에"}
      ]
    },
    {
      "id": "s2", "role": "cta", "background_color": "#111111",
      "placements": [
        {
          "id": "s2-title", "kind": "text", "element_id": "title", "text": "LiftCode로 기록하기",
          "style_override": {"font_size": 80, "shadow": "none"}
        }
      ]
    }
  ]
}
```

## Done when

1. The example validates. `elements[0]` is a TextElement and the first placement of `s1` is a ShapePlacement. Dumping the document to JSON and validating it again gives an equal document.
2. The resolved style of `title` on `s1` has font_family `inter` (kind default), font_size 64, and the default Shadow (element). On `s2` it has font_size 80 and shadow `"none"` (override), and color is still `#FFFFFF` (element).
3. Adding `font_size` to the `style_override` of `s1-box` is rejected.
4. Changing the kind of `s1-box` to `"circle"` is rejected, because the element `box` is a rectangle.
5. A placement whose `element_id` is `"missing"` is rejected.

## Not included yet

Add each as an optional field when it is needed, so stored documents stay valid: color or weight on part of a text, repeating vs. sequential structure, slide names.

## Decisions

- **One class per element kind, tagged by `kind`.** A text placement can set `font_size`; a shape placement cannot. TS types and model output schemas show exactly which fields each kind has. The alternative, one shape for every kind (as content-studio does), is simpler but carries meaningless fields and cannot require fields per kind.
- **`kind` is repeated on placements.** A placement can then be checked on its own, and its override type is visible in the schema. The cost is rule 5. The alternative, a placement that does not know its kind, keeps one loose override type and moves the check into code that the schema does not show.
- **One style class per kind, used in three layers** (defaults, element, override). A field is added or changed in one place. `None` and `"none"` keep "not set" and "off" apart, so a slide can turn off a shadow its element has.
- **Background is `Slide.background_color`, not a special element.** content-studio's background element needed reserved ids, several rules, and the same color stored twice. A background image is an ordinary image element covering the slide.
- **snake_case JSON keys.** Python attributes, JSON keys, and TS properties share one name, with no alias configuration. content-studio documents (camelCase) do not load as they are; their shape already differs because of the per-kind classes.
- **Unknown fields are rejected, and documents carry `version`.** When the shape changes, old or invented fields fail loudly instead of being dropped, and `version` tells which migration to run.
