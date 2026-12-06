"""Evidence for defect fixes D1, D2, D6, D8 from runs/validation3 (writes docs/validation/results/defect_checks.json).
    backend/.venv/Scripts/python docs/validation/scripts/defect_checks.py
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

R = Path("runs/validation3")
out: dict = {}
files = ("zones.csv", "energy.csv", "occupants.csv", "decisions.jsonl", "summary.json")
for season in ("summer", "winter"):
    d: dict = {}
    seeds = sorted(p.name for p in (R / f"compare_{season}" / "pmv").iterdir())
    diff = {f: 0 for f in files}
    maxdiff = 0.0
    for s in seeds:
        a, b = R / f"compare_{season}" / "pmv" / s, R / f"compare_{season}" / "physics" / s
        for f in files:
            if f == "decisions.jsonl":  # controller name differs by construction; compare actions only
                la = [json.loads(x)["applied_actions"] for x in (a / f).read_text().splitlines()]
                lb = [json.loads(x)["applied_actions"] for x in (b / f).read_text().splitlines()]
                diff[f] += la != lb
            else:
                diff[f] += (a / f).read_bytes() != (b / f).read_bytes()
        sa, sb = json.loads((a / "summary.json").read_text()), json.loads((b / "summary.json").read_text())
        maxdiff = max(maxdiff, *(abs(sa[k] - sb[k]) for k in sa))
    d["pmv_vs_physics_files_differing_of_seeds"] = {**diff, "n_seeds": len(seeds)}
    d["pmv_vs_physics_max_abs_summary_metric_diff"] = maxdiff
    # invalid hours, fallbacks, arrivals per controller
    inv, fb, arr = {}, {}, {}
    for c in ("fixed", "pmv", "physics", "linear", "rf", "mlp"):
        iv, fbt, temps, pmvs = [], 0, [], []
        for s in seeds:
            p = R / f"compare_{season}" / c / s
            sm = json.loads((p / "summary.json").read_text())
            iv.append(sm["invalid_comfort_person_hours"])
            fbt += json.loads((p / "manifest.json").read_text())["fallback_ticks"]
            z = pd.read_csv(p / "zones.csv")
            o = pd.read_csv(p / "occupants.csv")
            # first occupied tick per zone (arrival): zone temperature at that tick and PMV of occupants there
            for zid, g in z.groupby("zone_id"):
                g = g.sort_values("tick")
                occ = g[g.occupancy > 0]
                if len(occ):
                    first = int(occ.tick.iloc[0])
                    temps.append(float(occ.temperature_c.iloc[0]))
                    pv = o[(o.tick == first) & (o.zone_id == zid) & o.valid.astype(bool)].pmv
                    if len(pv):
                        pmvs.append(float(pv.mean()))
        inv[c] = {"invalid_person_h_mean": float(np.mean(iv)), "invalid_person_h_max": float(np.max(iv))}
        fb[c] = fbt
        arr[c] = {"zone_T_at_first_occupied_tick_mean_c": float(np.mean(temps)), "min_c": float(np.min(temps)),
                  "pmv_at_first_occupied_tick_mean": float(np.mean(pmvs)) if pmvs else None, "n_zone_seeds": len(temps)}
    d["invalid_hours"], d["fallback_ticks_total"], d["arrival"] = inv, fb, arr
    out[season] = d
Path("docs/validation/results/defect_checks.json").write_text(json.dumps(out, indent=2))
print(json.dumps(out, indent=1))
