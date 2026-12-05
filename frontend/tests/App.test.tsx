import { render, screen } from '@testing-library/react'
import { expect, it } from 'vitest'
import App from '../src/App'

it('renders heading and studio root', () => {
  render(<App />)
  expect(screen.getByRole('heading', { name: 'EnergyTwin Studio' })).toBeInTheDocument()
  expect(screen.getByTestId('studio-root')).toBeInTheDocument()
})
