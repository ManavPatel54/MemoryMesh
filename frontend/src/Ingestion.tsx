import { useEffect, useState, type FormEvent } from 'react'
import { api, errorText, type Memory, type Source } from './api'
import { Icon } from './Icons'

type Config = { provider_mode: 'mock' | 'gemini', extraction_model: string, embedding_model: string }
type Fact = {
  memory_id: string, source_id: string, subject: string, attribute: string, value: string, context: string | null,
  valid_from: string | null, valid_until: string | null, evidence: string, outcome: string, resolution_action?: string,
  explanation: string, confidence: number, confidence_factors: Record<string, number>,
}
type Receipt = {
  provider_mode: string, processing_ms: number, replayed: boolean, warnings: string[], extracted_facts: Fact[],
}
type History = { submission_id: string, source_title: string, submitted_at: string, facts: number, conflicts: number, provider_mode: string }
type Hit = {memory: Memory, similarity: number}
type Provenance = {sources: Source[], evidence: {source_id: string, submission_id: string, excerpt: string}[]}
const formatDate = (value: string | null) => value ? new Date(value).toLocaleString() : 'Unspecified'
const percent = (value: number) => new Intl.NumberFormat(undefined, {style: 'percent', maximumFractionDigits: 1}).format(value)

function SearchPanel() {
  const [hits, setHits] = useState<Hit[] | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [evidence, setEvidence] = useState<Record<string, Provenance>>({})
  async function search(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const fields = new FormData(event.currentTarget)
    setBusy(true); setError(''); setHits(null); setEvidence({})
    try {
      const { results } = await api<{results: Hit[]}>('/memories/search', {
        query: fields.get('query'), subject: fields.get('subject') || null, attribute: fields.get('attribute') || null,
      }, 300000)
      setHits(results)
    } catch (e) { setError(errorText(e)) } finally { setBusy(false) }
  }
  async function loadEvidence(id: string) {
    try {
      const result = await api<Provenance>('/memories/' + id + '/sources')
      setEvidence(prev => ({...prev, [id]: result}))
    } catch (e) { setError(errorText(e)) }
  }
  return <section className="ingest-panel"><h2>Semantic memory search</h2><form onSubmit={search}>
    <label>Search query<input name="query" required maxLength={4000}/></label>
    <div className="pair"><label>Subject filter<input name="subject" placeholder="Any subject"/></label>
      <label>Attribute filter<input name="attribute" placeholder="Any attribute"/></label></div>
    <button disabled={busy}><Icon name="search"/>{busy ? 'Searching…' : 'Search memories'}</button></form>
    {error && <p className="error" role="alert">{error}</p>}
    {hits?.length === 0 && <p role="status">No candidates met the search threshold.</p>}
    {hits?.map(({memory: m, similarity}) => <article className="fact" key={m.id}>
      <h3>{m.subject} · {m.attribute}</h3><p>{m.value}</p><small>{percent(similarity)} similarity · {m.status}</small>
      <button className="text-button" onClick={() => loadEvidence(m.id)}>View sources</button>
      {evidence[m.id] && <div>{evidence[m.id].sources.map(s => <div key={s.id}><b>{s.title}</b>
        {evidence[m.id].evidence.filter(e => e.source_id === s.id).map((e,i) => <blockquote key={i}>{e.excerpt}</blockquote>)}</div>)}</div>}
    </article>)}</section>
}

