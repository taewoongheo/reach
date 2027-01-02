"""What a format is: the parts of the script, and where the material of each part comes from."""

from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

# Where a search looks: what sources say, what people wrote under them, or their first lines.
Library = Literal["facts", "comments", "hooks"]


class Strict(BaseModel):
    # A format is written by hand and kept as JSON, so a misspelled name must not go unnoticed.
    model_config = ConfigDict(extra="forbid", frozen=True)


class Slot(Strict):
    """One part of the script, in the order in which it is said."""

    name: str
    # What people call it on the dashboard.
    title: str
    about: str = ""
    job: str
    examples: list[str] = []
    # Without material for it, the topic can't be made at all.
    required: bool = False
    # A fact can't be made up. Without material this part is left out, while others are invented.
    is_fact: bool = False
    # The slot this one sums up. "Twice as much" has to follow from the numbers there.
    sums_up: str | None = None


class Search(Strict):
    """One query, and the slots that are filled with what it finds."""

    name: str
    title: str = ""
    wanted: str
    # A query that works well, for another topic. The model writes one like it.
    example: str | None = None
    # Or the query itself, with "{topic}" in it. This search is done for every topic, before one of
    # them is picked: a topic without a source that has what is wanted can't be made.
    query: str | None = None
    slots: list[str]
    library: Library
    # How many texts to take, or how many sources when it looks for a study.
    count: int = Field(gt=0)
    # Look only at sources of this format, and only at those that did far better than usual.
    same_format: bool = False
    hits_only: bool = False
    # The slots tell one story, so their material must come from one source. Everything else that
    # source says is added to what was found.
    one_source: bool = False

    @model_validator(mode="after")
    def has_a_query(self) -> Self:
        if (self.query is None) == (self.example is None):
            raise ValueError(f"{self.name} needs either a query or an example of one")
        if self.query is not None and not (
            "{topic}" in self.query and self.library == "facts" and self.one_source
        ):
            raise ValueError(f"the query of {self.name} must look for one source about the topic")
        if self.query is not None and (self.same_format or self.hits_only):
            raise ValueError(f"{self.name} looks for a study in all sources")
        if self.one_source and self.library != "facts":
            raise ValueError(f"{self.name} can only read the facts of one source")
        return self


class Question(Strict):
    """What to ask about a topic, to be answered with yes or no. Yes is always the good answer."""

    title: str = ""
    text: str
    # One "no" to a required question rules the topic out. The others give a point for a "yes".
    required: bool


class Format(Strict):
    """Every `title` and `about` is for people, in Korean. The model never sees them.

    They are empty in the formats that were stored before they existed.
    """

    # A run keeps the format it began with, which may have parts that are gone by now.
    model_config = ConfigDict(extra="ignore")

    name: str
    title: str = ""
    about: str = ""
    # What kind of topic fits, such as "A vs B".
    topic_shape: str
    # How the script sounds as a whole.
    style: str
    slots: list[Slot]
    searches: list[Search]
    questions: list[Question]

    @model_validator(mode="after")
    def searches_fit_the_slots(self) -> Self:
        names = {slot.name for slot in self.slots}
        if unknown := {slot.sums_up for slot in self.slots if slot.sums_up} - names:
            raise ValueError(f"unknown slots are summed up: {unknown}")
        for search in self.searches:
            if unknown := set(search.slots) - names:
                raise ValueError(f"{search.name} fills unknown slots: {unknown}")
        if sum(search.query is not None for search in self.searches) > 1:
            raise ValueError("a script is made from one study, so only one search can look for it")
        filled = {name for search in self.searches for name in search.slots}
        if unfounded := {slot.name for slot in self.slots if slot.is_fact} - filled:
            raise ValueError(f"no search finds the facts of {unfounded}")
        return self

    def slot(self, name: str) -> Slot:
        return next(slot for slot in self.slots if slot.name == name)

    @property
    def study(self) -> Search | None:
        """The search that decides whether a topic can be made."""
        return next((search for search in self.searches if search.query is not None), None)
