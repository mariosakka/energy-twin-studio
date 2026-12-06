# Independent validation (A8), third run (after D1-D12 fixes)

All data is synthetic simulator output (ADR-005). No real-building calibration, no real savings claim. Numbers below were copied from commands actually run on 2026-12-06; raw run directories are in the git-ignored `runs/validation3/`, small tables in [results/](results/). The first validation (commit ecf1f2c) and the second (a849c46, `runs/validation2`) are superseded; the ML, dataset and fault numbers changed after the D11/D12 fixes, so only this run's numbers are valid.

## Environment
Python 3.14.7 (CI baseline 3.11), numpy 2.5.5, pandas 3.1.2, scikit-learn 1.9.1, scipy 1.18.1, pythermalcomfort 4.8.1, pydantic 2.14.4, pytest 9.2.0. Windows 11. All runs used code at commit `47af6ee98f97f79b5d189d0eab2ea0537f527949` (HEAD; recorded in each run manifest as `git_sha`; the working tree held only A8 doc/test changes).

## Reproduction (repo root, Git Bash)
```
ET=backend/.venv/Scripts/energytwin; R=runs/validation3
$ET validate --scenario fixtures/summer.json --json
$ET dataset --scenario fixtures/summer.json --scenario fixtures/winter.json --seeds 101,102,103,104,105,106,107,108,109,110,111,112 --out $R/data --json
$ET train --dataset $R/data --models linear,rf,mlp --out $R/models --json
$ET evaluate --models $R/models --dataset $R/data --out $R/eval --json
for s in summer winter; do
  $ET compare --scenario fixtures/$s.json --controllers fixed,pmv,physics,linear,rf,mlp --models $R/models --seeds 201,202,203,204,205,206,207,208 --out $R/compare_$s --json
  $ET compare --scenario fixtures/$s.json --controllers fixed,pmv,physics,linear,rf,mlp --models $R/models --seeds 201,202,203,204,205,206,207,208 --forecast-mode perfect --out $R/matched_$s --json   # matched forecast (ADR-012, ADR-022)
done
$ET faults --scenario fixtures/summer_fault.json --seeds 42,43,44,45,46,47,48,49 --out $R/faults --json
$ET simulate --scenario fixtures/summer.json --controller fixed --seed 42 --out $R/smoke --json
for s in summer winter; do for c in linear rf mlp; do $ET simulate --scenario fixtures/$s.json --controller $c --seed 7 --models $R/models --out $R/d12_${s}_$c --json; done; done   # D12 strict check
bash docs/validation/scripts/check_all.sh                                          # `energytwin check` on every run dir
backend/.venv/Scripts/python docs/validation/scripts/analyze.py                    # paired tables -> docs/validation/results
backend/.venv/Scripts/python docs/validation/scripts/action_sweep.py
backend/.venv/Scripts/python docs/validation/scripts/paired_vs_physics.py
backend/.venv/Scripts/python docs/validation/scripts/defect_checks.py              # D1/D2/D6/D8 evidence
backend/.venv/Scripts/python -m pytest backend/tests/acceptance -q
```
Timings (wall, results/timings.txt): dataset 7 s, train 19 s, evaluate 6 s; the four compare runs ran in parallel with faults, smoke and the six D12 simulates: compare/matched 321 s each (parallel, so inflated), faults 85 s, smoke 25 s, each D12 simulate 41-45 s (parallel); `check` on 223 dirs about 8 min. Per-run runtime in compare.csv: fixed about 1 s, predictive 10-17 s (rf slowest).

Held-out design: dataset seeds 101-112 only (6912 temperature rows, 2304 PV rows, lounge occupancy 0..8 because seeds divisible by 3 keep the base schedule; groups 16 train / 4 validation / 4 test, `results/split.json`); controller comparisons use seeds 201-208 (never in the dataset); fault detectors are fit and tuned on seeds 10000-10003, evaluated on 42-49 (disjoint). Caveat: compare scenarios vary only the occupant schedule (`vary_scenario`); weather and thermal parameters are the base fixture's, inside the family the models trained on. "Held-out" means unseen seeds/schedules, not out-of-family weather.

## Results actually obtained
- CLI: all commands rc 0 (`ok: true`). `check` on **223/223** run dirs OK (`results/check_results.txt`). Fallback ticks: 0 for every controller in all 8 seeds x 2 seasons (compare and matched); no IncompatibleModelError. D12 strict check: `simulate` with linear, rf and mlp on seed 7, summer and winter, all rc 0, 0 fallback ticks.
- `pytest backend/tests`: **172 passed**, 0 failed (72+72+28 dots, no failures). `pytest backend/tests/acceptance`: **32 passed**. `ruff check backend/tests/acceptance docs/validation/scripts`: clean.
- Frontend tests/build, API over HTTP, browser/3D were not run by A8.

