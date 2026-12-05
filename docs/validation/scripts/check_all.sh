#!/usr/bin/env bash
# Run `energytwin check` (CLI) on every run directory under runs/validation, 4 in parallel. Repo root.
ET=backend/.venv/Scripts/energytwin
find runs/validation -name summary.json | sed 's|/summary.json||' | sort > runs/validation/check_dirs.txt
xargs -P 4 -I{} sh -c "$ET check --run {} --json >/dev/null 2>&1 && echo OK {} || echo FAIL {}" < runs/validation/check_dirs.txt > runs/validation/check_results.txt
echo "checked=$(wc -l < runs/validation/check_results.txt) ok=$(grep -c '^OK' runs/validation/check_results.txt) failed=$(grep -c '^FAIL' runs/validation/check_results.txt)"
