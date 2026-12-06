"""Domain dataclasses and protocols shared by all slices. A7 owns orchestration (sim/).

Truth vs observation: physics produces BuildingState (truth). faults.observe turns truth into an
Observation (what sensors report). Controllers receive only Observation, Forecast and the static
Scenario, never BuildingState.
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

import numpy as np
import pandas as pd
from pydantic import BaseModel, ConfigDict

from .scenario import Fault, Scenario, WeatherRow, Zone
from .snapshot import EnergyInterval, RunSummary, Snapshot


# ---------- physics state ----------
@dataclass(frozen=True)
class ZoneState:
    temperature_c: float
    humidity_ratio_kg_kg: float
    rh_pct: float  # derived from temperature and humidity ratio; kept consistent by physics
    co2_ppm: float


@dataclass(frozen=True)
class BuildingState:
    tick: int
    zones: dict[str, ZoneState]


@dataclass(frozen=True)
class ZoneAction:
    hvac_thermal_w: float  # signed delivered thermal power: heating > 0, cooling < 0
    airflow_m3_s: float  # outdoor air


Actions = dict[str, ZoneAction]


@dataclass(frozen=True)
class StateAndEnergy:
    state: BuildingState  # end of interval
    applied_actions: Actions  # after actuator limits/clamping
    energy: EnergyInterval  # building interval ledger
    zone_hvac_electric_w: dict[str, float]  # interval mean, incl. fan
    pv_ac_w: float  # actual (truth) mean AC output over interval, after derating
    condensate_kg: dict[str, float] = field(default_factory=dict)
    max_balance_error_w: float = 0.0  # energy-balance check diagnostic


# ---------- occupants / comfort ----------
@dataclass(frozen=True)
class OccupantState:
    id: str
    zone_id: str | None  # authoritative room assignment; None = absent
    x_m: float  # visual only
    z_m: float  # visual only
    clo: float
    met: float


@dataclass(frozen=True)
class ComfortInputs:
    air_temperature_c: float
    radiant_temperature_c: float
    rh_pct: float
    air_velocity_m_s: float


@dataclass(frozen=True)
class ComfortResult:
    pmv: float | None
    ppd: float | None
    valid: bool  # False for out-of-domain / non-finite; never counted comfortable
    reason: str = ""


# ---------- sensing / control ----------
@dataclass(frozen=True)
class ZoneObservation:
    temperature_c: float | None  # None = dropout
    rh_pct: float | None
    co2_ppm: float | None


@dataclass(frozen=True)
class Observation:
    tick: int
    zones: dict[str, ZoneObservation]
    pv_power_w: float | None
    previous_temperature_c: dict[str, float | None] = field(default_factory=dict)


@dataclass(frozen=True)
class Forecast:
    """Information a controller may use about interval [tick, tick+1).
    source labels the assumption, e.g. 'persistence', 'known_schedule', 'perfect'."""

    weather: WeatherRow
    occupancy: dict[str, int]
    source: str


@dataclass(frozen=True)
class Decision:
    controller: str
    actions: Actions
    reason: str
    feasible: bool
    candidates: int
    predicted_temperature_c: dict[str, float]
    fallback: str | None = None
    diagnostics: dict[str, Any] = field(default_factory=dict)  # -> decisions.jsonl


@dataclass(frozen=True)
class Alert:
    sensor_id: str
    tick: int
    score: float
    reason: str


@dataclass(frozen=True)
class RunResult:
    run_id: str
    snapshots: list[Snapshot]
    summary: RunSummary
    decisions: list[Decision] = field(default_factory=list)
    alerts: list[Alert] = field(default_factory=list)


class ModelMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid", protected_namespaces=())

    model_id: str
    model_type: str  # linear | rf | mlp (temperature) or pv_linear | pv_rf | pv_mlp
    target: str
    feature_schema_version: str
    feature_names: list[str]
    dt_s: int
    training_seed: int
    git_sha: str | None
    data_hash: str
    split_hash: str
    library_versions: dict[str, str]
    input_ranges: dict[str, tuple[float, float]]
    created_utc: str
    metrics: dict[str, Any] = {}


# ---------- protocols ----------
@runtime_checkable
class TemperaturePredictor(Protocol):
    """Action-conditioned next-step zone temperature. Physics reference and ML models implement
    it. Must raise contracts.errors.IncompatibleModelError on feature/timestep mismatch."""

    feature_names: tuple[str, ...]

    def predict(self, rows: pd.DataFrame) -> np.ndarray: ...


@runtime_checkable
class AirPredictor(Protocol):
    """One-step physical forecast of RH and CO2 (implemented by physics, used by controllers)."""

    def next_air(self, zone: Zone, temperature_next_c: float, rh_pct: float, co2_ppm: float,
                 occupancy: int, airflow_m3_s: float, outdoor: WeatherRow,
                 dt_s: float) -> tuple[float, float]:
        """Return (rh_pct, co2_ppm) at end of interval."""
        ...


@runtime_checkable
class ComfortEvaluator(Protocol):
    def evaluate(self, inputs: ComfortInputs, clo: float, met: float) -> ComfortResult: ...


@runtime_checkable
class Controller(Protocol):
    id: str

    def decide(self, observation: Observation, forecast: Forecast,
               scenario: Scenario) -> Decision: ...


@runtime_checkable
class FaultDetector(Protocol):
    def fit(self, healthy_residuals: pd.DataFrame) -> None: ...

    def detect(self, observation: Observation, expected: dict[str, float]) -> list[Alert]:
        """expected maps sensor_id -> reference value; residual = measured - expected."""
        ...


@runtime_checkable
class Simulator(Protocol):
    run_id: str
    scenario: Scenario
    tick: int

    def reset(self) -> Snapshot: ...
    def step(self) -> Snapshot: ...
    def run(self, n_steps: int | None = None) -> RunResult: ...
    def history(self) -> list[Snapshot]: ...
    def summary(self) -> RunSummary: ...
    def inject_fault(self, fault: Fault) -> Snapshot: ...


@dataclass(frozen=True)
class OperationResult:
    artifacts: dict[str, str]
    summary: dict[str, Any]


@runtime_checkable
class Engine(Protocol):
    """Facade the CLI and API call (A6). A7 provides the real implementation in sim/; A6 tests
    with a fake. No business logic in CLI/API. Errors: contracts.errors.*"""

    def create_simulator(self, scenario: Scenario, seed: int, controller: str,
                         model_dir: Path | None = None) -> Simulator: ...
    def simulate(self, scenario: Scenario, controller: str, seed: int, out: Path,
                 model_dir: Path | None = None,
                 forecast_mode: str = "persistence") -> OperationResult: ...
    def dataset(self, scenarios: Sequence[Scenario], seeds: Sequence[int],
                out: Path) -> OperationResult: ...
    def train(self, dataset_dir: Path, models: Sequence[str], out: Path,
              seed: int = 0) -> OperationResult: ...
    def evaluate(self, models_dir: Path, dataset_dir: Path, out: Path) -> OperationResult: ...
    def compare(self, scenario: Scenario, controllers: Sequence[str], seeds: Sequence[int],
                out: Path, models_dir: Path | None = None,
                forecast_mode: str = "persistence") -> OperationResult: ...
    def faults(self, scenario: Scenario, seed: int, out: Path,
               seeds: Sequence[int] | None = None) -> OperationResult: ...
    def check(self, run_dir: Path) -> OperationResult: ...
    def list_models(self, models_root: Path) -> list[ModelMetadata]: ...
