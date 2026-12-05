# A3 — Dataset and ML
Dependencies: A0
Owned paths: backend/src/energytwin/ml/; backend/tests/unit/test_ml*

## Assignment
You are implementation agent A3. Read AGENTS.md, README, relevant specs and contracts. Implement feature contract, synthetic stub generator for unit tests only, trajectory ingestion, grouped time splits, linear/RF/MLP models, PV predictor, persistence comparator, artifact metadata/evaluation. A7 connects real physics generator.

## Acceptance
No leakage, deterministic splits, target correctness, model compatibility, holdout metrics, OOD behavior.

## Handoff
Return branch/commit, changed files, commands actually executed and pass/fail counts, assumptions, blockers and next integration steps. Do not claim completion with mocks alone where integration is required. Do not edit others' paths without coordination. If blocked by contract, propose a minimal change and keep working on independent tests.
