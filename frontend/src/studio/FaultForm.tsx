import { useState } from 'react'
import type { Fault, FaultKind } from '../generated/contracts'
import { useStudio, useStudioStore } from './context'

const KINDS: FaultKind[] = ['offset', 'stuck', 'dropout', 'pv_derate']
const unitOf = (sensor: string) => sensor === 'pv.power_w' ? 'fraction lost [0,1]' : sensor.endsWith('temperature_c') ? '°C' : sensor.endsWith('rh_pct') ? '% RH' : sensor.endsWith('co2_ppm') ? 'ppm' : ''

export function validateFault(f: { sensor_id: string; kind: FaultKind; start: string; duration: string; value: string }, maxTick: number): { fault?: Fault; errors: string[] } {
  const errors: string[] = []
  const start = Number(f.start), dur = Number(f.duration), val = f.kind === 'dropout' ? 0 : Number(f.value)
  if (!f.sensor_id) errors.push('Select a sensor.')
  if (f.start.trim() === '' || !Number.isInteger(start) || start < 0 || start > maxTick) errors.push(`Start tick must be an integer in 0..${maxTick}.`)
  if (f.duration.trim() === '' || !Number.isInteger(dur) || dur < 1) errors.push('Duration must be an integer >= 1 tick.')
  if (f.kind !== 'dropout' && (f.value.trim() === '' || !Number.isFinite(val))) errors.push('Magnitude must be a finite number.')
  if (f.kind === 'pv_derate' && f.sensor_id !== 'pv.power_w') errors.push('pv_derate applies only to pv.power_w.')
  if (f.sensor_id === 'pv.power_w' && f.kind !== 'pv_derate' && f.kind !== 'dropout') errors.push('pv.power_w supports only pv_derate or dropout.')
  if (f.kind === 'pv_derate' && !(val >= 0 && val <= 1)) errors.push('pv_derate magnitude must be in [0,1].')
  return errors.length ? { errors } : { errors, fault: { kind: f.kind, sensor_id: f.sensor_id, start_tick: start, duration_ticks: dur, value: val } }
}

export function FaultForm() {
  const st = useStudioStore()
  const run = useStudio((s) => s.run)
  const busy = useStudio((s) => s.busy)
  const [f, setF] = useState({ sensor_id: '', kind: 'offset' as FaultKind, start: '', duration: '', value: '' })
  const [errors, setErrors] = useState<string[]>([])
  if (!run) return <p>Create a run to inject faults.</p>
  const sensors = [...run.scenario.zones.flatMap((z) => ['temperature_c', 'rh_pct', 'co2_ppm'].map((c) => `${z.id}.${c}`)), 'pv.power_w']
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value })
  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    const r = validateFault(f, run.scenario.steps)
    setErrors(r.errors)
    if (r.fault) await st.getState().injectFault(r.fault)
  }
  return (
    <form onSubmit={(e) => void submit(e)} aria-label="Fault injection" data-testid="fault-form" noValidate>
      <label>Sensor
        <select data-testid="fault-sensor" value={f.sensor_id} onChange={set('sensor_id')}>
          <option value="">(select)</option>
          {sensors.map((s) => <option key={s} value={s}>{s}</option>)}
        </select>
      </label>
      <label>Kind
        <select data-testid="fault-kind" value={f.kind} onChange={set('kind')}>{KINDS.map((k) => <option key={k}>{k}</option>)}</select>
      </label>
      <label>Start tick (current {run.snapshot.tick})
        <input data-testid="fault-start" value={f.start} onChange={set('start')} inputMode="numeric" />
      </label>
      <label>Duration (ticks of 15 min)
        <input data-testid="fault-duration" value={f.duration} onChange={set('duration')} inputMode="numeric" />
      </label>
      <label>Magnitude ({f.kind === 'dropout' ? 'ignored' : unitOf(f.sensor_id) || 'sensor units'})
        <input data-testid="fault-value" value={f.value} onChange={set('value')} inputMode="decimal" disabled={f.kind === 'dropout'} />
      </label>
      <button type="submit" data-testid="fault-submit" aria-label="Inject fault" disabled={busy}>Inject fault</button>
      {errors.length > 0 && <ul role="alert" data-testid="fault-errors">{errors.map((m) => <li key={m}>{m}</li>)}</ul>}
    </form>
  )
}
