"""Action-sweep sensitivity (spec 06 T3): how does each next-temperature model respond to the two
actuators compared with the physics predictor, on held-out TEST rows of runs/validation3/data?
Also: conditioning check for the linear baseline (scaled OLS vs sklearn LinearRegression).
    backend/.venv/Scripts/python docs/validation/scripts/action_sweep.py
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from energytwin.ml import SplitManifest, load_dataset, load_model, split_frame
from energytwin.physics import PhysicsTemperaturePredictor
from sklearn.linear_model import LinearRegression

D, M = Path("runs/validation3/data"), Path("runs/validation3/models")
ds, sp = load_dataset(D), SplitManifest.load(D / "split.json")
te, tr = split_frame(ds.rows, sp, "test"), split_frame(ds.rows, sp, "train")
phys = PhysicsTemperaturePredictor()
models = {k: load_model(M / k) for k in ("linear", "rf", "mlp")}
cols = list(models["linear"].feature_names)
out: dict = {"n_test_rows": len(te)}


def sweep(name, lo, hi, col, mask):
    base = te[mask]
    a, b = base.copy(), base.copy()
    a[col], b[col] = lo, hi
    row = {"physics": float(np.mean(phys.predict(b[cols]) - phys.predict(a[cols])))}
    for k, m in models.items():
        row[k] = float(np.mean(m.predict(b[cols]) - m.predict(a[cols])))
    out[name] = {"n": int(mask.sum()), "mean_dT_next_K": row}


hot = (te.outdoor_temperature_c > te.temperature_c + 3).to_numpy()
cold = (te.outdoor_temperature_c < te.temperature_c - 3).to_numpy()
sweep("airflow 0.026->0.2 m3/s, outdoor hotter than indoor by >3K", 0.026, 0.2, "airflow_m3_s", hot)
sweep("airflow 0.026->0.2 m3/s, outdoor colder than indoor by >3K", 0.026, 0.2, "airflow_m3_s", cold)
every = np.ones(len(te), bool)
sweep("hvac 0->+3000 W (all test rows)", 0.0, 3000.0, "hvac_thermal_w", every)
sweep("hvac 0->-3000 W (all test rows)", 0.0, -3000.0, "hvac_thermal_w", every)

# conditioning: sklearn LinearRegression vs OLS on standardized features (same model class)
x, y = tr[cols].to_numpy(float), tr["next_temperature_c"].to_numpy(float)
mu, sd = x.mean(0), x.std(0)
sd[sd == 0] = 1.0
Z = np.c_[np.ones(len(x)), (x - mu) / sd]
beta = np.linalg.lstsq(Z, y, rcond=None)[0]
xt, yt = te[cols].to_numpy(float), te["next_temperature_c"].to_numpy(float)
sk = LinearRegression().fit(x, y)
out["linear_conditioning"] = {
    "sklearn_LinearRegression_train_MAE": float(np.abs(sk.predict(x) - y).mean()),
    "standardized_OLS_train_MAE": float(np.abs(Z @ beta - y).mean()),
    "sklearn_LinearRegression_test_MAE": float(np.abs(sk.predict(xt) - yt).mean()),
    "standardized_OLS_test_MAE": float(np.abs(np.c_[np.ones(len(xt)), (xt - mu) / sd] @ beta - yt).mean()),
    "feature_std_ratio_max_over_min_nonconstant": float(sd[sd > 1e-9].max() / sd[sd > 1e-9].min()),
}
# physics-residual: how much of the next-T error is the HVAC term? (linear in raw W but divided by C)
out["note"] = ("Surrogates learn only the simulator; the physics predictor shares the generating equations, "
               "so it is near-exact by construction.")
Path("docs/validation/results").mkdir(parents=True, exist_ok=True)
Path("docs/validation/results/action_sweep.json").write_text(json.dumps(out, indent=2))
print(json.dumps(out, indent=2))
