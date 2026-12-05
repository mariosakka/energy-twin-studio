// DEVELOPMENT FIXTURE: in-memory, deterministic, NOT simulation output. All numbers are placeholders
// shaped like fixtures/snapshot.json so the UI can be exercised without the backend.
import type { Fault, Scenario, Snapshot, ZoneSnapshot } from '../generated/contracts'
import { ApiRequestError } from './types'
import type { ApiClient, CreateRunBody, ModelMetadata, RunSummary } from './types'

interface MockRun { scenario: Scenario; controller: string; snaps: Snapshot[]; faults: Fault[] }

export class MockApiClient implements ApiClient {
  readonly isMock = true
  private runs = new Map<string, MockRun>()
  private n = 0

  private get(id: string): MockRun {
    const r = this.runs.get(id)
    if (!r) throw new ApiRequestError(404, 'run_not_found', `Unknown run ${id}`)
    return r
  }

  private stale(run: MockRun, expected: number) {
    const cur = run.snaps[run.snaps.length - 1].tick
    if (expected !== cur) throw new ApiRequestError(409, 'stale_tick', `expected_tick ${expected} != current tick ${cur}`, { current_tick: cur })
  }

  private build(id: string, run: MockRun, tick: number): Snapshot {
    const sc = run.scenario
    const t0 = Date.parse(sc.start_utc)
    const zones: Record<string, ZoneSnapshot> = {}
    const occupants: Snapshot['occupants'] = []
    const predicted: Record<string, number> = {}
    for (const z of sc.zones) {
      const ids = sc.occupants.filter((o) => o.schedule.some((s) => s.zone_id === z.id && tick >= s.start_tick && tick < s.end_tick)).map((o) => o.id)
      const temp = z.initial_temperature_c + 0.02 * tick
      const fault = run.faults.find((f) => f.sensor_id === `${z.id}.temperature_c` && tick >= f.start_tick && tick < f.start_tick + f.duration_ticks)
      let observed: number | null = temp
      if (fault?.kind === 'offset') observed = temp + fault.value
      if (fault?.kind === 'stuck') observed = fault.value
      if (fault?.kind === 'dropout') observed = null
      const pmv = Number(((temp - 23) / 3).toFixed(2))
      zones[z.id] = {
        temperature_c: temp, rh_pct: z.initial_rh_pct, co2_ppm: z.initial_co2_ppm + 20 * ids.length,
        observed_temperature_c: observed, observed_rh_pct: z.initial_rh_pct, observed_co2_ppm: z.initial_co2_ppm + 20 * ids.length,
        occupant_ids: ids, hvac_thermal_w: 0, airflow_m3_s: 0,
        comfort: ids.map((oid) => ({ occupant_id: oid, pmv, ppd: 10, valid: true })),
      }
      predicted[z.id] = temp
      for (const oid of ids) occupants.push({ id: oid, zone_id: z.id, x_m: z.x_m + z.width_m / 2, z_m: z.z_m + z.depth_m / 2, pmv, ppd: 10, valid: true })
    }
    const w = sc.weather.find((r) => r.tick === tick)
    const pv = tick === 0 ? 0 : (w?.pv_irradiance_w_m2 ?? 0) * 0.0005
    const load = tick === 0 ? 0 : 0.5
    return {
      schema_version: '1.0', run_id: id, tick, timestamp_utc: new Date(t0 + tick * sc.dt_s * 1000).toISOString().replace('.000Z', 'Z'),
      zones, occupants,
      energy: { load_kwh: load, hvac_kwh: load * 0.4, equipment_kwh: load * 0.2, pv_kwh: pv, import_kwh: Math.max(load - pv, 0), export_kwh: Math.max(pv - load, 0), cost: Math.max(load - pv, 0) * sc.tariff_per_kwh, peak_interval_kw: load * 4 },
      decision: { controller: run.controller, reason: 'development fixture: no controller ran', feasible: true, candidates: 1, predicted_temperature_c: predicted, fallback: null },
      alerts: [],
    }
  }

  async createRun(body: CreateRunBody) {
    if (['linear', 'rf', 'mlp'].includes(body.controller)) {
      throw new ApiRequestError(404, 'model_not_found', `Controller "${body.controller}" requires a trained model; none is available in the development fixture.`)
    }
    const id = `mock-${++this.n}`
    const run: MockRun = { scenario: body.scenario, controller: body.controller, snaps: [], faults: [] }
    run.snaps.push(this.build(id, run, 0))
    this.runs.set(id, run)
    return run.snaps[0]
  }
  async getRun(id: string) { const r = this.get(id); return r.snaps[r.snaps.length - 1] }
  async step(id: string, expected: number, steps: number) {
    const r = this.get(id)
    if (!Number.isInteger(steps) || steps < 1 || steps > 96) throw new ApiRequestError(422, 'validation_error', 'steps must be an integer in 1..96')
    this.stale(r, expected)
    if (expected + steps > r.scenario.steps) throw new ApiRequestError(422, 'run_finished', 'Scenario horizon reached')
    for (let i = 0; i < steps; i++) r.snaps.push(this.build(id, r, r.snaps.length))
    return r.snaps[r.snaps.length - 1]
  }
  async reset(id: string, expected: number) {
    const r = this.get(id)
    this.stale(r, expected)
    r.snaps = [this.build(id, r, 0)]
    return r.snaps[0]
  }
  async history(id: string) { return { snapshots: [...this.get(id).snaps] } }
  async summary(id: string): Promise<RunSummary> {
    const s = this.get(id).snaps
    const sum = (f: (x: Snapshot) => number) => s.reduce((a, x) => a + f(x), 0)
    const occ = sum((x) => x.occupants.length) * 0.25
    return {
      total_load_kwh: sum((x) => x.energy.load_kwh), hvac_kwh: sum((x) => x.energy.hvac_kwh), pv_kwh: sum((x) => x.energy.pv_kwh),
      import_kwh: sum((x) => x.energy.import_kwh), export_kwh: sum((x) => x.energy.export_kwh), cost: sum((x) => x.energy.cost),
      peak_kw: Math.max(...s.map((x) => x.energy.peak_interval_kw)),
      // Comfort metrics are not fabricated: the fixture does not evaluate comfort.
      comfort_violation_person_hours: 0, occupied_person_hours: occ, comfort_fraction: null,
      co2_violation_person_hours: 0, invalid_comfort_person_hours: 0, worst_profile_violation_hours: 0,
    }
  }
  async listModels(): Promise<ModelMetadata[]> { return [] }
  async injectFault(id: string, expected: number, fault: Fault) {
    const r = this.get(id)
    this.stale(r, expected)
    r.faults.push(fault)
    r.snaps[r.snaps.length - 1] = this.build(id, r, expected)
    return r.snaps[r.snaps.length - 1]
  }
  async deleteRun(id: string) { this.get(id); this.runs.delete(id) }
}
