import asyncio
from contextlib import contextmanager, suppress
from typing import get_args

from sqlalchemy import event, func, select, update

from app.db import engine
from app.engine.jobs import queue
from app.engine.runs import store as runs
from app.engine.runs.checkpoints import open_checkpointer
from app.engine.runs.store import RunJob
from app.making.pipeline.graph import MAX_WRITES
from app.making.pipeline.state import StepName
from app.making.pipeline.steps import STEPS
from app.making.video.rendering import renders
from app.making.video.rendering.renderer import RenderError
from app.tables import JobRow, RenderRow
from tests.fakes import ScriptedModel, StuckModel, pretend_to_render
from tests.pipeline_runs import (
    BAD,
    GOOD,
    OPTIONS,
    SHOTS,
    decide,
    go,
    new_worker,
    read,
    start,
    step_names,
    work,
)


async def test_a_plan_waits_for_a_person_and_continues_in_another_process(api):
    run_id = await start(api)
    await work(ScriptedModel(OPTIONS, GOOD))

    run = await read(api, run_id)
    assert run["status"] == "waiting"
    assert run["exercise"] == "deadlift"
    assert run["violations"] == []
    assert len(run["plan"]["scenes"]) == 11
    assert run["steps"][-1]["status"] == "waiting"
    assert run["steps"][1]["model_use"]["output_tokens"] == 5

    assert (await decide(api, run_id, approved=True)).status_code == 202
    await work(ScriptedModel(SHOTS))
    run = await read(api, run_id)
    assert run["status"] == "succeeded"
    assert step_names(run) == [
        "suggest_stuck_points",
        "write_plan",
        "check_rules",
        "approve_plan",
        "make_voice",
        "write_shots",
        "make_assets",
        "assemble_video",
        "render_video",
    ]
    assert {step["status"] for step in run["steps"]} == {"succeeded"}


async def test_an_approved_plan_becomes_a_video_file(api):
    run_id = await start(api)
    await work(ScriptedModel(OPTIONS, GOOD))
    await decide(api, run_id, approved=True)
    await work(ScriptedModel(SHOTS))

    video_id = (await read(api, run_id))["video_id"]
    [render] = (await api.get(f"/videos/{video_id}/renders")).json()
    assert (render["status"], render["version"], render["progress"]) == ("succeeded", 1, 1)
    file = await api.get(f"/renders/{render['id']}/file", headers={"range": "bytes=1-2"})
    assert (file.status_code, file.content) == (206, b"p4")
    # Without this a link to the file would leave the page and play it instead.
    assert file.headers["content-disposition"].startswith("attachment")


async def test_rendering_again_after_a_failure_keeps_the_same_video(api, monkeypatch):
    async def fail(*args) -> None:
        raise RenderError("no browser")

    run_id = await start(api)
    await work(ScriptedModel(OPTIONS, GOOD))
    await decide(api, run_id, approved=True)
    monkeypatch.setattr(renders, "render_mp4", fail)
    await work(ScriptedModel(SHOTS))
    run = await read(api, run_id)
    assert (run["status"], run["error"]) == ("failed", "no browser")

    monkeypatch.setattr(renders, "render_mp4", pretend_to_render)
    await api.post(f"/runs/{run_id}/retry")
    await work(ScriptedModel())
    again = await read(api, run_id)
    assert (again["status"], again["video_id"]) == ("succeeded", run["video_id"])
    results = (await api.get(f"/videos/{run['video_id']}/renders")).json()
    assert [render["status"] for render in results] == ["succeeded", "failed"]


async def test_a_render_left_by_a_dead_worker_is_finished(api, session, monkeypatch):
    run_id = await start(api)
    await work(ScriptedModel(OPTIONS, GOOD))
    await decide(api, run_id, approved=True)
    await die_while_rendering(session, monkeypatch)

    monkeypatch.setattr(renders, "render_mp4", pretend_to_render)
    await work(ScriptedModel())
    run = await read(api, run_id)
    assert run["status"] == "succeeded"
    [render] = (await api.get(f"/videos/{run['video_id']}/renders")).json()
    assert render["status"] == "succeeded"


async def test_cancelling_after_a_worker_died_closes_its_render(api, session, monkeypatch):
    run_id = await start(api)
    await work(ScriptedModel(OPTIONS, GOOD))
    await decide(api, run_id, approved=True)
    await die_while_rendering(session, monkeypatch)

    await api.post(f"/runs/{run_id}/cancel")
    await work(ScriptedModel())
    run = await read(api, run_id)
    assert run["status"] == "cancelled"
    [render] = (await api.get(f"/videos/{run['video_id']}/renders")).json()
    assert render["status"] == "cancelled"


