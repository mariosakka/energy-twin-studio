"""T1 physics unit tests: analytic heat balance, stability, air, PV, ledger, predictors."""
import json
import math
from pathlib import Path

import pandas as pd
import pytest

from energytwin.contracts import (
    FEATURE_COLUMNS,
    IncompatibleModelError,
    Scenario,
    ZoneAction,
    zone_feature_row,
)
from energytwin.contracts.constants import COP_COOL, COP_HEAT, FAN_W_PER_M3_S
from energytwin.physics import (
    PhysicsAirPredictor,
    PhysicsTemperaturePredictor,
    advance,
    initial_state,
    pv_ac_power_w,
)
from energytwin.physics.air import humidity_ratio, rh_from_w, w_sat

FIX = Path(__file__).resolve().parents[3] / "fixtures"


def raw(name="winter"):
    return json.loads((FIX / f"{name}.json").read_text(encoding="utf-8"))


def make(zones=1, edges=True, name="winter", dt_free=True, **zone_kw):
    """Scenario with the first n zones, 1 tick, optional zone overrides."""
    d = raw(name)
    d["zones"] = d["zones"][:zones]
    for z in d["zones"]:
        z.update(zone_kw)
    ids = {z["id"] for z in d["zones"]}
    d["edges"] = [e for e in d["edges"] if e["a"] in ids and e["b"] in ids] if edges else []
    d["occupants"], d["faults"], d["steps"], d["weather"] = [], [], 1, d["weather"][:1]
    d["weather"][0].update(temperature_c=10.0, rh_pct=50.0, facade_irradiance_w_m2=0.0,
                           pv_irradiance_w_m2=0.0)
    return Scenario.model_validate(d)


def wx(sc, **kw):
    return sc.weather[0].model_copy(update=kw)


ISO = dict(equipment_w=0.0, window_area_m2=0.0)


def test_analytic_loss_and_first_euler_step():
    sc = make(ua_ext_w_k=100.0, capacitance_j_k=1e6, initial_temperature_c=20.0, **ISO)
    r = advance(sc, initial_state(sc), {}, wx(sc), {}, 60.0)
    # -1000 W for 60 s on 1e6 J/K -> -0.06 K
    assert r.state.zones["office"].temperature_c == pytest.approx(19.94, abs=1e-12)


def test_interzone_pair_net_zero_and_balance():
    sc = make(zones=2, ua_ext_w_k=0.0, **ISO)
    d = sc.model_dump()
    d["zones"][0]["initial_temperature_c"] = 30.0
    d["zones"][1]["initial_temperature_c"] = 10.0
    sc = Scenario.model_validate(d)
    r = advance(sc, initial_state(sc), {}, wx(sc), {}, 900.0)
    caps = [z.capacitance_j_k for z in sc.zones]
    dq = sum(c * (r.state.zones[z.id].temperature_c - z.initial_temperature_c)
             for c, z in zip(caps, sc.zones, strict=False))
    assert abs(dq) < 1e-8 * 900  # thermal energy conserved
    assert r.max_balance_error_w < 1e-8
    assert r.state.zones["office"].temperature_c < 30 and r.state.zones["meeting"].temperature_c > 10


def test_stability_stiff_system():
    sc = make(ua_ext_w_k=1e5, capacitance_j_k=1e4, initial_temperature_c=20.0, **ISO)
    t = initial_state(sc)
    for _ in range(4):
        t = advance(sc, t, {}, wx(sc), {}, 900.0).state
        assert 10.0 <= t.zones["office"].temperature_c <= 20.0
    assert t.zones["office"].temperature_c == pytest.approx(10.0, abs=1e-3)


def test_isolated_equilibrium_constant():
    sc = make(zones=2, ua_ext_w_k=0.0, initial_temperature_c=21.0, **ISO)
    r = advance(sc, initial_state(sc), {}, wx(sc), {}, 900.0)
    for z in sc.zones:
        assert r.state.zones[z.id].temperature_c == pytest.approx(21.0, abs=1e-12)


def test_more_insulation_less_loss():
    def loss(ua):
        sc = make(ua_ext_w_k=ua, initial_temperature_c=20.0, **ISO)
        s = initial_state(sc)
        for _ in range(40):
            s = advance(sc, s, {}, wx(sc), {}, 900.0).state
        return 20.0 - s.zones["office"].temperature_c
    assert loss(40.0) < loss(80.0)


