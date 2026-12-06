"""Controllers: fixed thermostat, predictive optimizers, PMV one-step adaptive (spec 04)."""
from __future__ import annotations

import logging
from dataclasses import replace

from energytwin.contracts import (
    AirPredictor,
    ComfortEvaluator,
    Controller,
    Decision,
    Forecast,
    IncompatibleModelError,
    MissingArtifactError,
    Observation,
    Scenario,
    TemperaturePredictor,
    ZoneAction,
    ZoneObservation,
    min_ventilation_m3_s,
)
from energytwin.contracts.constants import FIXED_DEADBAND_C, FIXED_GAIN_W_K, FIXED_SETPOINT_C

from .optimizer import optimize, present_profiles

log = logging.getLogger(__name__)


class _Holder:
    """Replaces dropped-out (None) readings by the last valid value the controller itself saw;
    before any valid reading, by the scenario's initial value. Never reads truth."""

    def __init__(self) -> None:
        self._last: dict[tuple[str, str], float] = {}

    def complete(self, obs: Observation, scenario: Scenario) -> tuple[Observation, list[str]]:
        held: list[str] = []
        zones: dict[str, ZoneObservation] = {}
        for zid, zo in obs.zones.items():
            z = scenario.zone(zid)
            init = {"temperature_c": z.initial_temperature_c, "rh_pct": z.initial_rh_pct,
                    "co2_ppm": z.initial_co2_ppm}
            vals = {}
            for ch in init:
                v = getattr(zo, ch)
                if v is None:
                    v = self._last.get((zid, ch), init[ch])
                    held.append(f"{zid}.{ch}")
                else:
                    self._last[(zid, ch)] = v
                vals[ch] = v
            zones[zid] = ZoneObservation(**vals)
        return replace(obs, zones=zones), held


def _with_dropout(d: Decision, held: list[str]) -> Decision:
    if not held:
        return d
    note = "sensor_dropout: held last valid " + ",".join(held)
    return replace(d, fallback=note if d.fallback is None else f"{d.fallback}; {note}",
                   reason=d.reason + " [dropout held]")


class FixedThermostat:
    """Proportional thermostat: winter heat toward 22 C, summer cool toward 24 C. Acts only when
    outside the deadband (T < sp - 0.5 heating; T > sp + 0.5 cooling); power = 1000 W/K * error,
    clamped to capacity. Airflow = minimum ventilation rule for forecast occupancy (cap max)."""

    id = "fixed"

    def __init__(self) -> None:
        self._hold = _Holder()

    def decide(self, observation: Observation, forecast: Forecast, scenario: Scenario) -> Decision:
        obs, held = self._hold.complete(observation, scenario)
        sp, acts = FIXED_SETPOINT_C[scenario.season], {}
        for zid in sorted(scenario.zone_ids):
            z, t = scenario.zone(zid), obs.zones[zid].temperature_c
            if scenario.season == "winter":
                p = min(FIXED_GAIN_W_K * (sp - t), z.heating_capacity_w) if t < sp - FIXED_DEADBAND_C else 0.0
            else:
                p = -min(FIXED_GAIN_W_K * (t - sp), z.cooling_capacity_w) if t > sp + FIXED_DEADBAND_C else 0.0
            flow = min(min_ventilation_m3_s(z.floor_area_m2, forecast.occupancy.get(zid, 0)),
                       z.max_airflow_m3_s)
            acts[zid] = ZoneAction(p, flow)
        d = Decision(self.id, acts, f"proportional thermostat, setpoint {sp} C", True,
                     1, {}, diagnostics={})
        return _with_dropout(d, held)


class PredictiveController:
    """One-step predictive optimization (H=1; not full MPC) with injected predictors."""

    reason = "one-step predictive optimization"

    def __init__(self, id: str, predictor: TemperaturePredictor, air: AirPredictor,
                 comfort: ComfortEvaluator, fallback_predictor: TemperaturePredictor | None = None):
        self.id, self.predictor, self.air, self.comfort = id, predictor, air, comfort
        self.fallback_predictor = fallback_predictor
        self._hold = _Holder()

    def _forecast(self, obs: Observation, forecast: Forecast, scenario: Scenario) -> Forecast:
        return forecast

    def _opt_kw(self, obs: Observation) -> dict:
        # schedule-aware controllers (physics/linear/rf/mlp) pre-condition before known arrivals
        return {"precondition": True}

    def decide(self, observation: Observation, forecast: Forecast, scenario: Scenario) -> Decision:
        obs, held = self._hold.complete(observation, scenario)
        fc = self._forecast(obs, forecast, scenario)
        try:
            d = optimize(self.id, obs, fc, scenario, self.predictor, self.air, self.comfort,
                         self.reason, **self._opt_kw(obs))
        except IncompatibleModelError as e:
            if self.fallback_predictor is None:
                raise
            log.warning("%s: predictor unusable (%s); using fallback predictor", self.id, e.message)
            d = optimize(self.id, obs, fc, scenario, self.fallback_predictor, self.air,
                         self.comfort, self.reason, **self._opt_kw(obs))
            d = replace(d, fallback=f"fallback_predictor: {e.message}")
        return _with_dropout(d, held)


class PmvReactiveController(PredictiveController):
    """'One-step adaptive' (ADR-012, ADR-020): same optimizer and physics predictor, but no
    schedule knowledge for the coming interval. Occupancy is what a presence sensor reports now,
    i.e. the realised schedule of the previous interval (tick - 1; nobody at tick 0); weather is
    the persistence forecast the simulator hands every controller. No pre-conditioning."""

    reason = "one-step adaptive"

    def __init__(self, predictor, air, comfort, fallback_predictor=None):
        super().__init__("pmv", predictor, air, comfort, fallback_predictor)

    def _forecast(self, obs: Observation, forecast: Forecast, scenario: Scenario) -> Forecast:
        occ = {z: len(present_profiles(scenario, z, obs.tick - 1)) for z in scenario.zone_ids}
        return Forecast(forecast.weather, occ, f"{forecast.source}+sensed_previous_occupancy")

    def _opt_kw(self, obs: Observation) -> dict:
        return {"occupancy_tick": obs.tick - 1, "precondition": False}


def make_controller(controller_id: str, predictor: TemperaturePredictor | None = None,
                    air: AirPredictor | None = None, comfort: ComfortEvaluator | None = None,
                    fallback_predictor: TemperaturePredictor | None = None) -> Controller:
    if controller_id == "fixed":
        return FixedThermostat()
    if controller_id not in ("pmv", "physics", "linear", "rf", "mlp"):
        raise MissingArtifactError(f"unknown controller {controller_id}")
    if predictor is None or air is None or comfort is None:
        raise MissingArtifactError(f"controller {controller_id} needs predictor, air and comfort")
    if controller_id == "pmv":
        return PmvReactiveController(predictor, air, comfort, fallback_predictor)
    return PredictiveController(controller_id, predictor, air, comfort, fallback_predictor)
