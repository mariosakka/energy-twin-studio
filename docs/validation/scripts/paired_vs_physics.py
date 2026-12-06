"""Paired differences vs the physics controller -> docs/validation/results/paired_vs_physics.md."""
from pathlib import Path

import pandas as pd

R, out = Path("runs/validation3"), []
out.append("Paired difference vs physics (controller - physics), mean +- std over 8 seeds (k/8 = seeds with controller higher); persistence forecast\n")
for s in ("summer", "winter"):
    d = pd.read_csv(R / f"compare_{s}" / "compare.csv")
    b = d[d.controller == "physics"].set_index("seed")
    out.append(f"### {s}\n| controller | d load kWh | d cost RON | d comfort fraction | d CO2 pers-h |\n|---|---|---|---|---|")
    for c in ("pmv", "linear", "rf", "mlp"):
        x = d[d.controller == c].set_index("seed")

        def f(m, x=x, b=b):
            v = x[m] - b[m]
            return f"{v.mean():+.3f} +- {v.std(ddof=1):.3f} ({int((v > 0).sum())}/8)"
        out.append(f"| {c} | {f('total_load_kwh')} | {f('cost')} | {f('comfort_fraction')} | {f('co2_violation_person_hours')} |")
    out.append("")
Path("docs/validation/results/paired_vs_physics.md").write_text("\n".join(out), encoding="utf-8")
print("\n".join(out))
