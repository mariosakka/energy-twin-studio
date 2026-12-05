from pathlib import Path

import pytest

from energytwin.contracts import ComfortInputs, load_scenario
from energytwin.occupants import (
    PmvComfortEvaluator,
    at_tick,
    comfort_metrics,
    occupancy_counts,
    ppd_from_pmv,
    radiant_temperature_c,
    vary_scenario,
    waypoints,
)

FIX = Path(__file__).resolve().parents[3] / "fixtures"
SC = load_scenario(FIX / "winter.json")


def test_schedule_half_open():
    p1 = SC.occupants[0]
    s = p1.schedule[0]
    inside = {o.id: o.zone_id for o in at_tick(SC, s.start_tick, 0)}
    assert inside["p1"] == s.zone_id
    last = {o.id: o.zone_id for o in at_tick(SC, s.end_tick - 1, 0)}
    assert last["p1"] == s.zone_id
    after = {o.id: o.zone_id for o in at_tick(SC, p1.schedule[-1].end_tick, 0)}
    assert after["p1"] is None
    assert {o.id: o.zone_id for o in at_tick(SC, s.start_tick - 1, 0)}["p1"] is None


def test_determinism_and_seed_difference():
    t = SC.occupants[0].schedule[0].start_tick
    assert at_tick(SC, t, 1) == at_tick(SC, t, 1)
    assert at_tick(SC, t, 1) != at_tick(SC, t, 2)


def test_positions_inside_zone_and_counts():
    for t in range(SC.steps):
        for o in at_tick(SC, t, 3):
            if o.zone_id:
                z = SC.zone(o.zone_id)
                assert z.x_m <= o.x_m <= z.x_m + z.width_m and z.z_m <= o.z_m <= z.z_m + z.depth_m
        c = occupancy_counts(SC, t)
        assert set(c) == set(SC.zone_ids)
        assert sum(c.values()) == sum(o.zone_id is not None for o in at_tick(SC, t, 3))


def test_waypoints_through_shared_wall():
    a, b = SC.zone("office"), SC.zone("meeting")
    _, door, _ = waypoints(SC, "office", "meeting")
    assert door[0] == a.x_m + a.width_m == b.x_m and 0 < door[1] < 5
    _, door, _ = waypoints(SC, "office", "lounge")
    assert door[1] == 5 and 0 < door[0] < 6


def test_vary_scenario():
    v = vary_scenario(SC, 4)
    assert v.id == f"{SC.id}-s4" and v == vary_scenario(SC, 4) and v != vary_scenario(SC, 5)
    assert SC.id != v.id and load_scenario(FIX / "winter.json") == SC


def test_ppd_exact():
    assert ppd_from_pmv(0) == pytest.approx(5.0)
    assert ppd_from_pmv(0.5) == pytest.approx(10.23, abs=0.02)


def test_lab2_example():
    r = PmvComfortEvaluator().evaluate(ComfortInputs(30, 30.5, 60, 0.15), 0.5, 1.2)
    assert r.valid and abs(r.pmv - 1.767) < 0.1 and abs(r.ppd - 65.3) < 3


def test_invalid_domain():
    r = PmvComfortEvaluator().evaluate(ComfortInputs(35, 35, 50, 0.15), 0.5, 1.2)
    assert (r.pmv, r.ppd, r.valid) == (None, None, False) and r.reason


def test_radiant():
    z = SC.zones[0]
    assert radiant_temperature_c(20.0, z) == 20.0 + z.radiant_offset_c


def test_metrics():
    empty = comfort_metrics([])
    assert empty["comfort_fraction"] is None and empty["occupied_person_hours"] == 0
    recs = [dict(occupant_id="a", pmv=0.0, valid=True, co2_ppm=500),
            dict(occupant_id="a", pmv=0.9, valid=True, co2_ppm=1200),
            dict(occupant_id="b", pmv=None, valid=False, co2_ppm=500),
            dict(occupant_id="b", pmv=-0.6, valid=True, co2_ppm=500)]
    m = comfort_metrics(recs)
    assert m["occupied_person_hours"] == 1.0
    assert m["comfort_violation_person_hours"] == 0.5
    assert m["invalid_comfort_person_hours"] == 0.25
    assert m["comfort_fraction"] == 0.25
    assert m["co2_violation_person_hours"] == 0.25
    assert m["worst_profile_violation_hours"] == 0.25
