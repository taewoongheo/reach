"""Find out when each word of a narration is said, so captions and cuts can follow the voice."""

import json
import re
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path

from app.common.process import Completed, run_process
from app.config import settings

# whisper.cpp marks the middle of a word's first sound. The word itself begins about this earlier.
FIRST_SOUND_SECONDS = 0.1
# Which way of timing words fits a model. The name is part of the model's file name.
TIMING_PRESETS = ("tiny", "base", "small", "medium")
NUMBERS = "zero one two three four five six seven eight nine ten".split()


class ListeningError(Exception):
    pass


@dataclass(frozen=True)
class HeardWord:
    word: str
    at: float


@dataclass(frozen=True)
class Pause:
    start: float
    end: float


def check_ready() -> Path:
    """The model that listens. It is an error when there is none."""
    model = settings.whisper_model
    if model is None or not model.is_file():
        raise ListeningError(
            "단어가 시작하는 시각을 찾을 Whisper 모델이 없습니다."
            " .env의 WHISPER_MODEL에 ggml 모델 파일의 경로를 적어 주세요"
        )
    return model


async def find_word_times(audio: Path, words: list[str]) -> list[float]:
    """The second at which each of `words` begins in the audio."""
    with tempfile.TemporaryDirectory(prefix="reach-listen-") as folder:
        wave = Path(folder) / "voice.wav"
        await _run("ffmpeg", "-v", "error", "-i", audio, "-ac", "1", "-ar", "16000", wave)
        heard = await _listen(wave)
        pauses = await _find_pauses(wave)
    times = match(words, heard)
    return [_after_pause(at, pauses) for at in times]


def match(words: Sequence[str], heard: list[HeardWord]) -> list[float]:
    """Give every word of the script a time, also the ones that were misheard.

    The script is known, so what was heard only has to say when. A misheard word gets its time from
    its neighbours: three unknown words between 2.0 and 3.0 seconds are spread out evenly.
    """
    same = SequenceMatcher(
        a=[_plain(word) for word in words],
        b=[_plain(item.word) for item in heard],
        autojunk=False,
    )
    known = {
        block.a + offset: heard[block.b + offset].at
        for block in same.get_matching_blocks()
        for offset in range(block.size)
    }
    if len(known) < len(words) / 2:
        raise ListeningError("음성이 대본과 다릅니다. 음성을 다시 만들어 주세요")
    anchors = sorted({-1: 0.0, **known, len(words): heard[-1].at + 0.3}.items())
    times = []
    for (left, start), (right, end) in zip(anchors, anchors[1:], strict=False):
        step = (end - start) / (right - left)
        times += [start + step * offset for offset in range(right - left)]
    return times[1:]


def _plain(word: str) -> str:
    """ "10," and "ten" are the same word, and so are "You're" and "youre"."""
    plain = re.sub(r"[^a-z0-9]", "", word.lower())
    return NUMBERS[int(plain)] if plain.isdigit() and int(plain) < len(NUMBERS) else plain


def _after_pause(at: float, pauses: list[Pause]) -> float:
    """After a pause, a word begins exactly where the pause ends."""
    near = [pause.end for pause in pauses if pause.end - 0.12 <= at <= pause.end + 0.3]
    return near[-1] if near else at


async def _listen(wave: Path) -> list[HeardWord]:
    model = check_ready()
    preset = next((name for name in TIMING_PRESETS if name in model.name), "base")
    await _run(
        *(settings.whisper_command, "-m", model, "-f", wave, "-l", "en"),
        *("-dtw", preset, "-nfa", "-np", "-ojf", "-of", wave.with_suffix("")),
    )
    found = json.loads(wave.with_suffix(".json").read_text())
    tokens = [token for part in found["transcription"] for token in part["tokens"]]
    return _join_tokens(tokens)


def _join_tokens(tokens: list[dict]) -> list[HeardWord]:
    """Whisper hears pieces of words. A piece that begins with a space begins a new word."""
    words: list[HeardWord] = []
    for token in tokens:
        text = token["text"]
        if text.startswith("[_"):
            continue  # a mark such as "[_BEG_]", not something that was said
        if text.startswith(" ") or not words:
            at = max(0.0, token["t_dtw"] / 100 - FIRST_SOUND_SECONDS)
            words.append(HeardWord(text.strip(), at))
        else:
            words[-1] = HeardWord(words[-1].word + text, words[-1].at)
    return [item for item in words if _plain(item.word)]


async def _find_pauses(wave: Path) -> list[Pause]:
    result = await _run(
        *("ffmpeg", "-hide_banner", "-nostats", "-i", wave),
        *("-af", "silencedetect=noise=-35dB:d=0.1", "-f", "null", "-"),
    )
    starts = re.findall(r"silence_start: (-?[\d.]+)", result.stderr)
    ends = re.findall(r"silence_end: ([\d.]+)", result.stderr)
    return [Pause(float(start), float(end)) for start, end in zip(starts, ends, strict=False)]


async def _run(*command: object) -> Completed:
    result = await run_process([str(part) for part in command], timeout=300)
    if result.exit_code != 0:
        raise ListeningError(f"{command[0]}: {result.stderr[-500:]}")
    return result
