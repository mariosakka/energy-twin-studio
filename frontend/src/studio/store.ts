import { createStore } from 'zustand/vanilla'
import type { Fault, Scenario, Snapshot } from '../generated/contracts'
import { ApiRequestError } from '../api/types'
import type { ApiClient, ModelMetadata, RunSummary } from '../api/types'
import type { CameraMode, OverlayKind, Selection } from '../scene'
import { BUNDLED_SCENARIOS, ML_CONTROLLERS } from './scenarios'
import type { Speed } from './scenarios'

export interface RunState { runId: string; scenario: Scenario; snapshot: Snapshot; history: Snapshot[] }
export interface SessionRun { runId: string; scenarioId: string; controller: string; seed: number }
export interface UiError { status: number; code: string; message: string }
export type SummaryEntry = { status: 'loading' } | { status: 'ready'; summary: RunSummary } | { status: 'error'; error: UiError }

export interface StudioState {
  // draft (left panel); applied only by createRun
  scenarioId: string
  controller: string
  seed: number
  modelId: string | null
  uaEdits: Record<string, number>
  models: { status: 'idle' | 'loading' | 'ready' | 'error'; items: ModelMetadata[]; error: UiError | null }
  // run
  run: RunState | null
  sessionRuns: SessionRun[]
  summaries: Record<string, SummaryEntry>
  busy: boolean
  reqSeq: number
  error: UiError | null
  // view
  overlay: OverlayKind
  selection: Selection
  cameraMode: CameraMode
  resetViewToken: number
  playing: boolean
  speed: Speed

  setScenario(id: string): void
  setController(c: string): void
  setSeed(n: number): void
  setModel(id: string | null): void
  setUaEdit(zoneId: string, v: number | null): void
  loadModels(): Promise<void>
  createRun(): Promise<boolean>
  step(steps?: number): Promise<boolean>
  reset(): Promise<boolean>
  injectFault(fault: Fault): Promise<boolean>
  /** Accepts a snapshot only if it is the newest known for the current run (and, if given, the latest request). */
  ingest(s: Snapshot, opts?: { reqId?: number; allowBackward?: boolean }): boolean
  loadSummaries(): Promise<void>
  setOverlay(o: OverlayKind): void
  select(s: Selection): void
  setCameraMode(m: CameraMode): void
  resetView(): void
  setPlaying(p: boolean): void
  setSpeed(s: Speed): void
  clearError(): void
}

const toUiError = (e: unknown): UiError =>
  e instanceof ApiRequestError ? { status: e.status, code: e.code, message: e.message } : { status: 0, code: 'unexpected', message: e instanceof Error ? e.message : String(e) }

export function draftScenario(s: Pick<StudioState, 'scenarioId' | 'uaEdits'>): Scenario {
  const base = BUNDLED_SCENARIOS.find((x) => x.id === s.scenarioId) ?? BUNDLED_SCENARIOS[0]
  return { ...base, zones: base.zones.map((z) => ({ ...z, ua_ext_w_k: s.uaEdits[z.id] ?? z.ua_ext_w_k })) }
}

