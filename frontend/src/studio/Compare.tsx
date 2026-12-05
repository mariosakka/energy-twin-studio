import type { RunSummary } from '../api/types'
import { useStudio, useStudioStore } from './context'
import { fmt } from './format'

const COLS: { key: keyof RunSummary; label: string; unit: string; digits: number }[] = [
  { key: 'total_load_kwh', label: 'Total load', unit: 'kWh', digits: 2 }, { key: 'hvac_kwh', label: 'HVAC', unit: 'kWh', digits: 2 },
  { key: 'pv_kwh', label: 'PV', unit: 'kWh', digits: 2 }, { key: 'import_kwh', label: 'Import', unit: 'kWh', digits: 2 },
  { key: 'export_kwh', label: 'Export', unit: 'kWh', digits: 2 }, { key: 'cost', label: 'Cost', unit: 'RON', digits: 2 },
  { key: 'peak_kw', label: 'Peak', unit: 'kW', digits: 2 },
  { key: 'comfort_violation_person_hours', label: 'Comfort violation', unit: 'person-h', digits: 2 },
  { key: 'occupied_person_hours', label: 'Occupied', unit: 'person-h', digits: 2 },
  { key: 'comfort_fraction', label: 'Comfort fraction', unit: '-', digits: 3 },
  { key: 'co2_violation_person_hours', label: 'CO2 violation', unit: 'person-h', digits: 2 },
  { key: 'invalid_comfort_person_hours', label: 'Invalid comfort', unit: 'person-h', digits: 2 },
]

export function Compare({ isMock }: { isMock: boolean }) {
  const st = useStudioStore()
  const runs = useStudio((s) => s.sessionRuns)
  const sums = useStudio((s) => s.summaries)
  if (runs.length === 0) return <p>No runs created in this session yet.</p>
  return (
    <div data-testid="compare">
      <p>Summary metrics from the backend summary endpoint for runs created in this session (to the current tick of each run).
        {isMock && ' DEVELOPMENT FIXTURE data: not simulation results.'}</p>
      <button type="button" data-testid="load-summaries" aria-label="Load summaries" onClick={() => void st.getState().loadSummaries()}>Load summaries</button>
      <div className="table-wrap">
        <table>
          <caption>Run comparison (energy and comfort)</caption>
          <thead><tr><th>Run</th><th>Scenario</th><th>Controller</th><th>Seed</th>{COLS.map((c) => <th key={c.key}>{c.label} ({c.unit})</th>)}</tr></thead>
          <tbody>
            {runs.map((r) => {
              const e = sums[r.runId]
              return (
                <tr key={r.runId} data-testid={`compare-row-${r.runId}`}>
                  <th scope="row">{r.runId}</th><td>{r.scenarioId}</td><td>{r.controller}</td><td>{r.seed}</td>
                  {!e ? <td colSpan={COLS.length}>not loaded</td> : e.status === 'loading' ? <td colSpan={COLS.length}>loading...</td>
                    : e.status === 'error' ? <td colSpan={COLS.length} role="alert">{e.error.code}: {e.error.message}</td>
                    : COLS.map((c) => <td key={c.key}>{fmt(e.summary[c.key], c.digits)}</td>)}
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </div>
  )
}
