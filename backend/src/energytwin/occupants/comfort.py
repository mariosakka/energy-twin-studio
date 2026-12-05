"""PMV/PPD evaluator wrapping pythermalcomfort 4.8.1.

Standard: ISO 7730 (pmv_ppd_iso, Fanger model) with its applicability limits enforced
(10<tdb<30, 10<tr<40, 0<vr<1, 0.8<met<4, 0<clo<2, pa<2700 Pa, |PMV|<=2); outside them the
library returns NaN and we report valid=False with the library's warning as reason. Course ref:
Labs/Lab 2 pp1-3. The supplied air velocity is used as the relative air speed directly and clo
is taken as given: no activity-generated air-speed (v_relative) or dynamic clothing correction,
matching the Lab 2 inputs. PPD is computed here from PMV (ppd_from_pmv), not taken from the
library.
"""
from __future__ import annotations

import math
import warnings

from pythermalcomfort.models import pmv_ppd_iso

from energytwin.contracts import ComfortInputs, ComfortResult, Zone
from energytwin.contracts.constants import AIR_VELOCITY_M_S


def ppd_from_pmv(pmv: float) -> float:
    """Fanger/ISO 7730 PPD [%] = 100 - 95 exp(-0.03353 PMV^4 - 0.2179 PMV^2)."""
    return 100.0 - 95.0 * math.exp(-0.03353 * pmv**4 - 0.2179 * pmv**2)


def radiant_temperature_c(air_c: float, zone: Zone) -> float:
    """Radiant proxy: air temperature plus the zone's configured offset [degC]."""
    return air_c + zone.radiant_offset_c


def default_inputs(air_c: float, rh_pct: float, zone: Zone) -> ComfortInputs:
    return ComfortInputs(air_c, radiant_temperature_c(air_c, zone), rh_pct, AIR_VELOCITY_M_S)


class PmvComfortEvaluator:
    def evaluate(self, inputs: ComfortInputs, clo: float, met: float) -> ComfortResult:
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            try:
                r = pmv_ppd_iso(tdb=inputs.air_temperature_c, tr=inputs.radiant_temperature_c,
                                vr=inputs.air_velocity_m_s, rh=inputs.rh_pct, met=met, clo=clo,
                                round_output=False)
                pmv = float(r.pmv)
            except Exception as e:  # library rejects e.g. non-finite/negative input
                return ComfortResult(None, None, False, f"pmv failed: {e}")
        if not math.isfinite(pmv):
            reason = "; ".join(str(w.message) for w in caught) or "non-finite PMV"
            return ComfortResult(None, None, False, reason)
        return ComfortResult(pmv, ppd_from_pmv(pmv), True)
