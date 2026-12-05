"""Spec 06 'Numeric acceptance' spot checks against the public physics/occupants APIs, plus the
course examples (Lab 6 PV exercise, Lab 2 PMV sample, Lecture 3 ventilation rule)."""
from __future__ import annotations

import math

import pytest

from energytwin.contracts import ComfortInputs, Scenario, ZoneAction, min_ventilation_m3_s
from energytwin.occupants.comfort import PmvComfortEvaluator, ppd_from_pmv
from energytwin.physics import advance, initial_state, pv_ac_power_w
from energytwin.physics.air import air_step, humidity_ratio, rh_from_w, w_sat
from energytwin.physics.pv import pv_panel_power_w


def single_zone(sc: Scenario, *, zones=1, t0=20.0, c=1e6, ua=100.0, t_out=10.0, steps=1, **zupd) -> Scenario:
    d = sc.model_dump()
    z0 = {**d["zones"][0], "ua_ext_w_k": ua, "capacitance_j_k": c, "window_area_m2": 0.0,
          "equipment_w": 0.0, "initial_temperature_c": t0, **zupd}
    zs = [{**z0, "id": f"z{i}", "x_m": 10.0 * i} for i in range(zones)]
    w = {**d["weather"][0], "temperature_c": t_out, "facade_irradiance_w_m2": 0.0,
         "pv_irradiance_w_m2": 0.0}
    d.update(zones=zs, edges=[], occupants=[], faults=[], steps=steps,
             weather=[{**w, "tick": i} for i in range(steps)])
    return Scenario.model_validate(d)


def test_analytic_conduction_first_euler_step(scenarios):
    sc = single_zone(scenarios["summer"])
    r = advance(sc, initial_state(sc), {"z0": ZoneAction(0.0, 0.0)}, sc.weather[0], {"z0": 0}, 60)
    assert (r.state.zones["z0"].temperature_c - 20.0) == pytest.approx(-0.06, abs=1e-12)  # -1000 W * 60 s / 1e6
    # dT/dt = -1000 W / C over a full 900 s interval, small-step exponential check
    r2 = advance(sc, initial_state(sc), {"z0": ZoneAction(0.0, 0.0)}, sc.weather[0], {"z0": 0}, 900)
    assert r2.state.zones["z0"].temperature_c == pytest.approx(10 + 10 * math.exp(-100 * 900 / 1e6), abs=5e-3)


def test_no_hvac_isolated_equilibrium(scenarios):
    sc = single_zone(scenarios["summer"], t0=10.0, t_out=10.0)
    r = advance(sc, initial_state(sc), {"z0": ZoneAction(0.0, 0.0)}, sc.weather[0], {"z0": 0}, 900)
    assert r.state.zones["z0"].temperature_c == pytest.approx(10.0, abs=1e-12)


def test_interzone_pair_conserves_energy(scenarios):
    sc = single_zone(scenarios["summer"], zones=2, ua=0.0)
    d = sc.model_dump()
    d["edges"] = [{"a": "z0", "b": "z1", "ua_w_k": 50.0}]
    d["zones"][0]["initial_temperature_c"], d["zones"][1]["initial_temperature_c"] = 25.0, 15.0
    sc = Scenario.model_validate(d)
    r = advance(sc, initial_state(sc), {}, sc.weather[0], {}, 900)
    dq = sum(z.capacitance_j_k * (r.state.zones[z.id].temperature_c - z.initial_temperature_c) for z in sc.zones)
    assert abs(dq / 900) < 1e-8  # net interzone power W
    assert r.state.zones["z0"].temperature_c < 25 and r.state.zones["z1"].temperature_c > 15
    assert r.max_balance_error_w < 1e-8


def test_two_kw_for_fifteen_minutes_is_half_kwh(scenarios):
    sc = single_zone(scenarios["summer"], heating_capacity_w=10000.0)
    r = advance(sc, initial_state(sc), {"z0": ZoneAction(6000.0, 0.0)}, sc.weather[0], {"z0": 0}, 900)
    assert r.energy.hvac_kwh == pytest.approx(0.5, abs=1e-12)  # 6 kW thermal / COP 3 = 2 kW electric
    assert r.energy.import_kwh == pytest.approx(0.5) and r.energy.export_kwh == 0.0


def test_insulation_reduces_steady_heat_loss(scenarios):
    loss = []
    for ua in (100.0, 50.0):
        sc = single_zone(scenarios["summer"], ua=ua)
        r = advance(sc, initial_state(sc), {"z0": ZoneAction(0.0, 0.0)}, sc.weather[0], {"z0": 0}, 60)
        loss.append(20.0 - r.state.zones["z0"].temperature_c)
    assert loss[1] == pytest.approx(loss[0] / 2)


def test_ppd_benchmarks():
    assert ppd_from_pmv(0.0) == pytest.approx(5.0, abs=0.02)
    assert ppd_from_pmv(0.5) == pytest.approx(10.23, abs=0.02)
    assert ppd_from_pmv(-0.5) == pytest.approx(ppd_from_pmv(0.5))


def test_lab2_pmv_sample_within_spec_tolerance():
    r = PmvComfortEvaluator().evaluate(ComfortInputs(30.0, 30.5, 60.0, 0.15), 0.5, 1.2)
    assert r.valid and abs(r.pmv - 1.767) <= 0.1 and abs(r.ppd - 65.3) <= 3.0


