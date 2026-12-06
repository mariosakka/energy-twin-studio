"""Independent recomputation of summary metrics from raw CSV/JSON artifacts.

Deliberately uses only pandas/json and constants restated here (A8 did not use
energytwin.occupants.metrics, sim.artifacts.check_run or the physics energy code to compute
expected values). Only the *inputs* come from the run directory (config.json, CSVs).
"""
from __future__ import annotations

import json
import math

import pandas as pd
import pytest

DT_H = 900 / 3600.0
COP_HEAT, COP_COOL, FAN_W_PER_M3_S = 3.0, 3.2, 500.0  # ADR-013 / spec 03, restated
BAND, CO2_LIMIT = 0.5, 1000.0
RUNS = ("summer_fixed", "winter_fixed", "summer_physics")


def load(path):
    cfg = json.loads((path / "config.json").read_text())
    return (cfg, json.loads((path / "summary.json").read_text()), pd.read_csv(path / "energy.csv"),
            pd.read_csv(path / "zones.csv"), pd.read_csv(path / "occupants.csv"))


@pytest.mark.parametrize("name", RUNS)
def test_energy_totals_and_identities(runs, name):
    cfg, summ, e, z, _ = load(runs[name])
    assert len(e) == cfg["steps"] and len(z) == cfg["steps"] * len(cfg["zones"])
    # per-row identities (spec 06: within 1e-9 kWh)
    assert ((e.load_kwh - e.hvac_kwh - e.equipment_kwh).abs() < 1e-9).all()
    assert (((e.import_kwh - e.export_kwh) - (e.load_kwh - e.pv_kwh)).abs() < 1e-9).all()
    assert (((e.import_kwh > 0) & (e.export_kwh > 0)) == False).all()  # noqa: E712
    assert ((e.import_kwh - (e.load_kwh - e.pv_kwh).clip(lower=0)).abs() < 1e-9).all()
    assert ((e.cost - e.import_kwh * cfg["tariff_per_kwh"]).abs() < 1e-9).all()
    for col, key in (("load_kwh", "total_load_kwh"), ("hvac_kwh", "hvac_kwh"), ("pv_kwh", "pv_kwh"),
                     ("import_kwh", "import_kwh"), ("export_kwh", "export_kwh"), ("cost", "cost")):
        assert e[col].sum() == pytest.approx(summ[key], abs=1e-9)
    assert (e.import_kwh * 3600 / 900).max() == pytest.approx(summ["peak_kw"], abs=1e-9)


@pytest.mark.parametrize("name", RUNS)
def test_hvac_and_equipment_energy_rederived_from_actuators(runs, name):
    """HVAC kWh recomputed from the logged applied actions with COP/fan constants; equipment from
    occupancy: the ledger is consistent with what the zones file says the actuators did."""
    cfg, _, e, z, _ = load(runs[name])
    eq_w = {zz["id"]: zz["equipment_w"] for zz in cfg["zones"]}
    z = z.assign(elec_w=z.hvac_thermal_w.clip(lower=0) / COP_HEAT + (-z.hvac_thermal_w).clip(lower=0) / COP_COOL
                 + FAN_W_PER_M3_S * z.airflow_m3_s,
                 eq_w=[eq_w[i] if o > 0 else 0.0 for i, o in zip(z.zone_id, z.occupancy, strict=True)])
    per_tick = z.groupby("tick")[["elec_w", "eq_w"]].sum()
    assert (per_tick.elec_w.to_numpy() * 900 / 3.6e6 == pytest.approx(e.hvac_kwh.to_numpy(), abs=1e-9))
    assert (per_tick.eq_w.to_numpy() * 900 / 3.6e6 == pytest.approx(e.equipment_kwh.to_numpy(), abs=1e-9))


@pytest.mark.parametrize("name", RUNS)
def test_pv_energy_rederived_from_course_noct_model(runs, name):
    cfg, _, e, _, _ = load(runs[name])
    n, eta = cfg["pv"]["panel_count"], cfg["pv"]["inverter_efficiency"]

    def panel(g, ta):  # Lab 6 / spec 03 equations, restated
        if g <= 0:
            return 0.0
        tc = ta + (45 - 20) / 800 * g
        il = g / 1000 * (8.36 + 0.005016 * (tc - 25))
        return max(0.0, 0.746 * (36.9 - 0.13284 * (tc - 25)) * il)

    exp = [panel(w["pv_irradiance_w_m2"], w["temperature_c"]) * n * eta * 900 / 3.6e6
           for w in cfg["weather"]]  # energy row k (tick k) is interval k-1 = weather[k-1]
    assert e.pv_kwh.to_numpy() == pytest.approx(exp, abs=1e-9)


@pytest.mark.parametrize("name", RUNS)
def test_comfort_and_co2_metrics_rederived(runs, name):
    cfg, summ, _, z, o = load(runs[name])
    occ = o[o.zone_id.notna()]  # rows where the occupant is in a zone = occupied occupant-ticks
    finite = occ.pmv.map(lambda x: pd.notna(x) and math.isfinite(x))
    valid = occ["valid"].astype(bool) & finite
    viol = valid & ((occ.pmv < -BAND) | (occ.pmv > BAND))
    invalid = ~valid
    comfortable = valid & ~viol
    n = len(occ)
    assert summ["occupied_person_hours"] == pytest.approx(n * DT_H)
    assert summ["comfort_violation_person_hours"] == pytest.approx(viol.sum() * DT_H)
    assert summ["invalid_comfort_person_hours"] == pytest.approx(invalid.sum() * DT_H)
    assert n == viol.sum() + invalid.sum() + comfortable.sum()
    assert summ["comfort_fraction"] == pytest.approx(comfortable.sum() / n)  # invalid never comfortable
    per = occ[viol].groupby("occupant_id").size()
    assert summ["worst_profile_violation_hours"] == pytest.approx((per.max() if len(per) else 0) * DT_H)
    j = occ.merge(z[["tick", "zone_id", "co2_ppm"]], on=["tick", "zone_id"], how="left")
    assert j.co2_ppm.notna().all()
    assert summ["co2_violation_person_hours"] == pytest.approx((j.co2_ppm > CO2_LIMIT).sum() * DT_H)
    # occupant rows are consistent with zones.csv occupancy
    assert occ.groupby(["tick", "zone_id"]).size().sort_index().to_numpy().tolist() == \
        z[z.occupancy > 0].sort_values(["tick", "zone_id"]).occupancy.to_numpy().tolist()


def test_invalid_pmv_never_counted_comfortable_in_summer(scenarios, tmp_path):
    """A hot, humid variant (old summer fixture: 32 C, 60 % RH outdoors) drives indoor vapour
    pressure out of the ISO 7730 domain; invalid PMV must never count as comfortable."""
    from energytwin.sim.engine import SimEngine

    sc = scenarios["summer"]
    humid = sc.model_copy(update={"weather": tuple(w.model_copy(update={"temperature_c": 32.0, "rh_pct": 60.0})
                                                   for w in sc.weather)})
    SimEngine().simulate(humid, "fixed", 301, tmp_path / "humid")
    _, summ, _, _, _ = load(tmp_path / "humid")
    assert summ["invalid_comfort_person_hours"] > 0
    assert summ["comfort_fraction"] <= 1 - summ["invalid_comfort_person_hours"] / summ["occupied_person_hours"] + 1e-12
