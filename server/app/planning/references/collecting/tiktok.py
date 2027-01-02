"""Reads the videos of a TikTok account, what is said in them, and their comments."""

import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlsplit

import httpx

from app.config import settings
from app.planning.references.collecting import monid

PAGE_SIZE = 35
COMMENTS_PER_VIDEO = 50
SUBTITLE_HOSTS = (".tiktokcdn.com", ".tiktokcdn-us.com", ".tiktokcdn-eu.com")

# A comment with fewer words than this, such as "so true" or a friend's name, is no use.
FEWEST_WORDS = 4
MENTION = re.compile(r"@\S+")

# A line of a subtitle file that says when, not what.
TIMING = re.compile(r"^\d+$|-->|^WEBVTT")


@dataclass(frozen=True)
class Post:
    """One video or set of slides, with the numbers it had on a certain day."""

    id: str
    is_slides: bool
    account: str
    caption: str
    posted_at: datetime
    views: int
    likes: int
    saves: int
    shares: int
    comments: int
    measured_at: datetime
    raw: dict[str, Any]

    @property
    def url(self) -> str:
        kind = "photo" if self.is_slides else "video"
        return f"https://www.tiktok.com/@{self.account}/{kind}/{self.id}"


@dataclass(frozen=True)
class Comment:
    id: str
    text: str
    likes: int


async def read_account(handle: str, *, pages: int, fresh: bool = False) -> list[Post]:
    """The newest posts of an account, at most `pages` times 35. Each page is paid for."""
    posts: dict[str, Post] = {}
    cursor: str | None = None
    for _ in range(pages):
        query = {"handle": handle, "count": PAGE_SIZE} | ({"cursor": cursor} if cursor else {})
        answer = await monid.ask("litescrape", "/tiktok/profile-videos", query, fresh=fresh)
        posts |= {item["id"]: _post(item, answer) for item in answer.output.get("items") or []}
        cursor = answer.output.get("cursor")
        if not answer.output.get("has_more") or not cursor:
            break
    return list(posts.values())


async def read_transcript(post: Post) -> str:
    """What is said in a video, from the subtitles TikTok made, or "" when it made none.

    The link to the subtitles stops working after two days, so the file is kept.
    """
    kept = settings.collected_dir / "subtitles" / f"{post.id}.vtt"
    if not kept.exists():
        link = _subtitle_link(post.raw)
        if link is None:
            return ""
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.get(link)
            response.raise_for_status()
        kept.parent.mkdir(parents=True, exist_ok=True)
        kept.write_text(response.text)
    return plain_text(kept.read_text())


async def read_comments(url: str, account: str | None) -> list[Comment]:
    """The comments TikTok shows first. They are paid for."""
    query = {"video_id": url.rsplit("/", 1)[-1], "count": COMMENTS_PER_VIDEO}
    answer = await monid.ask("unlimitedscrapers", "/tiktok/comments", query)
    return [
        Comment(id=item["cid"], text=item["text"].strip(), likes=item["digg_count"])
        for item in answer.output.get("data") or []
        # The account's own comments say nothing about its viewers.
        if item["user"]["unique_id"] != account and says_something(item["text"])
    ]


def says_something(comment: str) -> bool:
    return len(MENTION.sub("", comment).split()) >= FEWEST_WORDS


def plain_text(subtitles: str) -> str:
    """The words of a WebVTT file, without its times."""
    lines = (line.strip() for line in subtitles.splitlines())
    return " ".join(line for line in lines if line and not TIMING.search(line))


def _post(item: dict[str, Any], answer: monid.Answer) -> Post:
    # The same numbers are also given rounded, in "stats".
    numbers = item["statsV2"]
    return Post(
        id=item["id"],
        is_slides="imagePost" in item,
        account=item["author"]["uniqueId"],
        caption=item["desc"].strip(),
        posted_at=datetime.fromtimestamp(int(item["createTime"]), UTC),
        views=int(numbers["playCount"]),
        likes=int(numbers["diggCount"]),
        saves=int(numbers["collectCount"]),
        shares=int(numbers["shareCount"]),
        comments=int(numbers["commentCount"]),
        measured_at=answer.measured_at,
        raw=item,
    )


def _subtitle_link(item: dict[str, Any]) -> str | None:
    links = {subtitle["Source"]: subtitle["Url"] for subtitle in _english_subtitles(item)}
    # What speech recognition heard is closer to the video than a translation.
    return links.get("ASR") or links.get("MT")


def _english_subtitles(item: dict[str, Any]) -> Iterator[dict[str, Any]]:
    video = item.get("video") or {}
    for subtitle in video.get("subtitleInfos") or []:
        is_english = subtitle["LanguageCodeName"].startswith("eng")
        host = urlsplit(subtitle["Url"]).hostname or ""
        if is_english and subtitle["Format"] == "webvtt" and host.endswith(SUBTITLE_HOSTS):
            yield subtitle
