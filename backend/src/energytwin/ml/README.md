# ml: datasets, splits, models

Dataset directory (`write_dataset` / `load_dataset`, CSV only):
- `rows.csv`: ID_COLUMNS + optional `season` + FEATURE_COLUMNS + TARGET (one row per zone per tick; target = next tick's temperature in the same trajectory).
- `pv_rows.csv` (optional): scenario_id, seed, tick, optional season, PV_FEATURE_COLUMNS, PV_TARGET.
- `manifest.json`: feature_schema_version, dt_s, n_rows, n_pv_rows, data_hash (sha256 of the CSV bytes), generator, `synthetic: true`.

Splits: whole `(scenario_id, seed)` trajectories are assigned to train/validation/test (`split.json`, with split_hash). Explicit assignment entries are `scenario_id` (all seeds) or `scenario_id:seed`. Prefer assigning whole scenario families (ADR-010) for held-out claims.

Models: `fit(dataset, split, "linear"|"rf"|"mlp", seed, kind="temperature"|"pv")`, `save_model`, `load_model` (joblib: trusted local files only). `LoadedModel.predict` raises `IncompatibleModelError` on column/order/version/dt_s mismatch; `out_of_domain` flags rows outside training ranges (never alters predictions).
`synthetic_stub_dataset` is for unit tests only and is labelled `synthetic_stub`.
