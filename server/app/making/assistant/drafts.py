"""Videos that the assistant is working on right now."""

import secrets
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field

from app.making.video.document import VideoDocument
from app.making.video.store import Video

MAX_TOOL_CALLS = 30


@dataclass
class Draft:
    """A copy of one video that the assistant changes.

    It is saved once, when the assistant is done. So one request is one step to undo, and a request
    that fails or is stopped changes nothing.
    """

    video: Video
    document: VideoDocument
    # Whoever knows it may change this draft, and nothing else.
    token: str = field(default_factory=lambda: secrets.token_urlsafe(32))
    tool_calls: int = 0

    @property
    def is_changed(self) -> bool:
        return self.document != self.video.document


_open_drafts: dict[str, Draft] = {}


@contextmanager
def open_draft(video: Video) -> Iterator[Draft]:
    draft = Draft(video, video.document)
    _open_drafts[draft.token] = draft
    try:
        yield draft
    finally:
        del _open_drafts[draft.token]


def find_draft(token: str) -> Draft | None:
    return _open_drafts.get(token)
