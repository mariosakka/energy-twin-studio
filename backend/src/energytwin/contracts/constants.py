"""Physical constants and illustrative defaults (specs/03-physics.md, 04-ml-control.md).

Defaults are assumptions, not regulations or calibrated values (ADR-009). Change only with an ADR.
"""

DT_S = 900
MAX_SUBSTEP_S = 60.0
SUBSTEP_STABILITY_FACTOR = 0.2  # substep <= 0.2 * C / sum(conductances)

AIR_DENSITY_KG_M3 = 1.2
AIR_CP_J_KG_K = 1006.0
ATM_PRESSURE_PA = 101325.0
LATENT_HEAT_J_KG = 2.45e6

CO2_OUTDOOR_PPM = 420.0
CO2_GENERATION_M3_S_PER_PERSON = 5e-6
CO2_LIMIT_PPM = 1000.0  # scenario threshold, not a medical/safety guarantee

PERSON_SENSIBLE_W = 75.0
PERSON_LATENT_W = 45.0
PERSON_MOISTURE_KG_S = PERSON_LATENT_W / LATENT_HEAT_J_KG
EQUIPMENT_SENSIBLE_FRACTION = 1.0  # fixtures/README: all equipment power becomes heat

COP_HEAT = 3.0
COP_COOL = 3.2
# ADR-013 (A0): fan power proportional to outdoor airflow; specific fan power 500 W per m3/s
# is an illustrative assumption the spec leaves open.
FAN_W_PER_M3_S = 500.0

AIR_VELOCITY_M_S = 0.15
RADIANT_OFFSET_DEFAULT_C = {"winter": -2.0, "summer": 1.0}
PMV_BAND = (-0.5, 0.5)

FIXED_SETPOINT_C = {"winter": 22.0, "summer": 24.0}
FIXED_DEADBAND_C = 0.5
FIXED_GAIN_W_K = 1000.0
HVAC_LEVELS = (-1.0, -0.5, 0.0, 0.5, 1.0)  # fraction of applicable signed capacity

# Course PV example (Kyocera 230 W, NOCT variant, Lab 6)
PV_NOCT_C = 45.0
PV_ISC_STC_A = 8.36
PV_MU_ISC_A_K = 0.005016
PV_U0_STC_V = 36.9
PV_MU_U0_V_K = -0.13284
PV_FILL_FACTOR = 0.746


def min_ventilation_m3_s(floor_area_m2: float, occupants: int) -> float:
    """Course example rule (1.1*area + 15*N)/3600 m3/s; experiment rule, not legal compliance.
    Applied when occupied; 0 when vacant."""
    return (1.1 * floor_area_m2 + 15.0 * occupants) / 3600.0 if occupants > 0 else 0.0
