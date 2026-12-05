import numpy as np
import pandas as pd
import pytest

from energytwin.contracts import (
    FEATURE_COLUMNS,
    TARGET,
    IncompatibleModelError,
    TemperaturePredictor,
)
from energytwin.contracts.errors import InvalidInputError
from energytwin.ml import (
    SplitManifest,
    action_sweep,
    evaluate,
    evaluate_pv,
    feature_importance,
    fit,
    fit_pv,
    load_dataset,
    load_model,
    make_split,
    metrics,
    save_model,
    split_frame,
    synthetic_stub_dataset,
    write_dataset,
)
from energytwin.ml.splits import group_keys


@pytest.fixture(scope="module")
def ds():
    return synthetic_stub_dataset(6, seed=1)


@pytest.fixture(scope="module")
def split(ds):
    return make_split(ds.rows, seed=3)


@pytest.fixture(scope="module")
def lin(ds, split):
    return fit(ds, split, "linear", 0)[0]


def test_target_is_next_tick_temperature(ds):
    r = ds.rows.set_index(["scenario_id", "seed", "zone_id", "tick"])
    nxt = r["temperature_c"].reindex(r.index.map(lambda k: (*k[:3], k[3] + 1))).to_numpy()
    ok = ~np.isnan(nxt)
    assert ok.sum() > 0
    # next row's current T equals this row's target (noise is inside the target by construction)
    assert np.allclose(r[TARGET].to_numpy()[ok], nxt[ok])


def test_split_no_group_overlap_and_deterministic(ds, split):
    sets = [set(split.assignment[s]) for s in ("train", "validation", "test")]
    assert not (sets[0] & sets[1] or sets[0] & sets[2] or sets[1] & sets[2])
    assert sets[0] | sets[1] | sets[2] == set(group_keys(ds.rows))
    assert make_split(ds.rows, seed=3).split_hash == split.split_hash
    assert make_split(ds.rows, seed=4).split_hash != split.split_hash


def test_explicit_assignment_and_errors(ds, tmp_path):
    s = make_split(ds.rows, assignment={"train": ["stub0", "stub1", "stub2"],
                                        "validation": ["stub3"], "test": ["stub4", "stub5"]})
    s.save(tmp_path / "split.json")
    assert SplitManifest.load(tmp_path / "split.json") == s
    with pytest.raises(InvalidInputError):
        make_split(ds.rows, assignment={"train": ["stub0"], "validation": ["stub0"], "test": ["stub1"]})
    with pytest.raises(InvalidInputError):
        make_split(ds.rows, assignment={"train": ["stub0"], "validation": ["stub1"], "test": ["stub2"]})


def test_dataset_roundtrip_and_validation(ds, tmp_path):
    m = write_dataset(tmp_path / "d", ds.rows, ds.pv, ds.manifest)
    back = load_dataset(tmp_path / "d")
    assert back.manifest["synthetic"] is True and back.manifest["data_hash"] == m["data_hash"]
    assert len(back.rows) == len(ds.rows)
    with pytest.raises(InvalidInputError):
        write_dataset(tmp_path / "e", ds.rows.drop(columns=["co2_ppm"]), None, ds.manifest)
    bad = ds.rows.copy()
    bad.loc[0, "rh_pct"] = np.nan
    with pytest.raises(InvalidInputError):
        write_dataset(tmp_path / "f", bad, None, ds.manifest)


@pytest.mark.parametrize("mt", ["linear", "rf", "mlp"])
def test_fit_deterministic_and_roundtrip(ds, split, tmp_path, mt):
    a, meta = fit(ds, split, mt, 7)
    b, _ = fit(ds, split, mt, 7)
    x = split_frame(ds.rows, split, "test")[list(FEATURE_COLUMNS)]
    assert np.array_equal(a.predict(x), b.predict(x))
    assert meta.split_hash == split.split_hash and meta.model_type == mt
    save_model(tmp_path / "m", a)
    c = load_model(tmp_path / "m", dt_s=900)
    assert np.array_equal(a.predict(x), c.predict(x))
    assert isinstance(c, TemperaturePredictor)
    with pytest.raises(IncompatibleModelError):
        load_model(tmp_path / "m", dt_s=300)


def test_schema_enforced(lin, ds):
    x = ds.rows[list(FEATURE_COLUMNS)].head(5)
    with pytest.raises(IncompatibleModelError):
        lin.predict(x.drop(columns=["co2_ppm"]))
    with pytest.raises(IncompatibleModelError):
        lin.predict(x[list(reversed(FEATURE_COLUMNS))])
    x2 = x.copy()
    x2.attrs["dt_s"] = 60
    with pytest.raises(IncompatibleModelError):
        lin.predict(x2)


def test_holdout_metrics_test_only_and_persistence(ds, split):
    model = fit(ds, split, "linear", 0)[0]
    test = split_frame(ds.rows, split, "test")
    res = evaluate(model, test)
    y = test[TARGET].to_numpy()
    p = model.predict(test[list(FEATURE_COLUMNS)])
    assert res["model"]["overall"]["n"] == len(test)
    assert np.isclose(res["model"]["overall"]["mae"], np.mean(np.abs(p - y)))
    assert np.isclose(res["model"]["overall"]["rmse"], np.sqrt(np.mean((p - y) ** 2)))
    assert np.isclose(res["model"]["overall"]["r2"], 1 - ((p - y) ** 2).sum() / ((y - y.mean()) ** 2).sum())
    pers = test["temperature_c"].to_numpy()
    assert np.isclose(res["persistence"]["overall"]["mae"], np.mean(np.abs(pers - y)))
    assert "season:winter" in res["model"] or "season:summer" in res["model"]
    assert any(k.startswith("zone:") for k in res["model"])
    # physics comparator slot: any TemperaturePredictor works
    res2 = evaluate(model, test, physics_predictor=model)
    assert res2["physics"]["overall"] == res2["model"]["overall"]


def test_r2_none_on_zero_variance():
    assert metrics([1.0, 1.0], [1.0, 2.0])["r2"] is None


def test_ood(lin, ds):
    x = ds.rows[list(FEATURE_COLUMNS)].head(3).copy()
    assert not lin.out_of_domain(x).any()
    x.loc[x.index[1], "hvac_thermal_w"] = 1e6
    assert lin.out_of_domain(x).tolist() == [False, True, False]


def test_action_sweep_heating_raises_dT(lin, split, ds):
    rows = split_frame(ds.rows, split, "test").head(20)
    dt = action_sweep(lin, rows, [-2000, 0, 2000])
    assert (np.diff(dt, axis=1) > 0).all()


def test_pv_clamp_and_importance(ds, split):
    m, meta = fit_pv(ds, split, "linear", 0)
    assert meta.model_type == "pv_linear"
    x = pd.DataFrame({"pv_irradiance_w_m2": [0.0, 500.0, 1.0], "outdoor_temperature_c": [-30.0, 20.0, 60.0],
                      "wind_m_s": [0.0, 2.0, 2.0]})
    p = m.predict(x)
    assert p[0] == 0.0 and (p >= 0).all()
    test = split_frame(ds.pv, split, "test")
    r = evaluate_pv(m, test)
    assert r["daylight"]["n"] < r["overall"]["n"]
    rf, _ = fit_pv(ds, split, "rf", 0)
    assert set(feature_importance(rf)) == set(x.columns)


def test_grid_uses_validation_only(ds, split):
    _, meta = fit(ds, split, "rf", 0, grid=True)
    assert meta.metrics["hyperparameters"]["max_depth"] in (8, 12)
