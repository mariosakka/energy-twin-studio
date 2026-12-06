# Independent validation (A8)

All data is synthetic simulator output (ADR-005). No real-building calibration, no real savings claim. Numbers below were copied from commands actually run; raw run directories are in the git-ignored `runs/validation/`, small tables in [results/](results/).

## Environment
Python 3.14.7 (CI baseline 3.11), numpy 2.5.5, pandas 3.1.2, scikit-learn 1.9.1, scipy 1.18.1, pythermalcomfort 4.8.1, pydantic 2.14.4, pytest 9.2.0. Windows 11. Repo commit at validation time: `ecf1f2ccbf0f30d3a03979df7acbd5303c2fe28c` (`git rev-parse HEAD`; working tree also contained the uncommitted A8 files; run manifests record this SHA).

## Reproduction (repo root, Git Bash)
```
ET=backend/.venv/Scripts/energytwin
$ET validate --scenario fixtures/summer.json --json
$ET dataset --scenario fixtures/summer.json --scenario fixtures/winter.json --seeds 101,102,103,104,105,106,107,108,109,110,111,112 --out runs/validation/data --json
$ET train --dataset runs/validation/data --models linear,rf,mlp --out runs/validation/models --json
$ET evaluate --models runs/validation/models --dataset runs/validation/data --out runs/validation/eval --json
for s in summer winter; do $ET compare --scenario fixtures/$s.json --controllers fixed,pmv,physics,linear,rf,mlp --models runs/validation/models --seeds 201,202,203,204,205,206,207,208 --out runs/validation/compare_$s --json; done
$ET faults --scenario fixtures/summer_fault.json --seed 42 --out runs/validation/faults --json
$ET simulate --scenario fixtures/summer.json --controller fixed --seed 42 --out runs/validation/smoke --json
backend/.venv/Scripts/python docs/validation/scripts/matched_forecast.py summer   # and winter; Python API only (CLI has no forecast_mode option)
bash docs/validation/scripts/check_all.sh                                        # `energytwin check` on every run dir
backend/.venv/Scripts/python docs/validation/scripts/analyze.py                   # paired tables -> docs/validation/results
backend/.venv/Scripts/python docs/validation/scripts/action_sweep.py
backend/.venv/Scripts/python docs/validation/scripts/summer_course_weather.py
backend/.venv/Scripts/python -m pytest backend/tests/acceptance -q
```
Held-out design: the dataset (and so train/validation/test) uses seeds 101-112 only; the controller comparisons use seeds 201-208, which never appear in the dataset (asserted in `test_split_is_trajectory_disjoint_and_models_never_see_test` and by reading `results/split.json`). The split is by whole (scenario, seed) trajectory: 16 train / 4 validation / 4 test groups; seeds 103 and 110 are test, 105 and 108 validation. `train` fits on the train rows only (verified by an independent refit, see tests). Caveat: compare scenarios vary only the schedule (`vary_scenario`); weather and thermal parameters are the base fixture's, which lie inside the family the models trained on (dataset members perturb weather/UA/C around the same fixtures). So "held-out" means unseen seeds/schedules, not out-of-family conditions.

## Results actually obtained
- CLI: all commands rc 0 (`ok: true`). `check` on **202/202** run dirs OK (`results/check_results.txt`; includes compare, matched, faults, smoke, sensitivity runs).
- `pytest backend/tests`: **155 passed**, 0 failed (6 warnings, incl. MLP ConvergenceWarning at max_iter 500). `pytest backend/tests/acceptance`: **31 passed**. `ruff check backend/tests/acceptance`: clean.
- Frontend tests/build, API-over-HTTP and browser/3D were not run by A8 (not verified).