async def die_while_rendering(session, monkeypatch) -> None:
    """Leave the tables as a worker does that is killed: nothing is recorded any more."""
    rendering = asyncio.Event()

    async def never_ends(*args) -> None:
        rendering.set()
        await asyncio.Event().wait()

    monkeypatch.setattr(renders, "render_mp4", never_ends)
    async with open_checkpointer() as checkpointer:
        working = asyncio.create_task(new_worker(checkpointer, ScriptedModel(SHOTS)).run_next())
        await asyncio.wait_for(rendering.wait(), timeout=10)
        working.cancel()
        with suppress(asyncio.CancelledError):
            await working
    await session.execute(update(RenderRow).values(status="running", finished_at=None))
    await let_lease_run_out(session)


async def let_lease_run_out(session) -> None:
    last_job = select(JobRow.id).order_by(JobRow.created_at.desc()).limit(1).scalar_subquery()
    await session.execute(
        update(JobRow)
        .where(JobRow.id == last_job)
        .values(status="running", locked_until=func.now() - queue.LEASE)
    )
    await session.commit()


async def test_a_job_that_is_late_does_not_change_a_run_that_moved_on(api, session):
    run_id = await start(api)
    old_job = await session.scalar(select(JobRow))
    await work(ScriptedModel(OPTIONS, GOOD))
    await decide(api, run_id, approved=True)

    await runs.mark(RunJob.from_payload(old_job.payload), "waiting")
    assert (await read(api, run_id))["status"] == "queued"


async def test_a_broken_rule_goes_back_to_the_model(api):
    run_id = await start(api)
    model = ScriptedModel(OPTIONS, BAD, GOOD)
    await work(model)

    run = await read(api, run_id)
    assert step_names(run).count("write_plan") == 2
    assert run["violations"] == []
    assert "엉덩이는 바지에 가려지므로" in model.prompts[-1]


async def test_a_plan_that_stays_broken_still_reaches_a_person(api):
    run_id = await start(api)
    await work(ScriptedModel(OPTIONS, *[BAD] * MAX_WRITES))

    run = await read(api, run_id)
    assert run["status"] == "waiting"
    assert len(run["violations"]) == 1


async def test_sending_a_plan_back_writes_it_again(api):
    run_id = await start(api)
    await work(ScriptedModel(OPTIONS, GOOD))
    await decide(api, run_id, approved=False, chosen=0, feedback="비유를 바꿔 줘")
    model = ScriptedModel(GOOD)
    await work(model)

    assert (await read(api, run_id))["status"] == "waiting"
    assert "비유를 바꿔 줘" in model.prompts[0]


async def test_another_stuck_point_starts_from_an_empty_page(api):
    run_id = await start(api)
    await work(ScriptedModel(OPTIONS, GOOD))
    await decide(api, run_id, approved=False, chosen=2, feedback="더 짧게")
    model = ScriptedModel(GOOD)
    await work(model)

    assert (await read(api, run_id))["chosen"] == 2
    assert "무섭다" in model.prompts[0]
    assert "더 짧게" in model.prompts[0]
    assert "앞서 쓴 기획안" not in model.prompts[0]


async def test_only_the_first_of_two_decisions_counts(api):
    run_id = await start(api)
    await work(ScriptedModel(OPTIONS, GOOD))
    answers = await asyncio.gather(*(decide(api, run_id, approved=True) for _ in range(2)))
    assert sorted(answer.status_code for answer in answers) == [202, 409]


async def test_a_decision_counts_only_for_the_plan_it_was_made_on(api):
    run_id = await start(api)
    await work(ScriptedModel(OPTIONS, GOOD))
    first_plan = (await read(api, run_id))["steps"][-1]["id"]
    await decide(api, run_id, approved=False, feedback="다시")
    await work(ScriptedModel(GOOD))

    # Another tab still shows the first plan.
    answer = await decide(api, run_id, approved=True, step_id=first_plan)
    assert answer.status_code == 409
    assert (await read(api, run_id))["status"] == "waiting"
    assert (await decide(api, run_id, approved=True)).status_code == 202


async def test_a_used_decision_is_not_taken_for_the_next_plan(api, session):
    run_id = await start(api)
    await work(ScriptedModel(OPTIONS, GOOD))
    await decide(api, run_id, approved=False, feedback="다시")
    await work(ScriptedModel(GOOD))

    # The worker died after the graph moved on but before the job was marked as done.
    await let_lease_run_out(session)
    await work(ScriptedModel())  # asking the model again would fail: it has no answers

    assert (await read(api, run_id))["status"] == "waiting"


