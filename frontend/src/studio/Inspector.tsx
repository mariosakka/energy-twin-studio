import { useStudio } from './context'
import { fmt, hvacLabel } from './format'

function ZoneInspector({ id }: { id: string }) {
  const run = useStudio((s) => s.run)!
  const cfg = run.scenario.zones.find((z) => z.id === id)
  const z = run.snapshot.zones[id]
  if (!cfg || !z) return <p>Zone {id} not found in this run.</p>
  const predicted = run.snapshot.decision.predicted_temperature_c[id]
  return (
    <div data-testid="inspector-zone">
      <h3>Zone {id}</h3>
      <dl>
        <dt>Volume</dt><dd>{fmt(cfg.width_m * cfg.depth_m * cfg.height_m, 1)} m³</dd>
        <dt>UA (exterior)</dt><dd>{fmt(cfg.ua_ext_w_k, 1)} W/K</dd>
        <dt>Thermal capacitance C</dt><dd>{cfg.capacitance_j_k.toExponential(2)} J/K</dd>
        <dt>Occupants</dt><dd>{z.occupant_ids.length}{z.occupant_ids.length ? ` (${z.occupant_ids.join(', ')})` : ''}</dd>
        <dt>Temperature, simulated (truth)</dt><dd data-testid="t-truth">{fmt(z.temperature_c, 2)} °C</dd>
        <dt>Temperature, sensor (observed)</dt><dd data-testid="t-observed">{fmt(z.observed_temperature_c, 2)} °C{z.observed_temperature_c == null ? ' (dropout)' : ''}</dd>
        <dt>Temperature, predicted (controller decision)</dt><dd data-testid="t-predicted">{predicted === undefined ? 'n/a (no prediction for this controller)' : `${fmt(predicted, 2)} °C`}</dd>
        <dt>RH, simulated (truth) / sensor (observed)</dt><dd>{fmt(z.rh_pct, 1)} % / {fmt(z.observed_rh_pct, 1)} %</dd>
        <dt>CO2, simulated (truth) / sensor (observed)</dt><dd>{fmt(z.co2_ppm, 0)} ppm / {fmt(z.observed_co2_ppm, 0)} ppm</dd>
        <dt>HVAC thermal</dt><dd data-testid="hvac">{fmt(z.hvac_thermal_w, 0)} W ({hvacLabel(z.hvac_thermal_w)})</dd>
        <dt>Airflow</dt><dd>{fmt(z.airflow_m3_s, 3)} m³/s</dd>
      </dl>
      <h4>Modeled comfort per occupant</h4>
      {z.comfort.length === 0 ? <p>No occupants.</p> : (
        <ul>{z.comfort.map((c) => (
          <li key={c.occupant_id}>{c.occupant_id}: {c.valid ? `PMV ${fmt(c.pmv, 2)}, PPD ${fmt(c.ppd, 1)} %` : 'PMV/PPD n/a (out of domain)'}</li>
        ))}</ul>
      )}
    </div>
  )
}

function OccupantInspector({ id }: { id: string }) {
  const run = useStudio((s) => s.run)!
  const cfg = run.scenario.occupants.find((o) => o.id === id)
  const o = run.snapshot.occupants.find((x) => x.id === id)
  if (!cfg || !o) return <p>Occupant {id} not found.</p>
  return (
    <div data-testid="inspector-occupant">
      <h3>Occupant {id}</h3>
      <dl>
        <dt>Clothing</dt><dd>{cfg.clo} clo</dd>
        <dt>Metabolic rate</dt><dd>{cfg.met} met</dd>
        <dt>Zone</dt><dd>{o.zone_id ?? 'absent'}</dd>
        <dt>Modeled PMV / PPD</dt><dd>{o.valid ? `${fmt(o.pmv, 2)} / ${fmt(o.ppd, 1)} %` : 'n/a (out of domain)'}</dd>
      </dl>
      <p className="note">Modeled sensation, not a measured vote.</p>
    </div>
  )
}

export function Inspector() {
  const run = useStudio((s) => s.run)
  const sel = useStudio((s) => s.selection)
  return (
    <section aria-label="Inspector" data-testid="inspector">
      <h2>Inspector</h2>
      {!run ? <p>No run.</p> : !sel ? <p>Select a zone or occupant.</p> : sel.kind === 'zone' ? <ZoneInspector id={sel.id} /> : <OccupantInspector id={sel.id} />}
      {run && (
        <>
          <h3>Controller decision</h3>
          <dl data-testid="decision">
            <dt>Controller</dt><dd>{run.snapshot.decision.controller}</dd>
            <dt>Reason</dt><dd>{run.snapshot.decision.reason}</dd>
            <dt>Feasible</dt><dd>{run.snapshot.decision.feasible ? 'yes' : 'no'}</dd>
            <dt>Candidates</dt><dd>{run.snapshot.decision.candidates}</dd>
            <dt>Fallback</dt><dd>{run.snapshot.decision.fallback ?? 'none'}</dd>
          </dl>
          <h3>Alerts</h3>
          <ul data-testid="alerts">
            {run.snapshot.alerts.length === 0 && <li>No alerts.</li>}
            {run.snapshot.alerts.map((a, i) => <li key={i}>{a.sensor_id} @ tick {a.tick}: {a.reason} (score {fmt(a.score, 2)})</li>)}
          </ul>
        </>
      )}
    </section>
  )
}
