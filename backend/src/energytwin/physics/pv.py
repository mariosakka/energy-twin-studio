"""PV truth: course NOCT model (Lab 6; spec 03-physics.md "PV and energy")."""
from __future__ import annotations

from energytwin.contracts.constants import (
    PV_FILL_FACTOR,
    PV_ISC_STC_A,
    PV_MU_ISC_A_K,
    PV_MU_U0_V_K,
    PV_NOCT_C,
    PV_U0_STC_V,
)


def pv_panel_power_w(irradiance_w_m2: float, ambient_c: float) -> float:
    """DC power of one Kyocera 230 W panel. tc = ta + (NOCT-20)/800 G (ambient, not cell, T)."""
    g = irradiance_w_m2
    if g <= 0.0:
        return 0.0
    tc = ambient_c + (PV_NOCT_C - 20.0) / 800.0 * g
    il = g / 1000.0 * (PV_ISC_STC_A + PV_MU_ISC_A_K * (tc - 25.0))
    u0 = PV_U0_STC_V + PV_MU_U0_V_K * (tc - 25.0)
    return max(0.0, PV_FILL_FACTOR * u0 * il)


def pv_ac_power_w(irradiance_w_m2: float, ambient_c: float, panel_count: int,
                  inverter_efficiency: float) -> float:
    """Healthy AC output of the array, W."""
    return pv_panel_power_w(irradiance_w_m2, ambient_c) * panel_count * inverter_efficiency
