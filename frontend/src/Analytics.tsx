import {useEffect,useState} from 'react'
import {api,errorText} from './api'
type Stats={total:number,statuses:Record<string,number>,resolved:number,open:number,entities:number,sources:number,
 confidence:number|null,outcomes:Record<string,number>,ingestion_days:Record<string,number>,activity:{kind:string,label:string,at:string}[]}
function Bars({title,values}:{title:string,values:Record<string,number>}) {
  const total=Object.values(values).reduce((a,b)=>a+b,0)
  return <section><h3>{title}</h3>{total===0?<p>No records yet.</p>:Object.entries(values).map(([k,v])=><div key={k}><small>{k.toLowerCase().replaceAll('_',' ')} · {v}</small><progress value={v} max={total}/></div>)}</section>
}
export function Analytics({revision}:{revision:unknown}){
  const [s,set]=useState<Stats>(),[error,fail]=useState('')
  useEffect(()=>{let live=true;fail('')
    api<Stats>('/analytics').then(v=>live&&set(v)).catch(e=>live&&fail(errorText(e)))
    return ()=>{live=false}
  },[revision])
  if(error)return <p>Analytics unavailable. {error}</p>
  if(!s)return <p>Loading analytics…</p>
  const cards={'Total memories':s.total,'Active memories':s.statuses.ACTIVE??0,'Superseded':s.statuses.SUPERSEDED??0,
    'Disputed':s.statuses.DISPUTED??0,'Open conflicts':s.open,'Resolved conflicts':s.resolved,'Unique entities':s.entities,
    'Total sources':s.sources,'Average confidence':s.confidence==null?'—':Math.round(s.confidence*100)+'%'}
  return <section aria-label="Workspace analytics"><div className="analytic-cards">{Object.entries(cards).map(([k,v])=><div key={k}><small>{k}</small><b>{v}</b></div>)}</div>
    <div className="analytics-charts"><Bars title="Memory statuses" values={s.statuses}/><Bars title="Decision outcomes" values={s.outcomes}/>
    <Bars title="Recent ingestion days" values={s.ingestion_days}/>
    <section><h3>Recent activity</h3>{!s.activity.length&&<p>No activity yet.</p>}{s.activity.slice(0,8).map((e,i)=><p key={i}><b>{e.kind.toLowerCase().replaceAll('_',' ')}</b> · {e.label}<small>{new Date(e.at).toLocaleString()}</small></p>)}</section></div></section>
}
