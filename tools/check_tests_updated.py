"""Guard: source changes must come with test changes (and test deletions need a reason).

Usage: python tools/check_tests_updated.py <base-ref> <head-ref>
Bypass for a range: a commit message line `Tests-not-needed: <reason>`.
"""
from __future__ import annotations

import re
import subprocess
import sys

SOURCE = re.compile(r"^(backend/src/.*\.py|frontend/src/.*\.(ts|tsx))$")
TEST = re.compile(r"^(backend/tests/.*\.py|frontend/(tests|e2e)/.*\.(ts|tsx))$")
BYPASS = re.compile(r"^Tests-not-needed:[ \t]*\S", re.MULTILINE)


def evaluate(changes: list[tuple[str, str]], messages: str) -> list[str]:
    """changes: (status letter A/M/D/R..., path). Returns a list of problems (empty = ok)."""
    if BYPASS.search(messages):
        return []
    src = [(s, p) for s, p in changes if SOURCE.match(p)]
    tests = [(s, p) for s, p in changes if TEST.match(p)]
    problems = []
    if src and not tests:
        problems.append("source changed without any test change: " + ", ".join(p for _, p in src))
    deleted_tests = [p for s, p in tests if s == "D"]
    if deleted_tests and not any(s == "D" for s, _ in src):
        problems.append("tests deleted without removing source: " + ", ".join(deleted_tests))
    return problems


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout


def main(base: str, head: str) -> int:
    changes = []
    for line in _git("diff", "--name-status", f"{base}...{head}").splitlines():
        parts = line.split("\t")
        changes.append((parts[0][0], parts[-1]))
    problems = evaluate(changes, _git("log", "--format=%B", f"{base}..{head}"))
    for p in problems:
        print(f"check_tests_updated: {p}", file=sys.stderr)
    if problems:
        print("Add/adjust tests, or add a commit line 'Tests-not-needed: <reason>'.", file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
