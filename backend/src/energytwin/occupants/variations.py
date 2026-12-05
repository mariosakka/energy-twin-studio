"""Seeded schedule variations for experiment/training families."""
from __future__ import annotations

import numpy as np

from energytwin.contracts import Scenario

MAX_SHIFT_TICKS = 2
P_DROP = 0.1
P_EXTEND = 0.1
MAX_EXTEND_TICKS = 4


def vary_scenario(scenario: Scenario, seed: int) -> Scenario:
    """Shift each interval's start/end by up to +-2 ticks, occasionally extend its end by 1-4
    ticks or drop it (never the last remaining one). Intervals are clipped to stay sorted,
    non-overlapping, non-empty and within steps. Id becomes '<id>-s<seed>'; input unchanged."""
    rng = np.random.default_rng((seed, 7))
    occupants = []
    for o in scenario.occupants:
        kept, prev_end = [], 0
        for k, s in enumerate(o.schedule):
            last_chance = k == len(o.schedule) - 1 and not kept
            if rng.random() < P_DROP and not last_chance:
                continue
            start = s.start_tick + int(rng.integers(-MAX_SHIFT_TICKS, MAX_SHIFT_TICKS + 1))
            end = s.end_tick + int(rng.integers(-MAX_SHIFT_TICKS, MAX_SHIFT_TICKS + 1))
            if rng.random() < P_EXTEND:
                end += int(rng.integers(1, MAX_EXTEND_TICKS + 1))
            start, end = max(start, prev_end), min(end, scenario.steps)
            if end <= start:  # collapsed by clipping: keep the original interval if it fits
                start, end = max(s.start_tick, prev_end), min(s.end_tick, scenario.steps)
                if end <= start:
                    continue
            kept.append(s.model_copy(update={"start_tick": start, "end_tick": end}))
            prev_end = end
        occupants.append(o.model_copy(update={"schedule": tuple(kept)}))
    data = scenario.model_copy(update={"id": f"{scenario.id}-s{seed}",
                                       "occupants": tuple(occupants)}).model_dump()
    return Scenario.model_validate(data)
