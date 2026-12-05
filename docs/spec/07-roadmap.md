# Delivery stages and parallel execution
Stage 0 — A0 contract freeze, skeleton, fixture loader, smoke CI, dependency locks, model/action protocols. Gate G0: schema tests green; other agents branch from same commit. Stage 1 — A1 physics, A2 occupants/comfort, A3 ML, A4 control/faults, A5 frontend 3D, A6 CLI/API in parallel using fixture/mocks. Gate G1: each slice tests independently; no unresolved shared-interface changes. A3 uses synthetic contract-shaped stub data until A1 outputs integrated dataset; stub results never reported as final. A4 uses fake predictor; A6 uses fake engine; A5 mocked snapshot. Stage 2 — A7 integration: merge A1/A2, then A3/A4, then A6/A5; resolve conflicts, build real simulation, train models on generated trajectories, wire UI, compare. Gate G2: end-to-end CLI, API and frontend builds pass; both seasons; reproducible run artifacts. Stage 3 — A8 independent validation and report: blind held-out runs, inspect traces, run acceptance, document all failures and scientific assumptions. Gate G3: evidence table + actual results, screenshots from running UI if available, demo checklist. Stage 4 optional polish: editable layouts, assets, multi-step controller, real weather.

Critical path A0 -> A1/A2 -> A7 -> A8. A3 and A4 can develop in parallel but final evidence depends on integrated physics. A5 can progress using mocks from day one. A6 owns transport and CLI, not simulation orchestration. Reserve substantial integration/debugging effort; no guaranteed schedule. Prioritize a correct headless result over additional visual features.

## Demo script
1. Start winter scenario fixed thermostat; inspect wall insulation and PMV.
2. Switch to PMV and predictive RF in separate reset runs; compare actual energy and comfort metrics under same seed.
3. Summer meeting room occupancy spike; inspect heat and CO2 changes, show predicted actions.
4. Solar production graph; compare PV predictions, inject derating.
5. Sensor offset; show residual and anomaly flags. Export runs and show exact CLI command reproducing evidence.
