"""Psychrometrics, CO2 and moisture balance (spec 03-physics.md, Lecture 2 psychrometrics)."""
from __future__ import annotations

import math

from energytwin.contracts.constants import (
    AIR_DENSITY_KG_M3,
    ATM_PRESSURE_PA,
    CO2_GENERATION_M3_S_PER_PERSON,
    CO2_OUTDOOR_PPM,
    PERSON_MOISTURE_KG_S,
)


def p_sat_pa(t_c: float) -> float:
    """Saturation vapour pressure, Magnus form (Alduchov-Eskridge), Pa; valid about -45..60 C."""
    return 610.94 * math.exp(17.625 * t_c / (t_c + 243.04))


def w_sat(t_c: float) -> float:
    """Saturation humidity ratio, kg/kg dry air, at 101325 Pa."""
    p = p_sat_pa(t_c)
    return 0.622 * p / (ATM_PRESSURE_PA - p)


def humidity_ratio(t_c: float, rh_pct: float) -> float:
    p = rh_pct / 100.0 * p_sat_pa(t_c)
    return 0.622 * p / (ATM_PRESSURE_PA - p)


def rh_from_w(t_c: float, w: float) -> float:
    """Relative humidity in percent, capped at 100."""
    p = w * ATM_PRESSURE_PA / (0.622 + w)
    return min(100.0, max(0.0, 100.0 * p / p_sat_pa(t_c)))


def _relax(x0: float, a: float, b: float, dt_s: float) -> float:
    """Exact solution of dx/dt = a - b x over dt_s (b >= 0)."""
    if b <= 0.0:
        return x0 + a * dt_s
    return a / b + (x0 - a / b) * math.exp(-b * dt_s)


def air_step(t_c: float, w: float, co2_ppm: float, volume_m3: float, occupancy: int,
             airflow_m3_s: float, outdoor_t_c: float, outdoor_rh_pct: float,
             dt_s: float) -> tuple[float, float, float]:
    """One interval of CO2 and moisture at fixed air temperature t_c (end-of-interval value).

    dCO2/dt = 1e6 N g/V + q/V (420 - CO2);  dw/dt = (N mdot + rho q (w_out - w)) / (rho V).
    Returns (w, co2_ppm, condensate_kg); w is capped at saturation, excess leaves as condensate.
    """
    k = airflow_m3_s / volume_m3
    co2 = _relax(co2_ppm, 1e6 * occupancy * CO2_GENERATION_M3_S_PER_PERSON / volume_m3
                 + k * CO2_OUTDOOR_PPM, k, dt_s)
    w_out = humidity_ratio(outdoor_t_c, outdoor_rh_pct)
    m_dry = AIR_DENSITY_KG_M3 * volume_m3
    w_new = _relax(w, occupancy * PERSON_MOISTURE_KG_S / m_dry + k * w_out, k, dt_s)
    cap = w_sat(t_c)
    if w_new > cap:
        return cap, co2, (w_new - cap) * m_dry
    return w_new, co2, 0.0
