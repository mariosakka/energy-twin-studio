import type { Fault, Snapshot } from '../generated/contracts'
import { ApiRequestError } from './types'
import type { ApiClient, CreateRunBody, ModelMetadata, RunSummary } from './types'

export class HttpApiClient implements ApiClient {
  readonly isMock = false
  private readonly base: string
  constructor(baseUrl: string = import.meta.env.VITE_API_BASE ?? '/v1') {
    this.base = baseUrl.replace(/\/+$/, '')
  }

  private async req<T>(method: string, path: string, body?: unknown): Promise<T> {
    let res: Response
    try {
      res = await fetch(`${this.base}${path}`, {
        method,
        headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
        body: body === undefined ? undefined : JSON.stringify(body),
      })
    } catch (e) {
      throw new ApiRequestError(0, 'network_error', `Cannot reach API: ${e instanceof Error ? e.message : String(e)}`)
    }
    if (res.status === 204) return undefined as T
    let data: unknown = null
    try {
      data = await res.json()
    } catch {
      /* non-JSON body */
    }
    if (!res.ok) {
      const d = data as Record<string, unknown> | null
      const err = (d && typeof d.code === 'string' ? d : (d?.error ?? d?.detail)) as
        | { code?: string; message?: string; details?: unknown }
        | undefined
      throw new ApiRequestError(res.status, err?.code ?? 'http_error', err?.message ?? `HTTP ${res.status}`, err?.details ?? null)
    }
    return data as T
  }

  createRun(body: CreateRunBody) { return this.req<Snapshot>('POST', '/runs', body) }
  getRun(id: string) { return this.req<Snapshot>('GET', `/runs/${encodeURIComponent(id)}`) }
  step(id: string, expectedTick: number, steps: number) {
    return this.req<Snapshot>('POST', `/runs/${encodeURIComponent(id)}/step`, { expected_tick: expectedTick, steps })
  }
  reset(id: string, expectedTick: number) {
    return this.req<Snapshot>('POST', `/runs/${encodeURIComponent(id)}/reset`, { expected_tick: expectedTick })
  }
  history(id: string) { return this.req<{ snapshots: Snapshot[] }>('GET', `/runs/${encodeURIComponent(id)}/history`) }
  summary(id: string) { return this.req<RunSummary>('GET', `/runs/${encodeURIComponent(id)}/summary`) }
  async listModels(): Promise<ModelMetadata[]> {
    const r = await this.req<ModelMetadata[] | { models: ModelMetadata[] }>('GET', '/models')
    return Array.isArray(r) ? r : r.models
  }
  injectFault(id: string, expectedTick: number, fault: Fault) {
    return this.req<Snapshot>('POST', `/runs/${encodeURIComponent(id)}/faults`, { expected_tick: expectedTick, fault })
  }
  deleteRun(id: string) { return this.req<void>('DELETE', `/runs/${encodeURIComponent(id)}`) }
}
