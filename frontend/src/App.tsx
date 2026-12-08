import { lazy, Suspense } from 'react'
import './Explorer.css'
import { Analytics } from './Analytics'
import { Chat } from './Chat'
import { Ask } from './Ask'
import { useCallback, useEffect, useState } from 'react'
import { api, errorText, type Memory, type Source } from './api'
import { Dialog, Editor } from './Editor'
import { Icon } from './Icons'
import { ConflictCenter, Versions } from './ConflictCenter'
import { Ingestion } from './Ingestion'

const Explorer = lazy(() => import('./Explorer').then(module => ({default:module.Explorer})))

type Page = 'chat' | 'graph' | 'ask' | 'conflicts' | 'overview' | 'sources' | 'ingestion'
type Store = { memories: Memory[], sources: Source[] }
const date = (raw: string) => new Date(raw).toLocaleDateString(undefined, {year: 'numeric', month: 'short', day: 'numeric'})
const time = (raw: string) => new Date(raw).toLocaleString()
const percent = (confidence: number) => new Intl.NumberFormat(undefined, {style: 'percent', maximumFractionDigits: 2}).format(confidence)


function Empty({source, searching}: {source: boolean, searching: boolean}) {
  return <div className="empty"><span className="empty-icon"><Icon name={searching ? 'search' : source ? 'source' : 'layers'} size={29}/></span>
    <h3>{searching ? 'No matching records' : source ? 'No sources yet' : 'No memories yet'}</h3>
    <p>{searching ? 'Try a different search.' : source ? 'Add a source to document where a memory came from.' : 'Create a memory to see its value, confidence, and provenance here.'}</p></div>
}

