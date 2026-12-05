import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'

vi.mock('../src/scene', async () => (await import('./studio/helpers')).sceneMock())
vi.mock('echarts/core', () => ({ use: vi.fn(), init: () => ({ setOption: vi.fn(), resize: vi.fn(), dispose: vi.fn() }) }))

import App from '../src/App'
import { MockApiClient } from '../src/api'

afterEach(cleanup)

it('renders heading and studio root', () => {
  vi.stubGlobal('fetch', vi.fn(() => Promise.reject(new Error('no network in tests'))))
  render(<App />)
  expect(screen.getByRole('heading', { name: 'EnergyTwin Studio' })).toBeInTheDocument()
  expect(screen.getByTestId('studio-root')).toBeInTheDocument()
  expect(screen.queryByTestId('mock-banner')).toBeNull()
  vi.unstubAllGlobals()
})

it('shows development fixture banner for the mock client', () => {
  render(<App client={new MockApiClient()} />)
  expect(screen.getByTestId('mock-banner')).toHaveTextContent(/Development fixture/)
})
