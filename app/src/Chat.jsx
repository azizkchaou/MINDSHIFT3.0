import { useEffect, useRef, useState } from 'react'
import TraceLine from './TraceLine.jsx'
import { fmtQty } from './format.js'

// Chat with the assistant about the plan: "why this model?", "is GPT-5 (high) worth it?", "do the
// ranking in Excel". Each answer can unfold into what the agent did (thoughts, tool calls, engine
// answers) and shows what the answer itself cost.
const EXAMPLES = ['Why did you choose these models?', 'Is GPT-5 (high) worth it?', 'Water matters most to me']

export default function Chat({ messages, onSend, busy, onClose }) {
  const [text, setText] = useState('')
  const end = useRef(null)
  useEffect(() => { end.current?.scrollIntoView({ block: 'end' }) }, [messages, busy])

  const send = (value) => {
    const v = value.trim()
    if (!v || busy) return
    onSend(v)
    setText('')
  }

  return (
    <aside className="chat" aria-label="Ask GreenFlow">
      <button className="close" onClick={onClose} aria-label="Close">×</button>
      <h2>Ask GreenFlow</h2>
      <p className="chat-hint">Ask why a model was chosen, compare one you know, or ask for a change. Every number comes from the engine.</p>
      <ol className="chat-log" aria-live="polite">
        {messages.map((m, i) => (
          <li key={i} className={`chat-msg ${m.role}`}>
            <p>{m.text}</p>
            {m.trace?.length > 0 && (
              <details>
                <summary>How I answered ({m.trace.filter((l) => l.kind === 'action').length} tool calls{m.cost ? `, ${fmtQty(m.cost.energy_wh, 'Wh')}` : ''})</summary>
                <ol className="chat-trace">{m.trace.map((l, j) => <TraceLine key={j} line={l} />)}</ol>
              </details>
            )}
          </li>
        ))}
        {busy && <li className="chat-msg assistant thinking"><span className="agent-dot" aria-hidden="true" /> Checking with the engine…</li>}
        <div ref={end} />
      </ol>
      {messages.length === 0 && (
        <div className="chat-examples">
          {EXAMPLES.map((e) => <button key={e} className="ghost" onClick={() => send(e)} disabled={busy}>{e}</button>)}
        </div>
      )}
      <form className="chat-form" onSubmit={(e) => { e.preventDefault(); send(text) }}>
        <input value={text} onChange={(e) => setText(e.target.value)} placeholder="Why not a cheaper model for step 2?" aria-label="Your message" disabled={busy} />
        <button className="primary" disabled={busy || !text.trim()}>Send</button>
      </form>
    </aside>
  )
}
