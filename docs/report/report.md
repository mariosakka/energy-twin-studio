# EnergyTwin Studio: can predictive HVAC control cut simulated electricity use without hurting comfort?

All results come from a synthetic simulator with illustrative parameters (ADR-005, ADR-009). They say nothing about a real building and make no savings claim. Reproduction commands and the full evidence table are in `docs/validation/README.md`; small result tables are in `docs/validation/results/`.

## 1. Research question
Can action-conditioned predictive HVAC control reduce simulated electricity consumption relative to a fixed thermostat and PMV-aware reactive control while maintaining occupied thermal comfort and ventilation targets? Secondary: PV prediction accuracy and detection of injected sensor and PV faults.

## 2. Method
**Building and physics.** A single floor with three rectangular zones (office 30 m2, meeting 20 m2, lounge 30 m2, 3 m high), 8 occupants, 15 min steps, 96 steps per 24 h. Each zone is a lumped RC node (explicit Euler with substeps of at most 60 s) with exterior conductance, interzone conductances counted once per wall, ventilation heat (rho cp q), people (75 W sensible), equipment (only when occupied) and window solar gain. CO2 and humidity ratio follow mass balances (people 5e-6 m3/s CO2; 45 W latent), moisture is capped at saturation, and there is no latent HVAC. HVAC electricity is thermal power over COP (3.0 heating, 3.2 cooling) plus fan power (500 W per m3/s, an illustrative assumption). PV uses the course NOCT model (Lab 6) for 12 Kyocera 230 W panels with 0.96 inverter efficiency. Grid import is max(load - PV, 0), export max(PV - load, 0); cost is import times 1 RON/kWh.

**Occupants and comfort.** Occupants follow seeded interval schedules with clothing and metabolic profiles. PMV/PPD comes from pythermalcomfort (ISO 7730) with its applicability limits; results outside the domain (for example vapour pressure above 2700 Pa) are marked invalid and never counted as comfortable. The comfort band is |PMV| <= 0.5. Metrics are person-hours: violation, invalid, comfort fraction (comfortable / all occupied), CO2 above 1000 ppm, and worst-profile violation hours.

**Controllers.** Fixed: proportional thermostat (1000 W/K, 0.5 K deadband, setpoint 22 C winter / 24 C summer, minimum ventilation by the Lecture 3 rule). Predictive (`physics`, `linear`, `rf`, `mlp`): one-step optimisation (H = 1, not MPC) over cooling or heating levels and three airflows per zone, picking the least-energy candidate that satisfies predicted PMV, CO2 and minimum airflow; otherwise minimum normalised violation. Vacant zones only have to stay inside a setback band (winter >= 16 C, summer <= 28 C), and schedule-aware controllers pre-condition a zone 1 h before scheduled arrival (ADR-020). `physics` uses the physical predictor, the others learned next-temperature models. `pmv`: same optimiser and physical predictor but purely reactive: occupancy of the previous interval, no schedule, no pre-conditioning. Controllers see noisy observations, a forecast (persistence of the last outdoor row) and, for schedule-aware ones, the realised schedule.

**ML.** Training data are physics rollouts under random held actions with schedule, weather, UA, C and initial-temperature variation. Linear (physics-informed interaction features, standardised, OLS), random forest (100 trees, depth 12) and MLP (32,16, scaled) predict next zone temperature; PV models predict AC power. Split is by whole trajectory (scenario and seed): 16 train, 4 validation, 4 test groups from seeds 101-112. **Faults:** offset, stuck, dropout of named sensors and PV derating on sensors with seeded measurement noise (0.1 K, 1 % RH, 10 ppm, 1 % PV); residual threshold and Isolation Forest on residuals against a perfect-model digital twin, fit and tuned on seeds disjoint from the evaluation seeds (ADR-021).

## 3. Experimental setup
Dataset seeds 101-112 (6912 temperature rows, 2304 PV rows, outdoor RH varied; seeds divisible by 3 keep the base schedule, so lounge occupancy spans 0..8). Controller comparison on seeds 201-208 (never in the dataset), both seasons, six controllers, identical scenario per seed; seeds change only the occupant schedule (62.7 occupied person-hours per run). Summer weather is the Lecture 2 p10 Bucharest 8 Aug table. Matched-forecast repeat with `--forecast-mode perfect` (ADR-012, ADR-022). Fault run: `summer_fault.json`, evaluation seeds 42-49, detectors fit on 10000-10002 and tuned on 10003. All 223 run directories pass `energytwin check`; 0 fallback ticks and 0 out-of-domain errors in all comparison runs. Code commit 47af6ee. Results are from the second validation (`docs/validation/README.md`); the first run's numbers are obsolete.

