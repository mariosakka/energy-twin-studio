import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from energytwin.api import create_app

from .fake_engine import FakeEngine

FIX = Path(__file__).resolve().parents[3] / "fixtures"
SCENARIO = json.loads((FIX / "summer.json").read_text(encoding="utf-8"))
FAULT = {"kind": "offset", "sensor_id": "office.temperature_c", "start_tick": 1,
         "duration_ticks": 2, "value": 1.0}


@pytest.fixture
def env(tmp_path):
    eng = FakeEngine()
    (tmp_path / "models" / "m1").mkdir(parents=True)
    return eng, TestClient(create_app(eng, tmp_path, max_runs=2)), tmp_path


def mk(c, **kw):
    return c.post("/v1/runs", json={"scenario": SCENARIO, "seed": 1, "controller": "fixed", **kw})


def assert_err(r, status):
    assert r.status_code == status
    assert set(r.json()) == {"code", "message", "details"}


def test_happy_path(env):
    eng, c, _ = env
    r = mk(c)
    assert r.status_code == 201 and r.json()["tick"] == 0
    rid = r.json()["run_id"]
    assert c.get(f"/v1/runs/{rid}").json()["tick"] == 0
    r = c.post(f"/v1/runs/{rid}/step", json={"expected_tick": 0, "steps": 3})
    assert r.status_code == 200 and r.json()["tick"] == 3
    assert [s["tick"] for s in c.get(f"/v1/runs/{rid}/history").json()["snapshots"]] == [0, 1, 2, 3]
    assert "total_load_kwh" in c.get(f"/v1/runs/{rid}/summary").json()
    assert c.post(f"/v1/runs/{rid}/faults", json={"expected_tick": 3, "fault": FAULT}).status_code == 200
    assert c.post(f"/v1/runs/{rid}/reset", json={"expected_tick": 3}).json()["tick"] == 0
    assert c.delete(f"/v1/runs/{rid}").status_code == 204
    assert_err(c.get(f"/v1/runs/{rid}"), 404)
    assert_err(c.delete(f"/v1/runs/{rid}"), 404)


def test_models_listing(env):
    eng, c, root = env
    assert c.get("/v1/models").json() == []
    assert eng.models_roots == [root / "models"]


def test_stale_and_no_mutation(env):
    _, c, _ = env
    rid = mk(c).json()["run_id"]
    c.post(f"/v1/runs/{rid}/step", json={"expected_tick": 0, "steps": 2})
    for path, body in [("step", {"expected_tick": 0, "steps": 1}),
                       ("reset", {"expected_tick": 0}),
                       ("faults", {"expected_tick": 0, "fault": FAULT})]:
        assert_err(c.post(f"/v1/runs/{rid}/{path}", json=body), 409)
    assert c.get(f"/v1/runs/{rid}").json()["tick"] == 2
    assert len(c.get(f"/v1/runs/{rid}/history").json()["snapshots"]) == 3


def test_422_bodies_and_bounds(env):
    _, c, _ = env
    rid = mk(c).json()["run_id"]
    for body in [{"expected_tick": 2}, {"expected_tick": 2, "steps": 0},
                 {"expected_tick": 2, "steps": 97}, {"expected_tick": -1, "steps": 1},
                 {"expected_tick": 2, "steps": 1, "extra": 1}]:
        assert_err(c.post(f"/v1/runs/{rid}/step", json=body), 422)
    assert c.post(f"/v1/runs/{rid}/step", json={"expected_tick": 0, "steps": 96}).status_code == 200
    assert_err(c.post("/v1/runs", json={"seed": 1}), 422)
    assert_err(c.post(f"/v1/runs/{rid}/faults",
                      json={"expected_tick": 96, "fault": {**FAULT, "kind": "bogus"}}), 422)
    assert c.get(f"/v1/runs/{rid}").json()["tick"] == 96


def test_400_semantic(env):
    _, c, _ = env
    assert_err(c.post("/v1/runs", json={"scenario": {"x": 1}, "seed": 1, "controller": "fixed"}), 400)
    bad = {**SCENARIO, "steps": 10**6}
    assert_err(c.post("/v1/runs", json={"scenario": bad, "seed": 1, "controller": "fixed"}), 400)
    rid = mk(c).json()["run_id"]
    r = c.post(f"/v1/runs/{rid}/faults",
               json={"expected_tick": 0, "fault": {**FAULT, "sensor_id": "nope.x"}})
    assert_err(r, 400)
    assert c.get(f"/v1/runs/{rid}").json()["tick"] == 0


def test_model_dir_id(env):
    eng, c, root = env
    assert mk(c, model_dir_id="m1").status_code == 201
    assert eng.model_dirs[-1] == root / "models" / "m1"
    for bad in ["../x", "..", "m1/../m1", "nope", "C:\\x", "/etc", "a" * 65]:
        assert_err(mk(c, model_dir_id=bad), 404)


def test_model_dir_id_resolves_metadata_id(env):
    eng, c, root = env
    d = root / "models" / "rf"
    d.mkdir()
    (d / "metadata.json").write_text('{"model_id": "rf-abc-s0"}', encoding="utf-8")
    assert mk(c, model_dir_id="rf-abc-s0").status_code == 201
    assert eng.model_dirs[-1] == root / "models"
    assert_err(mk(c, model_dir_id="rf-zzz-s0"), 404)


def test_registry_bound_evicts_oldest(env):
    _, c, _ = env
    ids = [mk(c).json()["run_id"] for _ in range(3)]
    assert c.get(f"/v1/runs/{ids[0]}").status_code == 404
    assert c.get(f"/v1/runs/{ids[1]}").status_code == 200
    assert c.get(f"/v1/runs/{ids[2]}").status_code == 200


def test_static_frontend_spa_fallback(tmp_path):
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<html>app</html>", encoding="utf-8")
    (dist / "assets" / "a.js").write_text("x=1", encoding="utf-8")
    c = TestClient(create_app(FakeEngine(), tmp_path, static_dir=dist))
    assert c.get("/").text == "<html>app</html>"
    assert c.get("/assets/a.js").text == "x=1"
    assert c.get("/some/spa/route").text == "<html>app</html>"
    assert c.get("/../secret").text == "<html>app</html>" or c.get("/../secret").status_code in (200, 404)
    assert c.get("/v1/models").json() == []
    assert c.get("/v1/nope").status_code == 404
    # no dist -> no static routes
    assert TestClient(create_app(FakeEngine(), tmp_path, static_dir=tmp_path / "none")).get("/").status_code == 404


def test_learned_controller_without_model_is_refused(env):
    _, c, _ = env
    for ctl in ("linear", "rf", "mlp"):
        r = mk(c, controller=ctl)
        assert_err(r, 404)
        assert "needs a models directory" in r.json()["message"]
    assert mk(c, controller="rf", model_dir_id="m1").status_code == 201
