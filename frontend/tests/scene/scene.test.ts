import { describe, it, expect, vi } from 'vitest'
import summer from '../../../fixtures/summer.json'
import type { Scenario, OccupantSnapshot, ZoneSnapshot } from '../../src/generated/contracts'
import { buildLayout, wallBoxes, doorwayWaypoints, interpolateOccupant, overlayLegend, overlayColor, webglAvailable } from '../../src/scene'

const sc = summer as unknown as Scenario
const layout = buildLayout(sc)
const zs = (o: Partial<ZoneSnapshot>): ZoneSnapshot => ({
  temperature_c: 22, rh_pct: 50, co2_ppm: 600, observed_temperature_c: null, observed_rh_pct: null, observed_co2_ppm: null,
  occupant_ids: [], hvac_thermal_w: 0, airflow_m3_s: 0, comfort: [], ...o,
})

describe('buildLayout', () => {
  it('has 3 floors, deduplicated interior walls with doors, no doors on exterior', () => {
    expect(layout.floors).toHaveLength(3)
    const interior = layout.walls.filter((w) => w.kind === 'interior')
    expect(interior).toHaveLength(3)
    expect(new Set(interior.map((w) => w.id)).size).toBe(3)
    for (const w of interior) expect(w.openings.filter((o) => o.kind === 'door')).toHaveLength(1)
    for (const w of layout.walls.filter((x) => x.kind === 'exterior')) expect(w.openings.some((o) => o.kind === 'door')).toBe(false)
    const door = interior[0].openings[0]
    expect(door.end - door.start).toBeCloseTo(0.9)
    expect((door.start + door.end) / 2).toBeCloseTo(interior[0].length / 2)
  })
  it('keeps windows within wall bounds, one per zone, and all numbers finite', () => {
    const wins = layout.walls.flatMap((w) => w.openings.filter((o) => o.kind === 'window').map((o) => ({ w, o })))
    expect(wins).toHaveLength(3)
    for (const { w, o } of wins) { expect(o.start).toBeGreaterThanOrEqual(0); expect(o.end).toBeLessThanOrEqual(w.length) }
    const nums = JSON.stringify(layout) + JSON.stringify(layout.walls.flatMap(wallBoxes))
    expect(nums).not.toMatch(/null|NaN|Infinity/)
    for (const b of layout.walls.flatMap(wallBoxes)) for (const v of Object.values(b)) if (typeof v === 'number') expect(Number.isFinite(v)).toBe(true)
  })
  it('exterior perimeter equals footprint perimeter', () => {
    const per = layout.walls.filter((w) => w.kind === 'exterior').reduce((s, w) => s + w.length, 0)
    expect(per).toBeCloseTo(2 * (10 + 8))
  })
})

describe('waypoints and interpolation', () => {
  it('passes through shared wall midpoint', () => {
    expect(doorwayWaypoints(layout, 'office', 'meeting')).toEqual([{ x: 6, z: 2.5 }])
    expect(doorwayWaypoints(layout, 'office', 'lounge')).toEqual([{ x: 3, z: 5 }])
    expect(doorwayWaypoints(layout, 'office', 'office')).toEqual([])
  })
  it('interpolates x/z only and never changes zone', () => {
    const a: OccupantSnapshot = { id: 'p', zone_id: 'office', x_m: 0, z_m: 0, pmv: 0, ppd: 5, valid: true }
    const b: OccupantSnapshot = { ...a, zone_id: 'lounge', x_m: 10, z_m: 4 }
    expect(interpolateOccupant(a, b, 0)).toMatchObject({ x_m: 0, z_m: 0, zone_id: 'lounge' })
    expect(interpolateOccupant(a, b, 1)).toEqual(b)
    expect(interpolateOccupant(a, b, 0.5)).toMatchObject({ x_m: 5, z_m: 2, zone_id: 'lounge' })
    expect(interpolateOccupant(null, b, 0.5)).toEqual(b)
  })
})

describe('colors and legends', () => {
  it('grey when missing, distinct for low/high', () => {
    expect(overlayColor('temperature', undefined)).toBe('#9aa0a6')
    expect(overlayColor('pmv', zs({}))).toBe('#9aa0a6')
    for (const [k, lo, hi] of [['temperature', { temperature_c: 16 }, { temperature_c: 30 }], ['co2', { co2_ppm: 400 }, { co2_ppm: 1600 }], ['hvac', { hvac_thermal_w: -3000 }, { hvac_thermal_w: 3000 }]] as const)
      expect(overlayColor(k, zs(lo))).not.toBe(overlayColor(k, zs(hi)))
    const c = (pmv: number) => ({ occupant_id: 'p', pmv, ppd: 5, valid: true })
    expect(overlayColor('pmv', zs({ comfort: [c(-2)] }))).not.toBe(overlayColor('pmv', zs({ comfort: [c(2)] })))
    expect(overlayColor('occupancy', zs({ occupant_ids: [] }))).not.toBe(overlayColor('occupancy', zs({ occupant_ids: ['a', 'b', 'c', 'd', 'e'] })))
  })
  it('legends carry units', () => {
    expect(['temperature', 'co2', 'pmv', 'occupancy', 'hvac'].map((k) => overlayLegend(k as never).unit)).toEqual(['°C', 'ppm', 'PMV', 'persons', 'W'])
  })
})

it('webglAvailable probes once (each probe leaks a GL context)', () => {
  const spy = vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(null)
  expect(webglAvailable()).toBe(false)
  webglAvailable(); webglAvailable()
  expect(spy.mock.calls.length).toBeLessThanOrEqual(2) // webgl2 + webgl on the first call only
  spy.mockRestore()
})
