# Integration report (A7, backend)

All data is synthetic simulator output (ADR-005). Numbers below were copied from real runs of the commands shown (artifacts in ignored `runs/`). No real-building or savings claim is made.

## Commands run (repo root, `backend/.venv/Scripts/energytwin`)
```
energytwin validate --scenario fixtures/summer.json --json
energytwin simulate --scenario fixtures/summer.json --controller fixed --seed 42 --out runs/smoke --json
energytwin check --run runs/smoke --json
energytwin dataset --scenario fixtures/summer.json --scenario fixtures/winter.json --seeds 1,2,3,4,5,6,7,8,9,10 --out runs/data --json
energytwin train --dataset runs/data --models linear,rf,mlp --out runs/models --json
energytwin evaluate --models runs/models --dataset runs/data --out runs/eval --json
energytwin compare --scenario fixtures/{summer,winter}.json --controllers fixed,pmv,physics,linear,rf,mlp --models runs/models --seeds 41,42,43,44,45 --out runs/compare_{summer,winter} --json
energytwin faults --scenario fixtures/summer_fault.json --seed 42 --out runs/faults --json
```
All returned `ok: true`. Smoke run (fixed, summer, seed 42): load 15.729 kWh, HVAC 12.329, PV 14.988, import 3.748, export 3.006, cost 3.748 RON, peak 0.982 kW, comfort fraction 0.3125 (violation 7.5 of 72.0 occupied person-hours, **invalid-PMV 42.0 h**), CO2 violation 61.25 person-hours. `check` -> `{"ok": true, "violations": []}`.

## Timings (this laptop, Python 3.14)
- 24 h headless fixed run: 0.4-0.9 s in-process (CLI wall time ~4.7 s including interpreter/import startup; target < 5 s met for the run itself).
- Predictive controllers (pmv/physics/linear/mlp): 4.4-4.9 s per 24 h run; rf 7.4-7.7 s. PMV evaluation (pythermalcomfort, ~2.4 ms/call) dominates; an exact-input memoizing wrapper (`CachedComfort`) cut ~25 %.
- dataset (2 scenarios x 10 seeds, 5760 rows): ~5 s. train (linear, rf, mlp + PV): ~13 s total (mlp 6.5 s, rf 2.4 s). compare (6 controllers x 5 seeds): summer 141 s, winter 145 s.
- Backend suite: 123 passed in ~37 s.

