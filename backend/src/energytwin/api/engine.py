"""Lazy engine resolution; tests replace this function or pass an engine explicitly."""
from __future__ import annotations

from energytwin.contracts import Engine, MissingArtifactError


def get_engine(physics_fallback: bool = False) -> Engine:
    """physics_fallback: ML controllers switch to the physics predictor, logged per decision,
    when a model is missing or out of domain (spec 04: explicit fallback only if configured)."""
    try:
        from energytwin.sim.engine import SimEngine
    except ImportError as exc:
        raise MissingArtifactError("simulation engine not available") from exc
    return SimEngine(fallback_to_physics=physics_fallback)
