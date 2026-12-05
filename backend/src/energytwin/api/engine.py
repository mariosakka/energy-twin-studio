"""Lazy engine resolution; tests replace this function or pass an engine explicitly."""
from __future__ import annotations

from energytwin.contracts import Engine, MissingArtifactError


def get_engine() -> Engine:
    try:
        from energytwin.sim.engine import SimEngine
    except ImportError as exc:
        raise MissingArtifactError("simulation engine not available") from exc
    return SimEngine()
