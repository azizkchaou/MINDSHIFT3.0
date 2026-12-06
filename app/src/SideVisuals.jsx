import { useEffect, useState } from 'react'
import './SideVisuals.css'

// Decorative previews beside the two entry forms: a workflow being built, and Wrapped cards being dealt.
// They show the shape of what each feature makes, never figures: nothing here comes from the data.

// A phase counter that loops 0 → last, one tick at a time. With reduced motion it stays on the
// finished picture.
function useCycle(last, ms) {
  const reduced = typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
  const [phase, setPhase] = useState(reduced ? last - 1 : 0)
  useEffect(() => {
    if (reduced) return
    const t = setInterval(() => setPhase((p) => (p + 1) % (last + 1)), ms)
    return () => clearInterval(t)
  }, [last, ms, reduced])
  return phase
}

// ---------- Plan my work: the steps of the placeholder request appear, get linked, get a model.
const NODES = [
  { title: 'Read the course', x: 3, y: 36, at: 1 },
  { title: 'Summarise it', x: 37, y: 8, at: 3 },
  { title: 'Make a quiz', x: 37, y: 64, at: 3 },
  { title: 'Correct the answers', x: 71, y: 36, at: 5 },
]
// Edges from the right middle of one node to the left middle of the next (node: 26% wide, 28% tall).
const EDGES = [
  { from: 0, to: 1, at: 3 }, { from: 0, to: 2, at: 3 }, { from: 1, to: 3, at: 5 }, { from: 2, to: 3, at: 5 },
]
const AGENT_LINES = [
  [0, 'Planner', 'Reading your request…'],
  [1, 'Planner', 'Splitting it into steps…'],
  [2, 'Engine', 'Picking the lightest model that keeps quality…'],
  [5, 'Engine', 'Linking the steps…'],
  [7, 'Reviewer', 'Checking every step…'],
]
const FLOW_LAST = 10

export function BuildingFlow() {
  const phase = useCycle(FLOW_LAST, 850)
  const line = [...AGENT_LINES].reverse().find(([at]) => phase >= at)
  const done = phase >= 8
  return (
    <div className={`side-visual building-flow ${phase === FLOW_LAST ? 'resetting' : ''}`} aria-hidden="true">
      <p className="sv-status"><i className={done ? 'ok' : ''} /><b>{line[1]}</b> {line[2]}</p>
      <div className="sv-canvas">
        <svg className="sv-edges" viewBox="0 0 100 100" preserveAspectRatio="none">
          {EDGES.map((e) => {
            const a = NODES[e.from]; const b = NODES[e.to]
            const x1 = a.x + 26; const y1 = a.y + 14; const x2 = b.x; const y2 = b.y + 14; const mx = (x1 + x2) / 2
            return <path key={`${e.from}-${e.to}`} d={`M${x1} ${y1} C${mx} ${y1}, ${mx} ${y2}, ${x2} ${y2}`} pathLength="1" className={phase >= e.at ? 'on' : ''} />
          })}
        </svg>
        {NODES.map((n, i) => (
          <div key={n.title} className={`sv-node ${phase >= n.at ? 'on' : ''} ${phase >= n.at + 1 ? 'picked' : ''}`} style={{ left: `${n.x}%`, top: `${n.y}%`, '--c': ['#d0782f', '#b5483a', '#d9a93a', '#9a5a2a'][i] }}>
            <span className="sv-node-head"><i /> {n.title}</span>
            <span className="sv-chip"><span className="sv-skel" /><span className="sv-picked">Lightest model ✓</span></span>
            <span className="sv-qbar"><b /></span>
          </div>
        ))}
      </div>
      <p className={`sv-done ${done ? 'on' : ''}`}>Every step within 3 points of the best model</p>
    </div>
  )
}

// ---------- AI Wrapped: four cards are dealt into a fan, each one drawing its content.
const CARDS = [
  { kind: 'total', kicker: 'Your AI year' },
  { kind: 'priciest', kicker: 'Most expensive chat' },
  { kind: 'habits', kicker: 'Your habits' },
  { kind: 'save', kicker: 'What you could save' },
]
const DECK_LAST = 10

export function BuildingCards() {
  const phase = useCycle(DECK_LAST, 900)
  return (
    <div className={`side-visual building-cards ${phase === DECK_LAST ? 'resetting' : ''}`} aria-hidden="true">
      <p className="sv-status"><i className={phase >= 8 ? 'ok' : ''} /><b>Wrapped</b> {phase >= 8 ? 'Your deck is ready.' : 'Designing your cards…'}</p>
      <div className="sv-deck">
        {CARDS.map((c, i) => {
          const on = phase >= 1 + i * 2
          const drawn = phase >= 2 + i * 2
          return (
            <div key={c.kind} className={`sv-card sv-${c.kind} ${on ? 'on' : ''} ${drawn ? 'drawn' : ''}`} style={{ '--i': i }}>
              <span className="sv-kicker">{c.kicker}</span>
              {c.kind === 'total' && <><span className="sv-big" /><span className="sv-line w70" /><span className="sv-line w50" /></>}
              {c.kind === 'priciest' && <><span className="sv-line thick w90" /><span className="sv-line thick w60" /><span className="sv-big red" /></>}
              {c.kind === 'habits' && <span className="sv-habits"><i /><i /><i /></span>}
              {c.kind === 'save' && <span className="sv-bars"><i className="was" /><i className="smart" /></span>}
            </div>
          )
        })}
      </div>
    </div>
  )
}
