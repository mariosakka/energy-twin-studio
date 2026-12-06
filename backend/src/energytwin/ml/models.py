"""Train, save and load temperature / PV regressors.

Trusted local files only: model.joblib is unpickled by joblib (arbitrary code execution risk).
Course reference: Labs/Lab 8 (LR/RF/MLP with train-only scaling, chronological/grouped split).
"""
from __future__ import annotations

import subprocess
from datetime import UTC, datetime
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import scipy
import sklearn
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.neural_network import MLPRegressor
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import FunctionTransformer, StandardScaler

from energytwin.contracts import FEATURE_COLUMNS, FEATURE_SCHEMA_VERSION, TARGET, ModelMetadata
from energytwin.contracts.errors import IncompatibleModelError, InvalidInputError
from energytwin.contracts.features import PV_FEATURE_COLUMNS, PV_TARGET

from .dataset import Dataset, data_hash, load_dataset
from .splits import SplitManifest, split_frame

MODEL_TYPES = ("linear", "rf", "mlp")
# Tiny validation-only grids (kwargs per candidate); first entry is the spec default.
_GRIDS = {"linear": [{}], "rf": [{"max_depth": 12}, {"max_depth": 8}],
          "mlp": [{"hidden": (32, 16)}, {"hidden": (64, 32)}]}


_IX = {c: i for i, c in enumerate(FEATURE_COLUMNS)}


OOD_MARGIN = 0.1  # fraction of each feature's training span


def physics_interactions(x: np.ndarray) -> np.ndarray:
    """Append physics-informed products of FEATURE_COLUMNS (module-level so joblib can pickle it):
    airflow*(T_out-T), UA*(T_out-T), hvac/C, solar_aperture*irradiance, neighbor_flow/C.
    The model stays linear in its parameters (ordinary least squares)."""
    c = lambda n: x[:, _IX[n]]  # noqa: E731
    dt_out = c("outdoor_temperature_c") - c("temperature_c")
    cap = c("capacitance_j_k")
    extra = np.column_stack([c("airflow_m3_s") * dt_out, c("ua_ext_w_k") * dt_out,
                             c("hvac_thermal_w") / cap,
                             c("solar_aperture_m2") * c("facade_irradiance_w_m2"),
                             c("neighbor_heat_flow_w") / cap])
    return np.hstack([x, extra])


def _estimator(model_type: str, seed: int, kind: str = "temperature", **kw):
    if model_type == "linear":
        if kind == "pv":
            return LinearRegression()
        # OLS (linear in parameters) on standardized features plus physical interaction terms
        return Pipeline([("phys", FunctionTransformer(physics_interactions)),
                         ("scale", StandardScaler()), ("ols", LinearRegression())])
    if model_type == "rf":
        return RandomForestRegressor(n_estimators=100, max_depth=kw.get("max_depth", 12),
                                     random_state=seed, n_jobs=1)
    if model_type == "mlp":
        return Pipeline([("scale", StandardScaler()),
                         ("mlp", MLPRegressor(hidden_layer_sizes=kw.get("hidden", (32, 16)), activation="relu",
                                              max_iter=500, random_state=seed))])
    raise InvalidInputError(f"unknown model_type '{model_type}'")


def _git_sha() -> str | None:
    try:
        r = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True,
                           timeout=5, cwd=Path(__file__).parent)
        return r.stdout.strip() or None if r.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        return None


def _errs(y, p) -> dict[str, float]:
    e = np.asarray(p) - np.asarray(y)
    return {"mae": float(np.abs(e).mean()), "rmse": float(np.sqrt((e ** 2).mean()))}


class LoadedModel:
    """Implements contracts.TemperaturePredictor (also used for PV models)."""

    def __init__(self, estimator, metadata: ModelMetadata):
        self.estimator, self.metadata = estimator, metadata
        self.feature_names = tuple(metadata.feature_names)

    def _check(self, rows: pd.DataFrame, dt_s: int | None = None) -> None:
        if tuple(rows.columns) != self.feature_names:
            raise IncompatibleModelError("feature names/order mismatch",
                                         {"expected": list(self.feature_names),
                                          "got": list(rows.columns)})
        v = rows.attrs.get("feature_schema_version", self.metadata.feature_schema_version)
        d = rows.attrs.get("dt_s", self.metadata.dt_s)
        if v != self.metadata.feature_schema_version or d != self.metadata.dt_s:
            raise IncompatibleModelError("feature schema version or dt_s mismatch",
                                         {"version": v, "dt_s": d})

    def predict(self, rows: pd.DataFrame) -> np.ndarray:
        self._check(rows)
        out = np.asarray(self.estimator.predict(rows.to_numpy(dtype=float)), dtype=float)
        if self.metadata.target == PV_TARGET:  # physical limits: no negative power, none at night
            out = np.where(rows["pv_irradiance_w_m2"].to_numpy() <= 0, 0.0, np.maximum(out, 0.0))
        return out

    def out_of_domain(self, rows: pd.DataFrame) -> np.ndarray:
        """True per row if any feature lies outside the training [min, max] widened by
        OOD_MARGIN of the range on each side (sensor noise and mild extrapolation are tolerated).
        Controllers decide the fallback; this never alters predictions."""
        self._check(rows)
        lo = np.array([self.metadata.input_ranges[c][0] for c in self.feature_names])
        hi = np.array([self.metadata.input_ranges[c][1] for c in self.feature_names])
        pad = OOD_MARGIN * (hi - lo)
        x = rows.to_numpy(dtype=float)
        return ((x < lo - pad) | (x > hi + pad)).any(axis=1)


