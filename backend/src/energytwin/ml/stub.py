"""Synthetic STUB data from a known linear thermal law. Unit tests ONLY; never report as results."""
from __future__ import annotations

import numpy as np
import pandas as pd

from energytwin.contracts import FEATURE_COLUMNS, TARGET
from energytwin.contracts.features import PV_TARGET

from .dataset import Dataset, data_hash

DT_S = 900
_C, _UA, _UAN, _AP = 5e6, 100.0, 20.0, 4.0


T0 = pd.Timestamp("2024-01-01", tz="UTC")


def synthetic_stub_dataset(n_scenarios: int = 6, seed: int = 0, ticks: int = 96) -> Dataset:
    """Two coupled zones per scenario: dT = dt/C * (UA(To-T) + hvac + AP*G + equip + neighbor)."""
    rng = np.random.default_rng(seed)
    rows, pv = [], []
    for k in range(n_scenarios):
        sid, sseed = f"stub{k}", seed + k
        season = "winter" if k % 2 == 0 else "summer"
        base = 2.0 if season == "winter" else 28.0
        hour = np.arange(ticks) * DT_S / 3600.0
        to = base + 5 * np.sin(2 * np.pi * (hour - 9) / 24) + rng.normal(0, 0.3, ticks)
        g = np.clip(600 * np.sin(np.pi * (hour - 6) / 12), 0, None) * (hour > 6) * (hour < 18)
        t = np.array([20.0, 21.0]) + rng.normal(0, 0.5, 2)
        prev = t.copy()
        for i in range(ticks):
            hv = rng.choice([-2000.0, -1000.0, 0.0, 1000.0, 2000.0], 2)
            occ = float(rng.integers(0, 2))
            nxt = t.copy()
            for z in range(2):
                nb = _UAN * (t[1 - z] - t[z])
                eq = 100.0 * occ
                q = _UA * (to[i] - t[z]) + hv[z] + _AP * g[i] + eq + nb
                nxt[z] = t[z] + DT_S / _C * q + rng.normal(0, 0.01)
                if i < ticks - 1:  # last tick has no following temperature -> no row
                    f = dict(zip(FEATURE_COLUMNS, [
                        t[z], prev[z], 45.0, 600.0, to[i], 60.0, g[i], occ, _UA, _C, 50.0, _AP,
                        eq, hv[z], 0.01, nb, _UAN], strict=True))
                    rows.append({"scenario_id": sid, "seed": sseed, "tick": i,
                                 "timestamp_utc": (T0 + pd.Timedelta(seconds=i * DT_S)).isoformat(),
                                 "zone_id": f"z{z}",
                                 "season": season, **f, TARGET: nxt[z]})
            pv.append({"scenario_id": sid, "seed": sseed, "tick": i, "season": season,
                       "pv_irradiance_w_m2": g[i], "outdoor_temperature_c": to[i], "wind_m_s": 2.0,
                       PV_TARGET: 20.0 * g[i] * (1 - 0.004 * (to[i] - 25))
                       if g[i] > 0 else 0.0})
            prev, t = t, nxt
    rows, pv = pd.DataFrame(rows), pd.DataFrame(pv)
    manifest = {"data_hash": data_hash(rows, pv), "dt_s": DT_S,
                "generator": "synthetic_stub: linear thermal law + noise",
                "synthetic": True, "synthetic_stub": True}
    return Dataset(rows, pv, manifest)
