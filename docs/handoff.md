# Handoff — state as of 2026-12-06

Repo: `C:\Users\mmspe\Documents\energy-twin-studio` → https://github.com/mariosakka/energy-twin-studio (public, CI green).
The old copy under Google Drive is stale; do not work there.

## Done
- Stages 0–3 of [spec/07-roadmap.md](spec/07-roadmap.md): contracts (A0), physics, occupants/comfort, ML, control/faults, 3D scene + studio, CLI/API (A1–A6), integration incl. real-API UI and Playwright e2e (A7), independent validation and course report (A8).
- Status: [roadmap.md](roadmap.md). Results: [validation/README.md](validation/README.md), [report/report.md](report/report.md), [integration.md](integration.md), [ui-smoke.md](ui-smoke.md).
- Foundations: pre-push hook (`git config core.hooksPath .githooks`), gitleaks, ruff, test-change guard, pinned CI, Dependabot — see [development.md](development.md).

## Tested
- Automated (CI): 155 backend tests (unit, contract, integration, acceptance), 40 frontend tests, typecheck/lint/build.
- Manual runs by agents: full CLI pipeline (dataset → train → evaluate → compare 6 controllers × 8 held-out seeds × 2 seasons → faults → check on 202 runs); 5 Playwright specs incl. WebGL canvas (swiftshader).
- Not established: generalization to unseen weather (held-out seeds vary only schedules), significance tests (8 seeds), MLP convergence, fault detection beyond 1 scenario/seed, real-GPU 3D demo.

## Open work (priority order) — details in [validation/README.md](validation/README.md) "Defects"
1. D1 `pmv` ≡ `physics` controller (48/48 identical outputs): make `pmv` purely reactive (sensed/previous occupancy, no schedule), keep `physics` as lookahead reference.
2. D2 summer fixture 32 °C at constant 60 % RH → invalid PMV for ~half the occupied hours; switch to course Bucharest weather (Lecture 2 p10) or vary RH.
3. D6 one-step optimizer idles empty rooms (office drops to ~12 °C), no pre-heat → winter comfort loss.
4. D3 linear surrogate unscaled (ill-conditioned; near-zero airflow response) → add StandardScaler.
5. D5 fault detection expected values from healthy run → post-fault false alarms; add sensor noise; evaluate more scenarios/seeds.
6. D7–D10 (CO2 rule vs 1000 ppm, RH not varied in dataset, doc/source fixes, CLI `--forecast-mode`).
7. After fixes: rerun validation (commands in validation/README.md) and update the report numbers.
8. Manual real-GPU check: `energytwin serve --runs-root runs` + `npm --prefix frontend run dev`, orbit, click a room, toggle overlays.

## Working conventions used so far
- Parallel Sonnet agents per slice with disjoint owned paths ([agents/](agents/)); agents don't commit; the lead reviews, re-runs tests, commits per slice and pushes.
- Each source change needs a test change (or `Tests-not-needed: <reason>` in the commit message).
- Local artifacts in ignored `runs/` (trained models in `runs/models`, validation runs in `runs/validation`). Course PDFs in ignored `Labs/` and `lectures/`.
