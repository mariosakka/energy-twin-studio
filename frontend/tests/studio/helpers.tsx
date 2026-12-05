import { vi } from 'vitest'
import type { ApiClient } from '../../src/api'
import { MockApiClient } from '../../src/api'

export const webgl = { value: true }

/** Factory for vi.mock('../../src/scene'). */
export function sceneMock() {
  return {
    webglAvailable: () => webgl.value,
    overlayLegend: (k: string) => ({ label: `${k} legend`, unit: k === 'co2' ? 'ppm' : k === 'temperature' ? '°C' : '-', stops: [{ value: 0, color: '#000' }] }),
    overlayColor: () => '#000',
    BuildingScene: (p: { onSelect: (s: unknown) => void }) => (
      <div data-testid="mock-scene">
        <button onClick={() => p.onSelect({ kind: 'zone', id: 'office' })}>pick-office</button>
        <button onClick={() => p.onSelect({ kind: 'occupant', id: 'p1' })}>pick-occ</button>
      </div>
    ),
  }
}

export function spyClient(): ApiClient & { spies: Record<string, ReturnType<typeof vi.fn>> } {
  const real = new MockApiClient()
  const spies: Record<string, ReturnType<typeof vi.fn>> = {}
  const c = { isMock: true } as Record<string, unknown>
  for (const k of ['createRun', 'getRun', 'step', 'reset', 'history', 'summary', 'listModels', 'injectFault', 'deleteRun'] as const) {
    spies[k] = vi.fn((...a: unknown[]) => (real[k] as (...x: unknown[]) => unknown)(...a))
    c[k] = spies[k]
  }
  return Object.assign(c, { spies }) as never
}