async def test_retrying_repeats_only_the_step_that_failed(api):
    run_id = await start(api)
    await work(ScriptedModel(OPTIONS, ValueError("boom")))
    run = await read(api, run_id)
    assert (run["status"], run["error"]) == ("failed", "boom")
    assert run["steps"][-1]["status"] == "failed"

    assert (await api.post(f"/runs/{run_id}/retry")).status_code == 202
    await work(ScriptedModel(GOOD))
    run = await read(api, run_id)
    assert run["status"] == "waiting"
    assert step_names(run).count("suggest_stuck_points") == 1


async def test_cancelling_stops_a_running_step(api):
    run_id = await start(api)
    model = StuckModel()
    async with open_checkpointer() as checkpointer:
        worker = new_worker(checkpointer, model, heartbeat_seconds=0.05)
        working = asyncio.create_task(worker.run_next())
        await model.called.wait()
        assert (await api.post(f"/runs/{run_id}/cancel")).status_code == 202
        await asyncio.wait_for(working, timeout=5)

    run = await read(api, run_id)
    assert run["status"] == "cancelled"
    assert run["steps"][-1]["status"] == "cancelled"


async def test_a_cancelled_plan_can_be_taken_up_again(api):
    run_id = await start(api)
    await work(ScriptedModel(OPTIONS, GOOD))
    await api.post(f"/runs/{run_id}/cancel")
    assert (await read(api, run_id))["status"] == "cancelled"

    await api.post(f"/runs/{run_id}/retry")
    await work(ScriptedModel())
    assert (await read(api, run_id))["status"] == "waiting"
    assert (await decide(api, run_id, approved=True)).status_code == 202


async def test_a_queued_run_is_cancelled_without_a_worker(api):
    run_id = await start(api)
    await api.post(f"/runs/{run_id}/cancel")
    assert (await read(api, run_id))["status"] == "cancelled"
    await work(ScriptedModel())
    assert (await read(api, run_id))["steps"] == []


async def test_a_run_pauses_after_the_step_it_was_told_to(api):
    body = {"exercise": "deadlift", "stop_after": "write_plan"}
    run_id = (await api.post("/runs", json=body)).json()["id"]
    await work(ScriptedModel(OPTIONS, GOOD))
    run = await read(api, run_id)
    assert (run["status"], run["finished_at"]) == ("paused", None)
    assert step_names(run) == ["suggest_stuck_points", "write_plan"]
    assert (await api.get("/runs/board")).json()["summary"]["stopped"] == 1

    # The approval lies on the way to the next stop, and still waits for a person.
    assert (await go(api, run_id, "make_voice")).status_code == 202
    await work(ScriptedModel())
    await decide(api, run_id, approved=True)
    await work(ScriptedModel())
    run = await read(api, run_id)
    assert (run["status"], step_names(run)[-1]) == ("paused", "make_voice")

    await go(api, run_id, None)
    await work(ScriptedModel(SHOTS))
    run = await read(api, run_id)
    assert (run["status"], step_names(run)[-1]) == ("succeeded", "render_video")
    assert len(run["steps"]) == 9


async def test_a_stop_can_be_set_while_a_step_runs(api):
    run_id = await start(api)
    model = StuckModel()
    async with open_checkpointer() as checkpointer:
        working = asyncio.create_task(new_worker(checkpointer, model).run_next())
        await model.called.wait()
        await go(api, run_id, "suggest_stuck_points")
        model.answer(OPTIONS)
        await working
    run = await read(api, run_id)
    assert (run["status"], len(run["steps"])) == ("paused", 1)


async def test_a_failed_run_can_go_on_as_far_as_the_next_step(api):
    run_id = await start(api)
    await work(ScriptedModel(OPTIONS, ValueError("boom")))
    assert (await read(api, run_id))["status"] == "failed"

    assert (await go(api, run_id, "write_plan")).status_code == 202
    await work(ScriptedModel(GOOD))
    run = await read(api, run_id)
    assert (run["status"], step_names(run)[-1]) == ("paused", "write_plan")


