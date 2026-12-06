import { useEffect, useRef, useState } from 'react'
import Brand from './Brand.jsx'
import TraceLine from './TraceLine.jsx'

// Shown between "Plan my work" and the result.
// While the API works, each agent shows what it is doing, in generic words that claim no result.
// Once the answer arrives, the agents' real log is replayed line by line, then the plan appears.
const AGENTS = [
  { who: 'Planning agent', doing: 'Thinking about your request and designing the steps…' },
  { who: 'Engine', doing: 'Answering each of its tool calls from the dataset…' },
  { who: 'No-AI check', doing: 'Looking for steps a plain tool can do for free…' },
]
const LINE_MS = 500
const HOLD_MS = 700

// Wrapped passes its own agents and words; the Planner uses the defaults.
export default function AgentsAtWork({ log, onDone, onCancel, onHome, agents = AGENTS, busyTitle = 'The agents are working on your plan.', skipLabel = 'Skip to the plan', suffix }) {
  const [shown, setShown] = useState(0)
  const end = useRef(null)

  // Follow the trace as it plays: the newest line stays in view, however long the run.
  useEffect(() => { if (shown) end.current?.scrollIntoView({ block: 'end' }) }, [shown])

  useEffect(() => {
    if (!log) return
    if (shown < log.length) {
      const t = setTimeout(() => setShown((n) => n + 1), LINE_MS)
      return () => clearTimeout(t)
    }
    const t = setTimeout(onDone, HOLD_MS)
    return () => clearTimeout(t)
  }, [log, shown, onDone])

  return (
    <main className="working" aria-live="polite">
      <Brand onHome={onHome} suffix={suffix} />
      <h1>{log ? 'Here is what the agents did.' : busyTitle}</h1>
      <ul className="agents">
        {agents.map((a) => (
          <li key={a.who} className={`agent-card ${log ? 'done' : 'busy'}`}>
            <span className="agent-dot" aria-hidden="true" />
            <b>{a.who}</b>
            <span>{log ? 'Done' : a.doing}</span>
          </li>
        ))}
      </ul>
      {log && (
        <ol className="replay">
          {log.slice(0, shown).map((l, i) => <TraceLine key={i} line={l} />)}
        </ol>
      )}
      {log
        ? <button className="ghost skip" onClick={onDone}>{skipLabel}</button>
        : <button className="ghost cancel" onClick={onCancel}>Cancel</button>}
      <div ref={end} aria-hidden="true" />
    </main>
  )
}
