# EnergyTwin Studio — implementation specification v1.0
**Purpose:** AI for Energy course project; interactive 3D, human-centric building simulator and controlled ML experiments. No reinforcement learning. This archive is a specification, not implemented application code. Start with `AGENTS.md`, then `specs/01-product.md`, `specs/02-architecture.md`, `specs/03-physics.md`, `specs/04-ml-control.md`, `specs/05-interface.md`, `specs/06-testing.md`, `specs/07-roadmap.md`, `specs/08-course-evidence.md` and `contracts/README.md`.

## Run the specification checks now
From this directory: `python tools/check_spec.py` (stdlib only). It checks fixture references, basic invariants and agent dependency DAG; it does not validate any future implementation. The actual CLI commands in the testing spec are implementation requirements, not commands that work yet.

## Dispatch
First assign agent A0 alone to establish the shared package skeleton and freeze v1 contracts. Then dispatch A1–A6 concurrently in separate branches/worktrees. A7 integrates after their interfaces stabilize. A8 independently verifies and documents reproducible experiments after integration. Agent prompts are in `agents/`; paste the relevant file and provide repository access to each agent. Include original course PDFs separately if permitted; not duplicated in this archive.

## Key choices
Python backend, React/TypeScript with actual 3D WebGL rendering, deterministic headless simulator, five controller strategies, PV models and fault detection. Fixed room layout at first; editable physical parameters. No RL, no photorealism, no claim of measured real-building savings. The renderer is not the physical model. All core scientific tests must run without a browser or GPU.
