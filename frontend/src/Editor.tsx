import { useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react'
import { api, errorText, type Memory, type Source } from './api'
import { Icon } from './Icons'

export function Dialog({ title, close, children }: {title: string, close: () => void, children: ReactNode}) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const dialog = ref.current!
    dialog.showModal()
    return () => dialog.close()
  }, [])
  return <dialog ref={ref} aria-labelledby="dialog-title" onCancel={e => { e.preventDefault(); close() }}>
    <header className="dialog-head"><h2 id="dialog-title">{title}</h2>
      <button className="icon-button" onClick={close} aria-label="Close dialog"><Icon name="close"/></button></header>
    {children}
  </dialog>
}

type Props = {
  mode: 'memory' | 'source'
  sources: Source[]
  sourceSaved: (s: Source) => void
  memorySaved: (m: Memory) => void
  close: () => void
}

export function Editor({ mode, sources, sourceSaved, memorySaved, close }: Props) {
  const [addingSource, setAddingSource] = useState(mode === 'source')
  const [selected, setSelected] = useState<string[]>([])
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  function back() {
    if (busy) return
    setError('')
    if (mode === 'memory' && addingSource) setAddingSource(false)
    else close()
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy) return
    const fields = new FormData(event.currentTarget)
    const field = (name: string) => String(fields.get(name) ?? '').trim()
    setError('')
    setBusy(true)
    try {
      if (addingSource) {
        const source = await api<Source>('/sources', {
          title: field('title'), kind: field('kind'), reference: field('reference') || null,
        })
        sourceSaved(source)
        if (mode === 'memory') {
          setSelected(previous => [...previous, source.id])
          setAddingSource(false)
        } else close()
      } else {
        if (!selected.length) throw new Error('Choose at least one source.')
        const memory = await api<Memory>('/memories', {
          subject: field('subject'), attribute: field('attribute'), value: field('value'),
          context: field('context') || null, confidence: Number(field('confidence')) / 100,
          valid_from: field('from') ? new Date(field('from')).toISOString() : undefined,
          valid_until: field('until') ? new Date(field('until')).toISOString() : null,
          source_ids: selected,
        })
        memorySaved(memory)
        close()
      }
    } catch (e) { setError(errorText(e)) }
    finally { setBusy(false) }
  }
  const actions = <footer className="form-actions"><button type="button" disabled={busy} onClick={back}>
    {mode === 'memory' && addingSource ? 'Back to memory' : 'Cancel'}</button>
    <button className="primary" disabled={busy}>{busy ? 'Saving…' : addingSource ? 'Save source' : 'Save memory'}</button></footer>

  return <Dialog title={addingSource ? 'New source' : 'New memory'} close={back}>
    {error && <p role="alert" className="error">{error}</p>}
    {mode === 'memory' && <form hidden={addingSource} onSubmit={submit}>
      <div className="pair"><label>Subject<input name="subject" required maxLength={200}/></label>
      <label>Attribute<input name="attribute" required maxLength={120}/></label></div>
      <label>Value<textarea name="value" rows={2} required maxLength={4000}/></label>
      <label>Context <small>(optional)</small><input name="context" maxLength={4000}/></label>
      <fieldset><legend>Sources</legend>
        {sources.map(s => <label key={s.id} className="checkbox"><input type="checkbox" checked={selected.includes(s.id)}
          onChange={e => setSelected(e.target.checked ? [...selected, s.id] : selected.filter(id => id !== s.id))}/>
          {s.title} <small>{s.kind}</small></label>)}
        <button type="button" className="text-button" onClick={() => { setError(''); setAddingSource(true) }}>
          <Icon name="plus" size={14}/> Add source</button></fieldset>
      <label>Confidence (%)<input type="number" name="confidence" min="0" max="100" step="any" required/></label>
      <div className="pair"><label>Valid from<input type="datetime-local" name="from"/><small>Defaults to now.</small></label>
      <label>Valid until<input type="datetime-local" name="until"/><small>Leave blank for open-ended validity.</small></label></div>
      {actions}
    </form>}
    {addingSource && <form onSubmit={submit}>
      <label>Source title<input name="title" required maxLength={200}/></label>
      <label>Source type<select name="kind"><option>Note</option><option>Document</option><option>Conversation</option><option>Observation</option><option>Other</option></select></label>
      <label>Reference <small>(optional)</small><input name="reference" maxLength={500}/>
        <small>A citation or locator for the original material.</small></label>
      {actions}
    </form>}
  </Dialog>
}
