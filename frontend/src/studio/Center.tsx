import { BuildingScene, overlayLegend, webglAvailable } from '../scene'
import type { OverlayKind } from '../scene'
import { useStudio, useStudioStore } from './context'
import { fmt } from './format'

const OVERLAYS: { kind: OverlayKind; label: string }[] = [
  { kind: 'temperature', label: 'Temperature' }, { kind: 'co2', label: 'CO2' }, { kind: 'pmv', label: 'PMV' },
  { kind: 'occupancy', label: 'Occupancy' }, { kind: 'hvac', label: 'HVAC' },
]

function ZoneTable() {
  const st = useStudioStore()
  const run = useStudio((s) => s.run)
  const selection = useStudio((s) => s.selection)
  if (!run) return null
  return (
    <table data-testid="zone-table">
      <caption>Zones at tick {run.snapshot.tick} (accessible alternative to the 3D view)</caption>
      <thead>
        <tr><th>Zone</th><th>T simulated (°C)</th><th>T sensor (°C)</th><th>RH (%)</th><th>CO2 (ppm)</th><th>Occupants</th><th>HVAC (W)</th><th>Airflow (m³/s)</th></tr>
      </thead>
      <tbody>
        {Object.entries(run.snapshot.zones).map(([id, z]) => (
          <tr key={id} aria-selected={selection?.kind === 'zone' && selection.id === id}>
            <th scope="row"><button type="button" aria-label={`Select zone ${id}`} data-testid={`select-zone-${id}`} onClick={() => st.getState().select({ kind: 'zone', id })}>{id}</button></th>
            <td>{fmt(z.temperature_c, 2)}</td><td>{fmt(z.observed_temperature_c, 2)}</td><td>{fmt(z.rh_pct, 1)}</td><td>{fmt(z.co2_ppm, 0)}</td>
            <td>{z.occupant_ids.length}</td><td>{fmt(z.hvac_thermal_w, 0)}</td><td>{fmt(z.airflow_m3_s, 3)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

export function Center() {
  const st = useStudioStore()
  const { run, overlay, selection, cameraMode, resetViewToken } = useStudio((s) => s)
  const webgl = webglAvailable()
  const legend = overlayLegend(overlay)
  const prev = run && run.history.length > 1 ? run.history[run.history.length - 2] : null
  return (
    <section aria-label="Building view" data-testid="center-panel">
      <div role="group" aria-label="Overlay" className="toolbar">
        {OVERLAYS.map((o) => (
          <button key={o.kind} type="button" data-testid={`overlay-${o.kind}`} aria-pressed={overlay === o.kind} onClick={() => st.getState().setOverlay(o.kind)}>{o.label}</button>
        ))}
        <button type="button" data-testid="camera-mode" aria-label={`Camera mode: ${cameraMode}. Switch`} onClick={() => st.getState().setCameraMode(cameraMode === 'orbit' ? 'top' : 'orbit')}>
          Camera: {cameraMode === 'orbit' ? '3D orbit' : 'top-down'}
        </button>
        <button type="button" data-testid="reset-view" aria-label="Reset view" onClick={() => st.getState().resetView()}>Reset view</button>
      </div>
      <div className="legend" data-testid="legend" aria-label="Overlay legend">
        <span data-testid="legend-label">{legend.label}</span> (<span data-testid="legend-unit">{legend.unit}</span>)
        {legend.stops.map((s) => <span key={s.value} className="stop"><i style={{ background: s.color }} />{s.value}</span>)}
      </div>
      {!run ? <p className="empty">Create a run to see the building.</p> : webgl ? (
        <div className="scene" data-testid="scene-region">
          <BuildingScene scenario={run.scenario} snapshot={run.snapshot} previous={prev} overlay={overlay} selection={selection}
            onSelect={(s) => st.getState().select(s)} cameraMode={cameraMode} resetViewToken={resetViewToken} />
        </div>
      ) : <ZoneTable />}
    </section>
  )
}
