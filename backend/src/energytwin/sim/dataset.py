"""Training-data generation (spec 04 "Datasets", ADR-010): independent scenario families,
varied safe actuator actions, explicit train/validation/test assignment. All data is synthetic."""
from __future__ import annotations

import zlib
from collections.abc import Sequence
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from energytwin.contracts import InvalidInputError, Scenario, ZoneAction, zone_feature_row
from energytwin.contracts.constants import DT_S
from energytwin.contracts.features import PV_FEATURE_COLUMNS, PV_TARGET, TARGET
from energytwin.ml import make_split, write_dataset
from energytwin.occupants import occupancy_counts, vary_scenario
from energytwin.physics import advance, initial_state, pv_ac_power_w

GENERATOR = ("energytwin.sim.dataset v1: physics rollouts under random held (4-12 tick) "
             "heating/cooling/idle actions and random airflow; per-family seeded schedule "
             "(vary_scenario), weather offset/scale, outdoor RH profile, UA and C within +-20%, initial temperature")


def make_family_member(base: Scenario, seed: int) -> Scenario:
    """Independent scenario family member: schedule variation + weather/thermal variation.
    Every third seed keeps the base schedule so training covers its full occupancy (e.g. all
    occupants in the lounge at lunch); varied schedules alone never reach it (D12)."""
    sc = base if seed % 3 == 0 else vary_scenario(base, seed)
    rng = np.random.default_rng((seed, 11, zlib.crc32(base.id.encode())))
    t_off, t_scale = rng.uniform(-4.0, 4.0), rng.uniform(0.8, 1.2)
    g_scale = rng.uniform(0.7, 1.3)
    mean_t = float(np.mean([w.temperature_c for w in sc.weather]))
    # outdoor RH: seeded daily level (30-90 %) with a diurnal swing anti-correlated with T
    rh_mean, rh_k = rng.uniform(40.0, 80.0), rng.uniform(1.0, 3.0)
    t_std = float(np.std([w.temperature_c for w in sc.weather])) or 1.0
    weather = tuple(w.model_copy(update={
        "rh_pct": float(np.clip(rh_mean - rh_k * 10.0 * (w.temperature_c - mean_t) / t_std, 5.0, 100.0)),
        "temperature_c": mean_t + t_scale * (w.temperature_c - mean_t) + t_off,
        "facade_irradiance_w_m2": w.facade_irradiance_w_m2 * g_scale,
        "pv_irradiance_w_m2": w.pv_irradiance_w_m2 * g_scale}) for w in sc.weather)
    zones = tuple(z.model_copy(update={
        "ua_ext_w_k": z.ua_ext_w_k * rng.uniform(0.8, 1.2),
        "capacitance_j_k": z.capacitance_j_k * rng.uniform(0.8, 1.2),
        "initial_temperature_c": z.initial_temperature_c + rng.uniform(-3.0, 3.0)})
        for z in sc.zones)
    return Scenario.model_validate(sc.model_copy(update={"weather": weather,
                                                         "zones": zones}).model_dump())


