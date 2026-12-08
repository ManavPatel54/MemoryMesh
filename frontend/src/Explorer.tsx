import {useEffect,useState,useMemo} from 'react'
import {ReactFlow,Controls,Background,MarkerType,Position,useNodesState,type Node} from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import {api,errorText,type Memory,type Source} from './api'


type Item={id:string,label:string,kind:'entity'|'memory'|'source',record?:Memory|Source}
type Link={id:string,source:string,target:string,kind:string}
type Graph={nodes:Item[],edges:Link[],truncated:boolean,limit:number}
type Detail={sources:Source[],evidence:{excerpt:string,reliability:number,source_id:string}[],history:Memory[],impact:Memory[],
  conflicts:{reason:string,resolved:boolean,decision:{action:string,reason:string}|null,claims:{value:string,confidence:number,sources:string[]}[]}[]}
export const human=(s:string)=>s.replaceAll('_',' ').toLowerCase()
const day=(s:string|null)=>s?new Date(s).toLocaleDateString(undefined,{year:'numeric',month:'short',day:'numeric',timeZone:'UTC'}):'Unknown start date'
const pct=(n:number)=>Math.round(n*100)+'%'
const colors:Record<string,string>={entity:'#c3e8e2',ACTIVE:'#d9eed3',SUPERSEDED:'#e6e9ec',DISPUTED:'#ffdfaa',REJECTED:'#f6cecb',source:'#e8dbf7'}

function Inspector({item,graph,select}:{item:Item,graph:Graph,select:(id:string)=>void}) {
  const [detail,setDetail]=useState<Detail>(),[error,setError]=useState('')
  useEffect(()=>{let live=true
    if(item.kind==='memory') api<Detail>('/graph/memories/'+item.id.split(':')[1]).then(v=>live&&setDetail(v)).catch(e=>live&&setError(errorText(e)))
    return ()=>{live=false}
  },[item.id,item.kind])
  const links=graph.edges.filter(e=>e.source===item.id||e.target===item.id)
  const m=item.record as Memory, s=item.record as Source
  return <section className="panel explorer-detail"><h2>{item.label}</h2>
    {item.kind==='memory' && <><p>{m.subject} · {human(m.attribute)} · {human(m.status)}</p><p>{m.context??'Unspecified context'} · Confidence {pct(m.confidence)}</p><p>{day(m.valid_from)} to {m.valid_until?day(m.valid_until):'Open end'}</p>
      {error?<p role="alert">{error}</p>:!detail?<p>Loading evidence…</p>:<>
      <h3>Supporting sources</h3>{detail.sources.map(s=><div key={s.id}><b>{s.title}</b>{detail.evidence.filter(e=>e.source_id===s.id).map((e,i)=><blockquote key={i}>{e.excerpt}<small>Reliability {pct(e.reliability)}</small></blockquote>)}</div>)}
      <h3>Version history</h3>{detail.history.map(v=><p key={v.id}>{day(v.valid_from)} · {v.value} · {human(v.status)}</p>)}
      {detail.conflicts.map((c,i)=><div key={i}><h3>{c.resolved?'Resolved':'Open'} conflict</h3><p>{c.reason}</p>{c.claims.map((v,i)=><p key={i}>{v.value} · {pct(v.confidence)} · {v.sources.join(', ')}</p>)}{c.decision && <p>{human(c.decision.action)} · {c.decision.reason}</p>}</div>)}
      {detail.impact.length>0 && <><h3>Potentially affected</h3>{detail.impact.map(v=><p key={v.id}>{v.subject} · {v.value}</p>)}</>}</>}</>}
    {item.kind==='source' && <p>{s.kind} · {s.reference??'No reference'} · Added {day(s.created_at)}</p>}
    <h3>{item.kind==='entity'?'Entity timeline':'Connected records'}</h3>
    {links.map(e=>({e,v:graph.nodes.find(n=>n.id===(e.source===item.id?e.target:e.source))!}))
      .sort((a,b)=>((a.v.record as Memory)?.valid_from??'9999').localeCompare((b.v.record as Memory)?.valid_from??'9999'))
      .map(({e,v})=><button className="explorer-link" key={e.id} onClick={()=>select(v.id)}>{item.kind==='entity'?day((v.record as Memory).valid_from):human(e.kind)} · {v.label}</button>)}
  </section>
}

