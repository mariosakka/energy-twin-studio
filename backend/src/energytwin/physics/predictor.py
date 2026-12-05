"""Physics reference predictors implementing contracts TemperaturePredictor / AirPredictor."""
from __future__ import annotations

import numpy as np
import pandas as pd

from energytwin.contracts import FEATURE_COLUMNS, IncompatibleModelError, WeatherRow, Zone
from energytwin.contracts.constants import (
    AIR_CP_J_KG_K,
    AIR_DENSITY_KG_M3,
    DT_S,
    PERSON_SENSIBLE_W,
)

from .air import air_step, humidity_ratio, rh_from_w
from .thermal import integrate, substep_count


class PhysicsTemperaturePredictor:
    """Single-zone RC step; neighbor heat flow held constant over the step (dt 900 s)."""

    feature_names = FEATURE_COLUMNS

    def __init__(self, dt_s: float = DT_S):
        self.dt_s = dt_s

    def predict(self, rows: pd.DataFrame) -> np.ndarray:
        missing = [c for c in FEATURE_COLUMNS if c not in rows.columns]
        if missing:
            raise IncompatibleModelError(f"missing feature columns: {missing}")
        c = {k: rows[k].to_numpy(float) for k in FEATURE_COLUMNS}
        g_vent = AIR_DENSITY_KG_M3 * AIR_CP_J_KG_K * c["airflow_m3_s"]
        g_out = c["ua_ext_w_k"] + g_vent
        q = (PERSON_SENSIBLE_W * c["occupancy"] + c["equipment_w"]
             + c["solar_aperture_m2"] * c["facade_irradiance_w_m2"] + c["hvac_thermal_w"]
             + c["neighbor_heat_flow_w"])
        with np.errstate(divide="ignore"):
            vent_limit = np.where(c["airflow_m3_s"] > 0,
                                  0.2 * c["volume_m3"] / c["airflow_m3_s"], np.inf)
        n = substep_count(self.dt_s, c["capacitance_j_k"], g_out + c["neighbor_ua_w_k"],
                          vent_limit)
        out = np.empty(len(rows))
        # outdoor temperature differs per row, so integrate one row at a time
        for i in range(len(rows)):
            sl = slice(i, i + 1)
            out[i] = integrate(c["temperature_c"][sl], c["capacitance_j_k"][sl], g_out[sl],
                               float(c["outdoor_temperature_c"][i]), q[sl], np.zeros((1, 1)),
                               self.dt_s, n[sl])[0][0]
        return out


class PhysicsAirPredictor:
    """RH and CO2 at end of interval using the same equations as advance()."""

    def next_air(self, zone: Zone, temperature_next_c: float, rh_pct: float, co2_ppm: float,
                 occupancy: int, airflow_m3_s: float, outdoor: WeatherRow,
                 dt_s: float) -> tuple[float, float]:
        w, co2, _ = air_step(temperature_next_c, humidity_ratio(temperature_next_c, rh_pct),
                             co2_ppm, zone.volume_m3, occupancy, airflow_m3_s,
                             outdoor.temperature_c, outdoor.rh_pct, dt_s)
        return rh_from_w(temperature_next_c, w), co2
