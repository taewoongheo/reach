"""The voice of an episode, and when each word is said. Every cut and caption follows it."""

import uuid

from pydantic import BaseModel

from app.config import settings
from app.db import SessionLocal
from app.making.assets import files
from app.making.production.voice import speech, word_times
from app.making.ten_days.schema import Plan, Slot
from app.tables import AssetRow

# The day each part begins with. The voice says it, so its card gets the time that takes.
CARDS: dict[Slot, str] = {
    "day1_problem": "Day one.",
    "day3_calm": "Day three.",
    "day6_muscle": "Day six.",
    "day10_feeling": "Day ten.",
}

# Measured from the first published episode. Used while there is no voice.
WORDS_PER_SECOND = 3.1
# The last word is still being said, and then the picture stays for a moment.
SECONDS_AFTER_LAST_WORD = 1.2


class SpokenLine(BaseModel):
    slot: Slot
    is_card: bool = False
    text: str
    # In seconds from the beginning of the video, one for each word.
    word_starts: list[float] = []

    @property
    def words(self) -> list[str]:
        return self.text.split()


class Narration(BaseModel):
    # Without a voice, the times are a guess from the number of words.
    asset_id: uuid.UUID | None = None
    lines: list[SpokenLine]

    @property
    def end(self) -> float:
        return self.lines[-1].word_starts[-1] + SECONDS_AFTER_LAST_WORD

    def seconds_of(self, slot: Slot) -> float:
        """How long the picture of a scene is on the screen: until the next line begins."""
        starts = [line.word_starts[0] for line in self.lines] + [self.end]
        index = next(
            index for index, line in enumerate(self.lines) if line.slot == slot and not line.is_card
        )
        return starts[index + 1] - starts[index]


def write_script(plan: Plan) -> list[SpokenLine]:
    lines = []
    for scene in plan.scenes:
        if scene.slot in CARDS:
            lines.append(SpokenLine(slot=scene.slot, is_card=True, text=CARDS[scene.slot]))
        lines.append(SpokenLine(slot=scene.slot, text=scene.line))
    return lines


async def record(run_id: uuid.UUID, plan: Plan) -> Narration:
    """Have the script read aloud, and find out when each word is said."""
    lines = write_script(plan)
    if not settings.gemini_api_key.get_secret_value():
        return estimate(lines)
    # Asked first, because a voice without times can't be used and would be paid for in vain.
    word_times.check_ready()

    asset_id = await _read_aloud(run_id, f"{plan.exercise} voice", lines)
    words = [word for line in lines for word in line.words]
    times = await word_times.find_word_times(files.path_of(asset_id), words)
    return Narration(asset_id=asset_id, lines=spread(lines, times))


async def _read_aloud(run_id: uuid.UUID, name: str, lines: list[SpokenLine]) -> uuid.UUID:
    """Return the file of the voice. A run that is tried again gets the one it paid for before."""
    script = "\n".join(line.text for line in lines)
    asset_id = uuid.uuid5(run_id, script)
    async with SessionLocal() as session:
        if await session.get(AssetRow, asset_id):
            return asset_id
    async with speech.open_client() as client:
        voice = await speech.read_aloud(client, script)
    async with SessionLocal() as session:
        await files.keep(session, voice, name, "audio/wav", asset_id)
        await session.commit()
    return asset_id


def estimate(lines: list[SpokenLine]) -> Narration:
    count = sum(len(line.words) for line in lines)
    return Narration(lines=spread(lines, [index / WORDS_PER_SECOND for index in range(count)]))


def spread(lines: list[SpokenLine], times: list[float]) -> list[SpokenLine]:
    """Give each line the times of its own words."""
    left = iter(times)
    return [
        line.model_copy(update={"word_starts": [next(left) for _ in line.words]}) for line in lines
    ]
