"""Sensitivity: replace the fixture's summer outdoor T/RH by the Bucharest Meteonorm 8 August table
printed in Lecture 2 (p10, hourly, UTC; each hour held for 4 ticks); irradiance/PV/wind unchanged.
Tests whether the summer 'invalid PMV' hours come from the fixture weather (constant 60 % RH at up to
32 C) or from the moisture model. Not a spec scenario: a validation experiment only.
    backend/.venv/Scripts/python docs/validation/scripts/summer_course_weather.py
"""
from __future__ import annotations

import json
from pathlib import Path

from energytwin.contracts import Scenario, load_scenario
from energytwin.sim.engine import SimEngine

T = [22.5, 21.8, 21, 21, 20.7, 20.9, 22, 23.3, 24.4, 25.6, 26.3, 26.9, 27.3, 27.7, 27.9, 27.9, 27.3, 26.7,
     25.9, 24.6, 23.3, 22, 20.6, 19.3]
RH = [83, 89, 90, 91, 89, 86, 80, 80, 62, 55, 54, 53, 48, 47, 46, 44, 56, 46, 49, 53, 53, 55, 59, 60]
sc = load_scenario("fixtures/summer.json")
d = sc.model_dump()
for w in d["weather"]:
    h = w["tick"] // 4
    w["temperature_c"], w["rh_pct"] = T[h], float(RH[h])
d["id"] = "summer-course-weather"
sc = Scenario.model_validate(d)
eng, out, seeds = SimEngine(), Path("runs/validation/summer_course_weather"), [201, 202, 203]
# ML controllers are omitted: they raise IncompatibleModelError here (outdoor RH is outside training range)
res = eng.compare(sc, ["fixed", "physics"], seeds, out, Path("runs/validation/models"))
summ = {c: {k: v["mean"] for k, v in s.items() if k in (
    "total_load_kwh", "comfort_fraction", "comfort_violation_person_hours", "co2_violation_person_hours")}
        for c, s in res.summary["stats"].items()}
import pandas as pd  # noqa: E402
df = pd.read_csv(out / "compare.csv")
g = df.groupby("controller")[["total_load_kwh", "comfort_violation_person_hours", "invalid_comfort_person_hours",
                              "comfort_fraction", "co2_violation_person_hours"]].mean()
g.to_csv("docs/validation/results/summer_course_weather_means.csv", float_format="%.4g")
print(g.round(3).to_string())
