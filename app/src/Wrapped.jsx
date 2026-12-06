import { useCallback, useEffect, useRef, useState } from 'react'
import { fmtQty, unitFor } from './format.js'
import { wrapped } from './api.js'
import Brand from './Brand.jsx'
import { BuildingCards } from './SideVisuals.jsx'
import './Wrapped.css'

// AI Wrapped: upload a chat export → watch the agents work live → a story you tap through.
// With consent the Labeller tags every conversation and the Analyst investigates with engine tools.
// Every figure comes from the engine (Revisions 4–5).

const PROFILES = {
  'The Overkiller': 'You often reach for the heaviest model, even for simple things.',
  'The Novelist': 'Your answers run long, often longer than the task needed.',
  'The Sober User': 'You already use AI lightly. Keep it that way.',
}
const DEMO_FILE = '/demo/conversations.json'
const CARD_MS = 7000 // how long a card stays before the story moves on
const reduceMotion = () => window.matchMedia?.('(prefers-reduced-motion: reduce)').matches

export default function Wrapped({ onBack, onHome }) {
  const [file, setFile] = useState(null)
  const [consent, setConsent] = useState(true)
  const [stage, setStage] = useState('upload') // upload → live → story
  const [events, setEvents] = useState([])
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const [started, setStarted] = useState(0)

  const callId = useRef(0) // a cancelled call is ignored when it answers
  const read = async (withConsent, source = file) => {
    const id = ++callId.current
    setConsent(withConsent)
    setEvents([])
    setData(null)
    setError(null)
    setStarted(Date.now())
    setStage('live')
    try {
      const r = await wrapped(source, withConsent, (e) => { if (id === callId.current) setEvents((xs) => [...xs, e]) })
      if (id === callId.current) setData(r)
    } catch (err) {
      if (id !== callId.current) return
      setError(err.message)
      setStage('upload')
    }
  }
  // No export at hand (e.g. the jury): run the bundled demo history, 100 synthetic conversations.
  const tryDemo = async () => {
    setError(null)
    try {
      const res = await fetch(DEMO_FILE)
      if (!res.ok) throw new Error()
      const demo = new File([await res.blob()], 'conversations.json (demo)', { type: 'application/json' })
      setFile(demo)
      read(consent, demo)
    } catch {
      setError('Couldn’t load the demo file. Build it with python scripts/make_demo_conversations.py --public')
    }
  }
  const cancel = () => {
    callId.current++
    setStage('upload')
  }
  const openStory = useCallback(() => setStage('story'), [])

  if (stage === 'live') {
    return <Live events={events} consent={consent} started={started} done={!!data} onOpen={openStory} onCancel={cancel} onHome={onHome} />
  }
  if (stage === 'story' && data) {
    return <Story d={data} consent={consent} onAskConsent={() => read(true)} onRestart={() => { setData(null); setStage('upload') }} onHome={onHome} onBack={onBack} />
  }

  return (
    <>
      <main className="wrapped">
        <header className="wrapped-bar">
          <Brand onHome={onHome} suffix=" · AI Wrapped" />
          <button className="ghost" onClick={onBack}>Back to planning</button>
        </header>
        <form className="wrapped-upload" onSubmit={(e) => { e.preventDefault(); if (file) read(consent) }}>
          <h1>What did your AI use really cost?</h1>
          <p className="wrapped-lede">
            Drop your Claude export (<code>conversations.json</code>). We price every answer with the dataset, from the day it was written, and our agents look for the habits that cost you most.
          </p>
          <label className={`drop ${file ? 'has-file' : ''}`}>
            <input type="file" accept=".json,application/json" onChange={(e) => setFile(e.target.files[0] ?? null)} />
            <span>{file ? file.name : 'Choose conversations.json'}</span>
            <small>{file ? `${Math.round(file.size / 1024)} KB, read once and never stored` : 'Read once, never stored'}</small>
          </label>
          <label className="consent">
            <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
            <span>
              Let the agents read each conversation’s title and first message, to find what it really needed.
              Without this you still get your footprint, but not what you could have saved.
            </span>
          </label>
          <div className="wrapped-actions">
            <button className="primary" disabled={!file}>Show my Wrapped</button>
            <button type="button" className="ghost" onClick={tryDemo}>No export? Try it with demo data</button>
          </div>
          <small className="demo-note">
            Demo data: 100 synthetic conversations (<a href={DEMO_FILE} download="conversations.json">download the file</a>).
          </small>
          {error && <p className="error" role="alert">{error}</p>}
        </form>
      </main>
      <BuildingCards />
    </>
  )
}

