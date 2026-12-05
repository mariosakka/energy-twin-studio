"""Sensor-fault observation adapter (ADR-014). Faults touch only the named sensor channel."""
from __future__ import annotations

from collections.abc import Sequence

from energytwin.contracts import (
    PV_SENSOR_ID,
    SENSOR_CHANNELS,
    BuildingState,
    Fault,
    Observation,
    Scenario,
    ZoneObservation,
)


def _apply(value: float | None, sensor_id: str, tick: int, faults: Sequence[Fault]) -> float | None:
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
            previous_state: BuildingState | None = None) -> Observation:
    """Truth -> sensor readings. faults defaults to scenario.faults. previous_state (optional)
    fills previous_temperature_c via the same sensor (faults active at tick-1)."""
    fl = scenario.faults if faults is None else faults
    zones = {zid: ZoneObservation(*(_apply(getattr(zs, ch), f"{zid}.{ch}", tick, fl)
                                    for ch in SENSOR_CHANNELS))
             for zid, zs in state.zones.items()}
    prev = {} if previous_state is None else {
        zid: _apply(zs.temperature_c, f"{zid}.temperature_c", tick - 1, fl)
        for zid, zs in previous_state.zones.items()}
    return Observation(tick, zones, _apply(pv_ac_w, PV_SENSOR_ID, tick, fl), prev)


def pv_derate_fraction(faults: Sequence[Fault], tick: int) -> float:
    """Fraction of actual PV generation lost at tick (sum of active pv_derate, capped at 1)."""
    return min(1.0, sum(f.value for f in faults if f.kind == "pv_derate" and f.active(tick)))
