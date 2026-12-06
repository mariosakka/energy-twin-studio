"""Wall U-value from layers (Lab 4 p1: k = (1/alpha_i + sum(d/lambda) + 1/alpha_e)^-1; ADR-011)."""
from __future__ import annotations

from collections.abc import Sequence

H_INSIDE_W_M2K = 8.0   # Lab 4 p1: alpha_I, heated zone (6 for floor, 12 unheated)
H_OUTSIDE_W_M2K = 24.0  # Lab 4 p1: alpha_E


def u_value_w_m2k(layers: Sequence[tuple[float, float]], h_inside: float = H_INSIDE_W_M2K,
                  h_outside: float = H_OUTSIDE_W_M2K) -> float:
    """U [W/m2K] of (thickness_m, conductivity_w_mk) layers plus inside/outside film coefficients."""
    if h_inside <= 0 or h_outside <= 0:
        raise ValueError("film coefficients must be > 0")
    if any(d < 0 or k <= 0 for d, k in layers):
        raise ValueError("thickness must be >= 0 and conductivity > 0")
    return 1.0 / (1.0 / h_inside + sum(d / k for d, k in layers) + 1.0 / h_outside)


def ua_adjustment_w_k(opaque_area_m2: float, u_old: float, u_new: float) -> float:
    """Change to ADD to a zone's ua_ext_w_k when only the opaque wall changes (windows/other parts kept)."""
    if opaque_area_m2 < 0:
        raise ValueError("opaque_area_m2 must be >= 0")
    return opaque_area_m2 * (u_new - u_old)
