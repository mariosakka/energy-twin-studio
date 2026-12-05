import { useMemo, useState } from 'react'
import type { ApiClient } from '../api/types'
import { Center } from './Center'
import { Charts } from './Charts'
import { Compare } from './Compare'
import { Controls } from './Controls'
import { StudioContext, useStudio } from './context'
import { FaultForm } from './FaultForm'
import { Inspector } from './Inspector'
import { LeftPanel } from './LeftPanel'
import { download, historyToCsv } from './format'
import { createStudioStore } from './store'

type Tab = 'charts' | 'compare' | 'faults' | 'export'
const TABS: { id: Tab; label: string }[] = [{ id: 'charts', label: 'Charts' }, { id: 'compare', label: 'Compare' }, { id: 'faults', label: 'Fault injection' }, { id: 'export', label: 'Export' }]

function Export() {
  const run = useStudio((s) => s.run)
  if (!run) return <p>No run to export.</p>
  return (
    <div data-testid="export">
      <p>UI export of the history held in this browser. CLI run artifacts (zones.csv, summary.json, ...) are canonical.</p>
      <button type="button" aria-label="Download history JSON" onClick={() => download(`${run.runId}-history.json`, 'application/json', JSON.stringify({ snapshots: run.history }, null, 2))}>Download history JSON (UI export)</button>
      <button type="button" aria-label="Download history CSV" onClick={() => download(`${run.runId}-history.csv`, 'text/csv', historyToCsv(run.history))}>Download history CSV (UI export)</button>
    </div>
  )
}

function Panes({ isMock }: { isMock: boolean }) {
  const [tab, setTab] = useState<Tab>('charts')
  return (
    <section aria-label="Analysis" data-testid="bottom-panel">
      <div role="tablist" aria-label="Analysis views">
        {TABS.map((t) => <button key={t.id} role="tab" type="button" aria-selected={tab === t.id} data-testid={`tab-${t.id}`} onClick={() => setTab(t.id)}>{t.label}</button>)}
      </div>
      <div role="tabpanel">
        {tab === 'charts' && <Charts />}
        {tab === 'compare' && <Compare isMock={isMock} />}
        {tab === 'faults' && <FaultForm />}
        {tab === 'export' && <Export />}
      </div>
    </section>
  )
}

export function Studio({ client }: { client: ApiClient }) {
  const store = useMemo(() => createStudioStore(client), [client])
  const value = useMemo(() => ({ store, client }), [store, client])
  return (
    <StudioContext.Provider value={value}>
      <div className="studio" data-testid="studio-root">
        <aside className="area-left"><LeftPanel /></aside>
        <div className="area-center"><Center /></div>
        <aside className="area-right"><Inspector /></aside>
        <div className="area-bottom"><Controls /><Panes isMock={client.isMock} /></div>
      </div>
    </StudioContext.Provider>
  )
}