def test_actuator_clamp_and_cop_accounting():
    sc = make(**ISO)
    z = sc.zones[0]
    big = {"office": ZoneAction(1e9, 99.0)}
    r = advance(sc, initial_state(sc), big, wx(sc), {}, 900.0)
    a = r.applied_actions["office"]
    assert (a.hvac_thermal_w, a.airflow_m3_s) == (z.heating_capacity_w, z.max_airflow_m3_s)
    exp_w = z.heating_capacity_w / COP_HEAT + FAN_W_PER_M3_S * z.max_airflow_m3_s
    assert r.zone_hvac_electric_w["office"] == pytest.approx(exp_w)
    assert r.energy.hvac_kwh == pytest.approx(exp_w * 900 / 3.6e6)
    r = advance(sc, initial_state(sc), {"office": ZoneAction(-1e9, -1.0)}, wx(sc), {}, 900.0)
    assert r.applied_actions["office"] == ZoneAction(-z.cooling_capacity_w, 0.0)
    assert r.zone_hvac_electric_w["office"] == pytest.approx(z.cooling_capacity_w / COP_COOL)


def test_co2_ventilation_and_no_flow():
    sc = make(initial_co2_ppm=1500.0, **ISO)
    s0 = initial_state(sc)
    r = advance(sc, s0, {"office": ZoneAction(0, 0.1)}, wx(sc), {}, 900.0)
    assert 420.0 < r.state.zones["office"].co2_ppm < 1500.0
    r = advance(sc, s0, {}, wx(sc), {}, 900.0)
    assert r.state.zones["office"].co2_ppm == 1500.0
    r = advance(sc, s0, {}, wx(sc), {"office": 2}, 900.0)  # generation raises it
    assert r.state.zones["office"].co2_ppm > 1500.0


def test_saturation_cap_and_condensate():
    sc = make(initial_rh_pct=95.0, initial_temperature_c=20.0, **ISO)
    occ = {"office": 30}
    r = advance(sc, initial_state(sc), {}, wx(sc), occ, 900.0)
    zs = r.state.zones["office"]
    assert zs.rh_pct <= 100.0 + 1e-9
    assert r.condensate_kg["office"] > 0
    assert zs.humidity_ratio_kg_kg <= w_sat(zs.temperature_c) + 1e-12
    r2 = advance(sc, initial_state(sc), {}, wx(sc), {}, 900.0)
    assert r2.condensate_kg["office"] == 0.0


def test_psychro_roundtrip():
    assert rh_from_w(22.0, humidity_ratio(22.0, 40.0)) == pytest.approx(40.0)
    assert humidity_ratio(20.0, 50.0) == pytest.approx(0.00726, abs=2e-4)


def test_pv_benchmarks():
    # Lab 6 benchmark: 900 W/m2, 30 C is taken as AMBIENT (NOCT tc=58.1 C) -> 186.0 W
    assert pv_ac_power_w(900, 30, 1, 1.0) == pytest.approx(185.0, abs=2.0)
    assert pv_ac_power_w(0, 30, 10, 0.96) == 0.0
    assert pv_ac_power_w(-5, 30, 10, 0.96) == 0.0
    assert pv_ac_power_w(900, 30, 10, 0.96) == pytest.approx(10 * 0.96 * pv_ac_power_w(900, 30, 1, 1))


def test_ledger_identity_and_energy_units():
    sc = make(**ISO)
    for g in (0.0, 900.0):
        r = advance(sc, initial_state(sc), {"office": ZoneAction(2000.0, 0.0)},
                    wx(sc, pv_irradiance_w_m2=g), {"office": 1}, 900.0, pv_derate=0.25)
        e = r.energy
        assert e.load_kwh == pytest.approx(e.hvac_kwh + e.equipment_kwh, abs=1e-12)
        assert e.import_kwh - e.export_kwh == pytest.approx(e.load_kwh - e.pv_kwh, abs=1e-9)
        assert e.import_kwh * e.export_kwh == 0.0
        assert e.cost == pytest.approx(e.import_kwh * sc.tariff_per_kwh)
        assert e.peak_interval_kw == pytest.approx(e.import_kwh * 4)
        assert e.pv_kwh == pytest.approx(r.pv_ac_w * 900 / 3.6e6)
    assert 2000.0 * 900 / 3.6e6 == 0.5


def test_pv_derate_is_actual():
    sc = make(**ISO)
    w = wx(sc, pv_irradiance_w_m2=800.0)
    a = advance(sc, initial_state(sc), {}, w, {}, 900.0)
    b = advance(sc, initial_state(sc), {}, w, {}, 900.0, pv_derate=0.3)
    assert b.pv_ac_w == pytest.approx(0.7 * a.pv_ac_w) and a.pv_ac_w > 0


