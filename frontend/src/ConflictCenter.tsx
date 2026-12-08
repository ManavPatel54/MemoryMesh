import { useEffect, useState } from 'react'
import { api, errorText, type Memory, type Source } from './api'

type Side = Memory & {sources: Source[], evidence: {source_id:string, reliability:number}[]}
type Row = {id:string, reason:string, resolved:boolean}
type Detail = Row & {existing:Side, incoming:Side}
type Event = {id:string, action:string, reason:string, manual:boolean, created_at:string, policy?:string, operation?:string, incoming_reliability?:number, checks?:Record<string,boolean>, confidence_factors?:Record<string,number>}

export function Versions({id}:{id:string}) {
  const [rows,setRows] = useState<Memory[]>([])
  const [error,setError] = useState('')
  useEffect(() => {let live=true; api<Memory[]>('/memories/'+id+'/history').then(v=>live && setRows(v)).catch(e=>live && setError(errorText(e))); return ()=>{live=false}},[id])
  return <section><h3>Version history</h3>{error && <p role="alert">{error}</p>}{rows.map(m=><p key={m.id}>{m.value} · {m.status} · {m.valid_from ?? 'Unknown start'} to {m.valid_until ?? 'open end'}</p>)}</section>
}

export function ConflictCenter({onSaved}:{onSaved:()=>void}) {
  const [rows,setRows]=useState<Row[]>([]), [events,setEvents]=useState<Event[]>([])
  const [detail,setDetail]=useState<Detail|null>(null), [note,setNote]=useState(''), [action,setAction]=useState('COEXIST')
  const [error,setError]=useState(''), [busy,setBusy]=useState(false)
  async function refresh() {
    const [r,e]=await Promise.all([api<Row[]>('/conflicts'),api<Event[]>('/resolutions')])
    setRows(r); setEvents(e)
  }
  useEffect(()=>{refresh().catch(e=>setError(errorText(e)))},[])
  async function open(id:string) {
    setBusy(true); setError(''); setNote('')
    try {setDetail(await api<Detail>('/conflicts/'+id))} catch(e){setError(errorText(e))} finally {setBusy(false)}
  }
  async function resolve() {
    if(!detail)return
    setBusy(true); setError('')
    try {await api('/conflicts/'+detail.id+'/resolve',{action,rationale:note}); await refresh(); await open(detail.id); onSaved()}
    catch(e){setError(errorText(e))} finally {setBusy(false)}
  }
  return <section className="content"><h1>Conflict Center</h1><p>{rows.length} total · {rows.filter(r=>!r.resolved).length} unresolved</p>
    {error && <p role="alert">{error}</p>}
    {rows.map(r=><p key={r.id}><button disabled={busy} onClick={()=>open(r.id)}>{r.resolved?'Reviewed':'Review'} · {r.reason}</button></p>)}
    {detail && <section className="panel"><div className="comparison">{(['existing','incoming'] as const).map(k=>{
      const m=detail[k]; return <article key={k}><h3>{k==='existing'?'Existing fact':'Incoming fact'}</h3><b>{m.subject} · {m.attribute}</b><p>{m.value} · {m.status}</p><p>{m.context ?? 'Unknown context'} · {m.valid_from ?? 'Unknown start'} to {m.valid_until ?? 'open end'}</p><p>Confidence {m.confidence}</p>{m.sources.map(s=><p key={s.id}>{s.title} · reliability {m.evidence.filter(e=>e.source_id===s.id).map(e=>e.reliability).join(', ') || 'unrated'}</p>)}</article>})}</div>
      {!detail.resolved && <form onSubmit={e=>{e.preventDefault();resolve()}}><label>Decision <select value={action} onChange={e=>setAction(e.target.value)}>{['COEXIST','REJECT','REPLACE'].map(a=><option key={a}>{a}</option>)}</select></label><label>Review evidence and rationale <input required minLength={3} value={note} onChange={e=>setNote(e.target.value)}/></label><button disabled={busy}>Record decision</button></form>}</section>}
    <h2>Resolution history</h2>{events.map(e=><article key={e.id}><b>{e.action}</b> · {e.manual?'Manual':'Automatic'} · {new Date(e.created_at).toLocaleString()}<p>{e.reason}</p><small>{[e.policy, e.operation, e.incoming_reliability != null && "Source reliability "+e.incoming_reliability].filter(Boolean).join(" · ")}</small>{e.checks && <ul>{Object.entries(e.checks).map(([key,pass])=><li key={key}>{key.replaceAll("_"," ")} — {pass?"passed":"failed"}</li>)}</ul>}{e.confidence_factors && <small>{Object.entries(e.confidence_factors).map(([k,v])=>k.replaceAll('_',' ')+' '+v).join(' · ')}</small>}</article>)}</section>
}