// ---------- live: each step the agents take, as it happens

const CREW = [
  { id: 'Engine', role: 'Prices every answer from the dataset' },
  { id: 'Labeller', role: 'Reads what each conversation needed' },
  { id: 'Analyst', role: 'Investigates your heaviest habits' },
]

// What is probably happening now, from the last step we saw.
function nowDoing(events, consent, done) {
  if (done) return null
  const last = events[events.length - 1]
  if (!last) return { who: 'Engine', text: 'Opening your export…' }
  if (last.who === 'Engine' && last.text.startsWith('Opened')) return { who: 'Engine', text: 'Pricing every answer on the snapshot of its day…' }
  if (last.who === 'Engine' && last.text.startsWith('Priced')) return consent ? { who: 'Labeller', text: 'Starting to read your conversations…' } : { who: 'Engine', text: 'Building your cards…' }
  if (last.who === 'Labeller') return { who: 'Labeller', text: 'Reading the next conversations…' }
  if (last.who === 'Analyst') return { who: 'Engine', text: 'Running that against the dataset…' }
  return { who: 'Analyst', text: 'Thinking about what it just found…' }
}

function Live({ events, consent, started, done, onOpen, onCancel, onHome }) {
  const [now, setNow] = useState(Date.now())
  const listRef = useRef(null)
  useEffect(() => {
    if (done) return
    const t = setInterval(() => setNow(Date.now()), 250)
    return () => clearInterval(t)
  }, [done])
  useEffect(() => { listRef.current?.lastElementChild?.scrollIntoView({ block: 'nearest', behavior: reduceMotion() ? 'auto' : 'smooth' }) }, [events.length, done])
  useEffect(() => {
    if (!done) return
    const t = setTimeout(onOpen, 2200)
    return () => clearTimeout(t)
  }, [done, onOpen])

  const doing = nowDoing(events, consent, done)
  const crew = consent ? CREW : CREW.slice(0, 1)
  const seconds = Math.max(0, Math.round((now - started) / 1000))

  return (
    <main className="live" aria-live="polite">
      <header className="wrapped-bar">
        <Brand onHome={onHome} suffix=" · AI Wrapped" />
        {!done && <button className="ghost" onClick={onCancel}>Cancel</button>}
      </header>
      <div className="live-head">
        <h1>{done ? 'Your Wrapped is ready.' : 'Going through your history.'}</h1>
        <p className="live-clock">{done ? `Done in ${seconds} s, ${events.length} steps.` : `${seconds} s · ${events.length} steps so far`}</p>
      </div>
      <ul className="crew">
        {crew.map((c) => (
          <li key={c.id} className={`crew-${c.id.toLowerCase()} ${doing?.who === c.id ? 'active' : ''} ${events.some((e) => e.who === c.id) ? 'seen' : ''}`}>
            <b>{c.id}</b>
            <span>{c.role}</span>
          </li>
        ))}
      </ul>
      <ol className="trail" ref={listRef}>
        {events.map((e, i) => (
          <li key={i} className={`trail-step trail-step-${e.who.toLowerCase()}`}>
            <b>{e.who}</b>
            <p>{e.text}</p>
          </li>
        ))}
        {doing && (
          <li className={`trail-step trail-step-${doing.who.toLowerCase()} thinking`}>
            <b>{doing.who}</b>
            <p>{doing.text}<span className="dots" aria-hidden="true"><i /><i /><i /></span></p>
          </li>
        )}
        {done && (
          <li className="trail-step trail-step-ready">
            <button className="primary" onClick={onOpen}>Open my Wrapped</button>
          </li>
        )}
      </ol>
    </main>
  )
}