def fit(data: Dataset | str | Path, split: SplitManifest, model_type: str, seed: int,
        kind: str = "temperature", grid: bool = False) -> tuple[LoadedModel, ModelMetadata]:
    """Fit on the train split only; validation (optionally picking from a tiny grid) only tunes.
    kind: 'temperature' (FEATURE_COLUMNS -> TARGET) or 'pv' (PV_FEATURE_COLUMNS -> PV_TARGET)."""
    ds = load_dataset(data) if isinstance(data, (str, Path)) else data
    if kind == "pv":
        df, feats, target = ds.pv, list(PV_FEATURE_COLUMNS), PV_TARGET
        if df is None:
            raise InvalidInputError("dataset has no pv_rows")
    else:
        df, feats, target = ds.rows, list(FEATURE_COLUMNS), TARGET
    tr, va = split_frame(df, split, "train"), split_frame(df, split, "validation")
    xtr, ytr = tr[feats].to_numpy(float), tr[target].to_numpy(float)
    xva, yva = va[feats].to_numpy(float), va[target].to_numpy(float)
    best = None
    for kw in (_GRIDS[model_type] if grid and model_type in _GRIDS else [{}]):
        est = _estimator(model_type, seed, kind, **kw).fit(xtr, ytr)
        err = _errs(yva, est.predict(xva))
        if best is None or err["rmse"] < best[1]["rmse"]:
            best = (est, err, kw)
    est, val, kw = best
    dh = ds.manifest.get("data_hash") or data_hash(ds.rows, ds.pv)
    meta = ModelMetadata(
        model_id=f"{'pv_' if kind == 'pv' else ''}{model_type}-{dh[:8]}-s{seed}",
        model_type=("pv_" if kind == "pv" else "") + model_type, target=target,
        feature_schema_version=FEATURE_SCHEMA_VERSION, feature_names=feats,
        dt_s=int(ds.manifest["dt_s"]), training_seed=seed, git_sha=_git_sha(),
        data_hash=dh,
        split_hash=split.split_hash,
        library_versions={"scikit-learn": sklearn.__version__, "numpy": np.__version__,
                          "pandas": pd.__version__, "scipy": scipy.__version__,
                          "joblib": joblib.__version__},
        input_ranges={c: (float(tr[c].min()), float(tr[c].max())) for c in feats},
        created_utc=datetime.now(UTC).isoformat(),
        metrics={"validation": val, "hyperparameters": {k: list(v) if isinstance(v, tuple) else v
                                                         for k, v in kw.items()},
                 "n_train": len(tr)})
    return LoadedModel(est, meta), meta


def save_model(path: str | Path, model: LoadedModel) -> None:
    p = Path(path)
    p.mkdir(parents=True, exist_ok=True)
    joblib.dump(model.estimator, p / "model.joblib")
    (p / "metadata.json").write_text(model.metadata.model_dump_json(indent=2))


def load_model(path: str | Path, dt_s: int | None = None) -> LoadedModel:
    """Load a trusted local artifact; raises IncompatibleModelError on version/dt_s mismatch."""
    p = Path(path)
    meta = ModelMetadata.model_validate_json((p / "metadata.json").read_text())
    if meta.feature_schema_version != FEATURE_SCHEMA_VERSION:
        raise IncompatibleModelError("model feature schema version mismatch",
                                     {"model": meta.feature_schema_version})
    if dt_s is not None and dt_s != meta.dt_s:
        raise IncompatibleModelError("model dt_s mismatch", {"model": meta.dt_s, "wanted": dt_s})
    return LoadedModel(joblib.load(p / "model.joblib"), meta)


def feature_importance(model: LoadedModel) -> dict[str, float]:
    """RF impurity importances, or |coefficients| for linear (temperature linear: standardized
    coefficients of the first len(features) inputs; interaction terms are not listed)."""
    est = model.estimator
    if isinstance(est, Pipeline) and hasattr(est[-1], "coef_"):
        est = est[-1]
    if hasattr(est, "feature_importances_"):
        vals = est.feature_importances_
    elif hasattr(est, "coef_"):
        vals = np.abs(est.coef_)[:len(model.feature_names)]
    else:
        raise InvalidInputError("no importance available for this model type (use permutation)")
    return dict(zip(model.feature_names, map(float, vals), strict=True))