def test_pmv_matches_independent_iso7730_reimplementation():
    """Re-implementation of the Lab 2 printed algorithm (ISO 7730 iteration), converged tightly."""
    def lab(ta, tr, v, rh, clo, met):
        m, icl = met * 58.15, 0.155 * clo
        pa = rh * 10 * math.exp(16.6536 - 4030.183 / (ta + 235))
        fcl = 1 + 1.29 * icl if icl < 0.078 else 1.05 + 0.645 * icl
        hcf, taa, tra = 12.1 * math.sqrt(v), ta + 273, tr + 273
        p1 = icl * fcl
        p2, p3, p4 = p1 * 3.96, p1 * 100, p1 * taa
        p5 = 308.7 - 0.028 * m + p2 * (tra / 100) ** 4
        xn = xf = (taa + (35.5 - ta) / (3.5 * (6.45 * icl + 0.1))) / 100
        for _ in range(500):
            xf = (xf + xn) / 2
            hc = max(hcf, 2.38 * abs(100 * xf - taa) ** 0.25)
            new = (p5 + p4 * hc - p2 * xf ** 4) / (100 + p3 * hc)
            if abs(new - xn) < 1e-12:
                xn = new
                break
            xn = new
        tcl = 100 * xn - 273
        loss = (3.05e-3 * (5733 - 6.99 * m - pa) + (0.42 * (m - 58.15) if m > 58.15 else 0)
                + 1.7e-5 * m * (5867 - pa) + 0.0014 * m * (34 - ta)
                + 3.96 * fcl * (xn ** 4 - (tra / 100) ** 4) + fcl * hc * (tcl - ta))
        return (0.303 * math.exp(-0.036 * m) + 0.028) * (m - loss)

    ev = PmvComfortEvaluator()
    for ta, tr, rh, clo, met in ((30, 30.5, 60, 0.5, 1.2), (24, 25, 50, 0.5, 1.1), (22, 20, 40, 1.0, 1.1),
                                 (26, 27, 55, 0.6, 1.3)):
        got = ev.evaluate(ComfortInputs(ta, tr, rh, 0.15), clo, met)
        assert got.valid and got.pmv == pytest.approx(lab(ta, tr, 0.15, rh, clo, met), abs=0.01)


def test_pmv_domain_flags_invalid_not_comfortable():
    ev = PmvComfortEvaluator()
    hot_humid = ev.evaluate(ComfortInputs(26.0, 27.0, 90.0, 0.15), 0.5, 1.2)  # pa ~3000 Pa > 2700
    assert not hot_humid.valid and hot_humid.pmv is None
    assert not ev.evaluate(ComfortInputs(9.0, 8.0, 50.0, 0.15), 1.0, 1.1).valid  # below 10 C


def test_pv_lab_examples():
    assert pv_panel_power_w(900.0, 30.0) == pytest.approx(185.0, abs=2.0)  # Lab 6 hot noon ~80 % of 230 W
    assert pv_panel_power_w(0.0, 30.0) == 0.0 and pv_ac_power_w(0.0, 5.0, 12, 0.96) == 0.0
    tc = 12 + 25 / 800 * 500  # Lab 6 exercise: G=500, ta=12 (wind unused)
    expect = 0.746 * (36.9 - 0.13284 * (tc - 25)) * 0.5 * (8.36 + 0.005016 * (tc - 25))
    assert pv_panel_power_w(500.0, 12.0) == pytest.approx(expect, rel=1e-12)
    assert pv_ac_power_w(900.0, 30.0, 12, 0.96) == pytest.approx(12 * 0.96 * pv_panel_power_w(900.0, 30.0))


def test_co2_dynamics():
    t, w = 24.0, humidity_ratio(24.0, 50.0)
    _, c_none, _ = air_step(t, w, 800.0, 90.0, 0, 0.0, 20.0, 50.0, 900)  # no flow, no generation
    assert c_none == pytest.approx(800.0)
    _, c_flow, _ = air_step(t, w, 800.0, 90.0, 0, 0.1, 20.0, 50.0, 900)  # flow, no generation -> toward 420
    assert 420.0 < c_flow < 800.0
    _, c_gen, _ = air_step(t, w, 800.0, 90.0, 4, 0.0, 20.0, 50.0, 900)  # generation only
    assert c_gen == pytest.approx(800.0 + 1e6 * 4 * 5e-6 / 90.0 * 900)


def test_moisture_saturation_cap_and_condensate():
    t = 15.0
    w, _, cond = air_step(t, w_sat(t) * 0.999, 420.0, 90.0, 8, 0.0, 15.0, 50.0, 900)
    assert w == pytest.approx(w_sat(t)) and cond > 0
    assert rh_from_w(t, w) == pytest.approx(100.0)


def test_ventilation_rule_lecture3():
    # (1.1 m3/h/m2 * A + 15 m3/h/person * N) / 3600; 0 when vacant
    assert min_ventilation_m3_s(30.0, 4) == pytest.approx((1.1 * 30 + 15 * 4) / 3600)
    assert min_ventilation_m3_s(30.0, 0) == 0.0


def test_96_rows_per_zone_and_initial_snapshot_separate(runs, scenarios):
    import pandas as pd
    z = pd.read_csv(runs["summer_fixed"] / "zones.csv")
    assert (z.groupby("zone_id").size() == 96).all() and z.tick.min() == 1 and z.tick.max() == 96
