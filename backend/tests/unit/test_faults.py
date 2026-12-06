import dataclasses
import pathlib

import numpy as np
import pandas as pd
import pytest

from energytwin.contracts import (
    BuildingState,
    Fault,
    Observation,
    ZoneObservation,
    ZoneState,
    load_scenario,
)
from energytwin.faults import (
    IsolationForestDetector,
    ResidualThresholdDetector,
    detection_metrics,
    observe,
    pv_derate_fraction,
    residuals,
)

SCN = load_scenario(pathlib.Path(__file__).resolve().parents[3] / "fixtures" / "summer.json")
FSCN = load_scenario(pathlib.Path(__file__).resolve().parents[3] / "fixtures" / "summer_fault.json")
STATE = BuildingState(5, {z: ZoneState(22.0 + i, 0.008, 50.0 + i, 600.0 + i)
                          for i, z in enumerate(SCN.zone_ids)})


def f(kind, sid="office.temperature_c", start=0, dur=10, value=3.0):
    return Fault(kind=kind, sensor_id=sid, start_tick=start, duration_ticks=dur, value=value)


def diff(o, truth_pv=1000.0):
    return {(z, c) for z, zo in o.zones.items() for c in ("temperature_c", "rh_pct", "co2_ppm")
            if getattr(zo, c) != getattr(STATE.zones[z], c)}


def test_fault_semantics_and_isolation():
    base = observe(STATE, 5, SCN, 1000.0, faults=[])
    assert diff(base) == set() and base.pv_power_w == 1000.0
    o = observe(STATE, 5, SCN, 1000.0, [f("offset")])
    assert diff(o) == {("office", "temperature_c")} and o.zones["office"].temperature_c == 25.0
    o = observe(STATE, 5, SCN, 1000.0, [f("stuck", value=19.0)])
    assert o.zones["office"].temperature_c == 19.0 and diff(o) == {("office", "temperature_c")}
    o = observe(STATE, 5, SCN, 1000.0, [f("dropout", "meeting.co2_ppm")])
    assert o.zones["meeting"].co2_ppm is None and diff(o) == {("meeting", "co2_ppm")}
    o = observe(STATE, 5, SCN, 1000.0, [f("offset", "pv.power_w", value=-100.0)])
    assert o.pv_power_w == 900.0 and diff(o) == set()
    # inactive and pv_derate do not touch sensors
    o = observe(STATE, 5, SCN, 1000.0, [f("offset", start=6), f("pv_derate", "pv.power_w", value=0.5)])
    assert diff(o) == set() and o.pv_power_w == 1000.0


def test_default_scenario_faults_and_previous():
    o = observe(STATE, 45, FSCN, 1.0)  # office offset +3 from tick 40
    assert o.zones["office"].temperature_c == 25.0
    prev = dataclasses.replace(STATE, tick=4)
    o = observe(STATE, 5, SCN, 1.0, [f("offset")], previous_state=prev)
    assert o.previous_temperature_c["office"] == 25.0 and o.previous_temperature_c["lounge"] == 24.0


def test_pv_derate_fraction():
    fs = [f("pv_derate", "pv.power_w", start=2, dur=3, value=0.3),
          f("pv_derate", "pv.power_w", start=3, dur=1, value=0.5)]
    assert [pv_derate_fraction(fs, t) for t in (1, 2, 3, 5)] == [0.0, 0.3, 0.8, 0.0]


def healthy(n=300, seed=1):
    rng = np.random.default_rng(seed)
    return pd.DataFrame({"office.temperature_c": rng.normal(0, 0.2, n),
                         "pv.power_w": rng.normal(0, 20, n)})


def run(det, tick_obs):
    return [bool(det.detect(o, e)) for o, e in tick_obs]


def make(office_t, pv, tick=0):
    zones = {z: ZoneObservation(22.0, 50.0, 600.0) for z in SCN.zone_ids}
    zones["office"] = ZoneObservation(office_t, 50.0, 600.0)
    return Observation(tick, zones, pv), {"office.temperature_c": 22.0, "pv.power_w": 500.0}


def test_residuals():
    o, e = make(24.0, None)
    assert residuals(o, e) == {"office.temperature_c": 2.0, "pv.power_w": None}


