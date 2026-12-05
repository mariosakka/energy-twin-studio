import type { Snapshot } from '../generated/contracts'

export const fmt = (v: number | null | undefined, digits = 1) => (v == null || !Number.isFinite(v) ? 'n/a' : v.toFixed(digits))

/** Positive hvac_thermal_w = heating, negative = cooling (signed thermal W per contract). */
export const hvacLabel = (w: number) => (w > 0 ? 'heating' : w < 0 ? 'cooling' : 'off')

export function historyToCsv(history: Snapshot[]): string {
  const head = 'tick,timestamp_utc,zone_id,temperature_c,observed_temperature_c,rh_pct,co2_ppm,occupancy,hvac_thermal_w,airflow_m3_s'
  const rows = history.flatMap((s) =>
    Object.entries(s.zones).map(([id, z]) =>
      [s.tick, s.timestamp_utc, id, z.temperature_c, z.observed_temperature_c ?? '', z.rh_pct, z.co2_ppm, z.occupant_ids.length, z.hvac_thermal_w, z.airflow_m3_s].join(','),
    ),
  )
  return [head, ...rows].join('\n') + '\n'
}

export function download(name: string, mime: string, text: string) {
  const url = URL.createObjectURL(new Blob([text], { type: mime }))
  const a = document.createElement('a')
  a.href = url
  a.download = name
  a.click()
  URL.revokeObjectURL(url)
}
