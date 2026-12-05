"""Schedule lookup, cosmetic positions and doorway waypoints. Room assignment is authoritative;
x/z positions are visual only (the frontend mirrors waypoints purely visually)."""
from __future__ import annotations

import numpy as np

from energytwin.contracts import OccupantState, Scenario, Zone

MARGIN_M = 0.3  # keep dots off the walls


def zone_at(occupant, tick: int) -> str | None:
    """Zone of the half-open interval [start_tick, end_tick) containing tick, else None."""
    return next((s.zone_id for s in occupant.schedule if s.start_tick <= tick < s.end_tick), None)


def outside_position(scenario: Scenario) -> tuple[float, float]:
    """Fixed spot 1 m beyond the building's min-x/min-z corner, used for absent occupants."""
    return (min(z.x_m for z in scenario.zones) - 1.0, min(z.z_m for z in scenario.zones) - 1.0)


def _position(zone: Zone, seed: int, index: int, tick: int) -> tuple[float, float]:
    # Keyed by the stay's start tick so an occupant stays put during one schedule interval.
    rng = np.random.default_rng((seed, index, tick))
    mx, mz = min(MARGIN_M, zone.width_m / 2), min(MARGIN_M, zone.depth_m / 2)
    return (float(rng.uniform(zone.x_m + mx, zone.x_m + zone.width_m - mx)),
            float(rng.uniform(zone.z_m + mz, zone.z_m + zone.depth_m - mz)))


def at_tick(scenario: Scenario, tick: int, seed: int) -> list[OccupantState]:
    out = []
    for i, o in enumerate(scenario.occupants):
        stay = next((s for s in o.schedule if s.start_tick <= tick < s.end_tick), None)
        zid = stay.zone_id if stay else None
        x, z = (_position(scenario.zone(zid), seed, i, stay.start_tick) if stay
                else outside_position(scenario))
        out.append(OccupantState(o.id, zid, x, z, o.clo, o.met))
    return out


def occupancy_counts(scenario: Scenario, tick: int) -> dict[str, int]:
    counts = {z.id: 0 for z in scenario.zones}
    for o in scenario.occupants:
        zid = zone_at(o, tick)
        if zid:
            counts[zid] += 1
    return counts


def waypoints(scenario: Scenario, from_zone: str, to_zone: str) -> list[tuple[float, float]]:
    """[centre of from_zone, midpoint of the shared wall segment, centre of to_zone].
    Raises ValueError if the rectangles do not share a wall segment of positive length."""
    a, b = scenario.zone(from_zone), scenario.zone(to_zone)
    ca = (a.x_m + a.width_m / 2, a.z_m + a.depth_m / 2)
    cb = (b.x_m + b.width_m / 2, b.z_m + b.depth_m / 2)
    eps = 1e-9
    z_lo, z_hi = max(a.z_m, b.z_m), min(a.z_m + a.depth_m, b.z_m + b.depth_m)
    x_lo, x_hi = max(a.x_m, b.x_m), min(a.x_m + a.width_m, b.x_m + b.width_m)
    door = None
    if z_hi - z_lo > eps:  # vertical shared wall
        for xa, xb in ((a.x_m + a.width_m, b.x_m), (a.x_m, b.x_m + b.width_m)):
            if abs(xa - xb) < eps:
                door = (xa, (z_lo + z_hi) / 2)
    if door is None and x_hi - x_lo > eps:  # horizontal shared wall
        for za, zb in ((a.z_m + a.depth_m, b.z_m), (a.z_m, b.z_m + b.depth_m)):
            if abs(za - zb) < eps:
                door = ((x_lo + x_hi) / 2, za)
    if door is None:
        raise ValueError(f"zones {from_zone} and {to_zone} share no wall")
    return [ca, door, cb]
