# Roadmap status

The plan, gates and demo script are defined in [spec/07-roadmap.md](spec/07-roadmap.md); slice tasks and owned paths in [agents/](agents/). This file tracks status only.

| Stage | Outcome | Status | Acceptance evidence |
|---|---|---|---|
| 0 — A0 foundation | frozen v1 contracts, skeleton, fixtures, CI | done (G0) | contract tests (backend + TS parity) green |
| 1 — A1–A6 slices (parallel) | physics, occupants/comfort, ML, control/faults, 3D scene + studio, CLI/API | done (G1) | each slice's unit/contract tests green on fakes and fixtures |
| 2 — A7 integration | real engine, dataset/train/evaluate/compare/faults via CLI, API + UI wired | done (G2) | `backend/tests/integration/`, `frontend/e2e/`, [integration.md](integration.md), [ui-smoke.md](ui-smoke.md) |
| 3 — A8 validation | held-out experiments, evidence table, report | done (G3 except real-GPU demo); re-validated 2026-12-06 on 47af6ee (third validation, `runs/validation3`) | [validation/README.md](validation/README.md), [report/report.md](report/report.md), `backend/tests/acceptance/` |
| 4 — optional polish | room editor, multi-step control, real weather (PVGIS import) | not started | — |

Defects D1-D12 are fixed and re-validated (see [validation/README.md](validation/README.md)). Next: D13/D14 (MLP convergence, RF HVAC response), fault evaluation with model mismatch, optional polish stage 4.

Open decisions: where the browser GPU smoke runs (manual vs CI with software WebGL); whether to implement the course PMV algorithm alongside pythermalcomfort.
