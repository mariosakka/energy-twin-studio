import { expect, it } from 'vitest'
import { ApiRequestError, MockApiClient } from '../../src/api'
import { BUNDLED_SCENARIOS } from '../../src/studio/scenarios'

const body = { scenario: BUNDLED_SCENARIOS[0], seed: 1, controller: 'fixed' }

it('is labeled a development fixture and advances ticks', async () => {
  const c = new MockApiClient()
  expect(c.isMock).toBe(true)
  const s0 = await c.createRun(body)
  expect(s0.tick).toBe(0)
  const s2 = await c.step(s0.run_id, 0, 2)
  expect(s2.tick).toBe(2)
  expect((await c.history(s0.run_id)).snapshots).toHaveLength(3)
})

it('rejects a stale expected_tick with 409', async () => {
  const c = new MockApiClient()
  const s0 = await c.createRun(body)
  await c.step(s0.run_id, 0, 1)
  await expect(c.step(s0.run_id, 0, 1)).rejects.toMatchObject({ status: 409, code: 'stale_tick' })
  await expect(c.reset(s0.run_id, 0)).rejects.toBeInstanceOf(ApiRequestError)
})

it('fails ML controllers explicitly', async () => {
  await expect(new MockApiClient().createRun({ ...body, controller: 'rf' })).rejects.toMatchObject({ status: 404, code: 'model_not_found' })
})
