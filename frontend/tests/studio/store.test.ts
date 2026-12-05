import { expect, it, vi } from 'vitest'
import { MockApiClient } from '../../src/api'
import type { ApiClient } from '../../src/api'
import { createStudioStore } from '../../src/studio/store'

async function setup(client: ApiClient = new MockApiClient()) {
  const store = createStudioStore(client)
  await store.getState().createRun()
  return { store, client }
}

it('create run stores the canonical snapshot', async () => {
  const { store } = await setup()
  expect(store.getState().run?.snapshot.tick).toBe(0)
  expect(store.getState().sessionRuns).toHaveLength(1)
})

it('discards a snapshot with an older tick', async () => {
  const { store } = await setup()
  await store.getState().step(2)
  const run = store.getState().run!
  const old = { ...run.history[0] }
  expect(store.getState().ingest(old)).toBe(false)
  expect(store.getState().run!.snapshot.tick).toBe(2)
})

it('discards a response from an older request id and foreign runs', async () => {
  const { store } = await setup()
  const snap = store.getState().run!.snapshot
  const newer = { ...snap, tick: 5 }
  expect(store.getState().ingest(newer, { reqId: store.getState().reqSeq - 1 })).toBe(false)
  expect(store.getState().ingest({ ...newer, run_id: 'other' })).toBe(false)
  expect(store.getState().ingest(newer, { reqId: store.getState().reqSeq })).toBe(true)
})

it('busy blocks overlapping step', async () => {
  const client = new MockApiClient()
  const step = vi.spyOn(client, 'step')
  const { store } = await setup(client)
  const a = store.getState().step()
  const b = store.getState().step()
  expect(await b).toBe(false)
  expect(await a).toBe(true)
  expect(step).toHaveBeenCalledTimes(1)
  expect(step).toHaveBeenCalledWith(store.getState().run!.runId, 0, 1)
  expect(store.getState().busy).toBe(false)
})

it('surfaces missing-model error and does not create a run', async () => {
  const store = createStudioStore(new MockApiClient())
  store.getState().setController('rf')
  expect(await store.getState().createRun()).toBe(false)
  expect(store.getState().run).toBeNull()
  expect(store.getState().error).toMatchObject({ code: 'model_not_found', status: 404 })
})

it('reset returns to tick 0 and history restarts', async () => {
  const { store } = await setup()
  await store.getState().step(3)
  expect(store.getState().run!.history).toHaveLength(4)
  await store.getState().reset()
  expect(store.getState().run!.snapshot.tick).toBe(0)
  expect(store.getState().run!.history).toHaveLength(1)
})

it('sends the chosen model id as model_dir_id and clears it on controller change', async () => {
  const client = new MockApiClient()
  const create = vi.spyOn(client, 'createRun')
  const store = createStudioStore(client)
  store.getState().setController('rf')
  store.getState().setModel('rf-abc-s0')
  await store.getState().createRun()
  expect(create.mock.calls[0][0]).toMatchObject({ controller: 'rf', model_dir_id: 'rf-abc-s0' })
  store.getState().setController('linear')
  expect(store.getState().modelId).toBeNull()
})
