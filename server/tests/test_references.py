"""Collecting sources, telling how well they did, and searching in them."""

import asyncio
import json

import httpx
import pytest
from sqlalchemy import func, select

from app.common.process import Completed
from app.config import settings
from app.planning.formats import store as formats
from app.planning.formats.comparison import COMPARISON
from app.planning.formats.schema import Format
from app.planning.references.collecting import collect, monid, store, tiktok
from app.planning.references.collecting.papers import parse_papers
from app.planning.references.collecting.tiktok import Comment
from app.planning.references.lock import AlreadyRunning, only_one
from app.planning.references.performance import performances
from app.planning.references.reading import reader
from app.planning.references.searching import embeddings, search
from app.tables import CommentRow, FactRow, FormatRow, SourceRow
from tests.fakes import ScriptedModel, client
from tests.reference_samples import (
    FACTS,
    FIRST_DAY,
    MEASURED,
    add_account,
    add_facts,
    fill_library,
    pretend_to_embed,
    source,
)

ARTICLE = """
<PubmedArticleSet><PubmedArticle><MedlineCitation><PMID>42</PMID><Article>
  <Journal><JournalIssue><PubDate><Year>2024</Year><Month>Mar</Month></PubDate></JournalIssue></Journal>
  <ArticleTitle>Drop sets and <i>triceps</i> growth</ArticleTitle>
  <Abstract><AbstractText Label="METHODS">16 men.</AbstractText>
    <AbstractText Label="RESULTS">It grew <b>10%</b>.</AbstractText></Abstract>
</Article></MedlineCitation></PubmedArticle>
<PubmedArticle><MedlineCitation><PMID>43</PMID><Article>
  <ArticleTitle>No abstract</ArticleTitle></Article></MedlineCitation></PubmedArticle>
</PubmedArticleSet>
"""


@pytest.fixture(autouse=True)
def no_models(monkeypatch):
    monkeypatch.setattr(embeddings, "embed", pretend_to_embed)


# Reading what was collected


def test_only_the_words_of_subtitles_are_kept():
    subtitles = "WEBVTT\n\n1\n00:00.000 --> 00:01.500\nOne drop set\n\n2\n00:01 --> 00:02\nwins"
    assert tiktok.plain_text(subtitles) == "One drop set wins"


@pytest.mark.parametrize(
    "comment, useful",
    [
        ("I will just do three drop sets", True),
        ("so true", False),
        ("@one @two @three @four look", False),
    ],
)
def test_a_comment_has_to_say_something(comment, useful):
    assert tiktok.says_something(comment) == useful


def test_a_paper_without_an_abstract_is_left_out():
    [paper] = parse_papers(ARTICLE)
    assert paper.url == "https://pubmed.ncbi.nlm.nih.gov/42"
    assert paper.title == "Drop sets and triceps growth"
    assert paper.abstract == "METHODS: 16 men. RESULTS: It grew 10%."
    assert paper.published_at
    assert (paper.published_at.year, paper.published_at.month) == (2024, 3)


@pytest.mark.parametrize(
    "date, month",
    [("<Month>Mar</Month>", 3), ("<Month>11</Month>", 11), ("<Season>Spring</Season>", None)],
)
def test_a_paper_without_a_month_has_no_date(date, month):
    [paper] = parse_papers(ARTICLE.replace("<Month>Mar</Month>", date))
    assert (paper.published_at and paper.published_at.month) == month


def slides(**changes) -> dict:
    """What TikTok says about a post with pictures instead of a video."""
    numbers = dict.fromkeys(
        ["playCount", "diggCount", "collectCount", "shareCount", "commentCount"], "7"
    )
    item = {"id": "1", "imagePost": {}, "author": {"uniqueId": "lifter"}, "desc": "Drop sets"}
    return item | {"createTime": "1767225600", "statsV2": numbers} | changes


@pytest.mark.parametrize("item", [slides(), slides(video=None), slides(video={})])
async def test_slides_have_nothing_that_is_said(monkeypatch, tmp_path, item):
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    post = tiktok._post(item, monid.Answer({}, MEASURED))
    assert await tiktok.read_transcript(post) == ""


async def test_slides_do_not_keep_the_posts_after_them_from_being_saved(
    session, monkeypatch, tmp_path
):
    async def answer(*_, **__) -> monid.Answer:
        return monid.Answer({"items": [slides(), slides(id="2", video=None), video]}, MEASURED)

    video = {key: value for key, value in slides(id="3", video={}).items() if key != "imagePost"}
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setattr(monid, "ask", answer)
    await collect.collect_account("lifter", pages=1)
    saved = await session.execute(select(SourceRow.kind, SourceRow.url).order_by(SourceRow.url))
    assert [(kind, url[-1]) for kind, url in saved] == [
        ("slides", "1"),
        ("slides", "2"),
        ("video", "3"),
    ]


