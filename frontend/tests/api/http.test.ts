import { afterEach, expect, it, vi } from 'vitest'
import { ApiRequestError, HttpApiClient } from '../../src/api'
import type { Scenario } from '../../src/generated/contracts'

const ok = (body: unknown, status = 200) => Promise.resolve(new Response(JSON.stringify(body), { status }))
afterEach(() => vi.unstubAllGlobals())

it('builds URLs and bodies', async () => {
  const f = vi.fn(() => ok({ run_id: 'r1' }))
  vi.stubGlobal('fetch', f)
  const c = new HttpApiClient('/v1/')
  await c.createRun({ scenario: { id: 's' } as Scenario, seed: 1, controller: 'fixed' })
  await c.step('r1', 3, 5)
  await c.reset('r1', 3)
  await c.injectFault('r1', 3, { kind: 'offset', sensor_id: 'office.temperature_c', start_tick: 4, duration_ticks: 2, value: 1.5 })
  await c.getRun('r1'); await c.history('r1'); await c.summary('r1')
  const calls = f.mock.calls as unknown as [string, RequestInit][]
  expect(calls.map(([u, i]) => `${i.method} ${u}`)).toEqual([
    'POST /v1/runs', 'POST /v1/runs/r1/step', 'POST /v1/runs/r1/reset', 'POST /v1/runs/r1/faults',
    'GET /v1/runs/r1', 'GET /v1/runs/r1/history', 'GET /v1/runs/r1/summary',
  ])
  expect(JSON.parse(calls[1][1].body as string)).toEqual({ expected_tick: 3, steps: 5 })
  expect(JSON.parse(calls[3][1].body as string).fault.sensor_id).toBe('office.temperature_c')
})

it('lists models (bare array) and handles 204 delete', async () => {
  vi.stubGlobal('fetch', vi.fn().mockReturnValueOnce(ok([{ model_id: 'm1' }])).mockReturnValueOnce(Promise.resolve(new Response(null, { status: 204 }))))
  const c = new HttpApiClient('/v1')
  expect((await c.listModels())[0].model_id).toBe('m1')
  await expect(c.deleteRun('r1')).resolves.toBeUndefined()
})

it('maps error object to ApiRequestError', async () => {
  vi.stubGlobal('fetch', vi.fn(() => ok({ code: 'stale_tick', message: 'old', details: { current_tick: 7 } }, 409)))
  const err = await new HttpApiClient('/v1').step('r1', 1, 1).catch((e) => e)
  expect(err).toBeInstanceOf(ApiRequestError)
  expect(err).toMatchObject({ status: 409, code: 'stale_tick', message: 'old', details: { current_tick: 7 } })
})

it('maps network failure', async () => {
  vi.stubGlobal('fetch', vi.fn(() => Promise.reject(new Error('down'))))
  await expect(new HttpApiClient('/v1').listModels()).rejects.toMatchObject({ status: 0, code: 'network_error' })
})

// Replays responses captured from the real backend (see fixtures/real-api.json).
it('parses real-API responses and error objects', async () => {
  const real = (await import('../fixtures/real-api.json')).default as unknown as Record<string, [number, unknown]>
  const respond = (k: string) => vi.fn(() => ok(real[k][1], real[k][0]))
  const c = new HttpApiClient('/v1')
  vi.stubGlobal('fetch', respond('create'))
  expect((await c.createRun({ scenario: {} as Scenario, seed: 1, controller: 'fixed' })).tick).toBe(0)
  vi.stubGlobal('fetch', respond('models'))
  expect((await c.listModels())[0]).toMatchObject({ model_id: expect.stringMatching(/^linear-/), model_type: 'linear' })
  vi.stubGlobal('fetch', respond('summary'))
  expect(await c.summary('r')).toHaveProperty('comfort_violation_person_hours')
  vi.stubGlobal('fetch', respond('err_stale'))
  await expect(c.step('r', 0, 1)).rejects.toMatchObject({ status: 409, code: 'stale_tick', details: { current_tick: 2 } })
  vi.stubGlobal('fetch', respond('err_missing_model'))
  await expect(c.createRun({ scenario: {} as Scenario, seed: 1, controller: 'rf' })).rejects.toMatchObject({ status: 404, code: 'not_found' })
  vi.stubGlobal('fetch', respond('err_malformed'))
  await expect(c.step('r', 0, 1)).rejects.toMatchObject({ status: 422, code: 'malformed_body' })
})
