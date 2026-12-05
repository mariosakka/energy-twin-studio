import { useState } from 'react'
import { HttpApiClient, MockApiClient } from './api'
import type { ApiClient } from './api'
import { Studio } from './studio'

const makeClient = (): ApiClient => (import.meta.env.VITE_USE_MOCK === '1' ? new MockApiClient() : new HttpApiClient(import.meta.env.VITE_API_BASE ?? '/v1'))

export default function App({ client }: { client?: ApiClient }) {
  const [c] = useState<ApiClient>(() => client ?? makeClient())
  return (
    <>
      <header className="app-header">
        <h1>EnergyTwin Studio</h1>
        {c.isMock && <p role="note" data-testid="mock-banner" className="banner">Development fixture: data below is a placeholder, not simulation output.</p>}
      </header>
      <main><Studio client={c} /></main>
    </>
  )
}
