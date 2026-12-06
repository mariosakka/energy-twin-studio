"""Shared one-step optimizer (spec 04, Control policies). Course: Lab 9 pp 24 (reactive/predictive).

Per zone, candidates = season-applicable HVAC levels x airflow {min required, midpoint, max}.
Zones are swept in sorted-ID order. Neighbor temperatures come from the observation, so each zone's
choice is a local optimum given observed neighbors, not a global multi-zone optimum.
Lexicographic choice: feasible first, then min predicted electricity (kWh), then candidate index.
If nothing is feasible: min normalized aggregate violation, then energy, then index.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from energytwin.contracts import (
    AirPredictor,
    ComfortEvaluator,
    ComfortInputs,
    Decision,
    Forecast,
    IncompatibleModelError,
    Observation,
    Scenario,
    TemperaturePredictor,
    ZoneAction,
    min_ventilation_m3_s,
    zone_feature_row,
)
from energytwin.contracts.constants import (
    AIR_VELOCITY_M_S,
    CO2_LIMIT_PPM,
    COP_COOL,
    COP_HEAT,
    DT_S,
    FAN_W_PER_M3_S,
    FIXED_SETPOINT_C,
    HVAC_LEVELS,
    PMV_BAND,
)

_EPS = 1e-9
# ADR-020 (illustrative assumption): vacant-zone setback band on T_next and pre-conditioning horizon.
SETBACK_MIN_WINTER_C = 16.0
SETBACK_MAX_SUMMER_C = 28.0
PRECONDITION_TICKS = 4


@dataclass(frozen=True)
class Candidate:
    index: int
    hvac_w: float
    airflow: float


def present_profiles(scenario: Scenario, zone_id: str, tick: int) -> list:
    """Occupant profiles whose schedule places them in the zone at tick (static schedule)."""
    return [o for o in scenario.occupants
            if any(s.zone_id == zone_id and s.start_tick <= tick < s.end_tick for s in o.schedule)]


def candidates(scenario: Scenario, zone_id: str, occupancy: int) -> tuple[list[Candidate], float]:
    """Winter: heating levels (0, 50, 100 %) of heating capacity; summer: cooling levels only."""
    z = scenario.zone(zone_id)
    if scenario.season == "winter":
        powers = [lv * z.heating_capacity_w for lv in HVAC_LEVELS if lv >= 0]
    else:
        powers = [lv * z.cooling_capacity_w for lv in HVAC_LEVELS if lv <= 0]
    required = min(min_ventilation_m3_s(z.floor_area_m2, occupancy), z.max_airflow_m3_s)
    flows = sorted({required, (required + z.max_airflow_m3_s) / 2, z.max_airflow_m3_s})
    out = [Candidate(i, p, f) for i, (p, f) in enumerate((p, f) for p in powers for f in flows)]
    return out, required


def electricity_kwh(hvac_w: float, airflow: float) -> float:
    cop = COP_HEAT if hvac_w >= 0 else COP_COOL
    return (abs(hvac_w) / cop + FAN_W_PER_M3_S * airflow) * DT_S / 3.6e6


def optimize(controller_id: str, obs: Observation, forecast: Forecast, scenario: Scenario,
             predictor: TemperaturePredictor, air: AirPredictor, comfort: ComfortEvaluator,
             reason_prefix: str = "one-step predictive optimization", *,
             occupancy_tick: int | None = None, precondition: bool = False) -> Decision:
    """obs must be complete (no None). Raises IncompatibleModelError if predictor flags rows.

    occupancy_tick: tick whose schedule gives the occupant profiles (default obs.tick; pmv passes
    obs.tick - 1 = sensed presence). precondition: a zone vacant now with occupants scheduled in
    the next PRECONDITION_TICKS ticks is held to their PMV band (static schedule only)."""
    occ_tick = obs.tick if occupancy_tick is None else occupancy_tick
    temps = {z: v.temperature_c for z, v in obs.zones.items()}
    actions: dict[str, ZoneAction] = {}
    predicted: dict[str, float] = {}
    diag: dict[str, dict] = {}
    n_cand = 0
    all_feasible = True
    for zid in sorted(scenario.zone_ids):
        z = scenario.zone(zid)
        o = obs.zones[zid]
        occ = forecast.occupancy.get(zid, 0)
        cands, required = candidates(scenario, zid, occ)
        n_cand += len(cands)
        prev = obs.previous_temperature_c.get(zid)
        prev = o.temperature_c if prev is None else prev
        rows = pd.DataFrame([zone_feature_row(
            scenario, zid, o.temperature_c, prev, o.rh_pct, o.co2_ppm, forecast.weather, occ,
            c.hvac_w, c.airflow, temps) for c in cands])
        flagged = getattr(predictor, "out_of_domain", None)
        if flagged is not None and np.any(flagged(rows)):
            raise IncompatibleModelError(f"out-of-domain candidates in zone {zid}")
        t_next = np.asarray(predictor.predict(rows), dtype=float)
        profiles = present_profiles(scenario, zid, occ_tick) if occ > 0 else []
        mode = "occupied" if occ > 0 else "setback"
        if occ == 0 and precondition:
            for k in range(1, PRECONDITION_TICKS + 1):
                profiles = present_profiles(scenario, zid, obs.tick + k)
                if profiles:
                    mode = f"preconditioning (arrival in {k} ticks)"
                    break
        scored = []
        for c, t in zip(cands, t_next, strict=False):
            rh, co2 = air.next_air(z, float(t), o.rh_pct, o.co2_ppm, occ, c.airflow,
                                   forecast.weather, DT_S)
            viol, pmvs = 0.0, []
            if occ == 0 and not profiles:  # setback band as a feasibility constraint
                if scenario.season == "winter":
                    viol += max(0.0, SETBACK_MIN_WINTER_C - float(t)) / SETBACK_MIN_WINTER_C
                else:
                    viol += max(0.0, float(t) - SETBACK_MAX_SUMMER_C) / SETBACK_MAX_SUMMER_C
            if occ > 0 or profiles:
                for p in profiles:
                    r = comfort.evaluate(ComfortInputs(float(t), float(t) + z.radiant_offset_c,
                                                       rh, AIR_VELOCITY_M_S), p.clo, p.met)
                    pmvs.append(r.pmv if r.valid else None)
                    if not r.valid or r.pmv is None:
                        # invalid PMV is never comfortable and is ranked worse than any valid PMV
                        # (max valid violation is 3 at |PMV|=2) plus a distance-to-setpoint
                        # gradient (A7 integration fix: a flat 1.0 made "invalid" look better than
                        # a valid cold PMV and left the zone unheated)
                        viol += 5.0 + abs(float(t) - FIXED_SETPOINT_C[scenario.season]) / 10.0
                    else:
                        viol += max(0.0, PMV_BAND[0] - r.pmv, r.pmv - PMV_BAND[1]) / PMV_BAND[1]
                if occ > 0:
                    viol += max(0.0, co2 - CO2_LIMIT_PPM) / CO2_LIMIT_PPM
                    if c.airflow < required - _EPS:
                        viol += (required - c.airflow) / required
            scored.append((viol > _EPS, viol, electricity_kwh(c.hvac_w, c.airflow), c.index,
                           c, float(t), co2, pmvs))
        feasible_set = [s for s in scored if not s[0]]
        feasible = bool(feasible_set)
        best = min(feasible_set, key=lambda s: (s[2], s[3])) if feasible else \
            min(scored, key=lambda s: (s[1], s[2], s[3]))
        c = best[4]
        actions[zid] = ZoneAction(c.hvac_w, c.airflow)
        predicted[zid] = best[5]
        all_feasible &= feasible
        diag[zid] = {"candidate_index": c.index, "feasible": feasible, "violation": best[1],
                     "predicted_pmv": best[7], "predicted_co2_ppm": best[6],
                     "energy_kwh": best[2], "min_airflow_m3_s": required,
                     "n_candidates": len(cands), "mode": mode}
    bad = [z for z, d in diag.items() if not d["feasible"]]
    reason = (f"{reason_prefix}: least-energy feasible candidate" if all_feasible else
              f"{reason_prefix}: INFEASIBLE in {bad}; minimized normalized violation")
    return Decision(controller_id, actions, reason, all_feasible, n_cand, predicted,
                    diagnostics={"zones": diag, "forecast_source": forecast.source})
