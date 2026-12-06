# Known issues

| Issue | Impact | Severity | Status | Workaround / next step |
|---|---|---|---|---|
| 3D scene never rendered in a real browser (jsdom has no WebGL) | orbit, raycast clicks, interpolation unverified | medium | open | manual GPU smoke before demo; run `frontend/e2e/` after `npx playwright install` |
| PMV library vs Lab 2: 1.712 vs 1.767 (PPD 62.4 vs 65.3 %) | inside spec tolerance, PPD margin tight (2.9 of 3 pp) | low | accepted | documented method difference; optional course-algorithm implementation |
| ISO 7730 domain (air temperature 10–30 °C, abs(PMV) ≤ 2) | hot summer states become `invalid_comfort_person_hours`, not violations | low | accepted | report invalid hours alongside violations |
| Frontend bundle 2.3 MB single chunk (full ECharts import) | slower first load | low | open | code-split / import ECharts modules selectively |
| `pmv` and `physics` controllers are identical under the shared persistence forecast | five headline strategies effectively four | medium | open | differentiate (e.g. PMV reactive without schedule lookahead) or report as one policy |
| No latent HVAC (summer fixtures now use the Lecture 2 p10 Bucharest 8 Aug T/RH, validation D2) | humid or hot synthetic days can still give invalid PMV hours; old 32 C / 60 % RH fixture gave 31–36 of 72 | low | accepted (spec P0) | report invalid hours; latent model is P1 |
| One-step control does not pre-heat in winter | ~40 % less load than fixed but comfort fraction 0.62 vs 0.655 | low | accepted | multi-step horizon (P1) |
| Fault detection precision 0.5, 15–16 false alarms; one scenario/seed | weak detection evidence | medium | open | expected values from the faulty run's own physics prediction; tune contamination on validation |
| Validation defects D1–D10 (pmv≡physics, summer fixture humidity, linear surrogate scaling, fault expected values, no pre-heat, CO2 rule, RH not varied in dataset, CLI forecast_mode) | limits scientific conclusions | medium | open | see [validation/README.md](validation/README.md) |
| CO2 rule (Lecture 3 p7) cannot hold 1000 ppm at 5e-6 m3/s/person (validation D7) | fixed baseline violates CO2 (~51 of 72 person-h); CO2 comparison vs controllers not like-for-like | low | accepted | ADR-023; report caveat, rule unchanged |
