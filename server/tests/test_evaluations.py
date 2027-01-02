"""The measurements themselves, with texts for which the right result is known."""

import json
import uuid
from datetime import timedelta

import pytest

from app.engine.llm.model import Completion, Usage
from app.planning.evaluation import scripts, search
from app.planning.formats import store as formats
from app.planning.formats.comparison import COMPARISON
from app.planning.references.collecting.accounts import EXAMPLE
from app.planning.references.searching import embeddings
from app.tables import RunRow, RunStepRow
from tests.fakes import client
from tests.reference_samples import FIRST_DAY, add_account, fill_library, pretend_to_embed


class Judge:
    """Always chooses the script that has this word in it."""

    def __init__(self, word: str) -> None:
        self.word = word

    async def complete(self, **request) -> Completion:
        first = request["prompt"].split("Script A:")[1].split("Script B:")[0]
        better = "A" if self.word in first else "B"
        return Completion(output={"reason": "because", "better": better}, usage=Usage())


async def add_our_script(session, *texts: str, problem: dict | None = None) -> None:
    """The first text was checked. Another one was written after it, but not checked yet."""
    run = RunRow(id=uuid.uuid4(), settings={})
    session.add(run)
    await session.flush()
    written = [{"script": [{"slot": "hook", "text": text, "evidence": []}]} for text in texts]
    outputs: list[tuple[str, dict]] = [("write_script", output) for output in written]
    outputs.insert(1, ("check_script", {"problem": problem}))
    session.add_all(
        RunStepRow(
            run_id=run.id,
            name=name,
            status="succeeded",
            output=output,
            started_at=FIRST_DAY + timedelta(minutes=minute),
        )
        for minute, (name, output) in enumerate(outputs)
    )
    await session.commit()


@pytest.mark.parametrize("word, share", [("theirs", 1.0), ("ours", 0.0)])
async def test_the_share_counts_how_often_the_account_was_chosen(session, word, share):
    await formats.save_built_in(session)
    [format_id] = await formats.load_all(session)
    await add_account(session, [1] * 8, account=EXAMPLE, text="Theirs.", format_id=format_id)
    for _ in range(4):
        await add_our_script(session, "Ours.", "Not checked yet, like theirs.")
    await add_our_script(session, "Like theirs.", problem={"can_be_fixed": False, "message": ""})

    verdicts = await scripts.measure(client(Judge(word)), count=10)
    assert [verdict.share for verdict in verdicts.values()] == [share, share]
    assert all(len(verdict.reasons) == share * 4 for verdict in verdicts.values())


async def test_too_few_scripts_are_not_measured(session):
    with pytest.raises(ValueError, match="too few"):
        await scripts.measure(client(Judge("ours")), count=10)


def test_punctuation_gives_nobody_away():
    spoken = "one drop set plus 10 percent 1.4 times the growth"
    assert scripts.plain("One drop set, plus 10%. 1.4 times the growth.") == spoken


async def test_recall_counts_the_cases_whose_source_was_found(session, monkeypatch, tmp_path):
    async def keep_the_order(query, texts):
        return [-place for place in range(len(texts))]

    monkeypatch.setattr(embeddings, "embed", pretend_to_embed)
    monkeypatch.setattr(embeddings, "score", keep_the_order)
    hit = await fill_library(session)
    query = "One drop set or three normal sets for the triceps"
    cases = [
        {"topic": "", "query": query, "source_url": hit.url},
        {"topic": "", "query": query, "source_url": "https://example.com/gone"},
    ]
    monkeypatch.setattr(search, "CASES", tmp_path / "cases.json")
    search.CASES.write_text(json.dumps(cases))

    for numbers in (await search.measure()).values():
        assert numbers["recall@1"] == numbers["recall@30"] == 0.5


async def test_old_cases_stay_when_there_is_nothing_to_make_new_ones_from(monkeypatch, tmp_path):
    monkeypatch.setattr(search, "CASES", tmp_path / "cases.json")
    search.CASES.write_text("[1]")
    with pytest.raises(ValueError, match="read some"):
        await search.write_cases(client(Judge("")), COMPARISON, videos=1, papers=1)
    assert search.CASES.read_text() == "[1]"
