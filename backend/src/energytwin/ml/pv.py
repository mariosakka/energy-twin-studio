"""PV predictors: same estimators on (G, ambient T, wind) -> pv_ac_w; output clamped in predict()."""
from __future__ import annotations

from .models import feature_importance, fit

__all__ = ["fit_pv", "feature_importance"]


def fit_pv(data, split, model_type: str, seed: int, grid: bool = False):
    return fit(data, split, model_type, seed, kind="pv", grid=grid)