## 4. Results
### 4.1 Surrogate accuracy (held-out test, 1152 rows, next temperature)
| model | MAE degC | RMSE | R2 |
|---|---|---|---|
| linear | 0.0240 | 0.0346 | 0.99999 |
| rf | 0.1638 | 0.2245 | 0.9994 |
| mlp | 0.2127 | 0.2791 | 0.9991 |
| persistence | 0.3994 | 0.5057 | 0.9971 |
| physics predictor | 0.0027 | 0.0034 | 1.0000 |
PV test MAE (W): linear 13.6, rf 4.5, mlp 3.8. The action sweep shows the corrected linear model has the right actuator response (HVAC +3000 W: +0.733 K vs physics +0.752; airflow with hot outdoor air +0.285 vs +0.266), while rf under-reacts (+0.552 K; airflow about 0) and the MLP overshoots the HVAC response (+1.034). All learned models beat persistence, but none beats the physics predictor, because the data come from the same equations: the models learn the simulator and nothing more.

### 4.2 Controller comparison, mean +- std over 8 seeds (persistence forecast)
Summer:
| controller | load kWh | cost RON | peak kW | violation pers-h | comfort fraction | invalid pers-h | CO2 viol pers-h |
|---|---|---|---|---|---|---|---|
| fixed | 12.261 +- 0.262 | 1.418 +- 0.159 | 0.719 +- 0.100 | 13.125 +- 2.639 | 0.791 +- 0.039 | 0 | 50.812 +- 4.155 |
| pmv | 11.383 +- 0.478 | 1.034 +- 0.222 | 0.956 +- 0.261 | 5.062 +- 1.067 | 0.919 +- 0.016 | 0 | 0.406 +- 0.755 |
| physics | 11.261 +- 0.509 | 0.814 +- 0.277 | 0.850 +- 0.241 | 3.312 +- 0.729 | 0.947 +- 0.011 | 0 | 0.188 +- 0.372 |
| linear | 11.312 +- 0.522 | 0.912 +- 0.280 | 0.894 +- 0.317 | 3.031 +- 0.839 | 0.952 +- 0.013 | 0 | 0.188 +- 0.372 |
| rf | 11.274 +- 0.560 | 1.006 +- 0.214 | 1.020 +- 0.239 | 9.438 +- 1.314 | 0.849 +- 0.020 | 0 | 0.125 +- 0.231 |
| mlp | 11.601 +- 0.474 | 0.793 +- 0.183 | 0.742 +- 0.203 | 1.531 +- 0.647 | 0.976 +- 0.009 | 0 | 0.750 +- 0.681 |

Winter:
| controller | load kWh | cost RON | peak kW | violation pers-h | comfort fraction | invalid pers-h | CO2 viol pers-h |
|---|---|---|---|---|---|---|---|
| fixed | 29.942 +- 0.117 | 22.132 +- 0.133 | 2.002 +- 0.060 | 22.906 +- 3.803 | 0.635 +- 0.055 | 0 | 50.812 +- 4.155 |
| pmv | 22.935 +- 0.309 | 15.175 +- 0.314 | 2.358 +- 0.097 | 16.469 +- 1.734 | 0.738 +- 0.019 | 0 | 11.062 +- 2.223 |
| physics | 23.959 +- 0.271 | 16.224 +- 0.263 | 2.425 +- 0.075 | 6.906 +- 1.336 | 0.889 +- 0.025 | 0 | 4.312 +- 1.700 |
| linear | 23.943 +- 0.300 | 16.252 +- 0.353 | 2.519 +- 0.132 | 6.844 +- 1.239 | 0.890 +- 0.024 | 0 | 4.312 +- 1.893 |
| rf | 24.334 +- 0.300 | 16.652 +- 0.347 | 2.429 +- 0.070 | 9.250 +- 1.470 | 0.852 +- 0.022 | 0 | 3.562 +- 1.413 |
| mlp | 24.540 +- 0.353 | 16.908 +- 0.405 | 2.419 +- 0.101 | 7.250 +- 1.439 | 0.884 +- 0.024 | 0 | 1.875 +- 1.356 |