## Evidence table
| Claim | Command / test | Actual result | Status |
|---|---|---|---|
| Energy totals, import/export identity, cost, peak recompute from raw CSV | `test_metrics_independent.py::test_energy_totals_and_identities` (3 runs) | match summary.json within 1e-9 | PASS |
| HVAC and equipment kWh follow from logged actuator actions (COP 3/3.2, fan 500 W per m3/s) | `..::test_hvac_and_equipment_energy_rederived_from_actuators` | match within 1e-9 kWh | PASS |
| PV kWh follows course NOCT equations from config weather | `..::test_pv_energy_rederived_from_course_noct_model` | match within 1e-9 | PASS |
| Comfort fraction, violation, invalid, worst profile, CO2 person-hours recompute; invalid never comfortable | `..::test_comfort_and_co2_metrics_rederived`, `test_invalid_pmv_never_counted_comfortable_in_summer` | match; invalid hours > 0 exercised | PASS |
| Determinism | `test_determinism_and_heldout.py` | same seed gives byte-equal zones/energy/occupants/decisions/summary; dataset equal | PASS |
| Split disjoint, models never see test, evaluate = test rows only | same file | train/val/test seeds disjoint; saved linear model equals independent refit on train rows only and differs from a train+test refit; evaluate MAE (model, persistence) equals independent recomputation | PASS |
| Numeric acceptance (spec 06) | `test_numeric_acceptance.py` | -0.06 K Euler step; interzone net < 1e-8 W; PPD(0)=5, PPD(.5)=10.23; PV 900 W/m2, 30 C = 186.0 W (185 +-2); 6 kW/COP3 for 15 min = 0.5 kWh; CO2 and moisture cases; 96 rows per zone | PASS |
| PMV vs Lab 2 | same file | library 1.712 / PPD 62.4 vs course 1.767 / 65.3 (within spec tolerances 0.1 and 3 pp); independent ISO-7730 reimplementation of the printed Lab 2 algorithm converges to 1.710, so the 1.767 sample is not reproducible from the printed equations at tight tolerance | PASS with note |
| Held-out surrogate accuracy | `evaluate` | test MAE degC: linear 0.1808, rf 0.1758, mlp 0.1790; persistence 0.4174; physics predictor 0.0029 | PASS (see D4) |
| Controller comparison, 8 seeds, both seasons | `compare` | `results/compare_paired_tables.md` | reported, no ML win |
| Matched forecast (ADR-012) | `matched_forecast.py` | same conclusions; `results/matched_paired_tables.md` | reported |
| Fault detection | `faults` | both detectors precision 0.5, recall 1.0 / 0.9375, 16 / 15 false alarms | weak (D5) |
| `pmv` == `physics` | analyze.py; 48/48 CSVs byte-identical, all decisions equal | confirmed | defect D1 |

## Gate checklist (spec 07)
G2: end-to-end CLI both seasons, reproducible artifacts: PASS (above). API tests (in the 155) pass; frontend build/typecheck/tests: NOT RUN by A8, so G2 for the frontend is unverified here.
G3: evidence table with actual results: PASS (this file). Screenshots from a running UI: NOT DONE (no browser run). Demo checklist: steps 2 (separate runs, same seed), 5 (CLI commands above) are covered by CLI evidence; steps 1, 3, 4 need the UI (not verified). Disclosed assumptions: below.

