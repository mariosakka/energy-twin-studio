"""Run artifacts writer and `check` (contracts/README.md "Run artifacts")."""
from __future__ import annotations

import hashlib
import json
import math
import subprocess
from importlib import metadata
from pathlib import Path

import pandas as pd

from energytwin.contracts import MissingArtifactError, Scenario
from energytwin.contracts.constants import DT_S
from energytwin.contracts.snapshot import (
    ENERGY_CSV_COLUMNS,
    OCCUPANTS_CSV_COLUMNS,
    ZONES_CSV_COLUMNS,
)

from .simulation import Simulation

VERSION = "1"
UNITS = {"temperature_c": "degC", "rh_pct": "%", "co2_ppm": "ppm", "hvac_thermal_w": "W (heating>0)",
         "airflow_m3_s": "m3/s", "energy": "kWh", "cost": "scenario currency (RON)",
         "peak_interval_kw": "kW (mean grid import over the interval)", "dt_s": DT_S}
FILES = ("config.json", "manifest.json", "zones.csv", "occupants.csv", "energy.csv",
         "decisions.jsonl", "alerts.jsonl", "summary.json")
TOL = 1e-9


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def git_sha() -> str | None:
    try:
        r = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True,
                           timeout=5, cwd=Path(__file__).parent)
        return r.stdout.strip() or None if r.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        return None


def dependency_versions() -> dict[str, str]:
    out = {}
    for p in ("numpy", "pandas", "scipy", "scikit-learn", "pythermalcomfort", "pydantic"):
        try:
            out[p] = metadata.version(p)
        except metadata.PackageNotFoundError:
            out[p] = "unknown"
    return out


def _jsonable(o):
    if hasattr(o, "item"):
        return o.item()
    raise TypeError(type(o))


def _dec_row(i: int, d, applied) -> dict:
    return {"tick": i, "controller": d.controller, "reason": d.reason, "feasible": d.feasible,
            "candidates": d.candidates, "fallback": d.fallback,
            "predicted_temperature_c": d.predicted_temperature_c,
            "applied_actions": {z: {"hvac_thermal_w": a.hvac_thermal_w,
                                    "airflow_m3_s": a.airflow_m3_s} for z, a in applied.items()},
            "diagnostics": d.diagnostics}


def write_run(sim: Simulation, out: Path, runtime_s: float | None = None) -> dict[str, str]:
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    sc = sim.scenario
    cfg = json.dumps(sc.model_dump(mode="json"), indent=2, sort_keys=True)
    (out / "config.json").write_text(cfg, encoding="utf-8")
    snaps = sim.history()[1:]  # tick 0 (initial) is separate: rows are intervals 1..n
    zrows = []
    for s in snaps:
        for zid in sc.zone_ids:
            z = s.zones[zid]
            pm = [c.pmv for c in z.comfort if c.valid and c.pmv is not None]
            pp = [c.ppd for c in z.comfort if c.valid and c.ppd is not None]
            zrows.append({"tick": s.tick, "timestamp_utc": s.timestamp_utc, "zone_id": zid,
                          "temperature_c": z.temperature_c,
                          "observed_temperature_c": z.observed_temperature_c, "rh_pct": z.rh_pct,
                          "co2_ppm": z.co2_ppm, "occupancy": len(z.occupant_ids),
                          "hvac_thermal_w": z.hvac_thermal_w, "airflow_m3_s": z.airflow_m3_s,
                          "pmv_mean": sum(pm) / len(pm) if pm else None,
                          "ppd_mean": sum(pp) / len(pp) if pp else None})
    zdf = pd.DataFrame(zrows, columns=list(ZONES_CSV_COLUMNS)).sort_values(["tick", "zone_id"],
                                                                           kind="stable")
    zdf.to_csv(out / "zones.csv", index=False, lineterminator="\n")
    odf = pd.DataFrame(sim._occ_rows, columns=list(OCCUPANTS_CSV_COLUMNS)).sort_values(
        ["tick", "occupant_id"], kind="stable")
    odf.to_csv(out / "occupants.csv", index=False, lineterminator="\n")
    edf = pd.DataFrame([{"tick": s.tick, **s.energy.model_dump()} for s in snaps],
                       columns=list(ENERGY_CSV_COLUMNS))
    edf.to_csv(out / "energy.csv", index=False, lineterminator="\n")
    with (out / "decisions.jsonl").open("w", encoding="utf-8") as f:
        for i, (d, a) in enumerate(zip(sim.decisions, sim.applied, strict=True)):
            f.write(json.dumps(_dec_row(i, d, a), default=_jsonable, sort_keys=True) + "\n")
    with (out / "alerts.jsonl").open("w", encoding="utf-8") as f:
        for a in sorted(sim.alerts, key=lambda a: (a.tick, a.sensor_id)):
            f.write(json.dumps({"sensor_id": a.sensor_id, "tick": a.tick, "score": a.score,
                                "reason": a.reason}) + "\n")
    summ = sim.summary()
    (out / "summary.json").write_text(summ.model_dump_json(indent=2), encoding="utf-8")
    model_hash = None
    if sim.model_info.get("model_file"):
        model_hash = sha256_bytes(Path(sim.model_info["model_file"]).read_bytes())
    manifest = {
        "version": VERSION, "run_id": sim.run_id, "seed": sim.seed, "controller": sim.controller_id,
        "scenario_id": sc.id, "steps": sc.steps, "zone_ids": list(sc.zone_ids),
        "forecast_mode": sim.forecast_mode,
        "forecast_assumption": ("weather = persistence of last observed outdoor row; occupancy = "
                                "known schedule" if sim.forecast_mode == "persistence" else
                                "PERFECT weather for the interval (matched-forecast comparison); "
                                "occupancy = known schedule"),
        "git_sha": git_sha(), "config_hash": sha256_bytes(cfg.encode()),
        "data_hash": sim.model_info.get("data_hash"), "model_hash": model_hash,
        "model": sim.model_info, "synthetic": True, "units": UNITS,
        "dependencies": dependency_versions(), "fallback_ticks": sim.fallback_ticks,
        "runtime_s": runtime_s}
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True),
                                       encoding="utf-8")
    return {f: str(out / f) for f in FILES}


