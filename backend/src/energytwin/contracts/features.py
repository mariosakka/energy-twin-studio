"""Feature contract v1 for action-conditioned next-temperature models (A3 trains, A4 queries).

One row per zone per tick. At decision time only observed/forecast values are used; truth is
used only when generating training data inside the simulator.
"""
from __future__ import annotations

from .scenario import Scenario, WeatherRow

FEATURE_SCHEMA_VERSION = "1"
TARGET = "next_temperature_c"
FEATURE_COLUMNS: tuple[str, ...] = (
    "temperature_c",
    "previous_temperature_c",
    "rh_pct",
    "co2_ppm",
    "outdoor_temperature_c",
    "outdoor_rh_pct",
    "facade_irradiance_w_m2",
    "occupancy",
    "ua_ext_w_k",
    "capacitance_j_k",
    "volume_m3",
    "solar_aperture_m2",  # window_area_m2 * shgc
    "equipment_w",  # effective: zone equipment_w when occupied, else 0
    "hvac_thermal_w",  # candidate signed action
    "airflow_m3_s",  # candidate outdoor airflow
    "neighbor_heat_flow_w",  # sum_j UA_ij * (T_j - T_i)
    "neighbor_ua_w_k",  # sum_j UA_ij
)
ID_COLUMNS = ("scenario_id", "seed", "tick", "timestamp_utc", "zone_id")
PV_FEATURE_COLUMNS = ("pv_irradiance_w_m2", "outdoor_temperature_c", "wind_m_s")
PV_TARGET = "pv_ac_w"


def zone_feature_row(scenario: Scenario, zone_id: str, temperature_c: float,
                     previous_temperature_c: float, rh_pct: float, co2_ppm: float,
                     weather: WeatherRow, occupancy: int, hvac_thermal_w: float,
                     airflow_m3_s: float, zone_temperatures_c: dict[str, float]) -> dict[str, float]:
    """Build one feature row in FEATURE_COLUMNS order. zone_temperatures_c gives neighbor temps
    (observed at decision time, truth when generating training data)."""
    z = scenario.zone(zone_id)
    flow = ua_sum = 0.0
    for e in scenario.edges:
        if zone_id in (e.a, e.b):
            other = e.b if e.a == zone_id else e.a
            flow += e.ua_w_k * (zone_temperatures_c[other] - temperature_c)
            ua_sum += e.ua_w_k
    return {
        "temperature_c": temperature_c,
        "previous_temperature_c": previous_temperature_c,
        "rh_pct": rh_pct,
        "co2_ppm": co2_ppm,
        "outdoor_temperature_c": weather.temperature_c,
        "outdoor_rh_pct": weather.rh_pct,
        "facade_irradiance_w_m2": weather.facade_irradiance_w_m2,
        "occupancy": float(occupancy),
        "ua_ext_w_k": z.ua_ext_w_k,
        "capacitance_j_k": z.capacitance_j_k,
        "volume_m3": z.volume_m3,
        "solar_aperture_m2": z.window_area_m2 * z.shgc,
        "equipment_w": z.equipment_w if occupancy > 0 else 0.0,
        "hvac_thermal_w": hvac_thermal_w,
        "airflow_m3_s": airflow_m3_s,
        "neighbor_heat_flow_w": flow,
        "neighbor_ua_w_k": ua_sum,
    }
