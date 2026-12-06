import { cleanup, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'

vi.mock('../../src/scene', async () => (await import('./helpers')).sceneMock())
vi.mock('echarts/core', () => ({ use: vi.fn(), init: () => ({ setOption: vi.fn(), resize: vi.fn(), dispose: vi.fn() }) }))

import { Studio } from '../../src/studio'
import { validateFault } from '../../src/studio/FaultForm'
import { SPEEDS } from '../../src/studio/scenarios'
import { spyClient, webgl } from './helpers'

beforeEach(() => { webgl.value = true })
afterEach(cleanup) // vitest globals are off, so RTL auto-cleanup is not registered

async function created() {
  const client = spyClient()
  const user = userEvent.setup()
  render(<Studio client={client} />)
  await user.click(screen.getByTestId('create-run'))
  await screen.findByTestId('mock-scene').catch(() => screen.findByTestId('zone-table'))
  return { client, user }
}

it('create run shows tick 0 and UTC time', async () => {
  const { client } = await created()
  expect(client.spies.createRun).toHaveBeenCalledOnce()
  expect(screen.getByTestId('tick')).toHaveTextContent('Tick 0')
  expect(screen.getByTestId('time-utc')).toHaveTextContent('UTC')
})

it('step button calls client.step with expected_tick', async () => {
  const { client, user } = await created()
  await user.click(screen.getByTestId('step'))
  await screen.findByText(/Tick 1 /)
  expect(client.spies.step).toHaveBeenCalledWith(expect.any(String), 0, 1)
  await user.click(screen.getByTestId('step'))
  await screen.findByText(/Tick 2 /)
  expect(client.spies.step).toHaveBeenLastCalledWith(expect.any(String), 1, 1)
})

it('selecting a zone shows inspector with units and truth/sensor/predicted labels', async () => {
  const { user } = await created()
  await user.click(screen.getByText('pick-office'))
  const insp = screen.getByTestId('inspector-zone')
  expect(within(insp).getAllByText(/simulated \(truth\)/).length).toBeGreaterThan(0)
  expect(within(insp).getAllByText(/sensor \(observed\)/).length).toBeGreaterThan(0)
  expect(within(insp).getByText(/predicted/)).toBeInTheDocument()
  expect(within(insp).getByText(/m³$/)).toBeInTheDocument()
  expect(within(insp).getByText(/W\/K/)).toBeInTheDocument()
  expect(screen.getByTestId('hvac')).toHaveTextContent('W (off)')
})

it('occupant inspector states modeled sensation', async () => {
  const client = spyClient()
  const create = client.createRun.bind(client)
  client.createRun = async (b) => { const s = await create(b); return client.step(s.run_id, 0, 32) } // occupants are scheduled from tick 32
  const user = userEvent.setup()
  render(<Studio client={client} />)
  await user.click(screen.getByTestId('create-run'))
  await user.click(await screen.findByText('pick-occ'))
  expect(screen.getByTestId('inspector-occupant')).toHaveTextContent(/clo/)
  expect(screen.getByText(/not a measured vote/)).toBeInTheDocument()
})

it('displays the missing-model error', async () => {
  const user = userEvent.setup()
  render(<Studio client={spyClient()} />)
  await user.selectOptions(screen.getByTestId('controller-select'), 'rf')
  await user.click(screen.getByTestId('create-run'))
  expect(await screen.findByTestId('error')).toHaveTextContent(/model_not_found.*requires a trained model/)
  expect(screen.getByTestId('models-status')).toHaveTextContent(/No trained models/)
})

it('falls back to an accessible table without WebGL', async () => {
  webgl.value = false
  await created()
  expect(screen.queryByTestId('mock-scene')).toBeNull()
  const t = screen.getByTestId('zone-table')
  expect(within(t).getByText(/CO2 \(ppm\)/)).toBeInTheDocument()
  expect(within(t).getByText(/HVAC \(W\)/)).toBeInTheDocument()
  await userEvent.click(screen.getByTestId('select-zone-office'))
  expect(screen.getByTestId('inspector-zone')).toBeInTheDocument()
})

it('overlay toggle changes legend unit', async () => {
  const user = userEvent.setup()
  render(<Studio client={spyClient()} />)
  expect(screen.getByTestId('legend-unit')).toHaveTextContent('°C')
  await user.click(screen.getByTestId('overlay-co2'))
  expect(screen.getByTestId('legend-unit')).toHaveTextContent('ppm')
  expect(screen.getByTestId('overlay-co2')).toHaveAttribute('aria-pressed', 'true')
})

it('speed selector offers 1x/10x/60x', () => {
  render(<Studio client={spyClient()} />)
  const opts = within(screen.getByTestId('speed-select')).getAllByRole('option').map((o) => o.textContent)
  expect(opts).toEqual(['1x', '10x', '60x'])
  expect([...SPEEDS]).toEqual([1, 10, 60])
})

it('fault form validates and submits', async () => {
  const { client, user } = await created()
  await user.click(screen.getByTestId('tab-faults'))
  await user.click(screen.getByTestId('fault-submit'))
  expect(screen.getByTestId('fault-errors')).toHaveTextContent(/Select a sensor/)
  expect(client.spies.injectFault).not.toHaveBeenCalled()
  await user.selectOptions(screen.getByTestId('fault-sensor'), 'office.temperature_c')
  await user.type(screen.getByTestId('fault-start'), '2')
  await user.type(screen.getByTestId('fault-duration'), '4')
  await user.type(screen.getByTestId('fault-value'), '1.5')
  await user.click(screen.getByTestId('fault-submit'))
  await vi.waitFor(() => expect(client.spies.injectFault).toHaveBeenCalledOnce())
  expect(client.spies.injectFault).toHaveBeenCalledWith(expect.any(String), 0, { kind: 'offset', sensor_id: 'office.temperature_c', start_tick: 2, duration_ticks: 4, value: 1.5 })
})

it('validateFault rejects invalid input', () => {
  const ok = { sensor_id: 'pv.power_w', kind: 'pv_derate' as const, start: '0', duration: '2', value: '0.5' }
  expect(validateFault(ok, 96).fault).toBeDefined()
  expect(validateFault({ ...ok, value: '1.5' }, 96).errors.join()).toMatch(/\[0,1\]/)
  expect(validateFault({ ...ok, sensor_id: 'office.co2_ppm' }, 96).errors.join()).toMatch(/only to pv.power_w/)
  expect(validateFault({ ...ok, start: '1.5', duration: '0' }, 96).errors).toHaveLength(2)
  expect(validateFault({ ...ok, start: '200' }, 96).errors).toHaveLength(1)
})

it('compare view lists session runs with summary metrics and fixture label', async () => {
  const { user } = await created()
  await user.click(screen.getByTestId('tab-compare'))
  expect(screen.getByText(/DEVELOPMENT FIXTURE/)).toBeInTheDocument()
  await user.click(screen.getByTestId('load-summaries'))
  const row = await screen.findByTestId('compare-row-mock-1')
  await vi.waitFor(() => expect(row).toHaveTextContent(/0\.00/))
})

it('playback near the end requests only the remaining steps and stops cleanly', async () => {
  const client = spyClient()
  const create = client.createRun.bind(client)
  client.createRun = async (b) => { const s = await create(b); return client.step(s.run_id, 0, 90) }
  const user = userEvent.setup()
  render(<Studio client={client} />)
  await user.click(screen.getByTestId('create-run'))
  await screen.findByText(/Tick 90 /)
  await user.selectOptions(screen.getByTestId('speed-select'), '10')
  await user.click(screen.getByTestId('play'))
  await screen.findByText(/Tick 96 /, undefined, { timeout: 4000 })
  expect(client.spies.step).toHaveBeenLastCalledWith(expect.any(String), 90, 6)
  expect(screen.queryByRole('alert')).toBeNull()
  expect(screen.getByTestId('play')).toBeDisabled()
})
