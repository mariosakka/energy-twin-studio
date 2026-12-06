"""Simulation: authoritative step loop (spec 02-architecture "Run step"), implements Simulator.

Snapshot tick k describes interval k-1 and the end state at k*dt. Occupants and comfort entries in
snapshot k are those present during interval k-1 (the people who experienced the end state), so
zone occupant_ids, comfort and occupant list are mutually consistent; tick 0 uses schedule tick 0.
"""
from __future__ import annotations

import logging
import uuid
from collections.abc import Callable, Sequence
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path

from energytwin.contracts import (
    CONTROLLER_IDS,
    Alert,
    Controller,
    Decision,
    Fault,
    Forecast,
    InvalidInputError,
    MissingArtifactError,
    Observation,
    RunResult,
    RunSummary,
    Scenario,
    Snapshot,
    validate_fault,
)
from energytwin.contracts.constants import DT_S
from energytwin.contracts.snapshot import (
    AlertSnapshot,
    ComfortEntry,
    DecisionSnapshot,
    EnergyInterval,
    OccupantSnapshot,
    ZoneSnapshot,
)
from energytwin.control import FixedThermostat, make_controller
from energytwin.faults import DEFAULT_NOISE, observe, pv_derate_fraction
from energytwin.occupants import (
    PmvComfortEvaluator,
    at_tick,
    comfort_metrics,
    default_inputs,
    occupancy_counts,
)
from energytwin.physics import (
    PhysicsAirPredictor,
    PhysicsTemperaturePredictor,
    advance,
    initial_state,
)

log = logging.getLogger(__name__)
ML_CONTROLLERS = ("linear", "rf", "mlp")
FORECAST_MODES = ("persistence", "perfect")


class CachedComfort:
    """Memoizes PMV by exact inputs: identical (T, RH, clo, met) recur across occupants/ticks and
    the library call costs ~2 ms. Numerically identical to the wrapped evaluator."""

    def __init__(self) -> None:
        self._inner, self._cache = PmvComfortEvaluator(), {}

    def evaluate(self, inputs, clo, met):
        key = (inputs, clo, met)
        if key not in self._cache:
            self._cache[key] = self._inner.evaluate(inputs, clo, met)
        return self._cache[key]


def build_controller_factory(controller_id: str, models_dir: Path | None,
                             fallback_to_physics: bool = False) -> tuple[Callable[[], Controller], dict]:
    """Return (factory of fresh controllers, model info). ML models are loaded once. A missing
    model raises MissingArtifactError; only an explicit fallback flag substitutes the physics
    predictor (logged, and recorded in info["fallback"])."""
    if controller_id not in CONTROLLER_IDS:
        raise InvalidInputError(f"unknown controller {controller_id}",
                                {"allowed": list(CONTROLLER_IDS)})
    if controller_id == "fixed":
        return FixedThermostat, {}
    air, comfort, phys = PhysicsAirPredictor(), CachedComfort(), PhysicsTemperaturePredictor()
    if controller_id in ("pmv", "physics"):
        return (lambda: make_controller(controller_id, phys, air, comfort)), {}
    from energytwin.ml import load_model

    info: dict = {}
    predictor, fb = None, (phys if fallback_to_physics else None)
    try:
        if models_dir is None:
            raise MissingArtifactError(f"controller {controller_id} needs a models directory")
        path = Path(models_dir) / controller_id
        if not (path / "metadata.json").exists():
            raise MissingArtifactError(f"model {controller_id} not found in {models_dir}")
        predictor = load_model(path, dt_s=DT_S)
        info = {"model_id": predictor.metadata.model_id, "data_hash": predictor.metadata.data_hash,
                "split_hash": predictor.metadata.split_hash,
                "model_file": str(path / "model.joblib")}
    except MissingArtifactError as exc:
        if not fallback_to_physics:
            raise
        log.warning("model for %s unavailable (%s); EXPLICIT fallback to physics predictor",
                    controller_id, exc.message)
        predictor, info = phys, {"fallback": f"physics predictor ({exc.message})"}
    return (lambda: make_controller(controller_id, predictor, air, comfort, fb)), info


