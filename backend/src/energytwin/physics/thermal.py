"""Explicit-Euler lumped RC zone integrator, shared by advance() and the temperature predictor.

C_i dT_i/dt = g_i (T_out - T_i) + q_i + sum_j UA_ij (T_j - T_i)   [W]
(Lecture 3 thermal load; spec 03-physics.md). g_i = UA_ext + rho cp q_vent.
"""
from __future__ import annotations

import math

import numpy as np

from energytwin.contracts.constants import MAX_SUBSTEP_S, SUBSTEP_STABILITY_FACTOR


def substep_count(dt_s: float, cap_j_k: np.ndarray, conductance_w_k: np.ndarray,
                  extra_limit_s: np.ndarray | float = math.inf) -> np.ndarray:
    """Substeps per element: h <= 60 s, h <= 0.2 C / sum(conductances), h <= extra_limit_s."""
    with np.errstate(divide="ignore"):
        h = np.minimum(MAX_SUBSTEP_S, SUBSTEP_STABILITY_FACTOR * cap_j_k / conductance_w_k)
    h = np.minimum(h, extra_limit_s)
    return np.maximum(1, np.ceil(dt_s / h - 1e-9)).astype(int)


def integrate(t0: np.ndarray, cap: np.ndarray, g_out: np.ndarray, t_out: float, q_w: np.ndarray,
              ua: np.ndarray, dt_s: float, n: np.ndarray) -> tuple[np.ndarray, float]:
    """Integrate dt_s with n[i] equal substeps for element i. ua is the symmetric interzone
    matrix (zeros for independent rows). Returns (T_end, max |energy balance error| in W), the
    error being sum(C dT)/h minus the summed external inflows (interzone terms must cancel)."""
    t = t0.astype(float).copy()
    h = dt_s / n
    ua_sum = ua.sum(axis=1)
    err = 0.0
    for k in range(int(n.max())):
        active = k < n
        ext = g_out * (t_out - t) + q_w
        dt_k = h / cap * (ext + ua @ t - ua_sum * t) * active
        if ua.any():
            err = max(err, abs(float((cap * dt_k / h)[active].sum() - ext[active].sum())))
        t = t + dt_k
    return t, err