// ---------- the story

function useCountUp(target, ms = 1200) {
  const [v, setV] = useState(() => (reduceMotion() ? target : 0))
  useEffect(() => {
    if (reduceMotion()) return setV(target)
    let raf, t0
    const tick = (t) => {
      t0 ??= t
      const p = Math.min(1, (t - t0) / ms)
      setV(target * (1 - (1 - p) ** 3))
      if (p < 1) raf = requestAnimationFrame(tick)
    }
    raf = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(raf)
  }, [target, ms])
  return v
}

// A quantity that counts up in the unit of its final value: "2.4" then "kWh" (no Wh→kWh jump).
function Count({ value, unit, className = 'figure' }) {
  const [div, name] = unitFor(value, unit)
  const final = fmtQty(value, unit).split(' ')[0]
  const decimals = final.includes('.') ? final.split('.')[1].length : 0
  const v = useCountUp(value)
  return <p className={className}><span>{(v / div).toFixed(decimals)}</span><small>{name}</small></p>
}

function Pct({ value, className = 'figure' }) {
  const v = useCountUp(value)
  return <p className={className}><span>{Math.round(v)}</span><small>%</small></p>
}

// Phone charges as a field of marks that light up, one per charge (or per few, for big totals).
function Charges({ n }) {
  const per = Math.max(1, Math.ceil(n / 120))
  const marks = Math.max(1, Math.round(n / per))
  return (
    <div className="charges" aria-hidden="true">
      {Array.from({ length: marks }, (_, i) => <i key={i} style={{ animationDelay: `${Math.min(1.6, i * (1.6 / marks))}s` }} />)}
      <p className="charges-key">{per === 1 ? 'Each mark is one phone charge.' : `Each mark is ${per} phone charges.`}</p>
    </div>
  )
}

// "41% of your simple requests went to Opus" → 41 and the rest of the sentence.
function splitHabit(h) {
  const m = h.match(/^(\d+)%\s+(.*)$/)
  return m ? { pct: +m[1], text: m[2] } : { pct: null, text: h }
}

function Horizon({ tone }) {
  return (
    <svg className="horizon" viewBox="0 0 400 120" preserveAspectRatio="none" aria-hidden="true">
      <path d="M0 70 Q60 40 120 62 T240 58 T400 50 V120 H0Z" fill={tone} opacity="0.55" />
      <path d="M0 92 Q80 70 170 88 T330 82 T400 86 V120 H0Z" fill={tone} />
    </svg>
  )
}