@pytest.mark.parametrize("name", ["winter", "summer"])
def test_96_step_fixture_run_finite(name):
    sc = Scenario.model_validate(raw(name))
    s = initial_state(sc)
    hvac = {z.id: ZoneAction(500.0 if name == "winter" else -500.0, 0.05) for z in sc.zones}
    for k in range(96):
        occ = {z.id: (1 if 32 <= k < 68 else 0) for z in sc.zones}
        r = advance(sc, s, hvac, sc.weather[k], occ, 900.0)
        s = r.state
        assert r.max_balance_error_w < 1e-6
        vals = [v for z in s.zones.values() for v in (z.temperature_c, z.rh_pct, z.co2_ppm)]
        vals += list(vars(r.energy).values()) if hasattr(r.energy, "__dict__") else []
        assert all(math.isfinite(v) for v in vals)
    assert s.tick == 96


def _rows(sc, zid, state, act, weather, occ):
    zt = {z: s.temperature_c for z, s in state.zones.items()}
    zs = state.zones[zid]
    return zone_feature_row(sc, zid, zs.temperature_c, zs.temperature_c, zs.rh_pct, zs.co2_ppm,
                            weather, occ, act.hvac_thermal_w, act.airflow_m3_s, zt)


def test_predictor_matches_advance_isolated():
    sc = make(ua_ext_w_k=80.0, capacitance_j_k=2e6, window_area_m2=4.0, equipment_w=200.0)
    w = wx(sc, facade_irradiance_w_m2=300.0)
    st = initial_state(sc)
    act = ZoneAction(1200.0, 0.05)
    r = advance(sc, st, {"office": act}, w, {"office": 2}, 900.0)
    df = pd.DataFrame([_rows(sc, "office", st, act, w, 2)], columns=list(FEATURE_COLUMNS))
    pred = PhysicsTemperaturePredictor().predict(df)
    assert pred[0] == pytest.approx(r.state.zones["office"].temperature_c, abs=1e-9)


def test_predictor_coupled_close_and_schema_error():
    sc = make(zones=3)
    st = initial_state(sc)
    zid = sc.zone_ids[0]
    r = advance(sc, st, {}, wx(sc), {}, 900.0)
    df = pd.DataFrame([_rows(sc, zid, st, ZoneAction(0, 0), wx(sc), 0)])
    p = PhysicsTemperaturePredictor().predict(df)[0]
    assert p == pytest.approx(r.state.zones[zid].temperature_c, abs=0.05)
    with pytest.raises(IncompatibleModelError):
        PhysicsTemperaturePredictor().predict(df.drop(columns=["occupancy"]))


def test_air_predictor_matches_advance():
    sc = make(**ISO)
    st = initial_state(sc)
    act = ZoneAction(0.0, 0.08)
    r = advance(sc, st, {"office": act}, wx(sc), {"office": 3}, 900.0)
    z = r.state.zones["office"]
    s0 = st.zones["office"]
    rh, co2 = PhysicsAirPredictor().next_air(sc.zones[0], z.temperature_c, s0.rh_pct, s0.co2_ppm,
                                             3, 0.08, wx(sc), 900.0)
    # advance converts w at the old temperature; predictor re-derives w at temperature_next
    assert co2 == pytest.approx(z.co2_ppm)
    assert rh == pytest.approx(z.rh_pct, abs=3.0)


def test_wall_u_value_lab4_worked_example():
    """Lab 4 p1 wall (outside->inside), alpha_E=24, alpha_I=8: U = 1/4.5474 = 0.2199 W/m2K."""
    from energytwin.physics import u_value_w_m2k
    wall = [(0.005, 0.024), (0.10, 0.04), (0.003, 0.87), (0.25, 0.15), (0.002, 0.87)]
    assert u_value_w_m2k(wall) == pytest.approx(0.21991, abs=1e-4)
    # no EPS (Lab 4 case b)
    assert u_value_w_m2k([wall[0], *wall[2:]]) == pytest.approx(1 / (1 / 8 + 1 / 24 + 0.2083333 + 0.0034483
                                                                      + 1.6666667 + 0.0022989), abs=1e-6)
    with pytest.raises(ValueError):
        u_value_w_m2k([(0.1, 0.0)])


def test_ua_adjustment_is_delta_only():
    from energytwin.physics import ua_adjustment_w_k
    assert ua_adjustment_w_k(68.0, 1.0, 0.22) == pytest.approx(68.0 * -0.78)
    assert ua_adjustment_w_k(68.0, 0.5, 0.5) == 0.0
