import {useEffect,useRef,useState} from 'react'
import Markdown from 'react-markdown'
import {api,errorText,type Memory,type Source} from './api'
import './Chat.css'

type Thread={id:string,title:string}
type Citation=Memory & {sources:Source[], evidence:{excerpt:string,source_id:string,reliability:number}[]}
type Message={id:string,role:string,content:string,actions?:{action:string,memory_id:string,replayed:boolean,subject?:string,attribute?:string,value?:string}[],
  evidence?:Citation[],provider_mode?:string,response_method?:string}

export function Chat({onChange}:{onChange:()=>void}) {
  const [threads,setThreads]=useState<Thread[]>([]),[current,setCurrent]=useState(''),[messages,setMessages]=useState<Message[]>([])
  const [draft,setDraft]=useState(''),[busy,setBusy]=useState(true),[error,setError]=useState('')
  const end=useRef<HTMLDivElement>(null)
  const [pending,setPending]=useState('')
  useEffect(()=>{let live=true
    async function restore(){
      const rows=await api<Thread[]>('/conversations')
      const id=rows[0]?.id??''
      const history=id?await api<{messages:Message[]}>('/conversations/'+id):{messages:[]}
      if(live){setThreads(rows);setCurrent(id);setMessages(history.messages)}
    }
    restore().catch(e=>live&&setError(errorText(e))).finally(()=>live&&setBusy(false))
    return ()=>{live=false}
  },[])
  useEffect(()=>{if(messages.length||pending)end.current?.scrollIntoView({block:'nearest',behavior:'smooth'})},[messages,pending])
  async function manage(action:'new'|'rename'|'delete'){
    const title=action==='rename'?window.prompt('Conversation name',threads.find(t=>t.id===current)?.title)?.trim():''
    if(action==='rename'&&!title)return
    if(action==='delete'&&!window.confirm('Delete this conversation history? Shared memories and their supporting passages will remain.'))return
    setBusy(true);setError('')
    try {
      if(action==='new'){
        const t=await api<Thread>('/conversations',{})
        setThreads(rows=>[t,...rows]);setCurrent(t.id);setMessages([]);setDraft('')
      } else if(action==='rename'){
        const t=await api<Thread>('/conversations/'+current,{title},15000,'PATCH')
        setThreads(rows=>rows.map(row=>row.id===current?t:row))
      } else {
        await api('/conversations/'+current,undefined,15000,'DELETE')
        setThreads(rows=>rows.filter(row=>row.id!==current));setCurrent('');setMessages([]);setDraft('')
      }
    } catch(e){setError(errorText(e))} finally {setBusy(false)}
  }
  async function open(id:string){
    setBusy(true);setError('')
    try {const data=await api<{messages:Message[]}>('/conversations/'+id)
      setCurrent(id);setMessages(data.messages);setDraft('')
    } catch(e){setError(errorText(e))} finally {setBusy(false)}
  }
  async function send(){
    if(busy||!draft.trim())return
    setBusy(true);setError('');setPending(draft)
    try {
      const r=await api<{conversation_id:string,title:string,user:Message,assistant:Message}>('/chat',{conversation_id:current||null,message:draft},180000)
      setCurrent(r.conversation_id);setThreads(t=>[{id:r.conversation_id,title:r.title},...t.filter(x=>x.id!==r.conversation_id)])
      setMessages(m=>[...m,r.user,r.assistant]);setDraft('')
      if(r.assistant.actions?.length)onChange()
    } catch(e){setError(errorText(e))} finally {setBusy(false);setPending('')}
  }
  return <section className="content chat-page"><h1>Chat with MemoryMesh</h1>
    <div className="chat-tools"><label>Conversation <select disabled={busy} value={current} onChange={e=>open(e.target.value)}>
      {!current&&<option value="">New conversation</option>}{threads.map(t=><option key={t.id} value={t.id}>{t.title}</option>)}</select></label>
      <button disabled={busy} onClick={()=>manage('new')}>New conversation</button>
      <button disabled={busy||!current} onClick={()=>manage('rename')}>Rename</button>
      <button disabled={busy||!current} onClick={()=>manage('delete')}>Delete conversation</button></div>
    <div className="transcript" aria-label="Conversation messages">{!messages.length&&!busy&&<p>Tell me a fact to remember, or ask about a previous change.</p>}
      {messages.map(m=><article key={m.id} className={'chat-message '+m.role}><small>{m.role==='user'?'You':'MemoryMesh'}{m.response_method==='gemini'?' · Gemini':m.response_method==='local'?' · Local response':m.provider_mode?' · '+m.provider_mode:''}</small>
        {m.role==='user'?<p>{m.content}</p>:<Markdown skipHtml components={{img:()=>null}}>{m.content}</Markdown>}
        {m.actions?.map((a,i)=><p key={i}><span className="badge">{a.replayed?'Previously processed':a.action.toLowerCase().replaceAll('_',' ')}</span> {[a.subject,a.attribute?.replaceAll('_',' '),a.value].filter(Boolean).join(' · ')}</p>)}
        {m.evidence?.map((f,i)=><details key={i}><summary>{f.subject} · {f.value} · {Math.round(f.confidence*100)}% confidence</summary>
          {f.sources.map(s=><section key={s.id}><b>{s.title}</b>{f.evidence.filter(e=>e.source_id===s.id).map((e,j)=><blockquote key={j}>{e.excerpt}<small>Reliability {Math.round(e.reliability*100)}%</small></blockquote>)}</section>)}</details>)}
      </article>)}{pending&&<article className="chat-message user"><small>You</small><p>{pending}</p></article>}<div ref={end}/></div>
    {busy&&<p role="status">{pending?'Reading your message and checking memory…':'Loading conversation…'}</p>}{error&&<p role="alert">{error}</p>}
    <form onSubmit={e=>{e.preventDefault();send()}}><label>Message<textarea disabled={busy} rows={3} maxLength={1500} required value={draft} onChange={e=>setDraft(e.target.value)} placeholder="Ask a question or share a memory"/></label><button className="primary" disabled={busy||!draft.trim()}>Send message</button></form>
  </section>
}