## Evidence table
| Claim | Command / test | Actual result | Status |
|---|---|---|---|
| Energy totals, import/export identity, cost, peak recompute from raw CSV | `test_metrics_independent.py` | match summary.json within 1e-9 | PASS |
| HVAC and equipment kWh follow from logged actuator actions | same | match within 1e-9 kWh | PASS |
| PV kWh follows course NOCT model | same | match within 1e-9 | PASS |
| Comfort fraction, violation, invalid, worst profile, CO2 recompute | same | match | PASS |
| Determinism, split disjoint, train-only fit, evaluate = test rows only | `test_determinism_and_heldout.py` | pass | PASS |
| pmv != physics on the same seed (D1) | new acceptance test + `defect_checks.py` | decisions differ; winter pmv arrives colder by > 1 K | PASS |
| Numeric acceptance (spec 06) | `test_numeric_acceptance.py` | Euler step, interzone balance, PPD, PV 186.0 W, 0.5 kWh, CO2/moisture | PASS |
| PMV vs Lab 2 | same | library 1.712 / 62.4 vs course 1.767 / 65.3 (within spec tolerance) | PASS with note |
| Surrogate accuracy, 1152 test rows, next-T MAE degC | `evaluate` (`results/eval_metrics.json`) | linear 0.0240 (R2 0.99999), rf 0.1638, mlp 0.2127; persistence 0.3994; physics predictor 0.0027. PV MAE W: linear 13.6, rf 4.5, mlp 3.8 | PASS (see D4) |
| Action sweep (D3) | `action_sweep.py` | see D3 | PASS |
| Controller comparison, 8 seeds, both seasons | `compare` | `results/compare_paired_tables.md`, `results/paired_vs_physics.md` | reported |
| Matched forecast via `--forecast-mode perfect` | `compare ... --forecast-mode perfect` | conclusions unchanged (`results/matched_paired_tables.md`); manifests show `forecast_mode: perfect` | PASS |
| Fault detection, 8 seeds | `faults --seeds` | residual threshold pooled precision 0.848, recall 1.0, F1 0.918, 23 false alarms, 16/16 events; IF precision 0.838, recall 0.523, F1 0.644, 13 false alarms, 16/16 events; PV derate detected on 8/8 seeds (D11 fixed) | PASS (perfect-model twin) |

Key results (mean over 8 seeds, persistence forecast; load kWh / comfort fraction / invalid person-h / CO2 person-h; 62.7 occupied person-h per run):

| controller | summer | winter |
|---|---|---|
| fixed | 12.26 / 0.791 / 0 / 50.8 | 29.94 / 0.635 / 0 / 50.8 |
| pmv | 11.38 / 0.919 / 0 / 0.41 | 22.94 / 0.738 / 0 / 11.1 |
| physics | 11.26 / 0.947 / 0 / 0.19 | 23.96 / 0.889 / 0 / 4.3 |
| linear | 11.31 / 0.952 / 0 / 0.19 | 23.94 / 0.890 / 0 / 4.3 |
| rf | 11.27 / 0.849 / 0 / 0.13 | 24.33 / 0.852 / 0 / 3.6 |
| mlp | 11.60 / 0.976 / 0 / 0.75 | 24.54 / 0.884 / 0 / 1.9 |

Paired differences (std, k/8 worse seeds) are in `results/compare_paired_tables.md`. Every predictive controller uses less load than fixed on 8/8 seeds in both seasons (summer -0.66 to -1.00 kWh, winter -5.4 to -7.0 kWh) and has a better comfort fraction (except rf summer +0.058, worse on 1/8 seeds); winter peak grid import is higher on 8/8 seeds (+0.34 to +0.52 kW). Versus physics (`results/paired_vs_physics.md`): linear is indistinguishable; mlp uses +0.34 kWh (summer) and +0.58 kWh (winter) more on 8/8 seeds, with summer comfort +0.029 (8/8) and winter comfort -0.005 (no difference); rf has -0.098 comfort in summer on 8/8 and -0.037 in winter; pmv (reactive) uses more in summer, less in winter and has -0.15 comfort fraction in winter.

## Gate checklist (spec 07)
G2: end-to-end CLI both seasons, reproducible artifacts: PASS. Frontend build/typecheck/tests/e2e: NOT RUN by A8.
G3: evidence table with actual results: PASS (this file). Screenshots / UI demo steps: NOT DONE here. Disclosed assumptions below.