## Defects and findings
| ID | Severity | Where | Evidence | Suggested owner |
|---|---|---|---|---|
| D1 | medium | `control/controllers.py` PmvReactiveController; ADR-012 | `pmv` forecast occupancy = `present_profiles(scenario, z, obs.tick)` = `occupancy_counts(sc, t)`, the same as the shared forecast; weather is the same persistence forecast; same optimizer and predictor. Result: identical decisions and CSVs on 48/48 files (max metric difference 0.0). Only 4 distinct headline policies. Spec-faithful fix (not implemented): make `pmv` truly reactive (use occupancy and PMV from the previous interval or sensors, no schedule knowledge; evaluate against measured current conditions) and keep `physics` as the lookahead reference with the schedule (and `perfect` forecast or H>1 as option). | A7/A4 |
| D2 | medium | `fixtures/summer.json` + no latent HVAC | Invalid PMV hours (summer fixed 34.97 of 72 occupied person-h) are caused by vapour pressure > 2700 Pa (157 of 159 invalid occupied rows in fixed seed 206; no row is invalid for T>30). Fixture outdoor air is 32 C at constant 60 % RH (w = 18.0 g/kg); sensible-only cooling to 24 C gives about 96 % RH, plus occupant moisture saturates the zone. Lecture 2 p10 Bucharest 8 Aug data peak at 27.9 C, 46 % (w about 10.8 g/kg). Sensitivity run with the course table (seeds 201-203): invalid 0 h, physics comfort fraction 0.968 vs fixed 0.773, load 11.44 vs 12.29 kWh (`results/summer_course_weather_means.csv`). Moisture model is physically self-consistent; the defect is the fixture (and absent latent cooling), not the equations. Fix: fixture RH profile from the course table and/or latent HVAC; or report PMV outside ISO domain flagged. | A1/A7 |
| D3 | medium | `ml` linear surrogate, `control/optimizer.py` | Linear model has essentially zero airflow response (mean dT -0.0001 K for airflow 0.026 to 0.2 m3/s, physics 0.29 K hot / -0.37 K cold; `results/action_sweep.json`). It cannot represent the airflow x (T_out - T) interaction, so the linear controller over-ventilates in summer (mean occupied airflow 0.112 vs 0.020 m3/s fixed; +2.43 kWh, +2.04 RON vs fixed, worse on 8/8 seeds). RF under-reacts to HVAC (+0.47 vs physics +0.79 K per 3 kW), linear over-reacts (+1.06). Also unscaled sklearn LinearRegression is ill-conditioned (feature std ratio 7.4e6): train MAE 0.170 vs 0.0877 for OLS on standardized features; test MAE 0.181 vs 0.108. | A3 |
| D4 | info | evaluation design | ML only learns the simulator; physics predictor (MAE 0.0029) shares the generating equations, so surrogate accuracy is optimistic and no real-world claim follows. Training features use true interval weather, deployment uses persistence weather. | report |
| D5 | medium | `sim/engine.py` `faults`, `faults/detect.py` | Healthy residuals are numerical noise (thresholds 0.0008-0.0016 K, CO2 and PV thresholds exactly 0.0; 97 fit rows): no sensor-noise model. Expected values come from the healthy run's true trajectory; after the +3 K offset the fixed thermostat over-cools, so the faulty run's true state diverges and residuals persist in all three zones (alerts ticks 56-70 plus tick 78 against fault window 40-55): 15-16 "false alarms" are consequences, not noise. Isolation forest fit on near-constant data. One scenario and seed only; contamination 0.01 not tuned (Lab 9 uses 2 %). Fix: expected = one-step prediction from the run's own previous state (or a redundant sensor), add sensor noise, tune on validation, multiple seeds. | A4/A7 |
| D6 | medium | `control/optimizer.py` | One-step controllers idle when vacant (zero violation, minimum energy), so winter zones drift to about 12 C and arrive cold: office 12.0 C before occupancy, PMV -1.98 at first occupied tick, about 13 ticks (3.25 h) to reach 22 C. Predictive winter comfort fraction 0.608 vs 0.635 fixed (6/8 seeds worse), and 2.97 invalid person-h (cold, outside ISO domain) in every predictive controller vs 0 for fixed. In the infeasible case CO2 is traded against PMV in one aggregate (normalised sum), giving 14-18 CO2 person-h in winter. | A4 (multi-step P1) |
| D7 | low | CO2 rule vs 1000 ppm limit | Course rule 15 m3/h/person gives about 1200 ppm rise at the generation of 5e-6 m3/s/person; the fixed baseline (rule only) violates CO2 for 50.8 of 72 person-h. Predictive controllers beat fixed on CO2 partly by exceeding the rule, so CO2 comparison is not like-for-like. | spec/A7 |
| D8 | low | ML controllers vs outdoor RH | Dataset never varies RH (60 or 80 %); ML controllers raise IncompatibleModelError (OOD gate) on the course humidity table. Behaviour is by design (no fallback unless flagged) but limits use. | A3 |
| D9 | low | docs | Ventilation rule is from Lecture 3 p7 (1.1 m3/h/m2, 15 m3/h/person), not Lab 9 p13 (which only gives outdoor CO2 400-420 ppm). No wall U-value layer calculator in code (Lab 4; ADR-011 optional); UA is input directly. `peak_kw` is peak grid import after PV, not building load. "Known schedule" given to controllers is the realised schedule including random variations. | A7 docs |
| D10 | low | `known-issues` | `perfect` forecast not exposed in CLI. (fixed: ADR-022 `--forecast-mode`) | A6 |

