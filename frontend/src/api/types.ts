import type { Fault, Scenario, Snapshot } from '../generated/contracts'

export interface CreateRunBody {
  scenario: Scenario
  seed: number
  controller: string
  model_dir_id?: string
}

/** summary.json metrics (contracts/README.md). */
export interface RunSummary {
  total_load_kwh: number
  hvac_kwh: number
  pv_kwh: number
  import_kwh: number
  export_kwh: number
  cost: number
  peak_kw: number
  comfort_violation_person_hours: number
  occupied_person_hours: number
  comfort_fraction: number | null
  co2_violation_person_hours: number
  invalid_comfort_person_hours: number
  worst_profile_violation_hours: number
}

/** Mirrors backend ModelMetadata (contracts/domain.py). */
export interface ModelMetadata {
  model_id: string
  model_type: string
  target: string
  feature_schema_version: string
  feature_names: string[]
  dt_s: number
  training_seed: number
  git_sha: string | null
  data_hash: string
  split_hash: string
  library_versions: Record<string, string>
  input_ranges: Record<string, [number, number]>
  created_utc: string
  metrics: Record<string, unknown>
}

export class ApiRequestError extends Error {
  readonly status: number
  readonly code: string
  readonly details: unknown
  constructor(status: number, code: string, message: string, details: unknown = null) {
    super(message)
    this.name = 'ApiRequestError'
    this.status = status
    this.code = code
    this.details = details
  }
}

export interface ApiClient {
  /** True for the in-memory development fixture; the UI labels it. */
  readonly isMock: boolean
  createRun(body: CreateRunBody): Promise<Snapshot>
  getRun(runId: string): Promise<Snapshot>
  step(runId: string, expectedTick: number, steps: number): Promise<Snapshot>
  reset(runId: string, expectedTick: number): Promise<Snapshot>
  history(runId: string): Promise<{ snapshots: Snapshot[] }>
  summary(runId: string): Promise<RunSummary>
  listModels(): Promise<ModelMetadata[]>
  injectFault(runId: string, expectedTick: number, fault: Fault): Promise<Snapshot>
  deleteRun(runId: string): Promise<void>
}