def _rollout(sc: Scenario, seed: int, rng) -> tuple[list[dict], list[dict]]:
    t0 = datetime.fromisoformat(sc.start_utc.replace("Z", "+00:00"))
    state, rows, pv_rows = initial_state(sc), [], []
    prev = {z.id: state.zones[z.id].temperature_c for z in sc.zones}
    hold = {z.id: 0 for z in sc.zones}
    act = {z.id: ZoneAction(0.0, 0.0) for z in sc.zones}
    for t in range(sc.steps):
        w, occ = sc.weather[t], occupancy_counts(sc, t)
        for z in sc.zones:
            if hold[z.id] <= 0:  # new held action: heat / cool / idle, random airflow in bounds
                mode = rng.choice(["heat", "cool", "idle"], p=[0.35, 0.35, 0.3])
                p = {"heat": z.heating_capacity_w, "cool": -z.cooling_capacity_w, "idle": 0.0}[mode]
                # exact capacity / airflow limits are drawn often: controllers query those
                # candidates, and the OOD gate rejects anything outside the training range
                frac = 0.0 if mode == "idle" else (1.0 if rng.random() < 0.25 else rng.uniform(0.1, 1.0))
                flow = z.max_airflow_m3_s * rng.choice([0.0, 1.0, rng.uniform(0.0, 1.0)],
                                                       p=[0.15, 0.15, 0.7])
                act[z.id] = ZoneAction(p * frac, flow)
                hold[z.id] = int(rng.integers(4, 13))
            hold[z.id] -= 1
        res = advance(sc, state, act, w, occ, DT_S)
        temps = {zid: s.temperature_c for zid, s in state.zones.items()}
        ts = (t0 + timedelta(seconds=t * DT_S)).strftime("%Y-%m-%dT%H:%M:%SZ")
        for z in sc.zones:
            s, a = state.zones[z.id], res.applied_actions[z.id]
            f = zone_feature_row(sc, z.id, s.temperature_c, prev[z.id], s.rh_pct, s.co2_ppm, w,
                                 occ[z.id], a.hvac_thermal_w, a.airflow_m3_s, temps)
            rows.append({"scenario_id": sc.id, "seed": seed, "tick": t, "timestamp_utc": ts,
                         "zone_id": z.id, "season": sc.season, **f,
                         TARGET: res.state.zones[z.id].temperature_c})
        prev = temps
        pv_rows.append({"scenario_id": sc.id, "seed": seed, "tick": t, "season": sc.season,
                        "pv_irradiance_w_m2": w.pv_irradiance_w_m2,
                        "outdoor_temperature_c": w.temperature_c, "wind_m_s": w.wind_m_s,
                        PV_TARGET: pv_ac_power_w(w.pv_irradiance_w_m2, w.temperature_c,
                                                 sc.pv.panel_count, sc.pv.inverter_efficiency)})
        state = res.state
    return rows, pv_rows


def assign_split(group_keys: Sequence[str], seeds: Sequence[int]) -> dict[str, list[str]]:
    """Deterministic seed-level assignment (all scenarios of a seed share a split): seeds are
    permuted with a fixed RNG, ~20% test, ~20% validation, rest train."""
    uniq = sorted(set(seeds))
    if len(uniq) < 3:
        raise InvalidInputError("need at least 3 distinct seeds for a train/validation/test split")
    order = [uniq[i] for i in np.random.default_rng(0).permutation(len(uniq))]
    n_te = n_va = max(1, round(0.2 * len(uniq)))
    which = {s: "test" for s in order[:n_te]} | {s: "validation" for s in order[n_te:n_te + n_va]}
    out: dict[str, list[str]] = {"train": [], "validation": [], "test": []}
    for g in group_keys:
        out[which.get(int(g.rsplit(":", 1)[1]), "train")].append(g)
    return out


def generate_dataset(scenarios: Sequence[Scenario], seeds: Sequence[int], out: Path) -> dict:
    if not scenarios or not seeds:
        raise InvalidInputError("need at least one scenario and one seed")
    rows, pv_rows, keys = [], [], []
    for base in scenarios:
        for seed in seeds:
            sc = make_family_member(base, seed)
            rng = np.random.default_rng((seed, 13, zlib.crc32(base.id.encode())))
            r, p = _rollout(sc, seed, rng)
            rows += r
            pv_rows += p
            keys.append(f"{sc.id}:{seed}")
    df, pv = pd.DataFrame(rows), pd.DataFrame(pv_rows)
    split = make_split(df, assignment=assign_split(keys, seeds))
    meta = {"dt_s": DT_S, "generator": GENERATOR, "synthetic": True,
            "base_scenarios": [s.id for s in scenarios], "seeds": list(seeds),
            "pv_feature_columns": list(PV_FEATURE_COLUMNS), "split_hash": split.split_hash,
            "note": "synthetic simulator data; surrogate accuracy only, no real-building claim"}
    manifest = write_dataset(out, df, pv, meta)
    split.save(Path(out) / "split.json")
    return {"manifest": manifest, "split": split}
