"""Physics truth step: advance() and initial_state() (ADR-015)."""
from __future__ import annotations

import numpy as np

from energytwin.contracts import (
    Actions,
    BuildingState,
    Scenario,
    StateAndEnergy,
    WeatherRow,
    ZoneAction,
    ZoneState,
)
from energytwin.contracts.constants import (
    AIR_CP_J_KG_K,
    AIR_DENSITY_KG_M3,
    COP_COOL,
    COP_HEAT,
    FAN_W_PER_M3_S,
    PERSON_SENSIBLE_W,
)
from energytwin.contracts.snapshot import EnergyInterval

from .air import air_step, humidity_ratio, rh_from_w
from .pv import pv_ac_power_w
from .thermal import integrate, substep_count

_KWH = 3.6e6  # W*s per kWh


def initial_state(scenario: Scenario) -> BuildingState:
    zones = {}
    for z in scenario.zones:
        w = humidity_ratio(z.initial_temperature_c, z.initial_rh_pct)
        zones[z.id] = ZoneState(z.initial_temperature_c, w,
                                rh_from_w(z.initial_temperature_c, w), z.initial_co2_ppm)
    return BuildingState(0, zones)


def hvac_electric_w(thermal_w: float, airflow_m3_s: float) -> float:
    """max(Q,0)/COP_heat + max(-Q,0)/COP_cool + fan power (ADR-013)."""
    return (max(thermal_w, 0.0) / COP_HEAT + max(-thermal_w, 0.0) / COP_COOL
            + FAN_W_PER_M3_S * airflow_m3_s)


def advance(scenario: Scenario, state: BuildingState, actions: Actions, weather: WeatherRow,
            occupancy: dict[str, int], dt_s: float, pv_derate: float = 0.0) -> StateAndEnergy:
    """Advance all zones by dt_s with constant actions/weather/occupancy."""
    zs = scenario.zones
    idx = {z.id: i for i, z in enumerate(zs)}
    applied: Actions = {}
    for z in zs:
        a = actions.get(z.id, ZoneAction(0.0, 0.0))
        applied[z.id] = ZoneAction(
            min(max(a.hvac_thermal_w, -z.cooling_capacity_w), z.heating_capacity_w),
            min(max(a.airflow_m3_s, 0.0), z.max_airflow_m3_s))
    occ = {z.id: occupancy.get(z.id, 0) for z in zs}

    ua = np.zeros((len(zs), len(zs)))
    for e in scenario.edges:  # symmetric, counted once per edge
        ua[idx[e.a], idx[e.b]] = ua[idx[e.b], idx[e.a]] = e.ua_w_k
    cap = np.array([z.capacitance_j_k for z in zs])
    g_vent = np.array([AIR_DENSITY_KG_M3 * AIR_CP_J_KG_K * applied[z.id].airflow_m3_s for z in zs])
    g_out = np.array([z.ua_ext_w_k for z in zs]) + g_vent
    q_w = np.array([PERSON_SENSIBLE_W * occ[z.id] + (z.equipment_w if occ[z.id] > 0 else 0.0)
                    + z.shgc * weather.facade_irradiance_w_m2 * z.window_area_m2
                    + applied[z.id].hvac_thermal_w for z in zs])
    vent_limit = np.array([0.2 * z.volume_m3 / applied[z.id].airflow_m3_s
                           if applied[z.id].airflow_m3_s > 0 else np.inf for z in zs])
    n = substep_count(dt_s, cap, g_out + ua.sum(axis=1), vent_limit).max()
    t_end, err = integrate(np.array([state.zones[z.id].temperature_c for z in zs]), cap, g_out,
                           weather.temperature_c, q_w, ua, dt_s, np.full(len(zs), n))

    zones, condensate, hvac_w, equip_w = {}, {}, {}, 0.0
    for z, t in zip(zs, t_end, strict=False):
        s = state.zones[z.id]
        w, co2, cond = air_step(float(t), s.humidity_ratio_kg_kg, s.co2_ppm, z.volume_m3,
                                occ[z.id], applied[z.id].airflow_m3_s, weather.temperature_c,
                                weather.rh_pct, dt_s)
        zones[z.id] = ZoneState(float(t), w, rh_from_w(float(t), w), co2)
        condensate[z.id] = cond
        hvac_w[z.id] = hvac_electric_w(applied[z.id].hvac_thermal_w, applied[z.id].airflow_m3_s)
        equip_w += z.equipment_w if occ[z.id] > 0 else 0.0

    pv_w = pv_ac_power_w(weather.pv_irradiance_w_m2, weather.temperature_c, scenario.pv.panel_count,
                         scenario.pv.inverter_efficiency) * (1.0 - pv_derate)
    hvac_kwh, equip_kwh, pv_kwh = (sum(hvac_w.values()) * dt_s / _KWH, equip_w * dt_s / _KWH,
                                   pv_w * dt_s / _KWH)
    load = hvac_kwh + equip_kwh
    imp, exp = max(load - pv_kwh, 0.0), max(pv_kwh - load, 0.0)
    energy = EnergyInterval(load_kwh=load, hvac_kwh=hvac_kwh, equipment_kwh=equip_kwh,
                            pv_kwh=pv_kwh, import_kwh=imp, export_kwh=exp,
                            cost=imp * scenario.tariff_per_kwh,
                            peak_interval_kw=imp * 3600.0 / dt_s)
    return StateAndEnergy(BuildingState(state.tick + 1, zones), applied, energy, hvac_w, pv_w,
                          condensate, err)
