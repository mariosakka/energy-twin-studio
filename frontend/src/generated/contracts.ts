// Mirror of contracts v1 — parity enforced by frontend/tests/contracts.test.ts; change only via ADR

export type Season = 'summer' | 'winter'

export interface Zone {
  id: string
  x_m: number
  z_m: number
  width_m: number
  depth_m: number
  height_m: number
  ua_ext_w_k: number
  capacitance_j_k: number
  window_area_m2: number
  shgc: number
  initial_temperature_c: number
  initial_rh_pct: number
  initial_co2_ppm: number
  equipment_w: number
  heating_capacity_w: number
  cooling_capacity_w: number
  max_airflow_m3_s: number
  radiant_offset_c: number
}

export interface Edge {
  a: string
  b: string
  ua_w_k: number
}

export interface ScheduleInterval {
  start_tick: number
  end_tick: number
  zone_id: string
}

export interface Occupant {
  id: string
  clo: number
  met: number
  schedule: ScheduleInterval[]
}

export interface WeatherRow {
  tick: number
  temperature_c: number
  rh_pct: number
  facade_irradiance_w_m2: number
  pv_irradiance_w_m2: number
  wind_m_s: number
}

export interface PvConfig {
  panel_count: number
  inverter_efficiency: number
}

export type FaultKind = 'offset' | 'stuck' | 'dropout' | 'pv_derate'

export interface Fault {
  kind: FaultKind
  sensor_id: string
  start_tick: number
  duration_ticks: number
  value: number
}

export interface Scenario {
  schema_version: '1.0'
  id: string
  season: Season
  start_utc: string
  dt_s: 900
  steps: number
  zones: Zone[]
  edges: Edge[]
  occupants: Occupant[]
  weather: WeatherRow[]
  pv: PvConfig
  tariff_per_kwh: number
  currency: 'RON'
  faults: Fault[]
}

export interface ComfortEntry {
  occupant_id: string
  pmv: number | null
  ppd: number | null
  valid: boolean
}

export interface ZoneSnapshot {
  temperature_c: number
  rh_pct: number
  co2_ppm: number
  observed_temperature_c: number | null
  observed_rh_pct: number | null
  observed_co2_ppm: number | null
  occupant_ids: string[]
  hvac_thermal_w: number
  airflow_m3_s: number
  comfort: ComfortEntry[]
}

export interface OccupantSnapshot {
  id: string
  zone_id: string | null
  x_m: number
  z_m: number
  pmv: number | null
  ppd: number | null
  valid: boolean
}

export interface EnergyInterval {
  load_kwh: number
  hvac_kwh: number
  equipment_kwh: number
  pv_kwh: number
  import_kwh: number
  export_kwh: number
  cost: number
  peak_interval_kw: number
}

export interface Decision {
  controller: string
  reason: string
  feasible: boolean
  candidates: number
  predicted_temperature_c: Record<string, number>
  fallback: string | null
}

export interface Alert {
  sensor_id: string
  tick: number
  score: number
  reason: string
}

export interface Snapshot {
  schema_version: '1.0'
  run_id: string
  tick: number
  timestamp_utc: string
  zones: Record<string, ZoneSnapshot>
  occupants: OccupantSnapshot[]
  energy: EnergyInterval
  decision: Decision
  alerts: Alert[]
}

export interface ApiError {
  code: string
  message: string
  details: unknown
}

export interface CliResult {
  ok: boolean
  command: string
  artifacts: string[]
  summary: Record<string, unknown>
  errors: ApiError[]
}
