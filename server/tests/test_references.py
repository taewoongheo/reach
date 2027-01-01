"""Collecting sources, telling how well they did, and searching in them."""

import pytest
from sqlalchemy import func, select

from app.formats import store as formats
from app.formats.comparison import COMPARISON
from app.formats.schema import Format
from app.references import embeddings, reader, search, store, tiktok
from app.references.papers import parse_papers
from app.references.performance import performances
from app.references.tiktok import Comment
from app.tables import CommentRow, FactRow, FormatRow, SourceRow
from tests.fakes import ScriptedModel, client
from tests.reference_samples import (
    FACTS,
    FIRST_DAY,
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
    assert (paper.published_at.year, paper.published_at.month) == (2024, 3)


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