class Simulation:
    def __init__(self, scenario: Scenario, seed: int, controller_id: str,
                 models_dir: Path | None = None, run_id: str | None = None,
                 forecast_mode: str = "persistence", fallback_to_physics: bool = False,
                 detector=None, expected: Sequence[dict[str, float]] | None = None,
                 sensor_noise: dict[str, float] | None = DEFAULT_NOISE):
        if forecast_mode not in FORECAST_MODES:
            raise InvalidInputError(f"forecast_mode must be one of {FORECAST_MODES}")
        self.scenario, self.seed, self.controller_id = scenario, seed, controller_id
        self.forecast_mode, self.detector, self.expected = forecast_mode, detector, expected
        self.sensor_noise = sensor_noise  # None/{} = noiseless observations (exact-value tests)
        self.run_id = run_id or f"run-{uuid.uuid4().hex[:10]}"
        self._factory, self.model_info = build_controller_factory(
            controller_id, models_dir, fallback_to_physics)
        self._comfort = CachedComfort()
        self._t0 = datetime.fromisoformat(scenario.start_utc.replace("Z", "+00:00"))
        self.reset()

    # ---- helpers ----
    def _ts(self, tick: int) -> str:
        return (self._t0 + timedelta(seconds=tick * DT_S)).strftime("%Y-%m-%dT%H:%M:%SZ")

    @property
    def _faults(self) -> list[Fault]:
        return list(self.scenario.faults) + self.injected

    def _observe(self) -> Observation:
        prev = self.states[-2] if len(self.states) > 1 else None
        pv = self.pv_ac[-1] if self.pv_ac else 0.0
        return observe(self.states[-1], self.tick, self.scenario, pv, self._faults, prev,
                       self.sensor_noise, self.seed)

    def _alerts(self, obs: Observation) -> list[Alert]:
        if self.detector is None or self.expected is None:
            return []
        return self.detector.detect(obs, self.expected[obs.tick])

    def _forecast(self, t: int) -> Forecast:
        sc = self.scenario
        w = sc.weather[t] if self.forecast_mode == "perfect" else sc.weather[max(t - 1, 0)]
        return Forecast(w, occupancy_counts(sc, t),
                        "perfect+known_schedule" if self.forecast_mode == "perfect"
                        else "persistence+known_schedule")

    def _snapshot(self, decision: Decision | None, energy: EnergyInterval, alerts: list[Alert],
                  actions) -> Snapshot:
        sc, k, state, obs = self.scenario, self.tick, self.states[-1], self.obs
        occ_tick = max(k - 1, 0)
        occs = at_tick(sc, occ_tick, self.seed)
        zone_occ: dict[str, list[str]] = {z.id: [] for z in sc.zones}
        zone_comfort: dict[str, list[ComfortEntry]] = {z.id: [] for z in sc.zones}
        occ_snaps = []
        for o in occs:
            pmv = ppd = None
            valid = False
            if o.zone_id is not None:
                zs, z = state.zones[o.zone_id], sc.zone(o.zone_id)
                r = self._comfort.evaluate(default_inputs(zs.temperature_c, zs.rh_pct, z),
                                           o.clo, o.met)
                pmv, ppd, valid = r.pmv, r.ppd, r.valid
                zone_occ[o.zone_id].append(o.id)
                zone_comfort[o.zone_id].append(ComfortEntry(occupant_id=o.id, pmv=pmv, ppd=ppd,
                                                            valid=valid))
                if k >= 1:
                    self._records.append({"occupant_id": o.id, "pmv": pmv, "valid": valid,
                                          "co2_ppm": zs.co2_ppm})
            occ_snaps.append(OccupantSnapshot(id=o.id, zone_id=o.zone_id, x_m=o.x_m, z_m=o.z_m,
                                              pmv=pmv, ppd=ppd, valid=valid))
            if k >= 1:
                self._occ_rows.append({"tick": k, "occupant_id": o.id, "zone_id": o.zone_id,
                                       "pmv": pmv, "ppd": ppd, "valid": valid})
        zones = {}
        for z in sc.zones:
            zs, zo = state.zones[z.id], obs.zones[z.id]
            a = actions.get(z.id) if actions else None
            zones[z.id] = ZoneSnapshot(
                temperature_c=zs.temperature_c, rh_pct=zs.rh_pct, co2_ppm=zs.co2_ppm,
                observed_temperature_c=zo.temperature_c, observed_rh_pct=zo.rh_pct,
                observed_co2_ppm=zo.co2_ppm, occupant_ids=zone_occ[z.id],
                hvac_thermal_w=a.hvac_thermal_w if a else 0.0,
                airflow_m3_s=a.airflow_m3_s if a else 0.0, comfort=zone_comfort[z.id])
        d = decision
        dsnap = (DecisionSnapshot(controller=d.controller, reason=d.reason, feasible=d.feasible,
                                  candidates=d.candidates, predicted_temperature_c={
                                      k_: float(v) for k_, v in d.predicted_temperature_c.items()},
                                  fallback=d.fallback)
                 if d else DecisionSnapshot(controller=self.controller_id,
                                            reason="initial state", feasible=True, candidates=0,
                                            predicted_temperature_c={}, fallback=None))
        return Snapshot(run_id=self.run_id, tick=k, timestamp_utc=self._ts(k), zones=zones,
                        occupants=occ_snaps, energy=energy, decision=dsnap,
                        alerts=[AlertSnapshot(sensor_id=a.sensor_id, tick=a.tick, score=a.score,
                                              reason=a.reason) for a in alerts])

    # ---- Simulator ----
    def reset(self) -> Snapshot:
        self.controller = self._factory()
        self.tick = 0
        self.injected: list[Fault] = []
        self.states = [initial_state(self.scenario)]
        self.applied: list = []  # per interval, after actuator limits
        self.pv_ac: list[float] = []  # per interval actual PV AC W
        self.decisions: list[Decision] = []
        self.alerts: list[Alert] = []
        self.observations: list[Observation] = []
        self.energies: list[EnergyInterval] = []
        self._records: list[dict] = []
        self._occ_rows: list[dict] = []
        self.fallback_ticks = 0
        self.obs = self._observe()
        self.observations.append(self.obs)
        al = self._alerts(self.obs)
        self.alerts += al
        self._hist = [self._snapshot(None, EnergyInterval(), al, None)]
        return self._hist[0]

    def step(self) -> Snapshot:
        sc, t = self.scenario, self.tick
        if t >= sc.steps:
            raise InvalidInputError("run finished: no steps left", {"steps": sc.steps})
        w, occ = sc.weather[t], occupancy_counts(sc, t)
        dec = self.controller.decide(self.obs, self._forecast(t), sc)
        dec = replace(dec, diagnostics={**dec.diagnostics, "forecast_mode": self.forecast_mode})
        res = advance(sc, self.states[-1], dec.actions, w, occ, DT_S,
                      pv_derate=pv_derate_fraction(self._faults, t))
        self.decisions.append(dec)
        if dec.fallback and "fallback_predictor" in dec.fallback:
            self.fallback_ticks += 1
        self.states.append(res.state)
        self.applied.append(res.applied_actions)
        self.pv_ac.append(res.pv_ac_w)
        self.energies.append(res.energy)
        self.tick = t + 1
        self.obs = self._observe()
        self.observations.append(self.obs)
        al = self._alerts(self.obs)
        self.alerts += al
        snap = self._snapshot(dec, res.energy, al, res.applied_actions)
        self._hist.append(snap)
        return snap

    def run(self, n_steps: int | None = None) -> RunResult:
        n = self.scenario.steps - self.tick if n_steps is None else n_steps
        for _ in range(n):
            self.step()
        return RunResult(self.run_id, self.history(), self.summary(), list(self.decisions),
                         list(self.alerts))

    def history(self) -> list[Snapshot]:
        return list(self._hist)

    def summary(self) -> RunSummary:
        e = self.energies
        return RunSummary(
            total_load_kwh=sum(x.load_kwh for x in e), hvac_kwh=sum(x.hvac_kwh for x in e),
            pv_kwh=sum(x.pv_kwh for x in e), import_kwh=sum(x.import_kwh for x in e),
            export_kwh=sum(x.export_kwh for x in e), cost=sum(x.cost for x in e),
            peak_kw=max((x.peak_interval_kw for x in e), default=0.0),
            **comfort_metrics(self._records))

    def inject_fault(self, fault: Fault) -> Snapshot:
        try:
            validate_fault(fault, self.scenario)
        except ValueError as exc:
            raise InvalidInputError(str(exc)) from exc
        self.injected.append(fault)
        self.obs = self._observe()  # the next decision sees the fault; history is not rewritten
        return self._hist[-1]
