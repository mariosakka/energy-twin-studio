import { useEffect } from 'react'
import { CONTROLLERS, ML_CONTROLLERS, BUNDLED_SCENARIOS } from './scenarios'
import { useStudio, useStudioStore } from './context'
import { draftScenario } from './store'

export function LeftPanel() {
  const st = useStudioStore()
  const { scenarioId, controller, seed, modelId, uaEdits, models, busy, playing } = useStudio((s) => s)
  const hasRun = useStudio((s) => s.run !== null)
  useEffect(() => { void st.getState().loadModels() }, [st])
  const sc = draftScenario({ scenarioId, uaEdits })
  const ml = ML_CONTROLLERS.includes(controller)
  const uaInvalid = sc.zones.some((z) => !(Number.isFinite(z.ua_ext_w_k) && z.ua_ext_w_k > 0))
  const locked = busy || playing

  return (
    <section aria-label="Scenario and controller" data-testid="left-panel">
      <h2>Scenario</h2>
      <label>Scenario
        <select data-testid="scenario-select" value={scenarioId} disabled={locked} onChange={(e) => st.getState().setScenario(e.target.value)}>
          {BUNDLED_SCENARIOS.map((s) => <option key={s.id} value={s.id}>{s.id} ({s.season})</option>)}
        </select>
      </label>
      <p>Season: <strong data-testid="season">{sc.season}</strong>, {sc.steps} steps x 15 min (synthetic bundled fixture)</p>

      <label>Controller
        <select data-testid="controller-select" value={controller} disabled={locked} onChange={(e) => st.getState().setController(e.target.value)}>
          {CONTROLLERS.map((c) => <option key={c} value={c}>{ML_CONTROLLERS.includes(c) ? `${c} (requires trained model)` : c}</option>)}
        </select>
      </label>
      <label>Seed
        <input data-testid="seed-input" type="number" min={0} step={1} value={seed} disabled={locked}
          onChange={(e) => st.getState().setSeed(Math.max(0, Math.trunc(Number(e.target.value) || 0)))} />
      </label>

      <label>Trained model
        <select data-testid="model-select" value={modelId ?? ''} disabled={locked || !ml || models.status !== 'ready' || models.items.length === 0}
          onChange={(e) => st.getState().setModel(e.target.value || null)}>
          <option value="">(none)</option>
          {models.items.filter((m) => m.model_type === controller).map((m) => <option key={m.model_id} value={m.model_id}>{m.model_id} ({m.model_type})</option>)}
        </select>
      </label>
      <p data-testid="models-status" role="status">
        {models.status === 'loading' && 'Loading models...'}
        {models.status === 'error' && `Could not list models: ${models.error?.message}`}
        {models.status === 'ready' && models.items.length === 0 && 'No trained models available. ML controllers will fail with an explicit error (no silent fallback).'}
        {models.status === 'ready' && models.items.length > 0 && `${models.items.length} model(s) available.`}
      </p>

      <fieldset disabled={locked}>
        <legend>Insulation: exterior UA per zone (W/K)</legend>
        {sc.zones.map((z) => (
          <label key={z.id}>{z.id} UA (W/K)
            <input type="number" min={0.1} step={1} data-testid={`ua-${z.id}`} value={z.ua_ext_w_k}
              onChange={(e) => st.getState().setUaEdit(z.id, e.target.value === '' ? NaN : Number(e.target.value))} />
          </label>
        ))}
      </fieldset>
      {uaInvalid && <p role="alert">UA must be a positive number (W/K).</p>}
      <p className="note">Edits apply only by creating a NEW run (geometry/config changes reset the simulation).</p>

      <button type="button" data-testid="create-run" aria-label="Create run" disabled={locked || uaInvalid} onClick={() => void st.getState().createRun()}>
        {hasRun ? 'Create new run with these settings' : 'Create run'}
      </button>
    </section>
  )
}