async def test_subtitles_that_come_later_are_read(session):
    post = tiktok._post(slides(), monid.Answer({}, MEASURED))

    async def save(transcript: str) -> SourceRow:
        id = await store.save_post(session, post, transcript)
        return await session.get_one(SourceRow, id, populate_existing=True)

    saved = await save("")
    saved.read_at = MEASURED
    await session.flush()
    assert (await save("")).read_at == MEASURED
    mended = await save("One drop set wins.")
    assert (mended.text, mended.read_at) == ("One drop set wins.", None)
    mended.read_at = MEASURED
    await session.flush()
    for transcript in ("", "Something else."):
        kept = await save(transcript)
        assert (kept.text, kept.read_at) == ("One drop set wins.", MEASURED)


# Paying


@pytest.fixture
def paid(monkeypatch, tmp_path) -> list[list[str]]:
    """The commands that cost money. Each gives a link to its answer."""
    commands = []

    async def pretend(command, **_):
        commands.append(command)
        await asyncio.sleep(0)
        link = {"data": {"download_link": "https://sfs.monid.ai/1"}}
        answer = {"output": link, "createdAt": "2026-06-01T00:00:00+00:00"}
        return Completed(exit_code=0, stdout=json.dumps(answer), stderr="")

    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setattr(monid, "run_process", pretend)
    return commands


def answer_downloads(monkeypatch, *responses: httpx.Response | Exception) -> None:
    left = list(responses)

    def answer(request: httpx.Request) -> httpx.Response:
        response = left.pop(0)
        if isinstance(response, Exception):
            raise response
        return response

    client_class = httpx.AsyncClient
    transport = httpx.MockTransport(answer)
    monkeypatch.setattr(httpx, "AsyncClient", lambda **_: client_class(transport=transport))


async def test_a_failed_download_is_not_paid_for_again(monkeypatch, paid):
    answer = httpx.Response(200, json={"items": []})
    answer_downloads(monkeypatch, httpx.ConnectError("gone"), httpx.Response(503), answer)
    for _ in range(2):
        with pytest.raises(monid.MonidError, match="paid for, but not downloaded"):
            await monid.ask("seller", "/videos", {})
    for _ in range(2):
        assert (await monid.ask("seller", "/videos", {})).output == {"items": []}
    assert len(paid) == 1


async def test_asking_twice_at_the_same_time_is_paid_for_once(monkeypatch, paid):
    answer_downloads(monkeypatch, httpx.Response(200, json={"items": []}))
    await asyncio.gather(*(monid.ask("seller", "/videos", {}) for _ in range(2)))
    assert len(paid) == 1


async def test_a_command_runs_once_at_a_time():
    async with only_one("read"), only_one("papers"):
        with pytest.raises(AlreadyRunning):
            async with only_one("read"):
                pass
    async with only_one("read"):
        pass


# Saving and reading


async def test_the_same_comment_is_saved_once(session):
    [post] = await add_account(session, [100])
    first = Comment(id="1", text="I do three sets", likes=5)
    copied = Comment(id="2", text="I do three sets", likes=0)
    await store.save_comments(session, post.id, [first, copied])
    await store.save_comments(session, post.id, [first])
    assert await session.scalar(select(func.count(CommentRow.id))) == 1


async def test_reading_a_source_saves_its_facts_hook_and_format(session):
    await formats.save_built_in(session)
    [video] = await add_account(session, [100], text="One drop set wins. " * 5)
    await session.commit()
    answer = {"format": "comparison", "hook": "One drop set wins.", "facts": [*FACTS, FACTS[0]]}
    model = ScriptedModel(answer)
    await reader.read_all(client(model))
    await reader.read_all(client(model))  # nothing is left to read

    await session.refresh(video)
    assert video.hook == "One drop set wins."
    assert video.format_id is not None
    assert await session.scalar(select(func.count(FactRow.id))) == len(FACTS)


async def test_a_source_that_could_not_be_read_is_tried_again(session):
    await formats.save_built_in(session)
    await add_account(session, [100], text="One drop set wins. " * 5)
    await session.commit()
    wrong = {"facts": "none"}
    await reader.read_all(client(ScriptedModel(*[wrong] * 10)))
    await reader.read_all(client(ScriptedModel({"format": None, "hook": None, "facts": []})))
    assert await session.scalar(select(SourceRow.read_at)) is not None


async def test_what_gave_no_facts_can_be_read_again(session):
    await formats.save_built_in(session)
    await add_account(session, [100], text="One drop set wins. " * 5)
    await session.commit()
    nothing = {"format": None, "hook": None, "facts": []}
    await reader.read_all(client(ScriptedModel(nothing)))
    await reader.read_all(client(ScriptedModel(nothing | {"facts": FACTS})), empty=True)
    await reader.read_all(client(ScriptedModel()), empty=True)
    assert await session.scalar(select(func.count(FactRow.id))) == len(FACTS)


async def test_reading_again_replaces_the_facts(session):
    [video] = await add_account(session, [100])
    await add_facts(session, video, "An old fact.")
    await session.commit()
    await reader.save(video.id, reader.Reading(format=None, hook=None, facts=FACTS), {})
    assert set(await session.scalars(select(FactRow.text))) == set(FACTS)