### 4.3 Paired differences vs fixed (controller minus fixed, mean +- std; (k/8) = seeds on which the controller is worse)
Summer:
| controller | d load kWh | d cost RON | d peak kW | d violation h | d comfort fraction | d CO2 h |
|---|---|---|---|---|---|---|
| pmv | -0.878 +- 0.268 (0/8) | -0.383 +- 0.187 (0/8) | +0.237 +- 0.188 (7/8) | -8.062 +- 2.404 | +0.128 +- 0.037 | -50.4 +- 4.0 |
| physics | -1.000 +- 0.302 (0/8) | -0.604 +- 0.228 (0/8) | +0.131 +- 0.265 (5/8) | -9.812 +- 2.459 | +0.156 +- 0.038 | -50.6 +- 4.0 |
| linear | -0.949 +- 0.305 (0/8) | -0.505 +- 0.263 (0/8) | +0.176 +- 0.322 (6/8) | -10.094 +- 2.446 | +0.160 +- 0.037 | -50.6 +- 4.0 |
| rf | -0.987 +- 0.354 (0/8) | -0.412 +- 0.182 (0/8) | +0.302 +- 0.262 (8/8) | -3.688 +- 2.499 (1/8) | +0.058 +- 0.042 (1/8) | -50.7 +- 4.1 |
| mlp | -0.660 +- 0.278 (0/8) | -0.625 +- 0.194 (0/8) | +0.023 +- 0.195 (5/8) | -11.594 +- 2.518 | +0.184 +- 0.039 | -50.1 +- 3.7 |

Winter:
| controller | d load kWh | d cost RON | d peak kW | d violation h | d comfort fraction | d CO2 h |
|---|---|---|---|---|---|---|
| pmv | -7.007 +- 0.260 (0/8) | -6.957 +- 0.287 (0/8) | +0.356 +- 0.124 (8/8) | -6.438 +- 2.535 | +0.103 +- 0.041 | -39.8 +- 3.0 |
| physics | -5.983 +- 0.266 (0/8) | -5.908 +- 0.264 (0/8) | +0.422 +- 0.098 (8/8) | -16.000 +- 3.613 | +0.254 +- 0.051 | -46.5 +- 3.1 |
| linear | -5.999 +- 0.281 (0/8) | -5.880 +- 0.323 (0/8) | +0.517 +- 0.172 (8/8) | -16.062 +- 3.580 | +0.255 +- 0.050 | -46.5 +- 3.4 |
| rf | -5.608 +- 0.278 (0/8) | -5.480 +- 0.307 (0/8) | +0.427 +- 0.091 (8/8) | -13.656 +- 3.050 | +0.217 +- 0.046 | -47.3 +- 3.7 |
| mlp | -5.401 +- 0.336 (0/8) | -5.224 +- 0.372 (0/8) | +0.417 +- 0.137 (8/8) | -15.656 +- 2.970 | +0.249 +- 0.042 | -48.9 +- 4.4 |
Unmarked violation, comfort and CO2 columns: better than fixed on 8/8 seeds. Invalid person-hours are 0 for every controller in both seasons. Raw per-seed values: `docs/validation/results/raw_compare_*.csv`, `compare_*_paired_diffs_raw.csv`.

Paired differences vs `physics` (`results/paired_vs_physics.md`): summer, linear +0.051 +- 0.058 kWh (7/8 higher) and comfort +0.004; mlp +0.340 +- 0.062 kWh (8/8 higher) with comfort +0.029 +- 0.014 (higher on 8/8) and +0.56 CO2 person-hours; rf comfort -0.098 +- 0.017 (worse on 8/8). Winter: linear indistinguishable (-0.016 kWh, +0.001 comfort); rf +0.375 kWh (8/8) and -0.037 comfort; mlp +0.582 kWh (8/8) and -0.005 comfort (higher on 3/8); pmv -1.024 kWh but -0.152 comfort and +6.75 CO2 person-hours (8/8).

The matched-forecast repeat (`--forecast-mode perfect`, `matched_paired_tables.md`) gives the same picture (summer physics -1.021 kWh, comfort 0.954; winter physics -5.983 kWh, comfort 0.890; mlp summer 11.563 kWh and 0.973, winter 24.542 kWh and 0.884), so forecast quality does not separate the controllers here.

