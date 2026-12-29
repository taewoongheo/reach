import uuid
from datetime import UTC, datetime, timedelta

import pytest

from app.tables import ContentRow, LLMCallRow, RunRow, RunStepRow


@pytest.fixture
async def content(client) -> dict:
    body = {"exercise": " Hip Thrust ", "scheduled_on": "2027-01-05"}
    return (await client.post("/contents", json=body)).json()


async def change(client, content: dict, **changes):
    return await client.patch(f"/contents/{content['id']}", json=changes)


async def names_between(client, start: str, end: str) -> list[str]:
    response = await client.get("/contents", params={"start": start, "end": end})
    return [content["exercise"] for content in response.json()]


async def test_a_content_is_on_the_day_it_was_published_and_not_the_planned_one(client, content):
    assert await names_between(client, "2027-01-05", "2027-01-05") == ["hip thrust"]
    await change(client, content, published_on="2027-01-08")
    assert await names_between(client, "2027-01-01", "2027-01-07") == []
    assert await names_between(client, "2027-01-08", "2027-01-31") == ["hip thrust"]


async def test_a_content_without_a_day_waits_beside_the_calendar(client, content):
    assert (await client.get("/contents/undated")).json() == []
    await change(client, content, scheduled_on=None)
    [undated] = (await client.get("/contents/undated")).json()
    assert undated["id"] == content["id"]


async def test_only_the_fields_that_are_sent_change(client, content):
    url = "https://www.youtube.com/shorts/abc"
    published = await change(client, content, published_on="2027-01-08", published_url=url)
    assert published.json()["measured_at"] is None

    measured = (await change(client, content, views=1200, likes=0)).json()
    assert (measured["views"], measured["likes"], measured["saves"]) == (1200, 0, None)
    assert (measured["published_url"], measured["scheduled_on"]) == (url, "2027-01-05")
    assert measured["measured_at"] is not None

    cleared = (await change(client, content, views=None, likes=None)).json()
    assert (cleared["views"], cleared["measured_at"]) == (None, None)


@pytest.mark.parametrize(
    "changes",
    [
        {"views": 100},
        {"published_url": "https://example.com"},
        {"published_on": "2027-01-08", "published_url": "javascript:alert(1)"},
        {"published_on": "2027-01-08", "views": -1},
        {"published_on": "2027-01-08", "views": 3_000_000_000},
        {"exercise": "squat"},
    ],
)
async def test_a_change_that_makes_no_sense_is_refused(client, content, changes):
    assert (await change(client, content, **changes)).status_code == 422
    [unchanged] = (
        await client.get("/contents", params={"start": "2027-01-05", "end": "2027-01-05"})
    ).json()
    assert unchanged == content


async def test_a_content_is_made_once_at_a_time_and_then_stays(client, content):
    started = await client.post(f"/contents/{content['id']}/runs")
    assert (started.status_code, started.json()["status"]) == (201, "queued")
    assert (await client.post(f"/contents/{content['id']}/runs")).status_code == 409
    assert (await client.delete(f"/contents/{content['id']}")).status_code == 409

    run = (await client.get(f"/runs/{started.json()['id']}")).json()
    assert run["exercise"] == "hip thrust"


async def test_a_content_added_by_mistake_can_go(client, content):
    assert (await client.delete(f"/contents/{content['id']}")).status_code == 204
    assert (await change(client, content, views=1)).status_code == 404


@pytest.fixture
async def runs(session) -> list[RunRow]:
    """Five runs, oldest first. The middle three are of the same moment."""
    start = datetime(2027, 1, 1, tzinfo=UTC)
    rows = []
    for index, minutes in enumerate([0, 1, 1, 1, 2]):
        exercise = "deadlift" if index % 2 else "hip thrust"
        content = ContentRow(id=uuid.uuid4(), exercise=exercise)
        session.add(content)
        await session.flush()
        rows.append(
            RunRow(
                id=uuid.uuid4(),
                content_id=content.id,
                status="failed" if index == 4 else "succeeded",
                created_at=start + timedelta(minutes=minutes),
            )
        )
    session.add_all(rows)
    await session.commit()
    return rows


async def test_pages_of_the_history_show_every_run_once(client, session, runs):
    seen: list[str] = []
    while page := (
        await client.get("/runs", params={"limit": 2} | ({"before": seen[-1]} if seen else {}))
    ).json():
        seen += [run["id"] for run in page]
    assert len(seen) == 5
    assert set(seen) == {str(run.id) for run in runs}
    assert (seen[0], seen[-1]) == (str(runs[4].id), str(runs[0].id))


async def test_the_history_can_be_searched(client, session, runs):
    async def found(**params) -> int:
        return len((await client.get("/runs", params=params)).json())

    assert await found(exercise="HIP") == 3
    assert await found(exercise="hip", status="failed") == 1
    # A percent sign is a wildcard in SQL, and here it is just a character nobody typed.
    assert await found(exercise="%") == 0


async def test_the_history_adds_up_the_model_calls_of_each_run(client, session, runs):
    for run, tokens in [(runs[0], [10, 20]), (runs[1], [5])]:
        step = RunStepRow(id=uuid.uuid4(), run_id=run.id, name="write_plan")
        session.add(step)
        await session.flush()
        for count in tokens:
            call = {"purpose": "p", "model": "m", "system": "s", "prompt": "p", "duration_ms": 100}
            session.add(LLMCallRow(step_id=step.id, output_tokens=count, **call))
    await session.commit()

    records = {run["id"]: run["model_use"] for run in (await client.get("/runs")).json()}
    first, second, third = (records[str(run.id)] for run in runs[:3])
    assert (first["calls"], first["output_tokens"], first["duration_ms"]) == (2, 30, 200)
    assert (second["calls"], second["output_tokens"]) == (1, 5)
    assert third["calls"] == 0
