# ml: datasets, splits, models

Dataset directory (`write_dataset` / `load_dataset`, CSV only):
- `rows.csv`: ID_COLUMNS + optional `season` + FEATURE_COLUMNS + TARGET (one row per zone per tick; target = next tick's temperature in the same trajectory).
- `pv_rows.csv` (optional): scenario_id, seed, tick, optional season, PV_FEATURE_COLUMNS, PV_TARGET.
- `manifest.json`: feature_schema_version, dt_s, n_rows, n_pv_rows, data_hash (sha256 of the CSV bytes), generator, `synthetic: true`.

Splits: whole `(scenario_id, seed)` trajectories are assigned to train/validation/test (`split.json`, with split_hash). Explicit assignment entries are `scenario_id` (all seeds) or `scenario_id:seed`. Prefer assigning whole scenario families (ADR-010) for held-out claims.

Models: `fit(dataset, split, "linear"|"rf"|"mlp", seed, kind="temperature"|"pv")`, `save_model`, `load_model` (joblib: trusted local files only). `LoadedModel.predict` raises `IncompatibleModelError` on column/order/version/dt_s mismatch; `out_of_domain` flags rows outside training ranges (never alters predictions).
`synthetic_stub_dataset` is for unit tests only and is labelled `synthetic_stub`.

Linear temperature model (D3): `Pipeline(FunctionTransformer(physics_interactions) -> StandardScaler -> LinearRegression)`. The transformer appends five physics-informed products of FEATURE_COLUMNS (airflow*(T_out-T), UA_ext*(T_out-T), hvac/C, solar_aperture*irradiance, neighbor_flow/C); the feature contract is unchanged. It is still ordinary least squares (linear in its parameters), now well conditioned and able to represent the airflow x (T_out - T) interaction. PV linear stays plain `LinearRegression`.

Dataset generation (D8) varies outdoor RH per family (seeded profile, about 30-90 %, anti-correlated with temperature, clipped to 5-100 %) so `input_ranges` cover plausible humidity.
