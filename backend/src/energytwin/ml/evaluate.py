"""Holdout evaluation (never trains): model vs persistence vs optional physics comparator."""
from __future__ import annotations

import numpy as np
import pandas as pd

from energytwin.contracts import TARGET
from energytwin.contracts.features import PV_TARGET

from .models import LoadedModel


def metrics(y, p) -> dict:
    """MAE, RMSE (target units) and R2; R2 is None when the target variance is zero."""
    y, p = np.asarray(y, float), np.asarray(p, float)
    if len(y) == 0:
        return {"n": 0, "mae": None, "rmse": None, "r2": None}
    e = p - y
    ss = float(((y - y.mean()) ** 2).sum())
    return {"n": len(y), "mae": float(np.abs(e).mean()), "rmse": float(np.sqrt((e ** 2).mean())),
            "r2": None if ss == 0.0 else float(1 - (e ** 2).sum() / ss)}


def _groups(df: pd.DataFrame, ranges: dict) -> dict[str, np.ndarray]:
    g: dict[str, np.ndarray] = {}
    if "season" in df:
        for s in sorted(df["season"].unique()):
            g[f"season:{s}"] = (df["season"] == s).to_numpy()
    for z in sorted(df["zone_id"].unique()):
        g[f"zone:{z}"] = (df["zone_id"] == z).to_numpy()
    lo, hi = ranges["outdoor_temperature_c"]  # outdoor T vs the TRAIN range
    t, span = df["outdoor_temperature_c"], hi - lo
    g["extreme:cold_10pct"] = (t <= lo + 0.1 * span).to_numpy()
    g["extreme:hot_10pct"] = (t >= hi - 0.1 * span).to_numpy()
    g["extreme:outside_train_range"] = ((t < lo) | (t > hi)).to_numpy()
    return g


def _block(df, y, pred, groups) -> dict:
    return {"overall": metrics(y, pred),
            **{k: metrics(y[m], pred[m]) for k, m in groups.items()}}


def evaluate(model: LoadedModel, df_test: pd.DataFrame, physics_predictor=None) -> dict:
    """Metrics for the model, the persistence baseline (next T = current T, always) and an optional
    physics TemperaturePredictor, overall/per season/per zone/extreme outdoor conditions."""
    y = df_test[TARGET].to_numpy(float)
    x = df_test[list(model.feature_names)]
    groups = _groups(df_test, model.metadata.input_ranges)
    out = {"model": _block(df_test, y, model.predict(x), groups),
           "persistence": _block(df_test, y, df_test["temperature_c"].to_numpy(float), groups)}
    if physics_predictor is not None:
        px = df_test[list(physics_predictor.feature_names)]
        out["physics"] = _block(df_test, y, np.asarray(physics_predictor.predict(px), float), groups)
    return out


def evaluate_pv(model: LoadedModel, df_test: pd.DataFrame) -> dict:
    y = df_test[PV_TARGET].to_numpy(float)
    p = model.predict(df_test[list(model.feature_names)])
    day = (df_test["pv_irradiance_w_m2"] > 0).to_numpy()
    return {"overall": metrics(y, p), "daylight": metrics(y[day], p[day])}


def action_sweep(model: LoadedModel, rows: pd.DataFrame, levels_w) -> np.ndarray:
    """Predicted dT = T_next - T for each row (axis 0) and each hvac_thermal_w level (axis 1),
    all other features fixed. Heating levels should raise dT."""
    cols = []
    for w in levels_w:
        r = rows[list(model.feature_names)].copy()
        r["hvac_thermal_w"] = float(w)
        cols.append(model.predict(r) - r["temperature_c"].to_numpy(float))
    return np.stack(cols, axis=1)