export function createStudioStore(client: ApiClient) {
  return createStore<StudioState>()((set, get) => {
    // One mutation at a time; stale/out-of-order responses are discarded in ingest().
    const mutate = async (call: (run: RunState | null) => Promise<Snapshot>, apply: (snap: Snapshot, reqId: number) => boolean, needsRun = true) => {
      const s = get()
      if (s.busy || (needsRun && !s.run)) return false
      const reqId = s.reqSeq + 1
      set({ busy: true, reqSeq: reqId, error: null })
      try {
        const snap = await call(s.run)
        return apply(snap, reqId)
      } catch (e) {
        set({ error: toUiError(e), playing: false })
        return false
      } finally {
        set({ busy: false })
      }
    }

    return {
      scenarioId: BUNDLED_SCENARIOS[0].id,
      controller: 'fixed', seed: 42, modelId: null, uaEdits: {},
      models: { status: 'idle', items: [], error: null },
      run: null, sessionRuns: [], summaries: {}, busy: false, reqSeq: 0, error: null,
      overlay: 'temperature', selection: null, cameraMode: 'orbit', resetViewToken: 0, playing: false, speed: 1,

      setScenario: (id) => set({ scenarioId: id, uaEdits: {} }),
      setController: (controller) => set({ controller, modelId: null }),
      setSeed: (seed) => set({ seed }),
      setModel: (modelId) => set({ modelId }),
      setUaEdit: (zoneId, v) => set((s) => {
        const uaEdits = { ...s.uaEdits }
        if (v === null) delete uaEdits[zoneId]
        else uaEdits[zoneId] = v
        return { uaEdits }
      }),

      loadModels: async () => {
        set({ models: { status: 'loading', items: [], error: null } })
        try {
          set({ models: { status: 'ready', items: await client.listModels(), error: null } })
        } catch (e) {
          set({ models: { status: 'error', items: [], error: toUiError(e) } })
        }
      },

      createRun: async () => {
        const d = get()
        const scenario = draftScenario(d)
        const body = { scenario, seed: d.seed, controller: d.controller, ...(ML_CONTROLLERS.includes(d.controller) && d.modelId ? { model_dir_id: d.modelId } : {}) }
        return mutate(
          () => client.createRun(body),
          (snap, reqId) => {
            if (get().reqSeq !== reqId) return false
            set((s) => ({
              run: { runId: snap.run_id, scenario, snapshot: snap, history: [snap] },
              sessionRuns: [...s.sessionRuns, { runId: snap.run_id, scenarioId: scenario.id, controller: d.controller, seed: d.seed }],
              selection: null, playing: false,
            }))
            return true
          },
          false,
        )
      },

      step: async (steps = 1) => {
        const ok = await mutate(
          (run) => client.step(run!.runId, run!.snapshot.tick, steps),
          (snap, reqId) => get().ingest(snap, { reqId }),
        )
        if (ok && steps > 1) {
          // Multi-step responses carry only the last snapshot; refill the chart history.
          const run = get().run
          if (run) {
            try {
              const h = await client.history(run.runId)
              if (get().run?.runId === run.runId) set({ run: { ...get().run!, history: h.snapshots } })
            } catch (e) {
              set({ error: toUiError(e) })
            }
          }
        }
        return ok
      },

      reset: () => mutate(
        (run) => client.reset(run!.runId, run!.snapshot.tick),
        (snap, reqId) => get().ingest(snap, { reqId, allowBackward: true }),
      ),

      injectFault: (fault) => mutate(
        (run) => client.injectFault(run!.runId, run!.snapshot.tick, fault),
        (snap, reqId) => get().ingest(snap, { reqId }),
      ),

      ingest: (snap, opts = {}) => {
        const s = get()
        if (opts.reqId !== undefined && opts.reqId !== s.reqSeq) return false
        const run = s.run
        if (!run || snap.run_id !== run.runId) return false
        if (snap.tick < run.snapshot.tick && !opts.allowBackward) return false
        const last = run.history[run.history.length - 1]
        const history = snap.tick < run.snapshot.tick ? [snap] : last && last.tick === snap.tick ? [...run.history.slice(0, -1), snap] : [...run.history, snap]
        set({ run: { ...run, snapshot: snap, history } })
        return true
      },

      loadSummaries: async () => {
        const ids = get().sessionRuns.map((r) => r.runId)
        set((s) => ({ summaries: { ...s.summaries, ...Object.fromEntries(ids.map((i) => [i, { status: 'loading' } as SummaryEntry])) } }))
        await Promise.all(ids.map(async (id) => {
          let entry: SummaryEntry
          try { entry = { status: 'ready', summary: await client.summary(id) } } catch (e) { entry = { status: 'error', error: toUiError(e) } }
          set((s) => ({ summaries: { ...s.summaries, [id]: entry } }))
        }))
      },

      setOverlay: (overlay) => set({ overlay }),
      select: (selection) => set({ selection }),
      setCameraMode: (cameraMode) => set({ cameraMode }),
      resetView: () => set((s) => ({ resetViewToken: s.resetViewToken + 1 })),
      setPlaying: (playing) => set({ playing }),
      setSpeed: (speed) => set({ speed }),
      clearError: () => set({ error: null }),
    }
  })
}

export type StudioStore = ReturnType<typeof createStudioStore>
