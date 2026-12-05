# Roadmap status

The plan, gates and demo script are defined in [spec/07-roadmap.md](spec/07-roadmap.md); slice tasks and owned paths in [agents/](agents/). This file tracks status only.

| Stage | Outcome | Status | Acceptance evidence |
|---|---|---|---|
| 0 — A0 foundation | frozen v1 contracts, skeleton, fixtures, CI | done (G0) | contract tests (backend + TS parity) green |
| 1 — A1–A6 slices (parallel) | physics, occupants/comfort, ML, control/faults, 3D scene + studio, CLI/API | done (G1) | each slice's unit/contract tests green on fakes and fixtures |
| 2 — A7 integration | real engine, dataset/train/evaluate/compare/faults via CLI, API + UI wired | backend done; UI against real API pending | `backend/tests/integration/`, [integration.md](integration.md) |
| 3 — A8 validation | held-out experiments, evidence table, report | not started | `docs/validation/`, `docs/report/` |
| 4 — optional polish | room editor, multi-step control, real weather (PVGIS import) | not started | — |

Next decisions: where the browser GPU smoke runs (manual vs CI with software WebGL); whether to implement the course PMV algorithm alongside pythermalcomfort.
