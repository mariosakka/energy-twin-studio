# Agent instructions — EnergyTwin Studio

Canonical, tool-neutral entrypoint for coding agents. Details live in the linked docs; keep this file short.

## Read first
- [README.md](README.md) — product, layout, dependency rule.
- [docs/development.md](docs/development.md) — setup, commands, test strategy, enforcement matrix, conventions.
- [docs/spec/](docs/spec/) — normative specification. On conflict: contracts win on field names, [docs/spec/03-physics.md](docs/spec/03-physics.md) on units and equations, [docs/spec/06-testing.md](docs/spec/06-testing.md) on acceptance.
- [contracts/README.md](contracts/README.md) and [contracts/DECISIONS.md](contracts/DECISIONS.md) — frozen v1 contracts and ADRs.
- [docs/handoff.md](docs/handoff.md) — current state and next steps; [docs/roadmap.md](docs/roadmap.md) — stage status; [docs/known-issues.md](docs/known-issues.md).
- Slice assignments: [docs/agents/](docs/agents/).

## Workflow (must)
- Work inside your slice's owned paths (see the assignment file). Use adapters and fakes instead of editing another slice.
- Never change a shared contract silently (`contracts/`, `backend/src/energytwin/contracts/`, `frontend/src/generated/contracts.ts`): propose an ADR in `contracts/DECISIONS.md` and update Python, TS and parity tests together.
- Every change ships with tests and updated docs. Source changes without test changes fail `tools/check_tests_updated.py` unless a commit line says `Tests-not-needed: <reason>`.
- Small logical commits on a feature branch (`slice/Ax-<topic>` or `feat/<topic>`); imperative subject, body explains why.
- Report only commands you actually ran, with real pass/fail counts. Never fabricate evaluation results or savings.

## Quality gates (must pass before push)
Run the pre-push hook (`git config core.hooksPath .githooks` once) or the same commands from [docs/development.md](docs/development.md#commands). CI is authoritative.

## Architecture rules (must)
- Dependency direction: contracts <- physics/occupants/ml/control/faults <- sim <- cli/api <- frontend. ML never imports API or renderer.
- The headless Python simulator is the source of truth. The UI only displays backend values: no physics, PMV or power equations in TypeScript.
- Controllers see only observations, the allowed forecast and static config — never truth or fault labels.
- No tests may depend on the 3D renderer for physics or ML. Deterministic seeds, fixed fixtures, chronological/grouped splits; never train on held-out scenarios.

## Safety (must)
- No secrets, network calls in tests, or hidden services. API binds to 127.0.0.1 and accepts no arbitrary filesystem paths.
- Generated artifacts go to ignored `runs/`; never commit model binaries, course PDFs (`Labs/`, `lectures/`) or agent working folders.
- Synthetic data only: label it so; make no real-building calibration or savings claims.
