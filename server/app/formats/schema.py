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
    wanted: str
    # A query that works well, for another topic.
    example: str
    slots: list[str]
    library: Library
    count: int = Field(gt=0)
    # Look only at sources of this format, and only at those that did far better than usual.
    same_format: bool = False
    hits_only: bool = False
    # The slots tell one story, so their material must come from one source. Everything else that
    # source says is added to what was found.
    one_source: bool = False


class Question(Strict):
    """What to ask about a topic, to be answered with yes or no. Yes is always the good answer."""

    text: str
    # One "no" to a required question rules the topic out. The others give a point for a "yes".
    required: bool


class Label(Strict):
    """A choice that was made in the script, kept to compare the results later."""

    name: str
    title: str
    options: list[str]


class Format(Strict):
    name: str
    # What kind of topic fits, such as "A vs B".
    topic_shape: str
    # How the script sounds as a whole.
    style: str
    slots: list[Slot]
    searches: list[Search]
    questions: list[Question]
    labels: list[Label]

    @model_validator(mode="after")
    def searches_fit_the_slots(self) -> Self:
        names = {slot.name for slot in self.slots}
        if unknown := {slot.sums_up for slot in self.slots if slot.sums_up} - names:
            raise ValueError(f"unknown slots are summed up: {unknown}")
        for search in self.searches:
            if unknown := set(search.slots) - names:
                raise ValueError(f"{search.name} fills unknown slots: {unknown}")
        filled = {name for search in self.searches for name in search.slots}
        if unfounded := {slot.name for slot in self.slots if slot.is_fact} - filled:
            raise ValueError(f"no search finds the facts of {unfounded}")
        return self

    def slot(self, name: str) -> Slot:
        return next(slot for slot in self.slots if slot.name == name)