### 4.4 Failure cases
- **Winter, pmv (reactive)**: it only reacts to presence it has already sensed, so zones sit at the 16 C setback floor and are first occupied at 16.3 C on average (PMV -1.51) versus 19.3 C (PMV -0.90) for physics and 21.0 C for fixed. Comfort fraction 0.738, with 16.5 violation person-hours and 11.1 CO2 person-hours; this is the cost of not anticipating arrival.
- **Winter, schedule-aware controllers**: pre-conditioning one hour ahead still leaves a mean arrival temperature of 19.3 C (PMV about -0.9), 1.7 K below fixed, so a violation of 6.8-9.3 person-hours remains (fixed 22.9; fixed violates because its thermostat settles at about 21.3 C, below PMV neutral for the cold-sensitive profiles).
- **Summer rf**: weak HVAC response (+0.552 K vs +0.752 K per 3 kW) gives comfort fraction 0.849 and 9.4 violation person-hours (physics 3.3), and the highest peak import (1.02 kW).
- **mlp**: +0.34 kWh (summer) and +0.58 kWh (winter) versus physics on 8/8 seeds; its HVAC response is too strong (+1.034 K per 3 kW), and its extra energy buys summer comfort (+0.029) but not winter comfort.
- **Out-of-domain**: no failure in the comparison (0 fallback ticks). In the first validation, learned controllers on the base fixture schedule (8 occupants in the lounge at tick 48 versus a training maximum of 7) failed with `incompatible_model` (D12). After the fix (every third dataset seed keeps the base schedule, so training occupancy is 0..8) strict `simulate` with linear, rf and mlp on seed 7 succeeds in both seasons with 0 fallback ticks.

### 4.5 Faults (`summer_fault.json`: +3 K office temperature offset ticks 40-51, 30 % PV derate ticks 48-55; seeds 42-49, noisy sensors, perfect-model twin)
| detector | precision | recall | F1 | events detected (faulted sensor only) | false alarms | mean delay (ticks) |
|---|---|---|---|---|---|---|
| residual threshold (99.9th pct, tuned) | 0.848 | 1.000 | 0.918 | 16/16 | 23 | 0.5 |
| Isolation Forest (contamination 0.02, tuned) | 0.838 | 0.523 | 0.644 | 16/16 | 13 | 1.19 |
Pooled over 8 seeds and 2 events per seed; per seed precision is 0.8-0.94 (residual, recall 1.0 on every seed) and 0.71-1.0 (IF, recall 0.31-0.69). The expected PV now comes from the healthy-array model driven by weather instead of the run's own previous output, and an event counts as detected only if an alert on the faulted sensor falls in its window. On that basis the PV derate is detected on 8/8 seeds (56 in-window `pv.power_w` alerts for the residual detector, 33 for IF; before the fix there were none) and the office offset is detected as before. Detection did not change actions (`same_trace_as_no_detection` true). This is a large improvement over the noiseless first study (precision 0.5), but the twin equals the plant (perfect-model assumption, ADR-021), the metrics come from one scenario with two faults, and sample-level precision/recall is still scored per tick over all sensors, so real deployments would do worse.

## 5. Discussion: the energy-comfort trade-off
- **Summer**: all predictive controllers use less load than fixed on every seed (-0.8 to -1.0 kWh of 12.3, about 6.5-8 %) and, except rf, raise the comfort fraction from 0.791 to 0.92-0.98 (physics +0.156 +- 0.038, 8/8 seeds better). Peak grid import is higher for most (+0.13 to +0.30 kW; mlp +0.02 kW, higher on 5/8 seeds). So the energy and comfort gains are joint, modest in energy, and come with a peak penalty. The CO2 gain (about -50 person-hours) mostly reflects the fixed baseline being limited to the minimum ventilation rule, which cannot hold 1000 ppm (ADR-023), so it is not like-for-like.
- **Winter**: predictive controllers use 17-23 % less load (-5.2 to -7.0 kWh of 29.9, 8/8 seeds) and now also improve comfort (0.852-0.890 vs 0.635, 8/8 seeds), with 0 invalid hours. Part of the fixed baseline's energy is an artefact of heating around the clock with a proportional thermostat that settles below the comfort target. The comparison is against a simple baseline, not an optimised schedule. The comfort advantage depends on pre-conditioning with the schedule: the schedule-free `pmv` saves the most energy (-7.0 kWh) but reaches only 0.738.
- **ML versus physics**: no learned controller beats the physics controller on both energy and comfort. Linear (physics-informed features) is statistically indistinguishable from physics in both seasons. mlp has the best summer comfort (0.976 vs 0.947, +0.029, 8/8 seeds) but uses more energy (+0.34 kWh summer, +0.58 kWh winter, 8/8) and has the same winter comfort (-0.005). rf is worse in comfort in both seasons (-0.098 summer, -0.037 winter). The physics predictor equals the simulator, so ML can at best imitate it. No claim that ML wins is supported: mlp trades energy for summer comfort, and the near-parity of the linear model shows that controller quality is set by the one-step optimiser and the pre-conditioning rule, not by the model class.
- **pmv versus physics**: now distinct policies (differences on 8/8 seeds in every output file). The reactive controller is cheaper in winter (-1.0 kWh) and more expensive in summer (+0.12 kWh) than physics, but loses 0.15 (winter) and 0.03 (summer) in comfort fraction: schedule knowledge buys comfort.
- **Answer to the research question**: in this synthetic simulator, one-step predictive HVAC control with setback and one-hour pre-conditioning lowers electricity (6-8 % summer, 17-23 % winter) and improves occupied comfort at the same time, relative to a fixed thermostat; the reactive PMV controller gets part of the way. These gains depend on the simulator, on a weak baseline and on schedule knowledge; learned surrogates match but do not exceed physics.

