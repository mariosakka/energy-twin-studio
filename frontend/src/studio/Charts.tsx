import { useMemo } from 'react'
import type { Scenario, Snapshot } from '../generated/contracts'
import { useStudio } from './context'
import { useEChart } from './useEChart'

type Opt = Record<string, unknown>
const base = (yName: string, series: unknown[], extra: Opt = {}): Opt => ({
  animation: false, tooltip: { trigger: 'axis' }, legend: { top: 0, type: 'scroll' },
  grid: { left: 52, right: 12, top: 34, bottom: 24 },
  xAxis: { type: 'category', name: 'tick' }, yAxis: { type: 'value', name: yName, scale: true }, series, ...extra,
})
const ticks = (h: Snapshot[]) => h.map((s) => s.tick)
const line = (name: string, data: (number | null)[], extra: Opt = {}) => ({ name, type: 'line', showSymbol: false, data, ...extra })

export function chartOptions(history: Snapshot[], scenario: Scenario): Record<string, Opt> {
  const zoneIds = scenario.zones.map((z) => z.id)
  const x = ticks(history)
  const withX = (o: Opt): Opt => ({ ...o, xAxis: { type: 'category', name: 'tick', data: x } })
  const outdoor = history.map((s) => scenario.weather.find((w) => w.tick === s.tick)?.temperature_c ?? null)
  const meanComfort = (s: Snapshot, k: 'pmv' | 'ppd') => {
    const v = Object.values(s.zones).flatMap((z) => z.comfort.filter((c) => c.valid && c[k] != null).map((c) => c[k] as number))
    return v.length ? v.reduce((a, b) => a + b, 0) / v.length : null
  }
  const e = (k: keyof Snapshot['energy']) => history.map((s) => s.energy[k])
  return {
    indoor: withX(base('°C', [
      ...zoneIds.map((z) => line(`${z} simulated (truth)`, history.map((s) => s.zones[z]?.temperature_c ?? null))),
      ...zoneIds.map((z) => line(`${z} sensor (observed)`, history.map((s) => s.zones[z]?.observed_temperature_c ?? null), { lineStyle: { type: 'dashed' } })),
      line('outdoor (scenario weather)', outdoor, { lineStyle: { type: 'dotted' } }),
    ])),
    comfort: withX(base('PMV (-) / PPD (%)', [
      line('mean PMV (valid occupants)', history.map((s) => meanComfort(s, 'pmv'))),
      line('mean PPD % (valid occupants)', history.map((s) => meanComfort(s, 'ppd'))),
    ])),
    co2: withX(base('ppm', zoneIds.map((z, i) => line(`${z} CO2`, history.map((s) => s.zones[z]?.co2_ppm ?? null), i === 0 ? { markLine: { silent: true, data: [{ yAxis: 1000, name: '1000 ppm' }] } } : {})))),
    energy: withX(base('kWh per interval', [
      line('load', e('load_kwh')), line('PV', e('pv_kwh')), line('grid import', e('import_kwh')), line('grid export', e('export_kwh')),
    ])),
    residual: withX(base('observed − true (°C)', zoneIds.map((z) => line(`${z} residual`, history.map((s) => {
      const zs = s.zones[z]
      return zs && zs.observed_temperature_c != null ? zs.observed_temperature_c - zs.temperature_c : null
    }))))),
  }
}

function Chart({ id, title, option }: { id: string; title: string; option: Opt }) {
  const ref = useEChart(option)
  return (
    <figure className="chart" data-testid={`chart-${id}`}>
      <figcaption>{title}</figcaption>
      <div ref={ref} className="chart-canvas" role="img" aria-label={title} />
    </figure>
  )
}

export function Charts() {
  const run = useStudio((s) => s.run)
  const opts = useMemo(() => (run ? chartOptions(run.history, run.scenario) : null), [run])
  if (!opts) return <p>No run yet. Charts show history from the backend run.</p>
  return (
    <div className="charts" data-testid="charts">
      <Chart id="indoor" title="Indoor simulated vs sensor vs outdoor temperature (°C)" option={opts.indoor} />
      <Chart id="comfort" title="Modeled PMV / PPD (valid occupants only)" option={opts.comfort} />
      <Chart id="co2" title="CO2 (ppm), reference line 1000 ppm" option={opts.co2} />
      <Chart id="energy" title="Load / PV / grid import / export (kWh per 15 min interval)" option={opts.energy} />
      <Chart id="residual" title="Fault residual: sensor observed minus simulated truth (°C)" option={opts.residual} />
    </div>
  )
}
