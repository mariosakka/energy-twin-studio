"""Dataset directory: rows.csv, optional pv_rows.csv, manifest.json (see README.md)."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from energytwin.contracts import FEATURE_COLUMNS, FEATURE_SCHEMA_VERSION, TARGET
from energytwin.contracts.errors import IncompatibleModelError, InvalidInputError
from energytwin.contracts.features import ID_COLUMNS, PV_FEATURE_COLUMNS, PV_TARGET

ROW_COLUMNS = (*ID_COLUMNS, *FEATURE_COLUMNS, TARGET)
PV_COLUMNS = ("scenario_id", "seed", "tick", *PV_FEATURE_COLUMNS, PV_TARGET)


@dataclass
class Dataset:
    rows: pd.DataFrame
    pv: pd.DataFrame | None
    manifest: dict


def _validate(df: pd.DataFrame, required: tuple[str, ...], name: str) -> None:
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise InvalidInputError(f"{name}: missing columns {missing}")
    num = [c for c in required if c not in ("scenario_id", "timestamp_utc", "zone_id")]
    if not np.isfinite(df[num].to_numpy(dtype=float)).all():
        raise InvalidInputError(f"{name}: non-finite values")


def _csv_bytes(df: pd.DataFrame) -> bytes:
    return df.to_csv(index=False, lineterminator="\n").encode()


def data_hash(rows: pd.DataFrame, pv: pd.DataFrame | None) -> str:
    h = hashlib.sha256(_csv_bytes(rows))
    if pv is not None:
        h.update(_csv_bytes(pv))
    return h.hexdigest()


def write_dataset(path: str | Path, rows: pd.DataFrame, pv: pd.DataFrame | None, meta: dict) -> dict:
    """Validate and write the dataset. meta needs dt_s, generator, synthetic (bool)."""
    for k in ("dt_s", "generator", "synthetic"):
        if k not in meta:
            raise InvalidInputError(f"meta missing '{k}'")
    _validate(rows, ROW_COLUMNS, "rows")
    if pv is not None:
        _validate(pv, PV_COLUMNS, "pv_rows")
    manifest = {**meta, "feature_schema_version": FEATURE_SCHEMA_VERSION, "n_rows": len(rows),
                "n_pv_rows": 0 if pv is None else len(pv), "data_hash": data_hash(rows, pv)}
    out = Path(path)
    out.mkdir(parents=True, exist_ok=True)
    (out / "rows.csv").write_bytes(_csv_bytes(rows))
    if pv is not None:
        (out / "pv_rows.csv").write_bytes(_csv_bytes(pv))
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True))
    return manifest


def load_dataset(path: str | Path) -> Dataset:
    """Load and validate; rejects schema-version mismatch and hash drift."""
    p = Path(path)
    manifest = json.loads((p / "manifest.json").read_text())
    if manifest.get("feature_schema_version") != FEATURE_SCHEMA_VERSION:
        raise IncompatibleModelError("dataset feature schema version mismatch",
                                     {"found": manifest.get("feature_schema_version")})
    rows = pd.read_csv(p / "rows.csv")
    pv = pd.read_csv(p / "pv_rows.csv") if (p / "pv_rows.csv").exists() else None
    _validate(rows, ROW_COLUMNS, "rows")
    if pv is not None:
        _validate(pv, PV_COLUMNS, "pv_rows")
    if data_hash(rows, pv) != manifest["data_hash"]:
        raise InvalidInputError("dataset hash mismatch (files modified after writing)")
    return Dataset(rows, pv, manifest)
