import { useState } from 'react'
import { api, errorText, type Memory, type Source } from './api'
import './Ask.css'

type Fact = Memory & {sources: Source[], evidence: {excerpt:string,reliability:number,source_id:string}[]}
type Answer = {interpretation?:Record<string,string>,answer:string,evidence:Fact[],warnings:string[],provider_mode:string,provider_status:string,
  answer_mode:string,retrieval_mode:string, relationships:{kind:string,from_id:string,to_id:string}[]}

const percent=(n:number)=>Math.round(n*100)+'%'
const label=(s:string)=>s.replaceAll('_',' ')
const active=(f:Fact)=>f.status==='ACTIVE' && (!f.valid_from || Date.parse(f.valid_from)<=Date.now()) && (!f.valid_until || Date.now()<Date.parse(f.valid_until))
function date(raw:string) {
  const d=new Date(raw)
  const timed=d.getUTCHours() || d.getUTCMinutes() || d.getUTCSeconds() || d.getUTCMilliseconds()
  return d.toLocaleString('en-US',{year:'numeric',month:'long',day:'numeric',timeZone:'UTC',
    ...(timed ? {hour:'numeric',minute:'2-digit',second:'2-digit',timeZoneName:'short'} as const : {})})
}
const verbs:Record<string,string>={SUPERSEDES:'Replaces',MODIFIES:'Revises',DEPENDS_ON:'Depends on',COEXISTS_WITH:'Coexists with',CONTRADICTS:'Contradicts',SUPPORTS:'Supports'}

function Results({r}:{r:Answer}) {
  const facts=[...r.evidence].sort((a,b)=>(a.valid_from?Date.parse(a.valid_from):Infinity)-(b.valid_from?Date.parse(b.valid_from):Infinity))
  const replaced=new Set(r.relationships.filter(e=>['SUPERSEDES','MODIFIES'].includes(e.kind)).map(e=>e.to_id))
  const method=r.retrieval_mode==='keyword'?'Keyword retrieval fallback':r.provider_status.startsWith('selection_error')?'Stored-memory fallback':r.provider_mode==='mock'?'Offline structured reasoning':r.retrieval_mode==='hybrid'?'Gemini-assisted evidence retrieval':'Answered from stored memories'
  return <><section className="panel ask-result"><h2>Answer</h2><p>{r.answer}</p><small>{method}</small>
    {r.warnings.map(w=><p role="note" className="ask-warning" key={w}>{w}</p>)}
    {r.interpretation && <p className="ask-interpretation">{Object.entries(r.interpretation).map(([key,value])=><small key={key}><b>{key}</b> {value}</small>)}</p>}
    <details><summary>Technical details</summary><p>Answer method: {r.answer_mode} · Provider: {r.provider_mode} · Retrieval: {r.retrieval_mode} · Provider status: {label(r.provider_status)}</p></details></section>
    {facts.some(f=>replaced.has(f.id)) && <div className="ask-values">{facts.filter(f=>replaced.has(f.id)||active(f)).map(f=><article className="ask-value" key={f.id}><small>{active(f)?'Current value':'Previous value'}</small><strong>{f.value}</strong>{f.subject} · {label(f.attribute)} · {f.context}</article>)}</div>}
    {facts.length>0 && <><h2>Evidence timeline</h2><ol className="ask-timeline">{facts.map(f=><li key={f.id}><article className="panel">
      <small>{f.valid_from?date(f.valid_from):'Unknown start date'} – {f.valid_until?date(f.valid_until):active(f)?'Present':'No recorded end'}</small>
      <h3>{f.subject} · {f.value}</h3><p>{label(f.attribute)}{f.context && ' in '+f.context}</p>
      <span className={'ask-status '+f.status}>{f.status[0]+f.status.slice(1).toLowerCase()}</span> · Memory confidence {percent(f.confidence)} <meter aria-label="Memory confidence" value={f.confidence} min={0} max={1}/>
      {r.relationships.filter(e=>e.from_id===f.id).map(e=>{const target=facts.find(m=>m.id===e.to_id)
        return <p key={e.kind+e.to_id}>{verbs[e.kind]??label(e.kind)} {target?target.subject+' · '+target.value:'a linked memory outside these results'}.</p>})}
      {f.sources.map(src=><section className="ask-source" key={src.id}><strong>{src.title}</strong>{f.evidence.filter(e=>e.source_id===src.id).map((e,i)=><div key={i}><blockquote>{e.excerpt}</blockquote><small>Source reliability {percent(e.reliability)}</small></div>)}</section>)}
    </article></li>)}</ol></>}</>
}
export function Ask() {
  const [question,setQuestion]=useState('')
  const [result,setResult]=useState<Answer>(), [busy,setBusy]=useState(false), [error,setError]=useState('')
  async function submit() {
    setBusy(true); setError(''); setResult(undefined)
    try {setResult(await api<Answer>('/query',{question},180000))}
    catch(e){setError(errorText(e))} finally {setBusy(false)}
  }
  return <section className="content ask-page"><h1>Ask MemoryMesh</h1>
    <form className="panel" onSubmit={e=>{e.preventDefault();submit()}}>
      <label>Question<textarea rows={2} required placeholder="What changed in production?" value={question} onChange={e=>setQuestion(e.target.value)}/></label>
      <button className="primary" disabled={busy||!question.trim()}>{busy?'Searching memories…':'Ask MemoryMesh'}</button></form>
    {error && <p className="ask-warning" role="alert">{error}</p>}
    {busy && <p role="status">Retrieving evidence…</p>}
    {!busy&&!error&&!result && <p>Ask a question to see the answer and its supporting sources.</p>}
    {result && <Results r={result}/>}</section>
}

