"""Snapshot, run summary and transport shapes v1 (see contracts/README.md, fixtures/snapshot.json).

Tick 0 is the initial state with zero interval energy; tick k describes interval k-1 and the
end state at k*dt. True values are exposed for education; controllers never see them.
"""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

ControllerId = Literal["fixed", "pmv", "physics", "linear", "rf", "mlp"]
CONTROLLER_IDS: tuple[str, ...] = ("fixed", "pmv", "physics", "linear", "rf", "mlp")


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class ComfortEntry(_Strict):
    """Profile-level modeled PMV/PPD for one occupant; null + valid=False when out of domain."""

    occupant_id: str
    pmv: float | None
    ppd: float | None
    valid: bool


class ZoneSnapshot(_Strict):
    temperature_c: float
    rh_pct: float
    co2_ppm: float
    observed_temperature_c: float | None
    observed_rh_pct: float | None
    observed_co2_ppm: float | None
    occupant_ids: list[str]
    hvac_thermal_w: float  # signed delivered thermal power, heating > 0
    airflow_m3_s: float
    comfort: list[ComfortEntry]


class OccupantSnapshot(_Strict):
    id: str
    zone_id: str | None
    x_m: float  # visual only
    z_m: float  # visual only
    pmv: float | None
    ppd: float | None
    valid: bool


class EnergyInterval(_Strict):
    load_kwh: float = 0.0
    hvac_kwh: float = 0.0
    equipment_kwh: float = 0.0
    pv_kwh: float = 0.0
    import_kwh: float = 0.0
    export_kwh: float = 0.0
    cost: float = 0.0
    peak_interval_kw: float = 0.0


class DecisionSnapshot(_Strict):
    controller: str
    reason: str
    feasible: bool
    candidates: int
    predicted_temperature_c: dict[str, float]
    fallback: str | None


class AlertSnapshot(_Strict):
    sensor_id: str
    tick: int
    score: float
    reason: str


class Snapshot(_Strict):
    schema_version: Literal["1.0"] = "1.0"
    run_id: str
    tick: int = Field(ge=0)
    timestamp_utc: str
    zones: dict[str, ZoneSnapshot]
    occupants: list[OccupantSnapshot]
    energy: EnergyInterval
    decision: DecisionSnapshot
    alerts: list[AlertSnapshot]


class RunSummary(_Strict):
    """summary.json. Unknown comfort is never counted comfortable; comfort_fraction is null when
    there is no occupied time."""

    total_load_kwh: float
    hvac_kwh: float
    pv_kwh: float
    import_kwh: float
    export_kwh: float
    cost: float
    peak_kw: float
    comfort_violation_person_hours: float
    occupied_person_hours: float
    comfort_fraction: float | None
    co2_violation_person_hours: float
    invalid_comfort_person_hours: float
    worst_profile_violation_hours: float


class ApiError(_Strict):
    code: str
    message: str
    details: dict[str, Any] = Field(default_factory=dict)


class CliResult(_Strict):
    """The single JSON object every CLI command prints on stdout."""

    ok: bool
    command: str
    artifacts: dict[str, str] = Field(default_factory=dict)
    summary: dict[str, Any] = Field(default_factory=dict)
    errors: list[ApiError] = Field(default_factory=list)


# Run artifact CSV columns (row order: stable sorted by tick, then id).
ZONES_CSV_COLUMNS = (
    "tick", "timestamp_utc", "zone_id", "temperature_c", "observed_temperature_c", "rh_pct",
    "co2_ppm", "occupancy", "hvac_thermal_w", "airflow_m3_s", "pmv_mean", "ppd_mean",
)
OCCUPANTS_CSV_COLUMNS = ("tick", "occupant_id", "zone_id", "pmv", "ppd", "valid")
ENERGY_CSV_COLUMNS = ("tick",) + tuple(EnergyInterval.model_fields)
