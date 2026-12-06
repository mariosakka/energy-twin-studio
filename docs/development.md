# Development guide

## Setup
Prerequisites: Python ≥ 3.11 (CI uses 3.11), Node 22 LTS or newer, Git, [gitleaks](https://github.com/gitleaks/gitleaks) 8.x for the pre-push hook.
```bash
python -m venv backend/.venv
backend/.venv/Scripts/python -m pip install -c backend/requirements.lock -e "backend[dev]"   # bin/python on Linux/macOS
npm --prefix frontend ci
git config core.hooksPath .githooks   # enable the pre-push gate
```
Run the app with one command: build the UI once (`npm --prefix frontend run build`), then `energytwin serve --runs-root runs` and open http://127.0.0.1:8000 (serves `frontend/dist` with SPA fallback, API under `/v1`; `--static-dir` overrides the dist path; without a build the startup JSON prints a hint). The studio enables the explicit physics fallback for ML controllers: an out-of-domain or missing model makes that decision use the physics predictor and shows it in the inspector's Fallback field, instead of failing the run (`--no-physics-fallback` restores the strict behaviour; CLI `simulate`/`compare` stay strict). For UI development: `energytwin serve` plus `npm --prefix frontend run dev` (Vite proxies `/v1` to the API). `VITE_USE_MOCK=1` runs the UI against a labeled development fixture.

## Commands
| Purpose | Command | Pre-push | CI job |
|---|---|---|---|
| Spec consistency | `python tools/check_spec.py` | yes | repo |
| Agent instruction files (≤300 lines, valid links) | `python tools/check_agent_instructions.py .` | yes | repo |
| Tooling self-tests | `python -m unittest discover -s tools/tests -t .` | yes | repo |
| Source changes have test changes | `python tools/check_tests_updated.py <base> <head>` | yes (outgoing commits) | repo (PRs) |
| Secret scan | `gitleaks git --redact .` | yes (outgoing commits) | secrets (all history, weekly too) |
| Python lint | `backend/.venv/Scripts/python -m ruff check backend` | yes | backend |
| Python tests | `backend/.venv/Scripts/python -m pytest backend/tests -q` | unit + contract only | backend (all) |
| TS typecheck / lint | `npm --prefix frontend run typecheck` / `run lint` | yes | frontend |
| Frontend tests | `npm --prefix frontend test -- --run` | yes | frontend |
| Frontend build | `npm --prefix frontend run build` | no | frontend |
| Browser e2e (mock + real API) | `npm --prefix frontend run e2e` (once: `cd frontend && npx playwright install chromium`; starts `energytwin serve` on :8000 against `runs/` and Vite; needs trained models in `runs/models`; see [ui-smoke.md](ui-smoke.md)) | no | no (manual) |
| CLI experiments | see [docs/spec/06-testing.md](spec/06-testing.md) | no | no |

## Test strategy
Layer decisions (each line: covered with location, or N/A with reason).
- Drift/contract: covered by `backend/tests/contract/` (JSON schema, Pydantic, CLI/API shapes) and `frontend/tests/contracts.test.ts` (TS mirror parity).
- Unit: covered by `backend/tests/unit/` (physics, occupants/comfort, ML, control, faults) and `frontend/tests/scene/` (geometry, colors).
- Integration: covered by `backend/tests/integration/` (24 h seasons, all controllers, replay determinism, real engine via API/CLI).
- UI/component/accessibility: covered by `frontend/tests/studio/` (Testing Library, role/label queries, table fallback).
- End-to-end/smoke: covered by `frontend/e2e/` (Playwright with mock API; not yet run in CI — no browsers installed) and the CLI smoke in `backend/tests/integration/`.
- Performance/load: N/A: no automated budget yet; the 24 h run target (< 5 s) is measured manually and recorded in docs/integration.md.
- Security/data integrity: covered by `backend/tests/contract/test_api.py` (path traversal, stale ticks, no mutation on rejected requests) plus gitleaks in CI.
- Domain-specific: covered by `backend/tests/unit/test_physics.py` (course benchmarks: heat balance, PV 185 W, saturation) and `backend/tests/unit/test_occupants.py` (Lab 2 PMV/PPD).
- Localization: N/A: English-only course deliverable; no localized audience in scope.

## Enforcement matrix
| Rule | Enforced by |
|---|---|
| Contracts unchanged without ADR | parity tests (contract layer) + human review of `contracts/` diffs |
| Tests accompany source changes | `tools/check_tests_updated.py` (pre-push, CI on PRs) |
| No secrets | gitleaks (pre-push, CI, weekly full history) |
| Lint/type/format | ruff, tsc, eslint (pre-push, CI) |
| No physics in TS, controllers never see truth | human review; controller signatures take only Observation/Forecast |
| Agent files concise, links valid | `tools/check_agent_instructions.py` (pre-push, CI) |
| Docs updated with behavior changes | human review |

## Conventions
- Python: PEP 8 via ruff (line length 120), typed, `snake_case`, units in names (`_c`, `_w`, `_kwh`, `_m3_s`). Errors from `energytwin.contracts.errors`.
- TypeScript: strict mode, ESLint flat config, components `PascalCase.tsx`, `data-testid` on major regions.
- Branches `feat/<topic>` or `slice/Ax-<topic>`; commits imperative and small; PRs list commands run and results.
- Decisions go in [contracts/DECISIONS.md](../contracts/DECISIONS.md); open problems in [known-issues.md](known-issues.md); stage status in [roadmap.md](roadmap.md).
