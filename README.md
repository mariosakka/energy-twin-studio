# EnergyTwin Studio

Human-centric building simulator with a 3D studio and controlled ML experiments (AI for Energy course project). Synthetic data only; no claims of real-building savings. No reinforcement learning.

## Layout
```
backend/src/energytwin/
  contracts/   frozen v1 types, protocols, feature schema, errors (A0)
  physics/     RC heat balance, CO2, moisture, HVAC electricity, PV, energy ledger (A1)
  occupants/   schedules, positions, PMV/PPD comfort (A2)
  ml/          datasets, splits, linear/RF/MLP surrogates, PV predictors (A3)
  control/     fixed, PMV, physics and ML predictive controllers (A4)
  faults/      sensor fault injection, residual and Isolation Forest detection (A4)
  sim/         simulator orchestration, run artifacts, Engine implementation (A7)
  cli/ api/    Typer CLI and FastAPI transport (A6)
backend/tests/{unit,contract,integration,acceptance}/
frontend/src/{scene,studio,api,generated}/   React + React Three Fiber studio (A5)
contracts/   JSON schema, contract README, ADRs
fixtures/    synthetic scenarios and mock snapshot
docs/spec/   normative specification;  docs/agents/  slice assignments
runs/        generated artifacts (git-ignored)
```
Dependency rule: contracts <- physics/occupants/ml/control/faults <- sim <- cli/api <- frontend.

## Setup
```
python -m venv backend/.venv && backend/.venv/Scripts/python -m pip install -e "backend[dev]"
npm --prefix frontend ci
```
## Checks
```
python tools/check_spec.py
backend/.venv/Scripts/python -m pytest backend/tests -q
npm --prefix frontend run typecheck && npm --prefix frontend test -- --run && npm --prefix frontend run build
```
Course PDFs (`Labs/`, `lectures/`) are kept locally and not committed.