function buildCards(d, consent, onAskConsent) {
  const c = d.counts
  const cards = [{
    id: 'energy',
    body: (
      <>
        <p className="lead">Your {c.conversations} conversations used</p>
        <Count value={d.total.energy_wh.mean} unit="Wh" />
        <p className="sub">of electricity, give or take {fmtQty(d.total.energy_wh.std, 'Wh')}. That’s about {Math.round(d.phone_charges)} phone charges.</p>
        <Charges n={d.phone_charges} />
      </>
    ),
  }, {
    id: 'water',
    body: (
      <>
        <p className="lead">Behind that electricity</p>
        <div className="pair">
          <div><Count value={d.total.water_ml.mean} unit="mL" /><p className="sub">of water, ± {fmtQty(d.total.water_ml.std, 'mL')}, to cool the data centres and make the power</p></div>
          <div><Count value={d.total.co2_g.mean} unit="g" className="figure small" /><p className="sub">of CO₂, ± {fmtQty(d.total.co2_g.std, 'g')}</p></div>
        </div>
      </>
    ),
  }]
  if (d.most_expensive) {
    const share = Math.round((100 * d.most_expensive.impact.energy_wh.mean) / Math.max(d.total.energy_wh.mean, 1e-9))
    cards.push({
      id: 'heaviest',
      body: (
        <>
          <p className="lead">One conversation weighed more than any other</p>
          <p className="quote">“{d.most_expensive.title}”</p>
          <Count value={d.most_expensive.impact.energy_wh.mean} unit="Wh" className="figure small" />
          <div className="share" aria-hidden="true"><i style={{ width: `${Math.max(share, 1.5)}%` }} /></div>
          <p className="sub">{share}% of everything you used, in a single conversation.</p>
        </>
      ),
    })
  }
  cards.push({
    id: 'habits',
    body: (
      <>
        <p className="lead">Two habits stood out</p>
        <ul className="habit-list">
          {d.habits.map((h, i) => {
            const { pct, text } = splitHabit(h)
            return (
              <li key={h} style={{ animationDelay: `${0.35 + i * 0.5}s` }}>
                {pct != null && <Pct value={pct} className="figure small" />}
                <p>{text}</p>
              </li>
            )
          })}
        </ul>
      </>
    ),
  })
  cards.push({
    id: 'profile',
    body: (
      <>
        <p className="lead">That makes you</p>
        <p className="persona">{d.profile}</p>
        <p className="sub">{PROFILES[d.profile]}</p>
      </>
    ),
  })
  if (d.findings.length) {
    cards.push({
      id: 'findings',
      body: (
        <>
          <p className="lead">Then the Analyst looked closer</p>
          <ol className="finding-list">
            {d.findings.map((f, i) => (
              <li key={f.headline} style={{ animationDelay: `${0.3 + i * 0.45}s` }}>
                <b>{f.headline}</b>
                <p>{f.detail}</p>
              </li>
            ))}
          </ol>
        </>
      ),
    })
  }
  cards.push(d.saveable_pct != null
    ? {
        id: 'saving',
        body: (
          <>
            <p className="lead">At the same quality, you could have saved</p>
            <Pct value={d.saveable_pct} />
            <p className="sub">of the energy, with the lightest model good enough for each conversation and answers no longer than needed.</p>
            <div className="shrink" aria-hidden="true">
              <div><span>What you used</span><i /><b>{fmtQty(d.total.energy_wh.mean, 'Wh')}</b></div>
              <div className="lighter"><span>Same quality, lighter</span><i style={{ '--to': `${Math.max(3, 100 * d.smart.energy_wh.mean / Math.max(d.total.energy_wh.mean, 1e-9))}%` }} /><b>{fmtQty(d.smart.energy_wh.mean, 'Wh')}</b></div>
            </div>
          </>
        ),
      }
    : {
        id: 'saving',
        body: (
          <>
            <p className="lead">What could you have saved?</p>
            <p className="sub big-sub">To answer, the agents need to read each conversation’s title and first message, to find the quality it really needed.</p>
            <button className="primary on-card" onClick={(e) => { e.stopPropagation(); onAskConsent() }}>Let the agents read them</button>
          </>
        ),
      })
  if (d.next_time) {
    const n = d.next_time
    cards.push({
      id: 'next',
      body: (
        <>
          <p className="lead">Next time, for “{n.title}”</p>
          <div className="nt-chat">
            <p className="nt-bubble you"><small>You asked</small>{n.original}</p>
            <p className="nt-bubble ask"><small>Ask this instead, on {n.model}</small>{n.say_less_prompt}</p>
          </div>
          <p className="sub"><b>{n.saved_pct}% less energy</b> on that conversation, at the quality it needed.</p>
          <button className="ghost on-card" onClick={(e) => { e.stopPropagation(); navigator.clipboard?.writeText(n.say_less_prompt) }}>Copy the prompt</button>
        </>
      ),
    })
  }
  cards.push({
    id: 'notes',
    body: (
      <>
        <p className="lead">How we counted</p>
        <ul className="notes">
          <li>Every answer is priced from <code>master_environmental_dataset.csv</code>, at the snapshot nearest its date and its length in tokens. These are modelled estimates, not measurements.</li>
          {c.estimated > 0 && <li>{c.estimated} conversation{c.estimated > 1 ? 's' : ''} didn’t record the model; we assumed the closest one in the dataset.</li>}
          {c.skipped > 0 && <li>{c.skipped} conversation{c.skipped > 1 ? 's' : ''} used a model we couldn’t match and {c.skipped > 1 ? 'were' : 'was'} left out.</li>}
          {c.synthetic > 0 && <li>{c.synthetic} of the {c.conversations} conversations are synthetic demo data.</li>}
          {consent && d.labelling?.energy_wh > 0 && <li>The agents’ own work cost {fmtQty(d.labelling.energy_wh, 'Wh')} and {fmtQty(d.labelling.co2_g, 'g')} of CO₂, already counted from the dataset.</li>}
        </ul>
      </>
    ),
  })
  return cards
}