No energy-ledger, unit, or controller-sees-truth defect found: ledger identities and actuator-derived energy re-derive exactly; controllers read observations, forecast and static config only (the persistence forecast at tick 0 uses weather[0], a negligible exception).

## Course alignment
| Item | Source | Implementation | Test | Status |
|---|---|---|---|---|
| PV NOCT model, 230 W Kyocera, mu_Isc=0.0006*Isc, mu_U0=-0.0036*U0 | Lab 6 p1 (file "Lab 6"); spec calls it Lab 6/7 | `physics/pv.py`, `contracts/constants.py` | `test_pv_lab_examples`, PV rederivation | PASS: 186.0 W at 900 W/m2, 30 C; G=500, 12 C case matches closed form |
| PMV/PPD, sample 1.767 / 65.3 | Lab 2 pp1-3 | `occupants/comfort.py` (pythermalcomfort ISO 7730, domain limits) | `test_lab2_pmv_sample_within_spec_tolerance`, reimplementation test | PASS within spec tolerance; 1.712 vs 1.767 (reimplementation of printed algorithm gives 1.710) |
| PPD formula | Lab 2 p3 | `ppd_from_pmv` | `test_ppd_benchmarks` | PASS |
| Ventilation rule (1.1 m3/h/m2 + 15 m3/h/person) | Lecture 3 p7 (not Lab 9 p13) | `min_ventilation_m3_s` | `test_ventilation_rule_lecture3` | PASS; see D7, D9 |
| CO2 balance, outdoor 400-420 ppm | Lab 9 p13 | `physics/air.py` (420 ppm) | `test_co2_dynamics` | PASS (balance equation is a project extension) |
| Wall U = 1/(1/hi + sum d/k + 1/ho) | Lab 4 p1-2 | not implemented (UA input) | none | GAP (ADR-011 optional) |
| LR / RF / MLP, train-only scaling, split | Lab 8 pp17-24 | `ml/models.py`; grouped trajectory split, not chronological (Lab: Jan-Sep train, Oct-Dec test); RF 100 trees depth 12 (lab 200) | split tests | ADAPTED (24 h trajectories; grouped by seed) |
| Residual and Isolation Forest | Lab 9 pp2-7 | `faults/detect.py`, contamination 0.01 (lab 2 %) | unit tests + `faults` | IMPLEMENTED, weak evidence (D5) |
| Heat loss, ventilation 0.34 V (T_i-T_e) | Lecture 3 p7 | `physics/thermal.py` (rho cp q = 0.335 W per m3/h) | analytic tests | PASS |

## Assumptions
- Compare uses 8 seeds per season (spec minimum 5); seeds vary only the occupant schedule. No significance tests; with n=8 and std about 0.5-0.9 kWh, summer energy differences of about 0.1 kWh between controllers are not distinguishable from zero.
- ML trained once (seed 0) with the tiny validation grid; MLP did not converge in 500 iterations.
- Runtimes in compare.csv are inflated by running both seasons in parallel.
- Weather fixtures are illustrative; schedule UTC; tariff 1 RON/kWh.