export function Ingestion({sources, onSaved}: {sources: Source[], onSaved: () => void}) {
  const [config, setConfig] = useState<Config | null>(null)
  const [history, setHistory] = useState<History[]>([])
  const [effectiveDate,setEffectiveDate] = useState('')
  const [sourceId, setSourceId] = useState('')
  const [receipt, setReceipt] = useState<Receipt | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [loadError, setLoadError] = useState('')
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    let alive = true
    setLoadError('')
    Promise.all([api<Config>('/ingestion/config'), api<History[]>('/ingestion/history')])
      .then(([c,h]) => { if (alive) { setConfig(c); setHistory(h) } })
      .catch(e => { if (alive) setLoadError(errorText(e)) })
    return () => { alive = false }
  }, [attempt])
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const f = new FormData(event.currentTarget)
    setBusy(true); setError(''); setReceipt(null)
    try {
      const result = await api<Receipt>('/ingest', {
        text: f.get('text'), effective_from: effectiveDate || null, reliability: Number(f.get('reliability')),
        ...(sourceId ? {source_id: sourceId} : {source: {
          title: f.get('title'), kind: f.get('kind'), reference: f.get('reference') || null,
        }}),
      }, 300000)
      setReceipt(result); onSaved(); setAttempt(i => i+1)
    } catch (e) { setError(errorText(e)) } finally { setBusy(false) }
  }
  return <div className="content ingest-content"><header className="page-head"><div><h1>Natural language ingestion</h1>
    <p>Extract sourced facts and review how they relate to stored memories.</p></div>
    <span className="badge" title={config?.extraction_model}>{config ? (config.provider_mode === 'mock' ? 'Mock AI' : 'Gemini API') : 'Checking AI mode…'}</span></header>
    {loadError && <div role="alert" className="error">{loadError} <button onClick={() => setAttempt(i => i+1)}>Retry</button></div>}
    <div className="ingest-grid"><div><section className="ingest-panel"><h2>Submit a source passage</h2>
    <form onSubmit={submit}><label>Source text<textarea rows={5} name="text" required maxLength={16000}
      placeholder="Server A uses Python 3.10 in production."/></label>
    {config?.provider_mode === 'gemini' && <small>The configured provider receives this passage for extraction.</small>}
    <label>Source<select value={sourceId} onChange={e => setSourceId(e.target.value)}><option value="">New source</option>
      {sources.map(s => <option key={s.id} value={s.id}>{s.title}</option>)}</select></label>
    {!sourceId && <><div className="pair"><label>Source title<input name="title" required maxLength={200}/></label>
      <label>Source type<select name="kind"><option>Note</option><option>Document</option><option>Observation</option><option>Conversation</option></select></label></div>
      <label>Source reference <small>(optional)</small><input name="reference" maxLength={500}/></label></>}
    <div className="pair"><label>Effective date <small>(optional)</small><input type="date" name="effective" value={effectiveDate} onChange={e=>setEffectiveDate(e.target.value)}/><small>{effectiveDate ? "Submitting "+effectiveDate : "No form date selected. Supply the effective date here or in the passage for a dated replacement."}</small></label>
      <label>Source reliability (0–1)<input type="number" name="reliability" min="0" max="1" step="0.01" defaultValue="0.5" required/></label></div>
    <button className="primary" disabled={busy || !config}><Icon name="layers"/>{busy ? 'Processing passage…' : 'Ingest passage'}</button></form>
    {error && <p role="alert" className="error">{error}</p>}</section>
    {receipt && <section className="ingest-panel" aria-label="Extraction result"><h2>Extracted facts</h2>
      <small>{receipt.provider_mode} · {receipt.processing_ms.toFixed(1)} ms{receipt.replayed && ' · Previously processed'}</small>
      {receipt.warnings.map(w => <p key={w} className="notice">{w}</p>)}
      {receipt.extracted_facts.map((fact,i) => <article key={i} className="fact">
        <span className={'badge ' + (fact.outcome === 'potential_conflict' ? 'disputed' : 'active')}>{({CREATE:'created',MERGE_DUPLICATE:'duplicate',REPLACE:'replaced',MODIFY:'modified',COEXIST:'coexisting',REJECT:'rejected',DISPUTED:'disputed'} as Record<string,string>)[fact.resolution_action ?? ''] ?? fact.outcome.replace('_',' ')}</span>
        <h3>{fact.subject} · {fact.attribute}</h3><p>{fact.value}</p>
        <small>Context · {fact.context ?? 'Unspecified'}<br/>Valid from · {formatDate(fact.valid_from)}<br/>Valid until · {formatDate(fact.valid_until)}</small>
        <blockquote>{fact.evidence}</blockquote><p>{fact.explanation}</p><details><summary>Heuristic confidence · {percent(fact.confidence)}</summary>
          {Object.entries(fact.confidence_factors).map(([key,v]) => <div key={key}>{key.replaceAll('_',' ')} · {percent(v)}</div>)}</details>
      </article>)}</section>}</div>
      <div><SearchPanel/><section className="ingest-panel"><h2>Ingestion history</h2>
        {!history.length && <p>{config ? 'No submissions yet.' : 'Loading submissions…'}</p>}
        {history.map(s => <article key={s.submission_id} className="history-row"><b>{s.source_title}</b><small>{formatDate(s.submitted_at)}</small>
          <p>{s.facts} {s.facts === 1 ? 'fact' : 'facts'} · {s.conflicts} potential {s.conflicts === 1 ? 'conflict' : 'conflicts'} · {s.provider_mode}</p></article>)}</section></div>
    </div></div>
}
