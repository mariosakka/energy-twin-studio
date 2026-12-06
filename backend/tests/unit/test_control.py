import pathlib

import numpy as np
import pytest

from energytwin.contracts import (
    ComfortResult,
    Forecast,
    IncompatibleModelError,
    MissingArtifactError,
    Observation,
    ZoneObservation,
    load_scenario,
    min_ventilation_m3_s,
)
from energytwin.control import FixedThermostat, make_controller

FIX = pathlib.Path(__file__).resolve().parents[3] / "fixtures"
WINTER = load_scenario(FIX / "winter.json")
SUMMER = load_scenario(FIX / "summer.json")
TICK = 40  # office occupied by p1, p2


class FakePredictor:
    feature_names = ()

    def __init__(self, k=0.5):
        self.k = k

    def predict(self, rows):  # +k K per kW of signed HVAC
        return rows["temperature_c"].to_numpy() + self.k * rows["hvac_thermal_w"].to_numpy() / 1000


class FakeAir:
    def next_air(self, zone, t_next, rh, co2, occ, airflow, outdoor, dt_s):
        return 40.0, 500.0 + 100.0 * occ - 1000.0 * airflow


class FakeComfort:
    def evaluate(self, inputs, clo, met):
        return ComfortResult((inputs.air_temperature_c - 23) / 2, 10.0, True)


def obs(scn, temp, tick=TICK, **over):
    zones = {z: ZoneObservation(temp.get(z, 22.0), 40.0, 600.0) for z in scn.zone_ids}
    zones.update(over)
    return Observation(tick, zones, 0.0)


def fc(scn, tick=TICK):
    occ = {z: 0 for z in scn.zone_ids}
    occ["office"] = 2
    return Forecast(scn.weather[tick], occ, "known_schedule")


def ctl(id="physics", pred=None, **kw):
    return make_controller(id, pred or FakePredictor(), FakeAir(), FakeComfort(), **kw)


def test_feasible_least_energy_choice():
    d = ctl().decide(obs(WINTER, {"office": 21.5}), fc(WINTER), WINTER)
    a = d.actions["office"]
    assert d.feasible and a.hvac_thermal_w == 1500.0  # 22.25 C -> PMV -0.375; 0 W gives -0.75
    req = min_ventilation_m3_s(WINTER.zone("office").floor_area_m2, 2)
    assert a.airflow_m3_s == pytest.approx(req)
    assert d.diagnostics["zones"]["office"]["feasible"]
    assert d.candidates > 0 and d.predicted_temperature_c["office"] == pytest.approx(22.25)


def test_tie_break_by_index_and_vacant_zero_energy():
    d = ctl().decide(obs(WINTER, {}), fc(WINTER), WINTER)
    m = d.actions["meeting"]  # vacant: zero heat, zero airflow is cheapest and first
    assert (m.hvac_thermal_w, m.airflow_m3_s) == (0.0, 0.0)
    assert d.diagnostics["zones"]["meeting"]["candidate_index"] == 0


def test_infeasible_is_explicit():
    d = ctl().decide(obs(WINTER, {"office": 15.0}), fc(WINTER), WINTER)  # 16.5 C max -> PMV -3.25
    assert not d.feasible and "INFEASIBLE" in d.reason and "office" in d.reason
    assert d.actions["office"].hvac_thermal_w == 3000.0  # least violation
    assert d.diagnostics["zones"]["office"]["violation"] > 0


def test_season_mode_and_ventilation_min():
    for scn, sign in ((WINTER, 1), (SUMMER, -1)):
        d = ctl().decide(obs(scn, {"office": 23.0}), fc(scn), scn)
        for _z, a in d.actions.items():
            assert a.hvac_thermal_w * sign >= 0
        req = min_ventilation_m3_s(scn.zone("office").floor_area_m2, 2)
        assert d.actions["office"].airflow_m3_s >= req - 1e-12


def test_summer_cools_when_warm():
    d = ctl().decide(obs(SUMMER, {"office": 26.0}), fc(SUMMER), SUMMER)
    assert d.actions["office"].hvac_thermal_w < 0  # 26 C -> PMV 1.5 without cooling


def test_fixed_proportional_and_clamp():
    f = FixedThermostat()
    a = f.decide(obs(WINTER, {"office": 21.0, "meeting": 22.0}), fc(WINTER), WINTER).actions
    assert a["office"].hvac_thermal_w == pytest.approx(1000.0)  # 1000 W/K * 1 K
    assert a["meeting"].hvac_thermal_w == 0.0  # in deadband
    assert a["lounge"].hvac_thermal_w == 0.0
    b = f.decide(obs(WINTER, {"office": 10.0}), fc(WINTER), WINTER).actions
    assert b["office"].hvac_thermal_w == 3000.0  # clamped to capacity
    c = f.decide(obs(SUMMER, {"office": 27.0}), fc(SUMMER), SUMMER).actions
    assert c["office"].hvac_thermal_w == pytest.approx(-3000.0)
    assert f.decide(obs(WINTER, {}), fc(WINTER), WINTER).actions["office"].airflow_m3_s == pytest.approx(
        min_ventilation_m3_s(WINTER.zone("office").floor_area_m2, 2))


def test_controller_signature_has_no_truth():
    import inspect

    from energytwin.control import PredictiveController
    params = list(inspect.signature(PredictiveController.decide).parameters)
    assert params == ["self", "observation", "forecast", "scenario"]


