from app.making.video.document import TextLayer, VideoDocument


def document(text: str = "hello") -> VideoDocument:
    layer = TextLayer(name="caption", duration=30, width=100, height=50, text=text)
    return VideoDocument(layers=[layer])