def check_run(run_dir: Path) -> tuple[bool, list[str]]:
    run_dir = Path(run_dir)
    if not run_dir.is_dir():
        raise MissingArtifactError(f"no run directory at {run_dir}")
    v: list[str] = []
    missing = [f for f in FILES if not (run_dir / f).exists()]
    if missing:
        return False, [f"missing file {f}" for f in missing]
    cfg = json.loads((run_dir / "config.json").read_text(encoding="utf-8"))
    sc = Scenario.model_validate(cfg)
    man = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    for k in ("version", "seed", "controller", "git_sha", "config_hash", "data_hash",
              "model_hash", "units", "dependencies", "forecast_mode"):
        if k not in man:
            v.append(f"manifest missing {k}")
    cfg_text = (run_dir / "config.json").read_text(encoding="utf-8")
    if man.get("config_hash") != sha256_bytes(cfg_text.encode()):
        v.append("config hash does not match config.json")
    z = pd.read_csv(run_dir / "zones.csv")
    e = pd.read_csv(run_dir / "energy.csv")
    o = pd.read_csv(run_dir / "occupants.csv")
    if list(z.columns) != list(ZONES_CSV_COLUMNS):
        v.append("zones.csv columns")
    if list(e.columns) != list(ENERGY_CSV_COLUMNS):
        v.append("energy.csv columns")
    if list(o.columns) != list(OCCUPANTS_CSV_COLUMNS):
        v.append("occupants.csv columns")
    if v:
        return False, v
    n, nz = sc.steps, len(sc.zones)
    if len(z) != n * nz:
        v.append(f"zones.csv rows {len(z)} != steps*zones {n * nz}")
    if len(e) != n:
        v.append(f"energy.csv rows {len(e)} != steps {n}")
    if len(o) != n * len(sc.occupants):
        v.append(f"occupants.csv rows {len(o)} != steps*occupants {n * len(sc.occupants)}")
    if list(e["tick"]) != list(range(1, len(e) + 1)):
        v.append("energy.csv ticks not monotonic 1..n")
    zt = list(z["tick"])
    if zt != sorted(zt) or sorted(set(zt)) != list(range(1, len(set(zt)) + 1)):
        v.append("zones.csv ticks not monotonic 1..n")
    for name, df in (("zones.csv", z), ("energy.csv", e), ("occupants.csv", o)):
        num = df.select_dtypes("number")
        # blanks (NaN) are legal only for pmv/ppd/observed values; inf never is
        if any(math.isinf(x) for x in num.to_numpy().ravel()) or (name == "energy.csv" and num.isna().any().any()):
            v.append(f"{name}: non-finite values")
    for c in ("temperature_c", "rh_pct", "co2_ppm", "hvac_thermal_w", "airflow_m3_s"):
        if z[c].isna().any():
            v.append(f"zones.csv: missing {c}")
    # actuator bounds
    for zone in sc.zones:
        zz = z[z["zone_id"] == zone.id]
        if (zz["hvac_thermal_w"] > zone.heating_capacity_w + TOL).any() or \
                (zz["hvac_thermal_w"] < -zone.cooling_capacity_w - TOL).any():
            v.append(f"{zone.id}: hvac_thermal_w outside capacity bounds")
        if (zz["airflow_m3_s"] > zone.max_airflow_m3_s + TOL).any() or \
                (zz["airflow_m3_s"] < -TOL).any():
            v.append(f"{zone.id}: airflow outside bounds")
    # energy ledger identities per row (spec: within 1e-9 kWh)
    bad_load = (e["load_kwh"] - e["hvac_kwh"] - e["equipment_kwh"]).abs() > TOL
    bad_grid = ((e["import_kwh"] - e["export_kwh"]) - (e["load_kwh"] - e["pv_kwh"])).abs() > TOL
    bad_sign = (e["import_kwh"] < -TOL) | (e["export_kwh"] < -TOL) | \
        ((e["import_kwh"] > TOL) & (e["export_kwh"] > TOL))
    bad_cost = (e["cost"] - e["import_kwh"] * sc.tariff_per_kwh).abs() > TOL
    bad_peak = (e["peak_interval_kw"] - e["import_kwh"] * 3600.0 / DT_S).abs() > TOL
    for name, bad in (("load = hvac + equipment", bad_load), ("load - pv = import - export", bad_grid),
                      ("import/export sign", bad_sign), ("cost = import * tariff", bad_cost),
                      ("peak = import / dt", bad_peak)):
        if bad.any():
            v.append(f"energy ledger violated ({name}) at ticks {list(e['tick'][bad])[:5]}")
    summ = json.loads((run_dir / "summary.json").read_text(encoding="utf-8"))
    for col, key in (("load_kwh", "total_load_kwh"), ("hvac_kwh", "hvac_kwh"),
                     ("pv_kwh", "pv_kwh"), ("import_kwh", "import_kwh"),
                     ("export_kwh", "export_kwh"), ("cost", "cost")):
        if abs(float(e[col].sum()) - summ[key]) > 1e-8:
            v.append(f"summary.{key} does not match energy.csv")
    return not v, v