## Defects: status after the fixes (commit a849c46)
| ID | Status | Evidence |
|---|---|---|
| D1 pmv == physics | **FIXED** | pmv vs physics, 8 seeds per season: zones.csv, energy.csv, occupants.csv, decisions (applied actions) and summary.json differ on 8/8 seeds in both seasons (0/48 identical, was 48/48). Max summary-metric difference 3.0 (summer, a person-hour count) and 12.0 (winter). Reason (ADR-020): pmv uses previous-interval occupancy and no pre-conditioning; physics uses the schedule for interval t and pre-conditions 1 h ahead. Winter first-occupied-tick zone temperature: pmv 16.3 C, physics 19.3 C, fixed 21.0 C (`results/defect_checks.json`). |
| D2 invalid summer PMV | **FIXED** | Summer fixtures use the Lecture 2 p10 Bucharest 8 Aug T/RH. Invalid person-hours 0 for all 6 controllers on all 8 seeds (was 29-35 of 72). Winter also 0. |
| D3 linear surrogate | **FIXED** | Action sweep on 1152 held-out rows (mean dT_next K): airflow 0.026 to 0.2 m3/s, outdoor hotter: physics +0.266, linear +0.285 (was -0.0001), rf +0.002, mlp +0.205; outdoor colder: physics -0.326, linear -0.335, rf -0.059, mlp -0.477. HVAC +3000 W: physics +0.752, linear +0.733, rf +0.552, mlp +1.034; -3000 W: -0.752, -0.733, -0.473, -0.895. Signs correct for all. Linear test MAE 0.0240 (was 0.181). Residual: RF under-reacts (airflow about 0, HVAC 0.55 vs 0.75), MLP over-reacts and does not converge in 500 iterations (MAE 0.2127; see D13, D14). `linear_conditioning` in action_sweep.json still shows raw-feature sklearn LR (feature std ratio 7.2e6); it is an illustration, not the shipped model. |
| D4 ML learns only the simulator | info, unchanged | physics predictor MAE 0.0027 vs linear 0.0240 (shares the generating equations). |
| D5 fault detection | **FIXED (perfect-model twin)** | Noise, digital-twin expectation, detectors fit/tuned on disjoint seeds, 8 eval seeds. Pooled over seeds 42-49 (2 events per seed): residual threshold precision 0.848, recall 1.0, F1 0.918, false alarms 23, events 16/16, mean delay 0.5 ticks; Isolation Forest precision 0.838, recall 0.523, F1 0.644, false alarms 13, events 16/16, mean delay 1.19 ticks. Per seed (`results/faults.json`): residual precision 0.8-0.94, recall 1.0; IF precision 0.71-1.0, recall 0.31-0.69. Tuned: residual percentile 99.9, IF contamination 0.02. The twin equals the plant (ADR-021), so real detection would be weaker. |
| D6 winter cold arrival / comfort | **FIXED for schedule-aware controllers, by design not for pmv** | Winter comfort fraction vs fixed 0.635: physics 0.889, linear 0.890, rf 0.852, mlp 0.884 (all 8/8 seeds better), pmv 0.738. Invalid hours 0 (was 2.97). Arrival temperature (first occupied tick, mean over 24 zone-seeds): fixed 21.0 C (PMV -0.52), physics 19.3 C (PMV -0.90), pmv 16.3 C (PMV -1.51). Setback floor is 16 C, so pmv arrives at the floor. CO2 person-h winter 1.9-11.1 (was 14-18). |
| D7 CO2 rule vs 1000 ppm | accepted (ADR-023) | fixed baseline still violates CO2 50.8 of 62.7 person-h in both seasons; predictive controllers 0.13-0.75 (summer), 1.9-11.1 (winter). Not like-for-like. |
| D8 ML out-of-domain | **FIXED** | 0 fallback ticks and 0 errors across 48 ML runs per forecast mode (3 ML controllers x 8 seeds x 2 seasons) and the six strict seed-7 simulates (see D12). Dataset varies RH; 10 % OOD margin. |
| D9 docs / U-value | **FIXED** | Lab 4 U-value calculator added (`physics/envelope.py`, unit test in a849c46); doc corrections; ADR-024. Not re-verified beyond the unit test. |
| D10 forecast mode in CLI | **FIXED** | `compare --forecast-mode perfect` ran (rc 0) and manifests record `forecast_mode: perfect`; results differ slightly from persistence (for example summer physics load 11.240 vs 11.261, pmv winter comfort 0.734 vs 0.738). |

