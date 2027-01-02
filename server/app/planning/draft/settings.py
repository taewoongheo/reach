"""Every number that changes what comes out of a plan run. Each run keeps the ones it used."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from app.planning.references.searching.search import Method


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ExplorationMix(Strict):
    """What a run that explores begins with."""

    facts: int = Field(default=10, ge=0, le=100)
    comments: int = Field(default=10, ge=0, le=100)
    # Topics the model makes up by itself.
    invented: int = Field(default=10, ge=0, le=30)


class PlanSettings(Strict):
    # One run in so many explores what hasn't proven itself yet. With 1, all of them do.
    explore_every: int = Field(default=5, ge=1, le=100)
    # A video is a hit when it got this many times the views its account usually gets.
    hit_times: float = Field(default=2.0, gt=0, le=100)
    # A video that isn't a hit can still be promising: many of its few viewers liked or shared it.
    reaction_times: float = Field(default=1.5, gt=0, le=100)
    material_count: int = Field(default=30, ge=1, le=200)
    exploration: ExplorationMix = ExplorationMix()
    # The topics of this many approved plans are not proposed again. Those of plans that still wait
    # for a person never are.
    skip_recent: int = Field(default=10, ge=0, le=100)
    # The model reads the sources of a study from beginning to end, so a few have to be enough. The
    # slower search puts the right one further up. Of comments and first lines it reads only a line.
    study_method: Method = "rerank"
    search_method: Method = "embedding"
    # How much a search brings, by its name. The others bring what the format says.
    search_counts: dict[str, Annotated[int, Field(ge=1, le=200)]] = {}