## Dataset / split (ADR-010)
5760 temperature rows, 1920 PV rows, 20 trajectory groups (scenario family member x seed): 12 train / 4 validation / 4 test, assigned per seed with a fixed RNG, saved as `split.json`. Each family member = `vary_scenario` schedule variation + weather offset (+-4 C), temperature scale (0.8-1.2), irradiance scale (0.7-1.3), UA and C within +-20 %, initial temperature +-3 C. Actions: held (4-12 tick) random heat/cool/idle with exact capacity and airflow limits drawn often (the ML out-of-domain gate rejects candidates outside the training range, so the controller's boundary actions must be covered).

## Surrogate accuracy on the held-out test split (1152 rows, next-temperature, degC)
| model | MAE | RMSE | R2 |
|---|---|---|---|
| linear | 0.1677 | 0.2344 | 0.99959 |
| rf | 0.175 | 0.2375 | 0.99958 |
| mlp | 0.2609 | 0.3404 | 0.99914 |
| persistence | 0.3979 | 0.5114 | 0.99806 |
| physics predictor | 0.0026 | 0.0034 | 1.0 |

The ML surrogates beat persistence but **are far worse than the physics predictor**, which is near-exact because the data come from the same physics (surrogate accuracy only). PV test MAE (W): pv_linear 17.5, pv_mlp 6.6, pv_rf 5.1. Full per-season/zone/extreme breakdown: `runs/eval/metrics.json`.

## Controller comparison (5 seeds, `vary_scenario` per seed, persistence forecast, mean over seeds)
Summer: load kWh / cost RON / peak kW / comfort-violation person-h / comfort fraction / CO2-violation person-h
| ctrl | load | cost | peak | viol h | comfort frac | CO2 h |
|---|---|---|---|---|---|---|
| fixed | 16.39 | 4.13 | 1.02 | 7.15 | 0.305 | 48.8 |
| pmv | 17.19 | 4.66 | 1.92 | 1.95 | 0.460 | 0.85 |
| physics | 17.19 | 4.66 | 1.92 | 1.95 | 0.460 | 0.85 |
| linear | 19.50 | 6.68 | 1.99 | 2.10 | 0.457 | 0.65 |
| rf | 18.03 | 5.61 | 1.87 | 6.10 | 0.404 | 0.65 |
| mlp | 17.91 | 4.91 | 1.62 | 5.20 | 0.415 | 0.65 |

Winter:
| ctrl | load | cost | peak | viol h | comfort frac | CO2 h |
|---|---|---|---|---|---|---|
| fixed | 29.99 | 22.03 | 2.00 | 21.45 | 0.655 | 48.8 |
| pmv | 17.61 | 9.91 | 2.24 | 20.60 | 0.630 | 13.7 |
| physics | 17.61 | 9.91 | 2.24 | 20.60 | 0.630 | 13.7 |
| linear | 18.11 | 10.25 | 2.06 | 20.50 | 0.632 | 11.95 |
| rf | 18.34 | 10.71 | 2.27 | 20.40 | 0.633 | 14.15 |
| mlp | 18.65 | 10.77 | 2.34 | 21.15 | 0.621 | 17.75 |

Reading (no overclaiming):
- Summer: predictive controllers use MORE energy than fixed (+5 % for physics/pmv, up to +19 % linear) but cut CO2 violations (min-ventilation rule) and, for physics/pmv/linear, comfort violations. rf and mlp reduce comfort violations less. ML does **not** beat the physics controller on any summer metric.
- Winter: physics/pmv/ML use ~40 % less load than fixed with comfort fraction 0.62-0.63 vs 0.655 for fixed, i.e. slightly worse comfort (the one-step controllers do not pre-heat before occupancy; the fixed thermostat heats around the clock). This is an energy/comfort trade-off, not a free saving.
- `pmv` and `physics` are numerically identical under the shared-information policy (ADR-012): same optimizer, same physics predictor, same persistence weather and schedule. They differ only if forecast modes differ. Treat them as one policy in this comparison.
- Large "invalid comfort" person-hours (summer ~31-36 h of 72) are real: in the summer fixture RH rises to 85-98 % (no latent HVAC in P0) so vapour pressure exceeds the ISO 7730 PMV domain (pa < 2700 Pa) and PMV is reported invalid (never comfortable). All controllers are affected.
- No fallback predictor was used in any compare run (`fallback_ticks` 0).
- Differences between seeds are only the schedule variation (std of load 0.1-0.95 kWh); with 5 seeds, small differences (e.g. rf vs mlp) are not conclusive. Paired differences vs fixed are in `compare.csv` (`d_*_vs_fixed`), mean/std in `compare_stats.csv`.

## Faults (`summer_fault.json`: 12-tick +3 C offset on office temperature at tick 40; 8-tick 30 % PV derate at tick 48)
Fixed thermostat; detectors fit on a healthy run of the same scenario with faults stripped; expected values = one-step physics prediction from that healthy run's true state. Residual-threshold (99th percentile): precision 0.5, recall 1.0, F1 0.667, event recall 1.0, 16 false alarms, mean delay 0 ticks. IsolationForest (contamination 0.01 fixed, not tuned): precision 0.5, recall 0.9375, F1 0.652, event recall 1.0, 15 false alarms, mean delay 0.5 ticks. "False alarms" are mostly ticks after the fault windows: the faulty run's true state has diverged from the healthy reference (the controller reacted to the biased sensor), so residuals persist. Not tuned; both detectors flag consequences, not root cause. Detection does not alter actions (P0); runs with and without detectors are identical (checked: `same_trace_as_no_detection: true`).

## Assumptions
- Forecast policy (ADR-012): every controller gets weather = persistence of the last observed row (`weather[tick-1]`, row 0 at tick 0) and the known schedule for interval t. `forecast_mode="perfect"` (weather[t]) is available on `SimEngine`/`Simulation` and labelled in decisions/manifest; not used in the runs above.
- Snapshot tick k lists the occupants/comfort of interval k-1 evaluated on the end state (tick 0: schedule tick 0). `zones.csv` / `energy.csv` hold ticks 1..N; the initial snapshot is separate.
- Observation PV sensor = actual (derated) PV power of the previous interval.
- Compare varies seeds with `vary_scenario` (schedule only); weather/thermal parameters are not varied in compare (they are in dataset generation).
- ML controllers raise `IncompatibleModelError` for out-of-domain candidates unless `SimEngine(fallback_to_physics=True)`; a missing model always raises `MissingArtifactError` (fallback only when that flag is set, logged and recorded).

## Slice fixes (outside owned paths)
1. `control/controllers.py` PmvReactiveController: used `scenario.weather[obs.tick]` (interval-t truth). Now uses the forecast's weather and current-schedule occupancy; source label `<forecast source>+current_occupancy`. `tests/unit/test_control.py` expectation updated accordingly.
2. `control/optimizer.py`: invalid PMV counted a flat violation of 1.0, which ranked "invalid" better than a valid but cold PMV (|PMV| 1.5 => 2.1), so zones in winter drifted to 10-12 C unheated. Invalid is now 5.0 + |T - setpoint|/10 (worse than any valid violation, with a gradient toward the setpoint). Winter pmv comfort fraction went from 0.0 to ~0.6.

## Known limitations
- pmv == physics (see above); one-step controllers do not pre-heat/pre-cool.
- PMV invalid under high humidity (P0 has no latent HVAC).
- Fault detection evaluated on one scenario/seed; false alarms inflated by trajectory divergence; contamination not tuned on validation.
- 5 seeds, schedule variation only; no significance tests.
- Dataset physics = evaluation physics, so surrogate accuracy is optimistic and the physics predictor is trivially best.
- Git SHA is `null` when the repo has no git history at run time.