### Defects found in the second validation (status now)
| ID | Status | Evidence |
|---|---|---|
| D11 PV derate not detected; event scoring per tick, not per sensor | **FIXED** (lead's commit 47af6ee) | Expected PV is the healthy-array model from weather; an event is detected only by an alert on the faulted sensor. In-window `pv.power_w` alerts across 8 seeds: residual 56, IF 33 (second validation: 0 and 0); PV derate detected on 8/8 seeds by both detectors; events 16/16. Cost: residual false alarms rose from 15 to 23 (precision 0.848). |
| D12 dataset occupancy 0..7 vs 8 in the base fixture | **FIXED** (47af6ee) | Dataset lounge occupancy now 0..8 (seeds divisible by 3 keep the base schedule). Strict `simulate` seed 7, linear/rf/mlp, summer and winter: 6/6 rc 0, fallback_ticks 0 (previously rc 3 `incompatible_model`). |
| D13 MLP unconverged (low, open) | open | MLP test MAE 0.2127, ConvergenceWarning at 500 iterations, HVAC response too strong (+1.034 K per 3 kW vs 0.752); its energy is +0.34 (summer) and +0.58 kWh (winter) above physics on 8/8 seeds. Tune max_iter. |
| D14 RF under-reacts to HVAC (low, open) | open | +0.552 vs +0.752 K per 3 kW, airflow response about 0: summer comfort 0.849 (-0.098 vs physics on 8/8 seeds). Limitation of tree models. |

No energy-ledger, unit or controller-sees-truth defect found: ledger identities and actuator-derived energy re-derive exactly (acceptance tests). Controllers now see noisy observations. `peak_kw` is peak grid import after PV (ADR-024).

## Course alignment
| Item | Source | Implementation | Test | Status |
|---|---|---|---|---|
| PV NOCT model, 230 W Kyocera | Lab 6 p1 | `physics/pv.py` | `test_pv_lab_examples`, PV rederivation | PASS: 186.0 W at 900 W/m2, 30 C |
| PMV/PPD, sample 1.767 / 65.3 | Lab 2 pp1-3 | `occupants/comfort.py` (pythermalcomfort ISO 7730) | Lab 2 tests | PASS within spec tolerance (1.712 / 62.4) |
| PPD formula | Lab 2 p3 | `ppd_from_pmv` | `test_ppd_benchmarks` | PASS |
| Ventilation rule (1.1 m3/h/m2 + 15 m3/h/person) | Lecture 3 p7 | `min_ventilation_m3_s` | `test_ventilation_rule_lecture3` | PASS; D7 accepted |
| CO2 balance, outdoor 420 ppm | Lab 9 p13 | `physics/air.py` | `test_co2_dynamics` | PASS (balance is a project extension) |
| Wall U = 1/(1/hi + sum d/k + 1/ho) | Lab 4 p1-2 | `physics/envelope.py` U-value calculator | unit test (a849c46) | IMPLEMENTED (optional; UA remains the simulator input; not re-verified by A8 beyond the unit test) |
| Summer weather, Bucharest 8 Aug | Lecture 2 p10 | `fixtures/summer.json` | `compare` runs | IMPLEMENTED |
| LR / RF / MLP, train-only scaling, split | Lab 8 pp17-24 | `ml/models.py`; grouped trajectory split, not chronological; linear is physics-informed features + scaler | split tests | ADAPTED |
| Residual and Isolation Forest | Lab 9 pp2-7 | `faults/detect.py`; contamination tuned on validation (chosen 0.02, as the lab) | `faults` runs | IMPLEMENTED |
| Heat loss, ventilation 0.34 V (T_i-T_e) | Lecture 3 p7 | `physics/thermal.py` | analytic tests | PASS |

## Assumptions
- 8 seeds per season (spec minimum 5); seeds vary only the occupant schedule. No significance tests; with std 0.3-0.5 kWh, differences below about 0.2 kWh between predictive controllers are not distinguishable.
- ML trained once (seed 0); MLP did not converge in 500 iterations. Sample-level fault precision/recall is still scored per tick over all sensors; event detection per faulted sensor.
- Runtimes in compare.csv are inflated by running four compares in parallel.
- Weather is the Lecture 2 summer day (summer) and the winter fixture; schedule UTC; tariff 1 RON/kWh; setback 16 C / 28 C and 1 h pre-conditioning are illustrative (ADR-020); fault twin is a perfect model (ADR-021).
- Not verified: frontend, API over HTTP, 3D (API changes in 1aa2045/33e9b66 such as the serve-time physics fallback and the model-required check).
