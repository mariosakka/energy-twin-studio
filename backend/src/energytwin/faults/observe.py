"""Sensor-fault observation adapter (ADR-014). Faults touch only the named sensor channel."""
from __future__ import annotations

import zlib
from collections.abc import Mapping, Sequence

import numpy as np

from energytwin.contracts import (
    PV_SENSOR_ID,
    SENSOR_CHANNELS,
    BuildingState,
    Fault,
    Observation,
    Scenario,
    ZoneObservation,
)

# Gaussian measurement noise (ADR-021): sigma per channel; pv_power_w is relative to the reading.
DEFAULT_NOISE = {"temperature_c": 0.1, "rh_pct": 1.0, "co2_ppm": 10.0, "pv_power_w": 0.01}


def _noisy(value: float, sensor_id: str, tick: int, noise: Mapping[str, float] | None,
           seed: int) -> float:
    """Deterministic per (seed, tick, sensor); never touches the global RNG."""
    if not noise:
        return value
    ch = sensor_id.rsplit(".", 1)[-1]
    sigma = noise.get("pv_power_w", 0.0) * abs(value) if sensor_id == PV_SENSOR_ID         else noise.get(ch, 0.0)
    z = np.random.default_rng([seed, tick, zlib.crc32(sensor_id.encode())]).standard_normal()
    return value + float(z) * sigma


def _apply(value: float | None, sensor_id: str, tick: int, faults: Sequence[Fault],
           noise: Mapping[str, float] | None = None, seed: int = 0) -> float | None:
    if value is not None:
        value = _noisy(value, sensor_id, tick, noise, seed)
    for f in faults:
        if f.sensor_id != sensor_id or f.kind == "pv_derate" or not f.active(tick):
            continue
        if f.kind == "dropout":
            return None
        if value is None:
            continue
        value = value + f.value if f.kind == "offset" else f.value
    return value


def observe(state: BuildingState, tick: int, scenario: Scenario, pv_ac_w: float,
            faults: Sequence[Fault] | None = None,
            previous_state: BuildingState | None = None,
            noise: Mapping[str, float] | None = None, seed: int = 0) -> Observation:
    """Truth -> sensor readings (noise first, then faults: stuck = exact value, dropout = None).
    faults defaults to scenario.faults. previous_state (optional) fills
    previous_temperature_c via the same sensor (faults active at tick-1)."""
    fl = scenario.faults if faults is None else faults
    zones = {zid: ZoneObservation(*(_apply(getattr(zs, ch), f"{zid}.{ch}", tick, fl, noise, seed)
                                    for ch in SENSOR_CHANNELS))
             for zid, zs in state.zones.items()}
    prev = {} if previous_state is None else {
        zid: _apply(zs.temperature_c, f"{zid}.temperature_c", tick - 1, fl, noise, seed)
        for zid, zs in previous_state.zones.items()}
    return Observation(tick, zones, _apply(pv_ac_w, PV_SENSOR_ID, tick, fl, noise, seed), prev)


def pv_derate_fraction(faults: Sequence[Fault], tick: int) -> float:
    """Fraction of actual PV generation lost at tick (sum of active pv_derate, capped at 1)."""
    return min(1.0, sum(f.value for f in faults if f.kind == "pv_derate" and f.active(tick)))