export function App() {
  const [page, setPage] = useState<Page>('chat')
  const [store, setStore] = useState<Store | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [connection, setConnection] = useState('Checking')
  const [editor, setEditor] = useState<'memory' | 'source' | null>(null)
  const [detail, setDetail] = useState<Memory | null>(null)
  const [query, setQuery] = useState('')
  const [notice, setNotice] = useState('')
  const health = useCallback(async () => {
    try {
      const result = await api<{status: string, database: string}>('/health')
      setConnection(result.status === 'ok' && result.database === 'connected' ? 'Connected' : 'Unavailable')
    } catch { setConnection('Unavailable') }
  }, [])
  const refresh = useCallback(async () => {
    setLoading(true)
    setError('')
    setNotice('')
    const status = health()
    try {
      const [memories, sources] = await Promise.all([api<Memory[]>('/memories'), api<Source[]>('/sources')])
      setStore({ memories, sources })
    } catch (e) { setStore(null); setError(errorText(e)) }
    finally { await status; setLoading(false) }
  }, [health])
  useEffect(() => {
    void refresh()
    const timer = window.setInterval(health, 30000)
    return () => window.clearInterval(timer)
  }, [refresh, health])

  const sourcePage = page === 'sources'
  const title = sourcePage ? 'Sources' : 'Memory dashboard'
  function navigate(next: Page) { setPage(next); setQuery(''); setNotice('') }
  const needle = query.trim().toLowerCase()
  const memories = store?.memories.filter(m => [m.subject, m.attribute, m.value, m.status].some(v => v.toLowerCase().includes(needle))) ?? []
  const sources = store?.sources.filter(s => [s.title, s.kind, s.reference ?? ''].some(v => v.toLowerCase().includes(needle))) ?? []
  const sourceName = new Map(store?.sources.map(s => [s.id, s.title]))
  const count = sourcePage ? sources.length : memories.length
  const create = () => { setNotice(''); setEditor(sourcePage ? 'source' : 'memory') }

  return <div className="app">
    <aside><div className="brand"><span className="brand-mark"><Icon name="network" size={25}/></span>MemoryMesh</div>
      <nav aria-label="Workspace"><span className="nav-caption">Workspace</span>
        <button aria-current={page === 'chat' ? 'page' : undefined} onClick={() => navigate('chat')}><Icon name="network"/> Chat with MemoryMesh</button>
        <button aria-current={page === 'overview' ? 'page' : undefined} onClick={() => navigate('overview')}><Icon name="overview"/> Overview</button>
        <button aria-current={page === 'conflicts' ? 'page' : undefined} onClick={() => navigate('conflicts')}><Icon name="layers"/> Conflict Center</button>
        <button aria-current={page === 'graph' ? 'page' : undefined} onClick={() => navigate('graph')}><Icon name="network"/> Knowledge Graph</button>
        <button aria-current={page === 'ask' ? 'page' : undefined} onClick={() => navigate('ask')}><Icon name="search"/> Ask MemoryMesh</button>
        <button aria-current={page === 'ingestion' ? 'page' : undefined} onClick={() => navigate('ingestion')}><Icon name="layers"/> Ingestion</button>
        <button aria-current={sourcePage ? 'page' : undefined} onClick={() => navigate('sources')}><Icon name="source"/> Sources</button></nav>
      <div className="sidebar-foot"><Icon name="storage"/> Local workspace</div>
    </aside>
    <main><div className="topbar"><span className="crumb">Workspace <Icon name="right" size={13}/> <b>{page === 'chat' ? 'Chat' : page === 'graph' ? 'Knowledge Graph' : page === 'ask' ? 'Ask MemoryMesh' : page === 'conflicts' ? 'Conflict Center' : page === 'ingestion' ? 'Ingestion' : sourcePage ? 'Sources' : 'Overview'}</b></span>
      <span className={'connection ' + connection.toLowerCase()} role="status"><i/>Backend {connection.toLowerCase()}</span></div>
      {page === 'chat' ? <Chat onChange={refresh}/> : page === 'graph' ? <Suspense fallback={<p>Loading graph…</p>}><Explorer/></Suspense> : page === 'ask' ? <Ask/> : page === 'conflicts' ? <ConflictCenter onSaved={refresh}/> : page === 'ingestion' ? <Ingestion sources={store?.sources ?? []} onSaved={refresh}/> :
      <div className="content"><header className="page-head"><div><h1>{title}</h1>
        <p>{sourcePage ? 'Manage the references behind your memories.' : 'Manage structured memories and trace them back to their sources.'}</p></div>
        <button className="primary" disabled={loading || !store} onClick={create}><Icon name="plus"/>New {sourcePage ? 'source' : 'memory'}</button></header>
      {!sourcePage && store && <Analytics revision={store}/>}
      {notice && <p role="status" className="notice">{notice}</p>}
      <section className="registry"><header className="registry-head"><div className="registry-title"><Icon name={sourcePage ? 'source' : 'layers'} size={19}/><h2>{sourcePage ? 'Source directory' : 'Memory register'}</h2></div>
        <div className="tools"><label className="search"><Icon name="search" size={16}/><input aria-label="Search records" type="search" value={query} placeholder={sourcePage ? 'Search sources' : 'Search memories'} onChange={e => setQuery(e.target.value)}/></label>
          <button className="icon-button" title="Refresh records" aria-label="Refresh records" disabled={loading} onClick={refresh}><Icon name="refresh" size={16}/></button></div></header>
        {loading ? <p className="panel-message" role="status">Loading records…</p> : error ? <div className="panel-message" role="alert"><h3>Could not load records</h3><p>{error}</p><button onClick={refresh}>Retry</button></div> :
          <><div className="table-scroll"><table className={sourcePage ? 'source-table' : undefined}><thead><tr>{(sourcePage ? ['Source','Type','Reference','Added'] : ['Subject / Attribute','Value','Status','Confidence','Sources']).map(s => <th key={s}>{s}</th>)}</tr></thead>
            <tbody>{sourcePage ? sources.map(s => <tr key={s.id}><td><b>{s.title}</b></td><td>{s.kind}</td><td>{s.reference ?? '—'}</td><td>{date(s.created_at)}</td></tr>) :
              memories.map(m => <tr key={m.id}><td><button className="record-link" onClick={() => setDetail(m)}>{m.subject}</button><small>{m.attribute}</small></td>
                <td>{m.value}</td><td><span className={'badge ' + m.status.toLowerCase()}>{m.status.toLowerCase()}</span></td><td>{percent(m.confidence)}</td>
                <td>{m.source_ids.map(id => sourceName.get(id) ?? id).join(', ')}</td></tr>)}</tbody></table></div>
            {!count && <Empty source={sourcePage} searching={!!needle}/>}
            <footer className="registry-foot">{count} {count === 1 ? 'record' : 'records'}{needle ? ' matching search' : ''}</footer></>}
      </section></div>}
    </main>
    {editor && store && <Editor mode={editor} sources={store.sources} close={() => setEditor(null)}
      sourceSaved={s => { setStore(old => old && ({...old, sources: [s, ...old.sources]})); setNotice('Source saved.') }}
      memorySaved={m => { setStore(old => old && ({...old, memories: [m, ...old.memories]})); setQuery(''); setNotice('Memory saved.') }}/>}
    {detail && <Dialog title="Memory details" close={() => setDetail(null)}><dl>
      {Object.entries({'Subject': detail.subject, 'Attribute': detail.attribute, 'Value': detail.value, 'Status': detail.status,
        'Confidence': percent(detail.confidence), 'Context': detail.context ?? '—', 'Sources': detail.source_ids.map(id => sourceName.get(id) ?? id).join(', '),
        'Valid from': detail.valid_from ? time(detail.valid_from) : 'Unspecified', 'Valid until': detail.valid_until ? time(detail.valid_until) : 'Open-ended',
        'Created': time(detail.created_at), 'Updated': time(detail.updated_at), 'Memory ID': detail.id}).map(([k,v]) =>
          <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl><Versions id={detail.id}/></Dialog>}
  </div>
}
