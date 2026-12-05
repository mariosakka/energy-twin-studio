"""Scenario config v1: mirror of contracts/scenario.schema.json plus semantic validation."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

SCHEMA_VERSION = "1.0"
SENSOR_CHANNELS = ("temperature_c", "rh_pct", "co2_ppm")
PV_SENSOR_ID = "pv.power_w"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)


class Zone(_Strict):
    id: str = Field(min_length=1)
    x_m: float
    z_m: float
    width_m: float = Field(gt=0)
    depth_m: float = Field(gt=0)
    height_m: float = Field(gt=0)
    ua_ext_w_k: float = Field(ge=0)
    capacitance_j_k: float = Field(gt=0)
    window_area_m2: float = Field(ge=0)
    shgc: float = Field(ge=0, le=1)
    initial_temperature_c: float
    initial_rh_pct: float = Field(ge=0, le=100)
    initial_co2_ppm: float = Field(ge=0)
    equipment_w: float = Field(ge=0)
    heating_capacity_w: float = Field(ge=0)
    cooling_capacity_w: float = Field(ge=0)
    max_airflow_m3_s: float = Field(ge=0)
    radiant_offset_c: float

    @property
    def floor_area_m2(self) -> float:
        return self.width_m * self.depth_m

    @property
    def volume_m3(self) -> float:
        return self.width_m * self.depth_m * self.height_m


class Edge(_Strict):
    a: str = Field(min_length=1)
    b: str = Field(min_length=1)
    ua_w_k: float = Field(ge=0)


class ScheduleInterval(_Strict):
    """Half-open [start_tick, end_tick)."""

    start_tick: int = Field(ge=0)
    end_tick: int = Field(ge=0)
    zone_id: str = Field(min_length=1)


class Occupant(_Strict):
    id: str = Field(min_length=1)
    clo: float = Field(ge=0)
    met: float = Field(gt=0)
    schedule: tuple[ScheduleInterval, ...]


class WeatherRow(_Strict):
    tick: int = Field(ge=0)
    temperature_c: float
    rh_pct: float = Field(ge=0, le=100)
    facade_irradiance_w_m2: float = Field(ge=0)
    pv_irradiance_w_m2: float = Field(ge=0)
    wind_m_s: float = Field(ge=0)


class PvConfig(_Strict):
    panel_count: int = Field(ge=0)
    inverter_efficiency: float = Field(ge=0, le=1)


class Fault(_Strict):
    """offset: added in sensor units; stuck: absolute value; dropout: value ignored;
    pv_derate: fraction of actual PV generation lost, in [0, 1]."""

    kind: Literal["offset", "stuck", "dropout", "pv_derate"]
    sensor_id: str = Field(min_length=1)
    start_tick: int = Field(ge=0)
    duration_ticks: int = Field(ge=1)
    value: float

    def active(self, tick: int) -> bool:
        return self.start_tick <= tick < self.start_tick + self.duration_ticks


class Scenario(_Strict):
    schema_version: Literal["1.0"]
    id: str = Field(min_length=1)
    season: Literal["summer", "winter"]
    start_utc: str
    dt_s: Literal[900]
    steps: int = Field(ge=1, le=35040)
    zones: tuple[Zone, ...] = Field(min_length=1)
    edges: tuple[Edge, ...]
    occupants: tuple[Occupant, ...]
    weather: tuple[WeatherRow, ...] = Field(min_length=1)
    pv: PvConfig
    tariff_per_kwh: float = Field(ge=0)
    currency: Literal["RON"]
    faults: tuple[Fault, ...]

    def zone(self, zone_id: str) -> Zone:
        return next(z for z in self.zones if z.id == zone_id)

    @property
    def zone_ids(self) -> tuple[str, ...]:
        return tuple(z.id for z in self.zones)

    @model_validator(mode="after")
    def _semantic(self) -> Scenario:
        ids = [z.id for z in self.zones]
        if len(set(ids)) != len(ids):
            raise ValueError("zone ids must be unique")
        zs = set(ids)
        pairs = set()
        for e in self.edges:
            if e.a not in zs or e.b not in zs:
                raise ValueError(f"edge references unknown zone: {e.a}-{e.b}")
            if e.a == e.b:
                raise ValueError(f"self edge: {e.a}")
            key = frozenset((e.a, e.b))
            if key in pairs:
                raise ValueError(f"duplicate edge (edges are symmetric, list once): {e.a}-{e.b}")
            pairs.add(key)
        for i, a in enumerate(self.zones):  # rectangles may touch, not overlap
            for b in self.zones[i + 1 :]:
                if (a.x_m < b.x_m + b.width_m and b.x_m < a.x_m + a.width_m
                        and a.z_m < b.z_m + b.depth_m and b.z_m < a.z_m + a.depth_m):
                    raise ValueError(f"zones overlap: {a.id}, {b.id}")
        occ_ids = [o.id for o in self.occupants]
        if len(set(occ_ids)) != len(occ_ids):
            raise ValueError("occupant ids must be unique")
        for o in self.occupants:
            end = 0
            for s in o.schedule:
                if s.zone_id not in zs:
                    raise ValueError(f"{o.id}: unknown zone {s.zone_id}")
                if not (end <= s.start_tick < s.end_tick <= self.steps):
                    raise ValueError(f"{o.id}: schedule intervals must be sorted, "
                                     "non-overlapping, non-empty and within steps")
                end = s.end_tick
        if [w.tick for w in self.weather] != list(range(self.steps)):
            raise ValueError("weather must have exactly one row per tick 0..steps-1")
        for f in self.faults:
            validate_fault(f, self)
        return self


def sensor_ids(scenario: Scenario) -> set[str]:
    return {f"{z}.{c}" for z in scenario.zone_ids for c in SENSOR_CHANNELS} | {PV_SENSOR_ID}


def validate_fault(fault: Fault, scenario: Scenario) -> None:
    """Raise ValueError if a fault does not fit the scenario. Used for live injection too."""
    if fault.sensor_id not in sensor_ids(scenario):
        raise ValueError(f"unknown sensor_id {fault.sensor_id}")
    if fault.start_tick + fault.duration_ticks > scenario.steps:
        raise ValueError("fault extends beyond scenario steps")
    if fault.kind == "pv_derate":
        if fault.sensor_id != PV_SENSOR_ID or not 0 <= fault.value <= 1:
            raise ValueError("pv_derate applies to pv.power_w with value in [0, 1]")


def load_scenario(path: str | Path) -> Scenario:
    """Load and validate a scenario JSON file. Raises pydantic.ValidationError / ValueError."""
    return Scenario.model_validate(json.loads(Path(path).read_text(encoding="utf-8")))
