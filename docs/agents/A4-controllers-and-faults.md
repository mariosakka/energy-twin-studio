# A4 — Controllers and faults
Dependencies: A0
Owned paths: backend/src/energytwin/control/; backend/src/energytwin/faults/; backend/tests/unit/test_control*; backend/tests/unit/test_fault*

## Assignment
You are implementation agent A4. Read AGENTS.md, README, relevant specs and contracts. Implement fixed, PMV, physics and three ML policies via predictor protocol. Candidate constraints and tie-break, observation faults, residual threshold, Isolation Forest. Mock predictors for tests.

## Acceptance
Feasible least-energy decision, infeasible explicit, no hidden truth, faults only affect specified channel, fault detection metrics.

## Handoff
Return branch/commit, changed files, commands actually executed and pass/fail counts, assumptions, blockers and next integration steps. Do not claim completion with mocks alone where integration is required. Do not edit others' paths without coordination. If blocked by contract, propose a minimal change and keep working on independent tests.
