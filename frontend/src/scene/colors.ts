import type { ZoneSnapshot } from '../generated/contracts'

export type OverlayKind = 'temperature' | 'co2' | 'pmv' | 'occupancy' | 'hvac'
export const GREY = '#9aa0a6'

type Stop = { value: number; color: string }
// cividis-like (colorblind-safe) sequential; blue-white-orange diverging; HVAC diverging cooling blue / heating orange.
const CIV = ['#00204d', '#31446b', '#666970', '#958f78', '#cbba69', '#ffea46']
const seq = (lo: number, hi: number): Stop[] => CIV.map((color, i) => ({ value: lo + ((hi - lo) * i) / (CIV.length - 1), color }))
const div = (m: number): Stop[] => [
  { value: -m, color: '#2166ac' }, { value: -m / 2, color: '#92c5de' }, { value: 0, color: '#f7f7f7' },
  { value: m / 2, color: '#fdb863' }, { value: m, color: '#d95f02' },
]

const LEGENDS: Record<OverlayKind, { label: string; unit: string; stops: Stop[] }> = {
  temperature: { label: 'Zone air temperature (simulated)', unit: '°C', stops: seq(16, 30) },
  co2: { label: 'Zone CO2 (simulated)', unit: 'ppm', stops: seq(400, 1600) },
  pmv: { label: 'PMV, worst occupant in zone', unit: 'PMV', stops: div(3) },
  occupancy: { label: 'Occupants in zone', unit: 'persons', stops: seq(0, 5) },
  hvac: { label: 'HVAC thermal power (+heating / -cooling)', unit: 'W', stops: div(3000) },
}

export const overlayLegend = (kind: OverlayKind) => LEGENDS[kind]

const hex = (c: string) => [1, 3, 5].map((i) => parseInt(c.slice(i, i + 2), 16))
export function colorAt(stops: Stop[], v: number | null | undefined): string {
  if (v == null || !Number.isFinite(v)) return GREY
  if (v <= stops[0].value) return stops[0].color
  for (let i = 1; i < stops.length; i++) {
    if (v <= stops[i].value) {
      const t = (v - stops[i - 1].value) / (stops[i].value - stops[i - 1].value)
      const a = hex(stops[i - 1].color), b = hex(stops[i].color)
      return '#' + a.map((x, k) => Math.round(x + (b[k] - x) * t).toString(16).padStart(2, '0')).join('')
    }
  }
  return stops[stops.length - 1].color
}

export const pmvColor = (v: number | null | undefined) => colorAt(LEGENDS.pmv.stops, v)

/** Displayed per-zone value for an overlay (backend values only; PMV = valid entry with largest |PMV|). */
export function zoneValue(kind: OverlayKind, z: ZoneSnapshot | undefined): number | null {
  if (!z) return null
  switch (kind) {
    case 'temperature': return z.temperature_c
    case 'co2': return z.co2_ppm
    case 'occupancy': return z.occupant_ids.length
    case 'hvac': return z.hvac_thermal_w
    case 'pmv': {
      const v = z.comfort.filter((c) => c.valid && c.pmv != null).map((c) => c.pmv as number)
      return v.length ? v.reduce((m, x) => (Math.abs(x) > Math.abs(m) ? x : m)) : null
    }
  }
}

export const overlayColor = (kind: OverlayKind, zone: ZoneSnapshot | undefined) => colorAt(LEGENDS[kind].stops, zoneValue(kind, zone))