# Formats


async def test_saving_the_formats_again_replaces_them(session):
    await formats.save_built_in(session)
    [id] = await formats.load_all(session)
    await formats.save_built_in(session)
    assert await formats.load_all(session) == {id: COMPARISON}
    assert await session.scalar(select(func.count(FormatRow.id))) == 1


def test_a_search_can_only_fill_slots_that_exist():
    wrong = COMPARISON.searches[0].model_dump() | {"slots": ["refrain"]}
    with pytest.raises(ValueError, match="refrain"):
        Format.model_validate(COMPARISON.model_dump() | {"searches": [wrong]})


def test_only_a_slot_that_exists_is_summed_up():
    hook = COMPARISON.slots[0].model_dump() | {"sums_up": "nowhere"}
    others = [slot.model_dump() for slot in COMPARISON.slots[1:]]
    with pytest.raises(ValueError, match="nowhere"):
        Format.model_validate(COMPARISON.model_dump() | {"slots": [hook, *others]})


def test_a_slot_that_states_facts_needs_a_search():
    others = [search.model_dump() for search in COMPARISON.searches[1:]]
    with pytest.raises(ValueError, match="no search finds the facts"):
        Format.model_validate(COMPARISON.model_dump() | {"searches": others})


# How well a post did


async def times_views(session) -> dict[str, float]:
    results = performances().subquery()
    query = select(SourceRow.title, results.c.times_views).join(
        results, results.c.source_id == SourceRow.id
    )
    return {title: times for title, times in await session.execute(query)}


async def test_a_post_is_compared_with_the_ten_around_it(session):
    # The account grew. Later posts must not make the early one look bad.
    await add_account(session, [100] * 5 + [300] + [100] * 5 + [9000] * 11)
    times = await times_views(session)
    assert times["lifter/5"] == 3.0
    assert times["lifter/21"] == 1.0


async def test_the_first_post_is_compared_with_the_ten_after_it(session):
    await add_account(session, [500] + [100] * 10 + [9000] * 5)
    assert (await times_views(session))["lifter/0"] == 5.0


async def test_an_account_with_few_posts_and_a_new_post_say_nothing(session):
    await add_account(session, [100] * 10, account="small")
    await add_account(session, [100] * 10, account="busy")
    new = source("busy/new", account="busy", posted_at=FIRST_DAY, measured_at=FIRST_DAY)
    session.add(new)
    await session.flush()
    assert await times_views(session) == {}


# Searching


@pytest.mark.parametrize("method", ["embedding", "hybrid"])
async def test_the_closest_fact_comes_first(session, method):
    [video] = await add_account(session, [100])
    await add_facts(session, video, "Calves grow from standing raises.", *FACTS)
    query = "drop set or normal sets for triceps"
    found = await search.find(session, query, library="facts", count=2, method=method)
    assert found[0].text == FACTS[2]
    assert len(found) == 2


@pytest.mark.parametrize("method", ["hybrid", "rerank"])
async def test_as_many_come_back_as_were_asked_for(session, monkeypatch, method):
    async def keep_the_order(query, texts):
        return [-place for place in range(len(texts))]

    monkeypatch.setattr(embeddings, "score", keep_the_order)
    [video] = await add_account(session, [100])
    await add_facts(session, video, *(f"Drop set {number}." for number in range(search.POOL + 9)))
    count = search.POOL + 5
    found = await search.find(session, "drop set", library="facts", count=count, method=method)
    assert len(found) == count


async def test_the_reranker_has_the_last_word(session, monkeypatch):
    async def prefer_calves(query, texts):
        return [float("Calves" in text) for text in texts]

    monkeypatch.setattr(embeddings, "score", prefer_calves)
    [video] = await add_account(session, [100])
    await add_facts(session, video, *FACTS, "Calves grow from standing raises.")
    [best] = await search.find(session, "triceps", library="facts", count=1, method="rerank")
    assert best.text.startswith("Calves")


async def test_hooks_can_be_narrowed_to_hits_of_the_same_format(session):
    hit = await fill_library(session)
    usual = await session.scalar(select(SourceRow).where(SourceRow.title == "lifter/3"))
    usual.hook, usual.format_id = "One drop set", hit.format_id
    usual.hook_embedding = (await embeddings.embed(["One drop set"]))[0]
    await session.flush()

    everywhere = await search.find(session, "One drop set", library="hooks", count=5)
    assert len(everywhere) == 2
    [only] = await search.find(
        session,
        "One drop set",
        library="hooks",
        count=5,
        format_id=hit.format_id,
        hit_times=2.0,
    )
    assert only.source_id == hit.id


async def test_the_rest_of_a_source_has_nothing_twice(session):
    hit = await fill_library(session)
    found = await search.find(session, "MRI scanned arms", library="facts", count=1)
    rest = await search.rest_of_sources(session, found)
    assert sorted(fact.text for fact in [*found, *rest]) == sorted(FACTS)
    assert {fact.source_id for fact in rest} == {hit.id}
