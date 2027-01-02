"""What the API says about a content and the places it is posted on."""

import uuid
from datetime import date, datetime
from typing import Annotated
from urllib.parse import urlsplit

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, HttpUrl, model_validator

from app.making.ten_days.schema import Exercise
from app.tables import Platform, RunStatus

HOSTS: dict[Platform, tuple[str, ...]] = {
    "tiktok": ("tiktok.com",),
    "youtube": ("youtube.com", "youtu.be"),
    "instagram": ("instagram.com",),
}

# PostgreSQL's integer ends here. A larger number is a typo, and should be a 422 and not a crash.
Count = Annotated[int, Field(ge=0, le=2_147_483_647)]


def check_web_address(value: str) -> str:
    """Only http and https. A `javascript:` address would run as code when someone clicks it."""
    return str(HttpUrl(value))


WebAddress = Annotated[str, AfterValidator(check_web_address)]


def is_on(platform: Platform, url: str) -> bool:
    host = urlsplit(url).hostname or ""
    return any(host == known or host.endswith(f".{known}") for known in HOSTS[platform])


class NewContent(BaseModel):
    exercise: Exercise
    scheduled_on: date | None = None


class ContentChanges(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scheduled_on: date | None


class PostLink(BaseModel):
    platform: Platform
    url: WebAddress

    @model_validator(mode="after")
    def is_on_its_platform(self):
        # The addresses are pasted one after the other, so two of them are easily swapped.
        if not is_on(self.platform, self.url):
            raise ValueError(f"{self.platform} 주소가 아닙니다")
        return self


class NewPosts(BaseModel):
    published_on: date
    links: list[PostLink] = Field(min_length=1)


class PostChanges(BaseModel):
    """Only the fields that are sent change. A number is emptied by sending null."""

    model_config = ConfigDict(extra="forbid")

    # Never saved: these are only there because a field that may be left out needs a default.
    url: WebAddress = Field(default_factory=str)
    published_on: date = Field(default_factory=date.today)
    views: Count | None = None
    likes: Count | None = None
    comments: Count | None = None
    shares: Count | None = None
    saves: Count | None = None


class Post(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    platform: Platform
    url: str
    published_on: date
    views: int | None
    likes: int | None
    comments: int | None
    shares: int | None
    saves: int | None
    measured_at: datetime | None


class ContentRun(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    status: RunStatus
    created_at: datetime


class Content(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    # Empty for a content that began with a plan. There is no pipeline that makes its video yet.
    exercise: str | None
    plan_run_id: uuid.UUID | None
    scheduled_on: date | None
    published_on: date | None
    posts: list[Post]
    runs: list[ContentRun]
