from collections.abc import Iterable

from app.making.video.document import Layer, TextLayer, VideoDocument


def document(text: str = "hello") -> VideoDocument:
    layer = TextLayer(name="caption", duration=30, width=100, height=50, text=text)
    return VideoDocument(layers=[layer])


def texts(layers: Iterable[Layer]) -> list[TextLayer]:
    """The same layers, when all of them are texts."""
    found = []
    for layer in layers:
        assert isinstance(layer, TextLayer)
        found.append(layer)
    return found
