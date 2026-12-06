# Handoff — state as of 2026-12-06

Repo: `C:\Users\mmspe\Documents\energy-twin-studio` → https://github.com/mariosakka/energy-twin-studio (public, CI green).
The old copy under Google Drive is stale; do not work there.

## Done
- Stages 0–3 of [spec/07-roadmap.md](spec/07-roadmap.md): contracts (A0), physics, occupants/comfort, ML, control/faults, 3D scene + studio, CLI/API (A1–A6), integration incl. real-API UI and Playwright e2e (A7), independent validation and course report (A8).
- Status: [roadmap.md](roadmap.md). Results: [validation/README.md](validation/README.md), [report/report.md](report/report.md), [integration.md](integration.md), [ui-smoke.md](ui-smoke.md).
- Foundations: pre-push hook (`git config core.hooksPath .githooks`), gitleaks, ruff, test-change guard, pinned CI, Dependabot — see [development.md](development.md).

## Tested
- Automated: 172 backend tests (unit, contract, integration, acceptance; 32 acceptance) as of the third validation, 40 frontend tests, typecheck/lint/build.
- Manual runs by agents: full CLI pipeline (dataset → train → evaluate → compare 6 controllers × 8 held-out seeds × 2 seasons → faults → check on all run dirs; third validation in runs/validation3); 5 Playwright specs incl. WebGL canvas (swiftshader).
- Not established: generalization to unseen weather (held-out seeds vary only schedules), significance tests (8 seeds), MLP convergence, fault detection beyond one scenario, real-GPU 3D demo.

## Open work (priority order) — details in [validation/README.md](validation/README.md) "Defects"
Third validation (2026-12-06, commit 47af6ee, `runs/validation3`) closed D1-D3, D5, D6 (schedule-aware controllers), D8-D12; D7 accepted. Remaining:
1. D13 MLP unconverged (MAE 0.2127, HVAC response too strong); D14 RF under-reacts to HVAC (summer comfort 0.849). Neither beats physics; tune or keep as disclosed limitations.
2. Fault study: perfect-model twin (ADR-021), one scenario, residual detector 23 false alarms over 8 seeds; add model mismatch and more scenarios.
3. Limitations to keep disclosed: reactive `pmv` arrives at 16.3 C in winter; CO2 not like-for-like (ADR-023); 8 seeds, no significance tests; held-out = unseen schedules, not unseen weather.
4. Manual real-GPU check: `energytwin serve --runs-root runs` + `npm --prefix frontend run dev`, orbit, click a room, toggle overlays.

## Working conventions used so far
- Parallel Sonnet agents per slice with disjoint owned paths ([agents/](agents/)); agents don't commit; the lead reviews, re-runs tests, commits per slice and pushes.
- Each source change needs a test change (or `Tests-not-needed: <reason>` in the commit message).
- Local artifacts in ignored `runs/` (trained models in `runs/models`, validation runs in `runs/validation`). Course PDFs in ignored `Labs/` and `lectures/`.