def test_dropout_holds_last_valid():
    c = ctl()
    c.decide(obs(WINTER, {"office": 21.5}), fc(WINTER), WINTER)
    dropped = obs(WINTER, {}, office=ZoneObservation(None, None, None))
    d = c.decide(dropped, fc(WINTER), WINTER)
    assert d.fallback and "office.temperature_c" in d.fallback
    assert d.predicted_temperature_c["office"] == pytest.approx(22.25)  # held 21.5 + 0.75


def test_missing_predictor_raises():
    with pytest.raises(MissingArtifactError):
        make_controller("linear")


class BadPredictor(FakePredictor):
    def out_of_domain(self, rows):
        return np.ones(len(rows), bool)


class RaisingPredictor(FakePredictor):
    def predict(self, rows):
        raise IncompatibleModelError("feature mismatch")


@pytest.mark.parametrize("bad", [BadPredictor(), RaisingPredictor()])
def test_incompatible_without_fallback_raises_with_fallback_logs(bad, caplog):
    with pytest.raises(IncompatibleModelError):
        ctl("linear", bad).decide(obs(WINTER, {}), fc(WINTER), WINTER)
    with caplog.at_level("WARNING"):
        d = ctl("linear", bad, fallback_predictor=FakePredictor()).decide(
            obs(WINTER, {}), fc(WINTER), WINTER)
    assert d.fallback and "fallback_predictor" in d.fallback and "unusable" in caplog.text


def test_pmv_uses_current_conditions_only():
    d = ctl("pmv").decide(obs(WINTER, {"office": 21.5}), fc(WINTER), WINTER)
    assert d.controller == "pmv" and "one-step adaptive" in d.reason
    assert d.diagnostics["forecast_source"] == "known_schedule+sensed_previous_occupancy"


def sched_fc(scn, tick):
    """Real known-schedule forecast for interval tick (what physics receives)."""
    from energytwin.control.optimizer import present_profiles
    occ = {z: len(present_profiles(scn, z, tick)) for z in scn.zone_ids}
    return Forecast(scn.weather[tick], occ, "known_schedule")


def test_pmv_differs_from_physics_at_arrival_but_agrees_in_steady_state():
    cold = {"office": 18.0}
    for tick, same in ((32, False), (40, True)):  # 32 = first occupied tick; 40 = steady occupied
        f = sched_fc(WINTER, tick)
        a = ctl("pmv").decide(obs(WINTER, cold, tick), f, WINTER).actions
        b = ctl("physics").decide(obs(WINTER, cold, tick), f, WINTER).actions
        assert (a == b) is same
    # arrival: pmv sees nobody (tick 31 vacant) -> setback only; physics heats for the 5 arrivals
    assert a["office"].hvac_thermal_w >= 0
    d = ctl("pmv").decide(obs(WINTER, cold, 32), sched_fc(WINTER, 32), WINTER)
    assert d.actions["office"].hvac_thermal_w == 0.0 and d.diagnostics["zones"]["office"]["mode"] == "setback"
    p = ctl("physics").decide(obs(WINTER, cold, 32), sched_fc(WINTER, 32), WINTER)
    assert p.actions["office"].hvac_thermal_w > 0


def test_pmv_never_reads_schedule_for_current_tick():
    # tick 48: office occupants leave for the lounge; pmv still senses the office as occupied
    f = sched_fc(WINTER, 48)
    d = ctl("pmv").decide(obs(WINTER, {"office": 21.5}, 48), f, WINTER)
    assert d.diagnostics["zones"]["office"]["mode"] == "occupied"
    assert d.diagnostics["zones"]["lounge"]["mode"] == "setback"
    # and tick 0: nobody is sensed
    d0 = ctl("pmv").decide(obs(WINTER, {}, 0), sched_fc(WINTER, 0), WINTER)
    assert all(z["mode"] == "setback" for z in d0.diagnostics["zones"].values())


@pytest.mark.parametrize("cid", ["pmv", "physics"])
def test_setback_keeps_vacant_cold_zone_above_floor(cid):
    d = ctl(cid).decide(obs(WINTER, {"office": 15.5}, 10), sched_fc(WINTER, 10), WINTER)
    z = d.diagnostics["zones"]["office"]
    assert z["mode"] == "setback" and z["feasible"]
    assert d.predicted_temperature_c["office"] >= 16.0 and d.actions["office"].hvac_thermal_w > 0


def test_setback_summer_caps_vacant_hot_zone():
    d = ctl("pmv").decide(obs(SUMMER, {"office": 29.0}, 10), sched_fc(SUMMER, 10), SUMMER)
    assert d.predicted_temperature_c["office"] <= 28.0 and d.actions["office"].hvac_thermal_w < 0


def test_preconditioning_for_physics_not_pmv():
    f = sched_fc(WINTER, 29)  # vacant now, arrival at tick 32 (within 4 ticks)
    p = ctl("physics").decide(obs(WINTER, {"office": 18.0}, 29), f, WINTER)
    m = ctl("pmv").decide(obs(WINTER, {"office": 18.0}, 29), f, WINTER)
    assert p.actions["office"].hvac_thermal_w > 0 and "preconditioning" in p.diagnostics["zones"]["office"]["mode"]
    assert m.actions["office"].hvac_thermal_w == 0.0 and m.diagnostics["zones"]["office"]["mode"] == "setback"
    far = ctl("physics").decide(obs(WINTER, {"office": 18.0}, 20), sched_fc(WINTER, 20), WINTER)
    assert far.actions["office"].hvac_thermal_w == 0.0  # outside the 4-tick horizon
