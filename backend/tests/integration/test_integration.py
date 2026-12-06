"""T2/T3/API/CLI integration tests with the real SimEngine (no mocks)."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from energytwin.api import create_app
from energytwin.cli import app as cli_app
from energytwin.contracts import (
    CONTROLLER_IDS,
    Fault,
    InvalidInputError,
    MissingArtifactError,
    Scenario,
    ZoneAction,
    load_scenario,
)
from energytwin.ml import SplitManifest, load_dataset, split_frame
from energytwin.physics import advance, initial_state
from energytwin.sim.engine import SimEngine
from energytwin.sim.simulation import Simulation

FIX = Path(__file__).resolve().parents[3] / "fixtures"
SUMMER, WINTER = load_scenario(FIX / "summer.json"), load_scenario(FIX / "winter.json")
ENG = SimEngine()


def mod(sc: Scenario, **upd) -> Scenario:
    return Scenario.model_validate(sc.model_copy(update=upd).model_dump())


@pytest.fixture(scope="module")
def trained(tmp_path_factory):
    root = tmp_path_factory.mktemp("ml")
    ENG.dataset([SUMMER, WINTER], [1, 2, 3], root / "data")
    ENG.train(root / "data", ["linear", "rf", "mlp"], root / "models", seed=0)
    return root


# ---------------- T2 ----------------
@pytest.mark.parametrize("sc", [SUMMER, WINTER], ids=lambda s: s.id)
def test_24h_rows_and_check(sc, tmp_path):
    res = ENG.simulate(sc, "fixed", 42, tmp_path)
    z = pd.read_csv(tmp_path / "zones.csv")
    assert len(z) == 96 * 3 and (z.groupby("zone_id").size() == 96).all()
    assert z.tick.min() == 1 and z.tick.max() == 96  # tick 0 is the separate initial snapshot
    assert res.summary["runtime_s"] < 5
    assert ENG.check(tmp_path).summary == {"ok": True, "violations": []}
    sim = Simulation(sc, 42, "fixed")
    first = sim.history()[0]
    assert first.tick == 0 and first.energy.load_kwh == 0 and first.decision.reason == "initial state"
    assert first.decision.controller == "fixed"


def test_deterministic_replay(tmp_path):
    ENG.simulate(SUMMER, "fixed", 7, tmp_path / "a")
    ENG.simulate(SUMMER, "fixed", 7, tmp_path / "b")
    runs = [Simulation(SUMMER, 7, "physics", run_id="x") for _ in range(2)]  # predictive replay
    for r in runs:
        r.run(40)
    assert [s.model_dump() for s in runs[0].history()] == [s.model_dump() for s in runs[1].history()]
    for f in ("zones.csv", "occupants.csv", "energy.csv", "summary.json", "decisions.jsonl"):
        assert (tmp_path / "a" / f).read_bytes() == (tmp_path / "b" / f).read_bytes(), f


def test_all_six_controllers_same_scenario(trained):
    out = {}
    for c in CONTROLLER_IDS:
        sim = Simulation(SUMMER, 3, c, trained / "models")
        sim.run(40)
        out[c] = sim
        assert sim.tick == 40 and len(sim.history()) == 41
        assert sim.history()[-1].decision.controller == c
    # information fairness (ADR-012): same forecast label for every controller
    srcs = {c: s.decisions[-1].diagnostics.get("forecast_mode") for c, s in out.items()}
    assert set(srcs.values()) == {"persistence"}
    assert out["physics"].decisions[-1].diagnostics["forecast_source"].startswith("persistence")
    # same scenario/weather for all: identical initial snapshots
    assert len({json.dumps(s.history()[0].zones["office"].model_dump()) for s in out.values()}) == 1


def test_missing_model_is_explicit_not_silent(tmp_path):
    with pytest.raises(MissingArtifactError):
        Simulation(SUMMER, 1, "rf", tmp_path)
    with pytest.raises(MissingArtifactError):
        Simulation(SUMMER, 1, "linear", None)
    # only an explicit flag substitutes the physics predictor, and it is recorded
    s = Simulation(SUMMER, 1, "rf", tmp_path, fallback_to_physics=True)
    assert "fallback" in s.model_info


def test_forecast_is_persistence_not_truth():
    sim = Simulation(SUMMER, 1, "fixed")
    assert sim._forecast(10).weather == SUMMER.weather[9] and sim._forecast(0).weather == SUMMER.weather[0]
    assert sim._forecast(10).occupancy == {z: n for z, n in
                                           __import__("energytwin.occupants", fromlist=["x"])
                                           .occupancy_counts(SUMMER, 10).items()}
    assert Simulation(SUMMER, 1, "fixed", forecast_mode="perfect")._forecast(10).weather \
        == SUMMER.weather[10]


def _single_zone(ua=100.0, t=20.0, cap=1e6, hvac=0.0) -> Scenario:
    z = SUMMER.zones[0].model_copy(update={
        "ua_ext_w_k": ua, "capacitance_j_k": cap, "window_area_m2": 0.0, "initial_temperature_c": t,
        "heating_capacity_w": 5000.0, "cooling_capacity_w": 5000.0})
    w = tuple(x.model_copy(update={"temperature_c": 10.0, "facade_irradiance_w_m2": 0.0,
                                   "pv_irradiance_w_m2": 0.0}) for x in SUMMER.weather)
    return mod(SUMMER, zones=(z,), edges=(), occupants=(), weather=w)


def _steady(sc, power, n=300, airflow=0.0):
    st = initial_state(sc)
    for _ in range(n):
        st = advance(sc, st, {"office": ZoneAction(power, airflow)}, sc.weather[0], {"office": 0},
                     900).state
    return st.zones["office"].temperature_c


def test_isolated_equilibrium_no_hvac():
    sc = _single_zone(t=10.0)  # indoor == outdoor, nothing driving it
    sim = Simulation(sc, 1, "fixed")
    sim.run()
    assert all(abs(s.zones["office"].temperature_c - 10.0) < 1e-9 for s in sim.history())
    assert all(s.zones["office"].hvac_thermal_w == 0 for s in sim.history())


def test_insulation_reduces_steady_heat_loss():
    t_lo, t_hi = _steady(_single_zone(ua=100.0), 1000.0), _steady(_single_zone(ua=50.0), 1000.0)
    assert t_lo == pytest.approx(10.0 + 1000.0 / 100.0, abs=0.05)  # analytic T = Tout + Q/UA
    assert t_hi == pytest.approx(10.0 + 1000.0 / 50.0, abs=0.05)
    # steady heat loss at the same indoor 20 C is UA*(20-10): halved UA halves the loss
    assert 50.0 * 10.0 < 100.0 * 10.0


def test_ventilation_reduces_co2_with_fixed_occupancy():
    sc = _single_zone()
    ends = {}
    for q in (0.0, 0.1):
        st = initial_state(sc)
        for t in range(40):
            st = advance(sc, st, {"office": ZoneAction(0.0, q)}, sc.weather[t], {"office": 4},
                         900).state
        ends[q] = st.zones["office"].co2_ppm
    assert ends[0.1] < ends[0.0] and ends[0.0] > 420.0


def test_cop_energy_accounting():
    sc = _single_zone()
    def kwh(p, q):
        return advance(sc, initial_state(sc), {"office": ZoneAction(p, q)}, sc.weather[0],
                       {"office": 0}, 900).energy.hvac_kwh

    assert kwh(3000.0, 0.1) == pytest.approx((3000 / 3.0 + 500 * 0.1) * 900 / 3.6e6, rel=1e-12)
    assert kwh(-3200.0, 0.0) == pytest.approx(1000.0 * 900 / 3.6e6, rel=1e-12)


def test_malformed_fault_fails():
    bad = Fault(kind="offset", sensor_id="nowhere.temperature_c", start_tick=1, duration_ticks=2,
                value=1.0)
    with pytest.raises(InvalidInputError):
        Simulation(SUMMER, 1, "fixed").inject_fault(bad)
    with pytest.raises(ValueError):
        mod(SUMMER, faults=(bad,))
    r = CliRunner().invoke(cli_app, ["validate", "--scenario", str(FIX / "nonexistent.json")])
    assert r.exit_code == 3


def test_empty_occupants_comfort_fraction_none():
    s = Simulation(mod(SUMMER, occupants=()), 1, "fixed")
    s.run(20)
    m = s.summary()
    assert m.comfort_fraction is None and m.occupied_person_hours == 0


def test_impossible_comfort_is_reported():
    hot = tuple(w.model_copy(update={"temperature_c": w.temperature_c + 12}) for w in SUMMER.weather)
    zs = tuple(z.model_copy(update={"cooling_capacity_w": 0.0}) for z in SUMMER.zones)
    s = Simulation(mod(SUMMER, weather=hot, zones=zs), 1, "physics")
    s.run(56)
    assert any(not sn.decision.feasible for sn in s.history()[1:])
    m = s.summary()
    assert m.occupied_person_hours > 0 and m.comfort_fraction < 1.0


def test_stepping_past_end_raises():
    sc = mod(SUMMER, occupants=(), steps=4, weather=SUMMER.weather[:4])
    s = Simulation(sc, 1, "fixed")
    s.run()
    with pytest.raises(InvalidInputError):
        s.step()


def test_live_fault_only_affects_future(tmp_path):
    s = Simulation(SUMMER, 1, "fixed", sensor_noise=None)  # exact offset check
    s.run(10)
    before = s.history()[-1].model_dump()
    s.inject_fault(Fault(kind="offset", sensor_id="office.temperature_c", start_tick=10,
                         duration_ticks=5, value=4.0))
    assert s.history()[-1].model_dump() == before
    snap = s.step()
    z = snap.zones["office"]
    assert z.observed_temperature_c == pytest.approx(z.temperature_c + 4.0)
    s.reset()
    assert s.tick == 0 and not s.injected


def test_check_fails_on_tampered_energy(tmp_path):
    ENG.simulate(SUMMER, "fixed", 1, tmp_path)
    e = pd.read_csv(tmp_path / "energy.csv")
    e.loc[10, "import_kwh"] += 0.5
    e.to_csv(tmp_path / "energy.csv", index=False)
    res = ENG.check(tmp_path)
    assert res.summary["ok"] is False and any("ledger" in v for v in res.summary["violations"])
    r = CliRunner().invoke(cli_app, ["check", "--run", str(tmp_path), "--json"])
    assert r.exit_code == 4 and json.loads(r.stdout)["ok"] is False
    with pytest.raises(MissingArtifactError):
        ENG.check(tmp_path / "nope")


def test_manifest_metadata(tmp_path):
    ENG.simulate(SUMMER, "fixed", 5, tmp_path)
    m = json.loads((tmp_path / "manifest.json").read_text())
    for k in ("version", "seed", "controller", "git_sha", "config_hash", "units", "dependencies",
              "forecast_mode", "data_hash", "model_hash"):
        assert k in m
    assert m["seed"] == 5 and m["forecast_mode"] == "persistence"


# ---------------- T3 ----------------
def test_split_overlap_absent_and_evaluate_does_not_train(trained, tmp_path, monkeypatch):
    ds, split = load_dataset(trained / "data"), SplitManifest.load(trained / "data" / "split.json")
    parts = {n: set(split.assignment[n]) for n in ("train", "validation", "test")}
    assert not (parts["train"] & parts["validation"] or parts["train"] & parts["test"]
                or parts["validation"] & parts["test"])
    assert ds.manifest["synthetic"] is True and "season" in ds.rows
    frames = {n: split_frame(ds.rows, split, n) for n in parts}
    assert sum(len(f) for f in frames.values()) == len(ds.rows)
    assert len({a: set(f.scenario_id) for a, f in frames.items()}["train"] &
               set(frames["test"].scenario_id)) == 0

    before = {p: hashlib.sha256(p.read_bytes()).hexdigest()
              for p in (trained / "models").glob("*/model.joblib")}
    import energytwin.ml as ml
    monkeypatch.setattr(ml, "fit", lambda *a, **k: pytest.fail("evaluate must never train"))
    monkeypatch.setattr(ml, "fit_pv", lambda *a, **k: pytest.fail("evaluate must never train"))
    res = ENG.evaluate(trained / "models", trained / "data", tmp_path)
    assert {"linear", "rf", "mlp"} <= set(res.summary["models"])
    assert before == {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in before}
    assert "physics" in res.summary["models"]["linear"] and "persistence" in res.summary["models"]["linear"]


def test_compare_and_faults_engine(trained, tmp_path):
    short = mod(SUMMER, occupants=(), steps=8, weather=SUMMER.weather[:8])
    r = ENG.compare(short, ["fixed", "physics", "linear"], [1, 2], tmp_path / "c", trained / "models")
    df = pd.read_csv(tmp_path / "c" / "compare.csv")
    assert len(df) == 6 and "d_total_load_kwh_vs_fixed" in df and "runtime_s" in df
    assert (df[df.controller == "fixed"].d_total_load_kwh_vs_fixed == 0).all()
    assert r.summary["fallback_ticks"] == {"fixed": 0, "physics": 0, "linear": 0}
    f = ENG.faults(load_scenario(FIX / "summer_fault.json"), 1, tmp_path / "f")
    assert all(d["same_trace_as_no_detection"] for d in f.summary["detectors"].values())
    assert f.summary["detectors"]["residual_threshold"]["event_recall"] == 1.0
    f2 = ENG.faults(load_scenario(FIX / "summer_fault.json"), 1, tmp_path / "f2", [2, 3])
    assert f2.summary["eval_seeds"] == [2, 3]
    assert all(d["same_trace_as_no_detection"] for d in f2.summary["detectors"].values())


# ---------------- API / CLI ----------------
def test_api_real_engine(tmp_path):
    c = TestClient(create_app(ENG, tmp_path))
    body = {"scenario": json.loads((FIX / "summer.json").read_text()), "seed": 1,
            "controller": "fixed"}
    r = c.post("/v1/runs", json=body)
    assert r.status_code == 201 and r.json()["tick"] == 0
    rid = r.json()["run_id"]
    s = c.post(f"/v1/runs/{rid}/step", json={"expected_tick": 0, "steps": 3})
    assert s.status_code == 200 and s.json()["tick"] == 3
    assert c.post(f"/v1/runs/{rid}/step", json={"expected_tick": 0, "steps": 1}).status_code == 409
    fault = {"kind": "offset", "sensor_id": "office.temperature_c", "start_tick": 5,
             "duration_ticks": 3, "value": 2.0}
    assert c.post(f"/v1/runs/{rid}/faults", json={"expected_tick": 3, "fault": fault}).status_code == 200
    bad = {**fault, "sensor_id": "x.y"}
    assert c.post(f"/v1/runs/{rid}/faults", json={"expected_tick": 3, "fault": bad}).status_code == 400
    assert c.get(f"/v1/runs/{rid}/summary").status_code == 200
    assert len(c.get(f"/v1/runs/{rid}/history").json()["snapshots"]) == 4
    assert c.post(f"/v1/runs/{rid}/reset", json={"expected_tick": 3}).json()["tick"] == 0
    assert c.post("/v1/runs", json={**body, "controller": "rf"}).status_code == 404  # no model dir
    assert c.get("/v1/models").json() == []


def test_cli_smoke(tmp_path):
    r = CliRunner()
    for args in (["validate", "--scenario", str(FIX / "summer.json"), "--json"],
                 ["simulate", "--scenario", str(FIX / "winter.json"), "--controller", "fixed",
                  "--seed", "1", "--out", str(tmp_path / "r"), "--json"],
                 ["check", "--run", str(tmp_path / "r"), "--json"]):
        out = r.invoke(cli_app, args)
        assert out.exit_code == 0, out.stdout
        assert json.loads(out.stdout)["ok"] is True


# ---------------- D3 / D8: surrogate physics response, dataset RH coverage ----------------
def test_dataset_outdoor_rh_spans_range_and_is_deterministic(trained, tmp_path):
    rows = load_dataset(trained / "data").rows
    assert rows["outdoor_rh_pct"].max() - rows["outdoor_rh_pct"].min() >= 40.0
    assert rows["outdoor_rh_pct"].between(5, 100).all()
    ENG.dataset([SUMMER, WINTER], [1, 2, 3], tmp_path / "again")
    assert load_dataset(tmp_path / "again").manifest["data_hash"] == load_dataset(
        trained / "data").manifest["data_hash"]


def test_linear_surrogate_responds_to_airflow_and_hvac(trained):
    import numpy as np
    from sklearn.linear_model import LinearRegression

    from energytwin.contracts import FEATURE_COLUMNS, TARGET
    from energytwin.ml import fit, load_model, save_model

    ds, sp = load_dataset(trained / "data"), SplitManifest.load(trained / "data" / "split.json")
    lin, _ = fit(ds, sp, "linear", 0)
    test = split_frame(ds.rows, sp, "test")
    base = test[list(FEATURE_COLUMNS)].head(200).copy()
    base["airflow_m3_s"] = 0.0

    def dT(col, val, outdoor_offset):
        r = base.copy()
        r["outdoor_temperature_c"] = r["temperature_c"] + outdoor_offset
        r[col] = val
        return float((lin.predict(r) - r["temperature_c"].to_numpy()).mean())

    hot = dT("airflow_m3_s", 0.2, 10) - dT("airflow_m3_s", 0.0, 10)
    cold = dT("airflow_m3_s", 0.2, -10) - dT("airflow_m3_s", 0.0, -10)
    assert hot > 0.01 and cold < -0.01
    assert dT("hvac_thermal_w", 3000.0, 0) - dT("hvac_thermal_w", 0.0, 0) > 0.1

    # beats an unscaled plain LinearRegression on the same train data
    tr = split_frame(ds.rows, sp, "train")
    plain = LinearRegression().fit(tr[list(FEATURE_COLUMNS)].to_numpy(), tr[TARGET].to_numpy())
    mae = lambda p: float(np.abs(p - tr[TARGET].to_numpy()).mean())  # noqa: E731
    assert mae(lin.predict(tr[list(FEATURE_COLUMNS)])) < mae(plain.predict(tr[list(FEATURE_COLUMNS)].to_numpy()))

    save_model(trained / "rt", lin)
    assert np.array_equal(load_model(trained / "rt").predict(base), lin.predict(base))


def test_twin_expects_healthy_pv_so_derate_shows_as_residual():
    """D11: expected PV comes from the healthy-array model, not the run's derated output."""
    from energytwin.contracts import load_scenario
    from energytwin.sim.engine import _expected_from_reference

    sc = load_scenario(FIX / "summer_fault.json")
    derate = next(f for f in sc.faults if f.kind == "pv_derate")
    sim = Simulation(sc, 3, "fixed", sensor_noise=None)
    sim.run()
    exp = _expected_from_reference(sim)
    t = derate.start_tick + 1  # PV reading at tick t is the interval t-1
    assert sim.pv_ac[t - 1] > 0
    assert exp[t]["pv.power_w"] == pytest.approx(sim.pv_ac[t - 1] / (1 - derate.value), rel=1e-9)


def test_dataset_covers_full_base_occupancy(tmp_path):
    """D12: training occupancy reaches the base schedule's peak (8 in the lounge at lunch), so
    learned controllers are in domain on the bundled fixtures."""
    from energytwin.occupants import occupancy_counts
    from energytwin.sim.dataset import generate_dataset

    generate_dataset([SUMMER], [1, 2, 3], tmp_path)
    rows = pd.read_csv(tmp_path / "rows.csv")
    peak = max(max(occupancy_counts(SUMMER, t).values()) for t in range(SUMMER.steps))
    assert rows.occupancy.max() == peak == 8
