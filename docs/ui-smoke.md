# UI smoke (real API, headless Chromium)

Synthetic data only. Run: `npm --prefix frontend run e2e` (Playwright starts `energytwin serve --port 8000 --runs-root runs`, the Vite dev server on 5173 and a `VITE_USE_MOCK=1` preview build on 4173; existing servers are reused). Screenshots are written to `runs/ui-smoke/` (git-ignored).

## Verified in the browser (5 specs, all passing)
- `e2e/studio.spec.ts` (mock API project): banner, create run, step, no console errors.
- `e2e/real.spec.ts`, real backend:
  - summer + fixed: create run, 4 steps then 1 more, tick advances, zone inspector truth value changes, zone selection, offset fault on `<zone>.temperature_c`, observed minus true temperature > 2.5 C, Compare tab lists the run with loaded summary, no console errors. Screenshot: `runs/ui-smoke/real-run-fault-compare.png`.
  - Models: `GET /v1/models` lists the trained models (6 in `runs/models`); selecting a `linear-...` model and creating a run reaches the backend (decision shows `linear`). Screenshot: `runs/ui-smoke/real-ml-model.png`.
  - ML controller without a model: backend error `controller rf needs a models directory` is shown, no run is created, no fallback.
  - WebGL: with `--use-gl=angle --use-angle=swiftshader --enable-unsafe-swiftshader` WebGL2 is available; the R3F canvas renders (more than 5 distinct colours in the canvas pixels) and clicking a floor selects a zone (inspector opens, selection ring drawn). Screenshots: `runs/ui-smoke/webgl-canvas.png`, `runs/ui-smoke/webgl-canvas-zone-selected.png`. The test skips with a reason if WebGL2 is missing.

## Bugs found and fixed
- API: `model_dir_id` only matched a directory name, but `GET /v1/models` returns metadata ids (`rf-<hash>-s0`), and the engine needs a directory holding `<controller>/metadata.json`. The API now resolves a metadata id to its model-set directory (`runs/models`); test `test_model_dir_id_resolves_metadata_id`. Caveat: the engine loads `<dir>/<controller>`, so the UI lists only models whose type equals the chosen controller.
- Console error "Attempted to synchronously unmount a root while React was already rendering" (dev, 3x per scene mount) came from drei `<Html>` zone labels; replaced by canvas-texture sprites.
- `webglAvailable()` created a new WebGL context on every render and leaked it; browsers warn "Too many active WebGL contexts" and drop the oldest, which blanked the scene after a few interactions. Now probed once.
- Bundle: ECharts imported via `echarts/core` (line chart, grid, legend, tooltip, markLine, title, canvas renderer): 2.3 MB to 1.76 MB (three/drei dominate the rest).

## Skipped / limitations
- Page-level `page.screenshot` does not capture the WebGL canvas in headless swiftshader (canvas appears blank); the canvas is captured with `locator.screenshot()` instead, so the surrounding page has no 3D screenshot.
- Software GL (swiftshader) only; real GPU rendering, orbit/drag feel and performance are still a manual demo check.
- Zone labels are no longer DOM nodes (`zone-label-*` test ids removed); with WebGL on, zone selection has no DOM alternative except the 3D click (the table appears only without WebGL).
- Selecting a model whose type differs from the controller is prevented in the UI; the API alone would run the controller's own model from the same set.
