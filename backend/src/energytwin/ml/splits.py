"""Whole-trajectory splits: a (scenario_id, seed) group lives in exactly one split."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
from pydantic import BaseModel

from energytwin.contracts.errors import InvalidInputError

SPLITS = ("train", "validation", "test")


class SplitManifest(BaseModel):
    seed: int | None
    assignment: dict[str, list[str]]  # split -> sorted "scenario_id:seed" group keys
    split_hash: str

    def save(self, path: str | Path) -> None:
        Path(path).write_text(self.model_dump_json(indent=2))

    @classmethod
    def load(cls, path: str | Path) -> SplitManifest:
        return cls.model_validate_json(Path(path).read_text())


def group_keys(df: pd.DataFrame) -> pd.Series:
    return df["scenario_id"].astype(str) + ":" + df["seed"].astype(int).astype(str)


def _hash(assignment: dict[str, list[str]]) -> str:
    return hashlib.sha256(json.dumps(assignment, sort_keys=True).encode()).hexdigest()


def make_split(df: pd.DataFrame, seed: int = 0, fractions: tuple[float, float] = (0.6, 0.2),
               assignment: dict[str, list[str]] | None = None) -> SplitManifest:
    """Random group split (deterministic in seed), or explicit assignment (ADR-010) whose
    entries are 'scenario_id' (all its seeds) or 'scenario_id:seed'. Every group must be assigned."""
    groups = sorted(set(group_keys(df)))
    if assignment is None:
        if len(groups) < 3:
            raise InvalidInputError("need at least 3 trajectory groups to split")
        order = np.random.default_rng(seed).permutation(len(groups))
        n_tr = min(max(1, round(fractions[0] * len(groups))), len(groups) - 2)
        n_va = min(max(1, round(fractions[1] * len(groups))), len(groups) - n_tr - 1)
        shuffled = [groups[i] for i in order]
        parts = {"train": shuffled[:n_tr], "validation": shuffled[n_tr:n_tr + n_va],
                 "test": shuffled[n_tr + n_va:]}
    else:
        parts = {s: [] for s in SPLITS}
        for s, entries in assignment.items():
            if s not in parts:
                raise InvalidInputError(f"unknown split '{s}'")
            for e in entries:
                hit = [g for g in groups if g == e or g.rsplit(":", 1)[0] == e]
                if not hit:
                    raise InvalidInputError(f"assignment entry '{e}' matches no group")
                parts[s] += hit
    flat = [g for v in parts.values() for g in v]
    if len(flat) != len(set(flat)):
        raise InvalidInputError("a trajectory group is assigned to more than one split")
    if set(flat) != set(groups):
        raise InvalidInputError("unassigned groups", {"missing": sorted(set(groups) - set(flat))})
    if any(not v for v in parts.values()):
        raise InvalidInputError("every split needs at least one group")
    parts = {s: sorted(v) for s, v in parts.items()}
    return SplitManifest(seed=None if assignment else seed, assignment=parts,
                         split_hash=_hash(parts))


def split_frame(df: pd.DataFrame, split: SplitManifest, name: str) -> pd.DataFrame:
    """Rows of one split (name in train/validation/test)."""
    return df[group_keys(df).isin(set(split.assignment[name]))]
