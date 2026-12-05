# A6 — CLI and API
Dependencies: A0
Owned paths: backend/src/energytwin/cli/; backend/src/energytwin/api/; backend/tests/contract/test_api*; backend/tests/contract/test_cli*

## Assignment
You are implementation agent A6. Read AGENTS.md, README, relevant specs and contracts. Implement Typer commands and FastAPI endpoints around simulator protocol with mock engine. JSON stdout, errors, safe paths, run registry, expected tick; no business logic duplication.

## Acceptance
CLI exit codes, JSON shape, API TestClient and stale tick tests, artifact validation.

## Handoff
Return branch/commit, changed files, commands actually executed and pass/fail counts, assumptions, blockers and next integration steps. Do not claim completion with mocks alone where integration is required. Do not edit others' paths without coordination. If blocked by contract, propose a minimal change and keep working on independent tests.
