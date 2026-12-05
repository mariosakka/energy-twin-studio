"""Residuals and fault detectors. Course: Lab 9 pp 2-7, 13 (residual, Isolation Forest).
Fit on healthy residuals only; no fault labels used."""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest

from energytwin.contracts import PV_SENSOR_ID, SENSOR_CHANNELS, Alert, Observation

MISSING = "missing_data"


def measured(obs: Observation, sensor_id: str) -> float | None:
    if sensor_id == PV_SENSOR_ID:
        return obs.pv_power_w
    zid, ch = sensor_id.rsplit(".", 1)
    assert ch in SENSOR_CHANNELS
    return getattr(obs.zones[zid], ch)


def residuals(obs: Observation, expected: dict[str, float]) -> dict[str, float | None]:
    """measured - expected; None where the sensor dropped out."""
    return {s: (None if (m := measured(obs, s)) is None else m - e) for s, e in expected.items()}


def _missing(obs: Observation, res: dict[str, float | None]) -> list[Alert]:
    return [Alert(s, obs.tick, 1.0, MISSING) for s, r in res.items() if r is None]


class ResidualThresholdDetector:
    """Per-sensor threshold = percentile of |residual| on healthy data (default 99th)."""

    def __init__(self, percentile: float = 99.0):
        self.percentile = percentile
        self.thresholds: dict[str, float] = {}

    def fit(self, healthy_residuals: pd.DataFrame) -> None:
        self.thresholds = {c: float(np.percentile(healthy_residuals[c].abs().dropna(), self.percentile))
                           for c in healthy_residuals.columns}

    def detect(self, observation: Observation, expected: dict[str, float]) -> list[Alert]:
        res = residuals(observation, {s: e for s, e in expected.items() if s in self.thresholds})
        out = _missing(observation, res)
        for s, r in res.items():
            if r is not None and abs(r) > self.thresholds[s]:
                out.append(Alert(s, observation.tick, abs(r) / max(self.thresholds[s], 1e-12),
                                 "residual_threshold"))
        return out


class IsolationForestDetector:
    """sklearn IsolationForest on healthy residual rows. One alert per anomalous tick, attributed
    to the sensor with the largest standardized residual (attribution is not root cause)."""

    def __init__(self, contamination: float = 0.01, random_state: int = 0, n_estimators: int = 100):
        self._model = IsolationForest(n_estimators=n_estimators, contamination=contamination,
                                      random_state=random_state, n_jobs=1)
        self.columns: list[str] = []
        self._std = np.ones(0)

    def fit(self, healthy_residuals: pd.DataFrame) -> None:
        self.columns = list(healthy_residuals.columns)
        x = healthy_residuals.to_numpy(dtype=float)
        self._std = np.where(x.std(axis=0) > 0, x.std(axis=0), 1.0)
        self._model.fit(x)

    def detect(self, observation: Observation, expected: dict[str, float]) -> list[Alert]:
        res = residuals(observation, {s: expected[s] for s in self.columns})
        out = _missing(observation, res)
        x = np.array([[0.0 if res[c] is None else res[c] for c in self.columns]])  # 0 = healthy mean
        if self._model.predict(x)[0] == -1:
            k = int(np.argmax(np.abs(x[0]) / self._std))
            out.append(Alert(self.columns[k], observation.tick,
                             float(-self._model.score_samples(x)[0]), "isolation_forest"))
        return out
