"""Person-hour comfort aggregates from per-tick per-occupant records (dt = 900 s)."""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping

from energytwin.contracts.constants import CO2_LIMIT_PPM, DT_S, PMV_BAND

H = DT_S / 3600.0


def comfort_metrics(records: Iterable[Mapping]) -> dict:
    """records: one per occupied occupant-tick with keys occupant_id, pmv, valid, co2_ppm.
    Each occupant-tick is exactly one of comfortable (valid, |PMV|<=0.5), violation (valid,
    |PMV|>0.5) or invalid; invalid is never comfortable. Returns RunSummary comfort fields."""
    occupied = violation = invalid = co2 = 0
    per_occ: dict[str, int] = defaultdict(int)
    for r in records:
        occupied += 1
        if not r["valid"] or r["pmv"] is None:
            invalid += 1
        elif not PMV_BAND[0] <= r["pmv"] <= PMV_BAND[1]:
            violation += 1
            per_occ[r["occupant_id"]] += 1
        co2 += r["co2_ppm"] > CO2_LIMIT_PPM
    return {
        "occupied_person_hours": occupied * H,
        "comfort_violation_person_hours": violation * H,
        "invalid_comfort_person_hours": invalid * H,
        "comfort_fraction": (occupied - violation - invalid) / occupied if occupied else None,
        "co2_violation_person_hours": co2 * H,
        "worst_profile_violation_hours": max(per_occ.values(), default=0) * H,
    }