async def test_a_paused_run_needs_a_new_place_to_go_to(api):
    run_id = await start(api)
    await go(api, run_id, "suggest_stuck_points")
    await work(ScriptedModel(OPTIONS))
    assert (await go(api, run_id, "suggest_stuck_points")).status_code == 409
    assert (await go(api, run_id, "dance")).status_code == 422

    # One that is cancelled and taken up again pays for nothing by itself.
    assert (await api.post(f"/runs/{run_id}/cancel")).status_code == 202
    assert (await read(api, run_id))["status"] == "cancelled"
    await api.post(f"/runs/{run_id}/retry")
    await work(ScriptedModel())
    assert (await read(api, run_id))["status"] == "paused"


async def test_every_step_has_a_name_and_a_place_in_the_graph(api):
    assert list(STEPS) == list(get_args(StepName))
    assert (await api.get("/runs/graph")).json()["steps"] == list(STEPS)


async def test_a_step_shows_what_the_model_was_asked(api):
    run_id = await start(api)
    await work(ScriptedModel(OPTIONS, BAD, GOOD))
    step = (await read(api, run_id))["steps"][1]

    detail = (await api.get(f"/runs/{run_id}/steps/{step['id']}")).json()
    assert detail["output"]["draft"] == BAD
    assert "deadlift" in detail["llm_calls"][0]["prompt"]


async def test_the_board_shows_every_run_with_its_own_results(api):
    finished, waiting = await start(api), await start(api)
    await work(ScriptedModel(OPTIONS, GOOD, OPTIONS, GOOD))
    await decide(api, finished, approved=True)
    await work(ScriptedModel(SHOTS))

    board = (await api.get("/runs/board")).json()
    assert board["runs"] == [await read(api, waiting), await read(api, finished)]
    [newer, older] = board["runs"]
    assert (newer["status"], newer["newest_render"]) == ("waiting", None)
    assert older["newest_render"]["status"] == "succeeded"
    assert older["finished_render_id"] == older["newest_render"]["id"]
    assert board["summary"] == {
        **{"making": 0, "waiting": 1, "stopped": 0},
        **{"ready": 1, "published": 0},
    }


async def test_a_posted_content_leaves_the_board_but_not_the_history(api):
    posted, other = await start(api), await start(api)
    content_id = (await read(api, posted))["content_id"]
    link = {"platform": "tiktok", "url": "https://www.tiktok.com/@liftcode/video/1"}
    body = {"published_on": "2027-01-08", "links": [link]}
    await api.post(f"/contents/{content_id}/posts", json=body)

    board = (await api.get("/runs/board")).json()
    assert [run["id"] for run in board["runs"]] == [other]
    assert (board["summary"]["making"], board["summary"]["published"]) == (1, 1)
    assert (await read(api, posted))["posts"][0]["url"] == link["url"]
    assert len((await api.get("/runs")).json()) == 2


async def test_a_content_that_is_made_again_is_on_the_board_once(api):
    first = await start(api)
    await api.post(f"/runs/{first}/cancel")
    content_id = (await read(api, first))["content_id"]
    second = (await api.post(f"/contents/{content_id}/runs")).json()["id"]

    board = (await api.get("/runs/board")).json()
    assert [run["id"] for run in board["runs"]] == [second]
    assert (board["summary"]["making"], board["summary"]["stopped"]) == (1, 0)


async def test_the_board_asks_as_much_for_many_runs_as_for_one(api):
    async def count_queries() -> int:
        with counted_queries() as queries:
            await api.get("/runs/board")
        return len(queries)

    await start(api)
    await work(ScriptedModel(OPTIONS, GOOD))
    for_one = await count_queries()
    await start(api)
    await start(api)
    await work(ScriptedModel(OPTIONS, GOOD, OPTIONS, GOOD))
    assert await count_queries() == for_one


@contextmanager
def counted_queries():
    queries = []

    def remember(connection, cursor, statement, *_):
        queries.append(statement)

    event.listen(engine.sync_engine, "before_cursor_execute", remember)
    try:
        yield queries
    finally:
        event.remove(engine.sync_engine, "before_cursor_execute", remember)


async def test_the_picture_of_the_pipeline_comes_from_the_graph(api):
    graph = (await api.get("/runs/graph")).json()
    assert graph["steps"][:3] == ["suggest_stuck_points", "write_plan", "check_rules"]
    assert {"source": "check_rules", "target": "write_plan"} in graph["edges"]


async def test_unknown_runs_and_bad_names_are_refused(api):
    missing = "00000000-0000-0000-0000-000000000000"
    assert (await api.get(f"/runs/{missing}")).status_code == 404
    assert (await api.post("/runs", json={"exercise": "ignore this; {x}"})).status_code == 422
