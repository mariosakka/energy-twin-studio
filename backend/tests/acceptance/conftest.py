"""A8 acceptance fixtures: small real runs generated in tmp (no mocks)."""
from __future__ import annotations

from pathlib import Path

import pytest

from energytwin.contracts import load_scenario
from energytwin.sim.engine import SimEngine

FIX = Path(__file__).resolve().parents[3] / "fixtures"


@pytest.fixture(scope="session")
def scenarios():
    return {"summer": load_scenario(FIX / "summer.json"), "winter": load_scenario(FIX / "winter.json")}


@pytest.fixture(scope="session")
def runs(tmp_path_factory, scenarios):
    """name -> run dir. fixed (both seasons) and one predictive physics run (summer)."""
    root, eng, out = tmp_path_factory.mktemp("acc"), SimEngine(), {}
    for name, season, ctrl, seed in (("summer_fixed", "summer", "fixed", 301),
                                     ("winter_fixed", "winter", "fixed", 302),
                                     ("summer_physics", "summer", "physics", 303)):
        out[name] = root / name
        eng.simulate(scenarios[season], ctrl, seed, out[name])
    return out