def test_threshold_detector():
    h = healthy()
    d = ResidualThresholdDetector()
    d.fit(h)
    rate = np.mean([bool(d.detect(*make(22.0 + a, 500.0 + b)))
                    for a, b in zip(h.iloc[:, 0], h.iloc[:, 1], strict=False)])
    assert rate <= 0.03
    al = d.detect(*make(25.0, 500.0))  # +3 K offset
    assert [a.sensor_id for a in al] == ["office.temperature_c"] and al[0].reason == "residual_threshold"
    al = d.detect(*make(22.0, None))
    assert [(a.sensor_id, a.reason) for a in al] == [("pv.power_w", "missing_data")]


def test_isolation_forest_deterministic_and_detects():
    h = healthy()
    outs = []
    for _ in range(2):
        d = IsolationForestDetector(contamination=0.01, random_state=3)
        d.fit(h)
        outs.append([d.detect(*make(22.0 + a, 500.0)) for a in (0.0, 0.1, 3.0, -3.0)])
    assert outs[0] == outs[1]
    assert not outs[0][0] and outs[0][2] and outs[0][2][0].sensor_id == "office.temperature_c"
    assert d.detect(*make(22.0, None))[0].reason == "missing_data"


def test_detection_metrics_exact():
    # windows [10,15) and [30,34); alerts at 12,13 (in), 20 (false), 31 (in), 32 (in), 50 (false)
    m = detection_metrics([12, 13, 20, 31, 32, 50], [(10, 15), (30, 34)], 60)
    assert m["precision"] == pytest.approx(4 / 6)
    assert m["recall"] == pytest.approx(4 / 9)
    assert m["f1"] == pytest.approx(2 * (2 / 3) * (4 / 9) / (2 / 3 + 4 / 9))
    assert m["false_alarms"] == 2 and m["events_detected"] == 2 and m["event_recall"] == 1.0
    assert m["delays_ticks"] == [2, 1] and m["mean_delay_ticks"] == 1.5
    assert detection_metrics([], [(1, 2)], 5)["precision"] is None
    # per-sensor attribution: the second event's own sensor never alerted, so it is missed (D11)
    m = detection_metrics([12, 13, 20, 31, 32, 50], [(10, 15), (30, 34)], 60, [[12, 13], []])
    assert m["events_detected"] == 1 and m["event_recall"] == 0.5 and m["delays_ticks"] == [2]
    assert m["precision"] == pytest.approx(4 / 6)  # sample-level metrics unchanged


def test_sensor_noise_deterministic_and_fault_semantics():
    from energytwin.faults import DEFAULT_NOISE
    a = observe(STATE, 5, SCN, 1000.0, [], noise=DEFAULT_NOISE, seed=1)
    b = observe(STATE, 5, SCN, 1000.0, [], noise=DEFAULT_NOISE, seed=1)
    c = observe(STATE, 6, SCN, 1000.0, [], noise=DEFAULT_NOISE, seed=1)
    assert a == b and a != c and a != observe(STATE, 5, SCN, 1000.0, [], noise=DEFAULT_NOISE, seed=2)
    assert a.zones["office"].temperature_c != 22.0 and abs(a.zones["office"].temperature_c - 22.0) < 1.0
    assert abs(a.pv_power_w - 1000.0) < 100.0
    assert observe(STATE, 5, SCN, 0.0, [], noise=DEFAULT_NOISE, seed=1).pv_power_w == 0.0
    # stuck = exact value, dropout = None, offset = noisy truth + offset
    assert observe(STATE, 5, SCN, 1.0, [f("stuck", value=19.0)], noise=DEFAULT_NOISE,
                   seed=1).zones["office"].temperature_c == 19.0
    assert observe(STATE, 5, SCN, 1.0, [f("dropout")], noise=DEFAULT_NOISE,
                   seed=1).zones["office"].temperature_c is None
    off = observe(STATE, 5, SCN, 1.0, [f("offset")], noise=DEFAULT_NOISE, seed=1)
    assert off.zones["office"].temperature_c == pytest.approx(a.zones["office"].temperature_c + 3.0)
