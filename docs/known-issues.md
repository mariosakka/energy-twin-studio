# Known issues
| Issue | Impact | Severity | Status | Workaround / next step |
|---|---|---|---|---|
| 3D scene never rendered in a real browser (jsdom has no WebGL) | orbit, raycast clicks, interpolation unverified | medium | open | manual GPU smoke before demo; run `frontend/e2e/` after `npx playwright install` |
| PMV library vs Lab 2: 1.712 vs 1.767 (PPD 62.4 vs 65.3 %) | inside spec tolerance, PPD margin tight (2.9 of 3 pp) | low | accepted | documented method difference; optional course-algorithm implementation |
| ISO 7730 domain (air temperature 10–30 °C, abs(PMV) ≤ 2) | hot summer states become `invalid_comfort_person_hours`, not violations | low | accepted | report invalid hours alongside violations |
| Frontend bundle 2.3 MB single chunk (full ECharts import) | slower first load | low | open | code-split / import ECharts modules selectively |
| CO2 rule (Lecture 3 p7) cannot hold 1000 ppm at 5e-6 m3/s/person (validation D7) | fixed baseline violates CO2 (~51 of 72 person-h); CO2 comparison vs controllers not like-for-like | low | accepted | ADR-023; report caveat, rule unchanged |
| No latent HVAC | humid or hot synthetic days would give invalid PMV hours; with the course summer weather they are 0 (validation 2) | low | accepted (spec P0) | latent model is P1; report invalid hours |
| One-step control (H = 1), setback 16 C / 28 C and 1 h pre-conditioning are assumptions (ADR-020) | winter arrival still 19.3 C (PMV -0.9) for schedule-aware controllers; reactive `pmv` arrives at 16.3 C (comfort 0.738) | low | accepted | multi-step horizon (P1) |
| D13/D14: MLP MAE 0.212 degC, not converged at 500 iterations; RF under-reacts to HVAC (summer comfort 0.845 vs physics 0.947) | learned controllers are not equal to physics in all metrics | low | open | tune MLP max_iter; documented limitation |
| Fault twin is a perfect model (ADR-021) | real detection would be weaker | low | accepted | disclosed; inject model mismatch in future work |
| Validation D1-D3, D5-D10 (third validation, commit 47af6ee) | see [validation/README.md](validation/README.md) | - | D1-D3, D5, D6 (schedule-aware), D8-D12 closed; D7 accepted (ADR-023); D13/D14 open | - |
| D11/D12 fixed in 47af6ee (PV-derate detection on the faulted sensor; dataset lounge occupancy 0..8) | strict `simulate` with learned controllers works on the base fixtures (seed 7, both seasons); PV derate detected on 8/8 seeds (validation 3) | - | closed | residual detector has 23 false alarms over 8 seeds (precision 0.848) |
