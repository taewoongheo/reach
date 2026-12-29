import uuid
from datetime import UTC, datetime, timedelta

import pytest

from app.tables import ContentRow, LLMCallRow, RunRow, RunStepRow


@pytest.fixture
async def content(client) -> dict:
    body = {"exercise": " Hip Thrust ", "scheduled_on": "2027-01-05"}
    return (await client.post("/contents", json=body)).json()


TIKTOK = {"platform": "tiktok", "url": "https://www.tiktok.com/@liftcode/video/1"}
YOUTUBE = {"platform": "youtube", "url": "https://www.youtube.com/shorts/abc"}


async def change(client, content: dict, **changes):
    return await client.patch(f"/contents/{content['id']}", json=changes)


async def publish(client, content: dict, *links: dict, on: str = "2027-01-08"):
    body = {"published_on": on, "links": links}
    return await client.post(f"/contents/{content['id']}/posts", json=body)


async def names_between(client, start: str, end: str) -> list[str]:
    response = await client.get("/contents", params={"start": start, "end": end})
    return [content["exercise"] for content in response.json()]


async def test_a_content_is_on_the_day_it_was_first_posted_and_not_the_planned_one(client, content):
    assert await names_between(client, "2027-01-05", "2027-01-05") == ["hip thrust"]
    await publish(client, content, TIKTOK, on="2027-01-08")
    await publish(client, content, YOUTUBE, on="2027-01-20")
    assert await names_between(client, "2027-01-01", "2027-01-07") == []
    assert await names_between(client, "2027-01-08", "2027-01-08") == ["hip thrust"]
    assert await names_between(client, "2027-01-20", "2027-01-20") == []


async def test_a_content_without_a_day_waits_beside_the_calendar(client, content):
    assert (await client.get("/contents/undated")).json() == []
    await change(client, content, scheduled_on=None)
    [undated] = (await client.get("/contents/undated")).json()
    assert undated["id"] == content["id"]


async def test_each_platform_has_its_own_numbers(client, content):
    published = await publish(client, content, TIKTOK, YOUTUBE)
    assert published.status_code == 201
    tiktok, youtube = published.json()["posts"]
    assert (tiktok["url"], tiktok["measured_at"]) == (TIKTOK["url"], None)

    counted = await client.patch(f"/posts/{tiktok['id']}", json={"views": 1200, "likes": 0})
    assert (counted.json()["views"], counted.json()["likes"]) == (1200, 0)
    assert counted.json()["measured_at"] is not None
    assert counted.json()["url"] == TIKTOK["url"]

    cleared = await client.patch(f"/posts/{tiktok['id']}", json={"views": None, "likes": None})
    assert (cleared.json()["views"], cleared.json()["measured_at"]) == (None, None)

    assert (await client.delete(f"/posts/{youtube['id']}")).status_code == 204
    [left] = (
        await client.get("/contents", params={"start": "2027-01-08", "end": "2027-01-08"})
    ).json()
    assert [post["platform"] for post in left["posts"]] == ["tiktok"]


async def test_a_platform_is_registered_once(client, content):
    await publish(client, content, TIKTOK)
    # Neither of the two is saved when one of them can't be.
    assert (await publish(client, content, YOUTUBE, TIKTOK)).status_code == 409
    [saved] = (
        await client.get("/contents", params={"start": "2027-01-08", "end": "2027-01-08"})
    ).json()
    assert len(saved["posts"]) == 1


@pytest.mark.parametrize(
    "links",
    [
        [],
        [{"platform": "tiktok", "url": YOUTUBE["url"]}],
        [{"platform": "tiktok", "url": "https://nottiktok.com/1"}],
        [{"platform": "tiktok", "url": "javascript:alert(1)//tiktok.com"}],
        [{"platform": "myspace", "url": "https://myspace.com/1"}],
    ],
)
async def test_an_address_that_makes_no_sense_is_refused(client, content, links):
    assert (await publish(client, content, *links)).status_code == 422


@pytest.mark.parametrize(
    "changes",
    [
        {"views": -1},
        {"views": 3_000_000_000},
        {"url": None},
        {"url": YOUTUBE["url"]},
        {"published_on": None},
        {"platform": "youtube"},
    ],
)
async def test_a_change_to_a_post_that_makes_no_sense_is_refused(client, content, changes):
    [post] = (await publish(client, content, TIKTOK)).json()["posts"]
    assert (await client.patch(f"/posts/{post['id']}", json=changes)).status_code == 422


async def test_a_content_is_made_once_at_a_time_and_then_stays(client, content):
    started = await client.post(f"/contents/{content['id']}/runs")
    assert (started.status_code, started.json()["status"]) == (201, "queued")
    assert (await client.post(f"/contents/{content['id']}/runs")).status_code == 409
    assert (await client.delete(f"/contents/{content['id']}")).status_code == 409

    run = (await client.get(f"/runs/{started.json()['id']}")).json()
    assert run["exercise"] == "hip thrust"


async def test_a_content_added_by_mistake_can_go(client, content):
    assert (await client.delete(f"/contents/{content['id']}")).status_code == 204
    assert (await change(client, content, scheduled_on=None)).status_code == 404


async def test_a_posted_content_stays(client, content):
    await publish(client, content, TIKTOK)
    assert (await client.delete(f"/contents/{content['id']}")).status_code == 409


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
