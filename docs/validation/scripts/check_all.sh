#!/usr/bin/env bash
# Run `energytwin check` (CLI) on every run directory under runs/validation3, 4 in parallel. Repo root.
ET=backend/.venv/Scripts/energytwin
find runs/validation3 -name summary.json | sed 's|/summary.json||' | sort > runs/validation3/check_dirs.txt
xargs -P 4 -I{} sh -c "$ET check --run {} --json >/dev/null 2>&1 && echo OK {} || echo FAIL {}" < runs/validation3/check_dirs.txt > runs/validation3/check_results.txt
echo "checked=$(wc -l < runs/validation3/check_results.txt) ok=$(grep -c '^OK' runs/validation3/check_results.txt) failed=$(grep -c '^FAIL' runs/validation3/check_results.txt)"
