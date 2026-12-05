"""Paired comparisons vs fixed from runs/validation/compare_{summer,winter}/compare.csv.
Recomputes paired differences from the raw per-seed summaries (not from the engine's d_* columns)
and writes small tables to docs/validation/results/. Run from repo root:
    backend/.venv/Scripts/python docs/validation/scripts/analyze.py [runs/validation]
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

RUNS = Path(sys.argv[1] if len(sys.argv) > 1 else "runs/validation")
OUT = Path("docs/validation/results")
OUT.mkdir(parents=True, exist_ok=True)
CTRL = ["fixed", "pmv", "physics", "linear", "rf", "mlp"]
METRICS = ["total_load_kwh", "hvac_kwh", "import_kwh", "cost", "peak_kw", "comfort_violation_person_hours",
           "comfort_fraction", "invalid_comfort_person_hours", "co2_violation_person_hours",
           "worst_profile_violation_hours"]


def table(df, cols):
    return df.to_markdown(index=False, floatfmt=".3f") if hasattr(df, "to_markdown") else df.to_string(index=False)


def main(tag="compare", suffix=""):
    md = []
    for season in ("summer", "winter"):
        p = RUNS / f"{tag}_{season}" / "compare.csv"
        if not p.exists():
            continue
        df = pd.read_csv(p)
        seeds = sorted(df.seed.unique())
        df.to_csv(OUT / f"raw_{tag}_{season}.csv", index=False, float_format="%.6g")
        base = df[df.controller == "fixed"].set_index("seed")
        rows, praw = [], []
        for c in CTRL:
            sub = df[df.controller == c].set_index("seed")
            r = {"controller": c, "n": len(sub)}
            for m in METRICS:
                r[f"{m}_mean"], r[f"{m}_std"] = sub[m].mean(), sub[m].std(ddof=1)
            rows.append(r)
            if c == "fixed":
                continue
            pr = {"controller": c}
            for m in METRICS:
                d = sub[m] - base[m]
                pr[f"d_{m}_mean"], pr[f"d_{m}_std"] = d.mean(), d.std(ddof=1)
                pr[f"d_{m}_n_worse"] = int((d > 0).sum() if m != "comfort_fraction" else (d < 0).sum())
                for s, v in d.items():
                    praw.append({"controller": c, "seed": s, "metric": m, "paired_diff_vs_fixed": v})
            rows[-1].update({k: v for k, v in pr.items() if k != "controller"})
        summary = pd.DataFrame(rows)
        summary.to_csv(OUT / f"{tag}_{season}_summary_mean_std.csv", index=False, float_format="%.5g")
        pd.DataFrame(praw).to_csv(OUT / f"{tag}_{season}_paired_diffs_raw.csv", index=False, float_format="%.6g")
        # compact markdown
        md.append(f"### {season} ({tag}), seeds {seeds}, mean +- std over seeds\n")
        hdr = "| controller | load kWh | cost RON | peak kW | viol pers-h | comfort frac | invalid pers-h | CO2 viol pers-h |\n|---|---|---|---|---|---|---|---|"
        md.append(hdr)
        for r in rows:
            f = lambda m: f"{r[m + '_mean']:.3f} +- {r[m + '_std']:.3f}"  # noqa: E731
            md.append(f"| {r['controller']} | {f('total_load_kwh')} | {f('cost')} | {f('peak_kw')} | "
                      f"{f('comfort_violation_person_hours')} | {f('comfort_fraction')} | "
                      f"{f('invalid_comfort_person_hours')} | {f('co2_violation_person_hours')} |")
        md.append(f"\nPaired difference vs fixed (controller - fixed), mean +- std; (k/n) = seeds on which the "
                  f"controller is worse than fixed (higher for all but comfort_fraction)\n")
        md.append("| controller | d load | d cost | d peak | d viol | d comfort frac | d invalid | d CO2 viol |\n|---|---|---|---|---|---|---|---|")
        for r in rows[1:]:
            g = lambda m: f"{r[f'd_{m}_mean']:+.3f} +- {r[f'd_{m}_std']:.3f} ({r[f'd_{m}_n_worse']}/{r['n']})"  # noqa: E731
            md.append(f"| {r['controller']} | {g('total_load_kwh')} | {g('cost')} | {g('peak_kw')} | "
                      f"{g('comfort_violation_person_hours')} | {g('comfort_fraction')} | "
                      f"{g('invalid_comfort_person_hours')} | {g('co2_violation_person_hours')} |")
        md.append("")
        # identical pmv vs physics?
        a = df[df.controller == "pmv"].set_index("seed")[METRICS]
        b = df[df.controller == "physics"].set_index("seed")[METRICS]
        md.append(f"max |pmv - physics| over all metrics and seeds: {float(np.abs(a - b).to_numpy().max()):.3e}\n")
        # worst run per controller by comfort-violation + invalid person-hours (comfort-failed hours)
        df["uncomfortable_ph"] = df.occupied_person_hours * (1 - df.comfort_fraction)
        w = df.loc[df.groupby("controller").uncomfortable_ph.idxmax(), ["controller", "seed", "uncomfortable_ph",
                                                                         "comfort_violation_person_hours",
                                                                         "invalid_comfort_person_hours",
                                                                         "total_load_kwh"]]
        w.to_csv(OUT / f"{tag}_{season}_worst_run_per_controller.csv", index=False, float_format="%.5g")
    (OUT / f"{tag}_paired_tables.md").write_text("\n".join(md), encoding="utf-8")
    print("\n".join(md))


if __name__ == "__main__":
    main()
    if (RUNS / "matched_summer").exists():
        main("matched")
