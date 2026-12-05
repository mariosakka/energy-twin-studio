"""Matched-forecast comparison (ADR-012). The CLI exposes no forecast_mode option, so this uses the
Python API (SimEngine(forecast_mode="perfect")) with exactly the same scenario, seeds, models and
controller set as the CLI compare. Output layout is identical to `energytwin compare`.
    backend/.venv/Scripts/python docs/validation/scripts/matched_forecast.py summer
"""
from __future__ import annotations

import sys
from pathlib import Path

from energytwin.contracts import load_scenario
from energytwin.sim.engine import SimEngine

season = sys.argv[1]
seeds = [int(s) for s in (sys.argv[2] if len(sys.argv) > 2 else "201,202,203,204,205,206,207,208").split(",")]
res = SimEngine(forecast_mode="perfect").compare(
    load_scenario(f"fixtures/{season}.json"), ["fixed", "pmv", "physics", "linear", "rf", "mlp"], seeds,
    Path(f"runs/validation/matched_{season}"), Path("runs/validation/models"))
print(res.summary["forecast_mode"], res.summary["fallback_ticks"])
