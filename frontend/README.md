# EnergyTwin Studio frontend

React 19 + Vite + Zustand + ECharts; 3D scene in `src/scene/` (separate slice).

- `npm run dev` / `npm test -- --run` / `npm run typecheck` / `npm run lint` / `npm run build`
- Mock mode: `VITE_USE_MOCK=1 npm run dev` uses `MockApiClient`, an in-memory **development fixture** (banner shown in UI). It is not simulation output.
- Real API: `HttpApiClient` calls `VITE_API_BASE` (default `/v1`).
- **A7 TODO:** `vite.config.ts` has no dev proxy. Add `server.proxy: { '/v1': 'http://127.0.0.1:8000' }` so the dev server reaches the backend.
- Assumed (unverified against the backend): `GET /v1/models` returns `ModelMetadata[]` or `{models: [...]}`; the selected `model_id` is sent as `model_dir_id`; positive `hvac_thermal_w` means heating; errors arrive as `{code,message,details}` (also accepted wrapped in `error`/`detail`).
- e2e: `e2e/studio.spec.ts` (Playwright, mock mode) is written but NOT executed; no browsers were installed.
- Playback: speed 1x/10x/60x sends `steps=speed` once per second (wall-clock request rate, not physics dt).