const TONES = { energy: '#2a1d10', water: '#0b2a36', heaviest: '#3a1712', habits: '#1d1a2c', profile: '#0f2a1a', findings: '#d9d2bf', saving: '#2f5a3a', next: '#d9d2bf', notes: '#d9d2bf' }

function Story({ d, consent, onAskConsent, onRestart, onHome, onBack }) {
  const cards = buildCards(d, consent, onAskConsent)
  const [i, setI] = useState(0)
  const [paused, setPaused] = useState(reduceMotion())
  const last = cards.length - 1
  const go = useCallback((n) => setI((x) => Math.max(0, Math.min(last, x + n))), [last])

  useEffect(() => {
    const key = (e) => {
      if (e.key === 'ArrowRight') go(1)
      if (e.key === 'ArrowLeft') go(-1)
      if (e.key === ' ') { e.preventDefault(); setPaused((p) => !p) }
    }
    window.addEventListener('keydown', key)
    return () => window.removeEventListener('keydown', key)
  }, [go])

  const card = cards[i]
  // Tap the left third to go back, anywhere else to go on; hold to pause.
  const tap = (e) => {
    const box = e.currentTarget.getBoundingClientRect()
    go(e.clientX - box.left < box.width / 3 ? -1 : 1)
  }

  return (
    <main className="story-stage">
      <header className="wrapped-bar">
        <Brand onHome={onHome} suffix=" · AI Wrapped" />
        <button className="ghost" onClick={onBack}>Back to planning</button>
      </header>
      <section className="story" aria-roledescription="carousel" aria-label="Your AI Wrapped">
        <div className={`frame tone-${card.id} ${paused ? 'paused' : ''}`}>
          <div className="segments" aria-hidden="true">
            {cards.map((c, k) => (
              <i key={c.id} className={k < i ? 'done' : k === i ? 'now' : ''}>
                {k === i && <b style={{ animationDuration: `${CARD_MS}ms` }} onAnimationEnd={reduceMotion() ? undefined : () => i < last && go(1)} />}
              </i>
            ))}
          </div>
          <article key={card.id} className={`scene scene-${card.id}`} aria-roledescription="slide" aria-label={`${i + 1} of ${cards.length}`}
            onClick={tap} onPointerDown={() => setPaused(true)} onPointerUp={() => setPaused(reduceMotion())} onPointerLeave={() => setPaused(reduceMotion())}>
            {card.body}
          </article>
          <Horizon tone={TONES[card.id]} />
        </div>
        <nav className="story-nav">
          <button className="ghost" onClick={() => go(-1)} disabled={i === 0}>Back</button>
          <button className="ghost" onClick={() => setPaused((p) => !p)} aria-pressed={paused}>{paused ? 'Play' : 'Pause'}</button>
          <span>{i + 1} of {cards.length}</span>
          {i < last
            ? <button className="primary" onClick={() => go(1)}>Next</button>
            : <button className="primary" onClick={onRestart}>Try another export</button>}
        </nav>
      </section>
    </main>
  )
}