function Canvas({graph}:{graph:Graph}) {
  const [selected,select]=useState(''),[reset,setReset]=useState(0)
  const initial=useMemo(()=>{
    const counts:Record<string,number>={}
    return graph.nodes.map((v):Node=>{
      const n=counts[v.kind]??0; counts[v.kind]=n+1
      const m=v.record as Memory
      return {id:v.id,position:{x:{entity:0,memory:420,source:840}[v.kind],y:n*118},sourcePosition:Position.Right,targetPosition:Position.Left,
        style:{background:colors[m?.status??v.kind],width:195},data:{label:<><small>{v.kind==='memory'?human(m.status)+' · '+human(m.attribute):v.kind}</small>{v.label}</>}}
    })
  },[graph])
  const [nodes,setNodes,onNodesChange]=useNodesState(initial)
  const item=graph.nodes.find(v=>v.id===selected)
  const neighbors=new Set([selected,...graph.edges.filter(e=>e.source===selected||e.target===selected).flatMap(e=>[e.source,e.target])])
  return <><div className="graph-legend">{Object.entries(colors).map(([k,c])=><span key={k}><i style={{background:c}}/>{human(k)}</span>)}<button onClick={()=>{setNodes(initial);select('');setReset(n=>n+1)}}>Reset layout</button></div>
    <div className="graph-canvas"><ReactFlow key={reset} nodes={nodes.map(n=>({...n,style:{...n.style,opacity:!selected||neighbors.has(n.id)?1:0.35}}))}
      edges={graph.edges.map(e=>({...e,type:e.source.startsWith('memory:')&&e.target.startsWith('memory:')?'bezier':'default',label:human(e.kind),markerEnd:{type:MarkerType.ArrowClosed},style:{stroke:e.kind==='CONTRADICTS'?'#ad452d':'#56756d',strokeWidth:e.source===selected||e.target===selected?3:1.5}}))}
      onNodesChange={onNodesChange} nodesConnectable={false} deleteKeyCode={null} onNodeClick={(_,n)=>select(n.id)} onPaneClick={()=>select('')} fitView minZoom={0.1}><Controls showInteractive={false}/><Background/></ReactFlow></div>
    {item && <Inspector key={item.id} item={item} graph={graph} select={select}/>}</>
}

export function Explorer(){
  const [mode,setMode]=useState('current'),[date,setDate]=useState(''),[entity,setEntity]=useState(''),[context,setContext]=useState(''),[status,setStatus]=useState('')
  const [params,setParams]=useState('mode=current'),[revision,refresh]=useState(0),[data,setData]=useState<Graph>(),[error,setError]=useState('')
  useEffect(()=>{let live=true;setData(undefined);setError('')
    api<Graph>('/graph?'+params).then(v=>live&&setData(v)).catch(e=>live&&setError(errorText(e)))
    return ()=>{live=false}
  },[params,revision])
  return <section className="content explorer"><h1>Knowledge Graph</h1><form className="graph-tools" onSubmit={e=>{e.preventDefault();const p=new URLSearchParams({mode,entity,context});if(status)p.set('status',status);if(mode==='historical')p.set('as_of',date);setParams(p.toString());refresh(n=>n+1)}}>
    <label>View<select value={mode} onChange={e=>setMode(e.target.value)}><option value="current">Current knowledge</option><option value="history">Complete memory history</option><option value="historical">Historical date</option></select></label>
    {mode==='historical'&&<label>Valid on<input required type="date" value={date} onChange={e=>setDate(e.target.value)}/></label>}
    <label>Entity<input type="search" value={entity} onChange={e=>setEntity(e.target.value)}/></label><label>Context<input value={context} onChange={e=>setContext(e.target.value)}/></label>
    <label>Status<select value={status} onChange={e=>setStatus(e.target.value)}><option value="">All statuses</option>{['ACTIVE','SUPERSEDED','DISPUTED','REJECTED'].map(s=><option key={s} value={s}>{human(s)}</option>)}</select></label><button className="primary">Refresh graph</button></form>
    {error?<p role="alert">{error}</p>:!data?<p>Loading graph…</p>:!data.nodes.length?<p>No memories match this view.</p>:<>{data.truncated&&<p>Showing the newest {data.limit} matching memories. Narrow the filters to see more.</p>}<Canvas key={params+revision} graph={data}/></>}
  </section>
}
