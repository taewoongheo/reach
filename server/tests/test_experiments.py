"""Trying one step alone, with an input that a person gives."""

import pytest
from pydantic import SecretStr

from app.config import settings
from app.making.production.pictures.shots import write_shots
from app.making.production.voice import narration
from app.making.ten_days.schema import Slot
from app.making.ten_days.template import build_plan
from tests.fakes import ScriptedModel, client
from tests.pipeline_runs import BAD, GOOD, OPTIONS, start, work
from tests.production_samples import EPISODE
from tests.ten_days_samples import DEADLIFT

PLAN = build_plan("deadlift", DEADLIFT)
VOICE = narration.estimate(narration.write_script(PLAN))
WRITE = {"exercise": "deadlift", "stuck_points": OPTIONS["options"], "chosen": 1}


async def experiment(api, step: str, given: dict, *answers, source: str | None = None) -> dict:
    """Try a step, and return the experiment after the worker is done with it."""
    body = {"step": step, "input": given, "run_id": source}
    response = await api.post("/experiments", json=body)
    assert response.status_code == 201, response.text
    model = ScriptedModel(*answers)
    await work(model)
    assert model.answers == []
    found = (await api.get("/experiments", params={"step": step})).json()
    return next(one for one in found if one["id"] == response.json()["id"])


async def test_only_the_given_step_runs(api):
    tried = await experiment(api, "write_plan", WRITE, GOOD)
    assert (tried["status"], tried["exercise"]) == ("succeeded", "deadlift")
    assert [step["name"] for step in tried["steps"]] == ["write_plan"]
    assert tried["steps"][0]["model_use"]["calls"] == 1
    assert tried["plan"]["exercise"] == "deadlift"
    assert tried["input"]["chosen"] == 1


async def test_experiments_stay_apart_from_the_contents(api):
    tried = await experiment(api, "check_rules", {"plan": PLAN.model_dump()})
    assert tried["violations"] == []
    board = (await api.get("/runs/board")).json()
    assert (board["runs"], sum(board["summary"].values())) == ([], 0)
    assert (await api.get("/runs")).json() == []
    assert (await api.get("/experiments", params={"step": "write_plan"})).json() == []


@pytest.mark.parametrize(
    ("step", "given", "problem"),
    [
        ("write_plan", {"exercise": "deadlift"}, "stuck_points: "),
        ("write_plan", {**WRITE, "chosen": 3}, "chosen"),
        ("write_plan", {**WRITE, "feedbak": "shorter"}, "feedbak: "),
        ("check_rules", {"plan": {"exercise": "deadlift"}}, "plan.scenes: "),
        ("approve_plan", {"chosen": 0}, "혼자"),
    ],
)
async def test_a_wrong_input_is_explained_and_nothing_runs(api, step, given, problem):
    response = await api.post("/experiments", json={"step": step, "input": given})
    assert response.status_code == 422
    assert problem in response.json()["detail"]
    await work(ScriptedModel())


async def test_the_input_can_come_from_a_content(api):
    async def input_of(step: str) -> dict:
        query = {"step": step, "run_id": run_id}
        return (await api.get("/experiments/input", params=query)).json()

    run_id = await start(api)
    await work(ScriptedModel(OPTIONS, BAD, GOOD))
    # What the second attempt was given, and not what came out of it.
    given = await input_of("write_plan")
    assert (given["draft"], given["writes"]) == (BAD, 1)
    assert given["violations"]
    assert list(given)[:3] == ["exercise", "stuck_points", "chosen"]
    # The pipeline has not come this far, so there is only a part of it.
    assert set(await input_of("write_shots")) == {"plan"}

    tried = await experiment(api, "write_plan", given, GOOD)
    assert tried["status"] == "succeeded"


async def test_each_result_can_be_given_to_the_next_step(api):
    async def go_on(step: str, *answers) -> dict:
        query = {"step": step, "run_id": last["id"]}
        given = (await api.get("/experiments/input", params=query)).json()
        return await experiment(api, step, given, *answers, source=last["id"])

    last = await experiment(api, "make_voice", {"plan": PLAN.model_dump()})
    last = await go_on("write_shots", EPISODE.model_dump())
    last = await go_on("make_assets")
    assert "plan" not in last["input"]
    # The pictures were made without the plan, and still it is not lost.
    last = await go_on("assemble_video")
    assert last["video_id"]


async def test_what_was_left_out_does_not_come_back(api):
    run_id = await start(api)
    await work(ScriptedModel(OPTIONS, BAD, GOOD))
    tried = await experiment(api, "write_plan", WRITE, GOOD, source=run_id)
    assert (tried["input"]["draft"], tried["input"]["writes"]) == (None, 0)


async def test_an_edit_can_be_put_together_alone(api):
    given = {"plan": PLAN.model_dump(), "narration": VOICE.model_dump(), "shots": {}}
    missing = {"hook": "00000000-0000-0000-0000-000000000000"}
    tried = await experiment(api, "assemble_video", {**given, "assets": missing})
    assert (tried["status"], tried["video_id"]) == ("failed", None)
    assert missing["hook"] in tried["error"]

    tried = await experiment(api, "assemble_video", {**given, "assets": {}})
    assert (await api.get(f"/videos/{tried['video_id']}")).status_code == 200
    assert (await api.post(f"/runs/{tried['id']}/retry")).status_code == 409


async def test_one_scene_can_be_made_alone(api, service, monkeypatch):
    monkeypatch.setattr(settings, "muse_api_key", SecretStr("test"))
    shots = await write_shots(client(ScriptedModel(EPISODE.model_dump())), PLAN, VOICE)
    voice = VOICE.model_dump(mode="json")

    def only(*slots: Slot) -> dict:
        return {"narration": voice, "shots": {slot: shots[slot].model_dump() for slot in slots}}

    tried = await experiment(api, "make_assets", only("day1_cue"))
    assert [scene["slot"] for scene in tried["scenes"]] == ["day1_cue"]
    assert (len(service.images), len(service.videos)) == (1, 0)

    lit = await api.post("/experiments", json={"step": "make_assets", "input": only("day6_muscle")})
    assert "day10_payoff" in lit.json()["detail"]
    await experiment(api, "make_assets", only("day6_muscle", "day10_payoff"))
    assert len(service.images) == 3
