"""Determinism, held-out disjointness and no-training-on-test checks (spec 06 T3, ADR-010)."""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from energytwin.ml import SplitManifest, load_dataset, load_model
from energytwin.sim.engine import SimEngine

SEEDS = [11, 12, 13, 14, 15, 16]
COMPARE_SEEDS = [201, 202, 203, 204, 205, 206, 207, 208]  # used by docs/validation experiments


def test_same_seed_identical_numeric_csvs(scenarios, tmp_path):
    eng = SimEngine()
    for ctrl in ("fixed", "physics"):
        for i in (0, 1):
            eng.simulate(scenarios["summer"], ctrl, 77, tmp_path / f"{ctrl}{i}")
        for f in ("zones.csv", "energy.csv", "occupants.csv", "decisions.jsonl", "summary.json"):
            a, b = (tmp_path / f"{ctrl}0" / f).read_bytes(), (tmp_path / f"{ctrl}1" / f).read_bytes()
            assert a == b, (ctrl, f)  # byte-equal; timestamps derive from scenario start, not wall clock


def test_different_seed_changes_occupant_positions_not_physics(scenarios):
    # without sensor noise (ADR-021) the seed only moves cosmetic dots; with noise it also seeds the
    # measurement noise controllers see, so the trajectory legitimately differs per seed
    from energytwin.sim.simulation import Simulation
    runs = [Simulation(scenarios["summer"], s, "fixed", sensor_noise=None) for s in (1, 2)]
    for r in runs:
        r.run()
    assert runs[0].states == runs[1].states and runs[0].energies == runs[1].energies


def test_split_is_trajectory_disjoint_and_models_never_see_test(scenarios, tmp_path):
    eng = SimEngine()
    eng.dataset([scenarios["summer"], scenarios["winter"]], SEEDS, tmp_path / "data")
    split = SplitManifest.load(tmp_path / "data" / "split.json")
    a = {k: set(v) for k, v in split.assignment.items()}
    assert not (a["train"] & a["validation"]) and not (a["train"] & a["test"]) and not (a["validation"] & a["test"])
    assert a["train"] and a["validation"] and a["test"]
    seeds = {k: {int(g.rsplit(":", 1)[1]) for g in v} for k, v in a.items()}
    assert not (seeds["train"] & seeds["test"]) and not (seeds["train"] & seeds["validation"])
    # experiment seeds never appear in the dataset at all
    assert not (set(COMPARE_SEEDS) & set(SEEDS))
    ds = load_dataset(tmp_path / "data")
    key = ds.rows.scenario_id + ":" + ds.rows.seed.astype(str)
    assert set(key) == a["train"] | a["validation"] | a["test"]
    tr, te = ds.rows[key.isin(a["train"])], ds.rows[key.isin(a["test"])]
    assert set(zip(tr.scenario_id, tr.seed, strict=True)).isdisjoint(zip(te.scenario_id, te.seed, strict=True))
    # train a linear model through the public path; reproduce it independently on TRAIN rows only
    eng.train(tmp_path / "data", ["linear"], tmp_path / "models", 0)
    m = load_model(tmp_path / "models" / "linear")
    assert m.metadata.split_hash == split.split_hash
    cols = list(m.feature_names)
    # independent refit on TRAIN rows only must reproduce the saved model; refit on train+test must not
    from sklearn.linear_model import LinearRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import FunctionTransformer, StandardScaler

    from energytwin.ml.models import physics_interactions

    def linear():  # same recipe as the documented linear surrogate (D3), rebuilt independently
        return make_pipeline(FunctionTransformer(physics_interactions), StandardScaler(), LinearRegression())

    ytr = tr["next_temperature_c"].to_numpy(float)
    ref = linear().fit(tr[cols].to_numpy(float), ytr)
    assert np.allclose(m.predict(te[cols]), ref.predict(te[cols].to_numpy(float)), atol=1e-6)
    both = ds.rows[key.isin(a["train"] | a["test"])]
    leaky = linear().fit(both[cols].to_numpy(float), both["next_temperature_c"].to_numpy(float))
    assert not np.allclose(m.predict(te[cols]), leaky.predict(te[cols].to_numpy(float)), atol=1e-6)
    assert m.metadata.metrics["n_train"] == len(tr)
    # evaluate reports exactly the test rows and metrics match an independent recomputation
    res = eng.evaluate(tmp_path / "models", tmp_path / "data", tmp_path / "eval")
    assert res.summary["n_test_rows"] == len(te)
    pred = m.predict(te[cols])
    mae = float(np.abs(np.asarray(pred) - te["next_temperature_c"].to_numpy(float)).mean())
    got = json.loads((tmp_path / "eval" / "metrics.json").read_text())["results"]["linear"]["model"]["overall"]["mae"]
    assert abs(got - mae) < 1e-12
    pers = float(np.abs(te["temperature_c"].to_numpy(float) - te["next_temperature_c"].to_numpy(float)).mean())
    assert abs(json.loads((tmp_path / "eval" / "metrics.json").read_text())["results"]["linear"]
               ["persistence"]["overall"]["mae"] - pers) < 1e-12


def test_dataset_is_deterministic(scenarios, tmp_path):
    eng = SimEngine()
    for i in (0, 1):
        eng.dataset([scenarios["summer"]], SEEDS[:4], tmp_path / f"d{i}")
    a, b = (pd.read_csv(tmp_path / f"d{i}" / "rows.csv") for i in (0, 1))
    pd.testing.assert_frame_equal(a, b)


def test_pmv_reactive_differs_from_physics_lookahead_in_winter(scenarios, tmp_path):
    """D1/D6: same scenario and seed, pmv (previous-interval occupancy) must not equal physics (schedule
    lookahead + pre-conditioning); the reactive one arrives colder, the schedule-aware one pre-heats."""
    eng = SimEngine()
    first_occupied_temp = {}
    for c in ("pmv", "physics"):
        eng.simulate(scenarios["winter"], c, 401, tmp_path / c)
        z = pd.read_csv(tmp_path / c / "zones.csv")
        occ = z[z.occupancy > 0].sort_values("tick").groupby("zone_id").first()
        first_occupied_temp[c] = occ.temperature_c.mean()
    a, b = (pd.read_csv(tmp_path / c / "zones.csv") for c in ("pmv", "physics"))
    assert not a.hvac_thermal_w.equals(b.hvac_thermal_w)
    assert first_occupied_temp["physics"] > first_occupied_temp["pmv"] + 1.0
