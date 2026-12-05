# Roadmap status

The plan, gates and demo script are defined in [spec/07-roadmap.md](spec/07-roadmap.md); slice tasks and owned paths in [agents/](agents/). This file tracks status only.

| Stage | Outcome | Status | Acceptance evidence |
|---|---|---|---|
| 0 — A0 foundation | frozen v1 contracts, skeleton, fixtures, CI | done (G0) | contract tests (backend + TS parity) green |
| 1 — A1–A6 slices (parallel) | physics, occupants/comfort, ML, control/faults, 3D scene + studio, CLI/API | done (G1) | each slice's unit/contract tests green on fakes and fixtures |
| 2 — A7 integration | real engine, dataset/train/evaluate/compare/faults via CLI, API + UI wired | done (G2) | `backend/tests/integration/`, `frontend/e2e/`, [integration.md](integration.md), [ui-smoke.md](ui-smoke.md) |
| 3 — A8 validation | held-out experiments, evidence table, report | done (G3 except real-GPU demo) | [validation/README.md](validation/README.md), [report/report.md](report/report.md), `backend/tests/acceptance/` |
| 4 — optional polish | room editor, multi-step control, real weather (PVGIS import) | not started | — |

Next: fix validation defects D1–D10 ([validation/README.md](validation/README.md)), highest value first: D1 distinct PMV-reactive controller, D2 course-based summer weather, D6 pre-heating/occupancy anticipation, D3 scaled linear surrogate, D5 fault expected values.

Open decisions: where the browser GPU smoke runs (manual vs CI with software WebGL); whether to implement the course PMV algorithm alongside pythermalcomfort.