## 6. Limitations and threats to validity
Synthetic data and illustrative parameters only; no calibration against a real building; no real savings claim. Eight seeds varying only the occupant schedule; no significance tests; one fixture per season. One-step control (not MPC); setback band and pre-conditioning window are assumptions (ADR-020); no latent HVAC (invalid PMV hours are 0 only because the course weather is mild). Controllers know the realised schedule exactly (ADR-024). The fixed baseline is limited to the ventilation rule, so CO2 comparisons are not like-for-like. Surrogates are trained and tested on the same physics; training uses true interval weather while deployment uses persistence weather. The MLP did not converge and over-reacts to HVAC (D13); RF under-reacts (D14). The fault study uses a perfect-model twin and a single scenario. Peak is peak grid import after PV. Frontend and 3D rendering were not validated here.

## 7. Course alignment
PV NOCT model and the 185 W example (Lab 6 p1): 186.0 W. PMV/PPD (Lab 2 pp1-3): library 1.712 / 62.4 % vs the course sample 1.767 / 65.3 %; an independent reimplementation of the printed algorithm gives 1.710; within spec tolerance. Ventilation rule 1.1 m3/h/m2 + 15 m3/h/person: Lecture 3 p7 (not Lab 9 p13). CO2 outdoor 420 ppm: Lab 9 p13. Summer weather: Lecture 2 p10 Bucharest 8 Aug. LR/RF/MLP with train-only scaling: Lab 8 (grouped trajectory split instead of chronological). Residual and Isolation Forest: Lab 9 pp2-7 (contamination tuned on validation, chosen 0.02, as in the lab). Wall U-value layer formula (Lab 4): calculator implemented (`physics/envelope.py`), UA still an input of the simulator. Full table in `docs/validation/README.md`.

## 8. Conclusion
On this synthetic three-zone office, one-step predictive control (physics-based or learned) with vacant-zone setback and one-hour pre-conditioning reduced electricity by about 6-8 % in summer and 17-23 % in winter relative to a fixed thermostat, on all 8 held-out seeds, while also raising the occupied comfort fraction (summer 0.79 to 0.92-0.98 except rf 0.85; winter 0.64 to 0.85-0.89) and producing no invalid PMV hours. Costs: higher peak grid import in most cases and a CO2 comparison that favours controllers allowed to exceed the minimum ventilation rule. A purely reactive PMV controller saves energy but arrives cold in winter (comfort 0.74). Learned surrogates reproduced next-temperature with MAE 0.024 (linear, physics-informed), 0.164 (rf) and 0.213 (mlp) degC against 0.003 for the physics predictor; no learned controller outperformed the physics controller, and the linear one was equal to it. The data show that the control strategy, not machine learning, produced the gains; ML only reproduces the simulator it was trained on. Fault detection with noisy sensors and a perfect-model twin finds both injected faults on all 8 seeds (residual precision 0.848, recall 1.0, 23 false alarms; Isolation Forest precision 0.838, recall 0.523), but this is a single scenario with an idealised twin. These conclusions concern a simulator, not real buildings.
