import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { ReactFlow, Controls, Background } from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import './App.css'
import StepNode from './StepNode.jsx'
import World from './World.jsx'
import ModelPicker from './ModelPicker.jsx'
import AgentsAtWork from './AgentsAtWork.jsx'
import Wrapped from './Wrapped.jsx'
import Home from './Home.jsx'
import Brand from './Brand.jsx'
import { BuildingFlow } from './SideVisuals.jsx'
import { fmtQty } from './format.js'
import TraceLine from './TraceLine.jsx'
import Chat from './Chat.jsx'
import { plan, evaluate, rebuild, tryModel, asAI, asFunction, assistant } from './api.js'

const nodeTypes = { step: StepNode }
// What the user saves first: the engine's priority, the key in the totals, the unit and the word.
const PRIORITIES = [
  { id: 'balanced', key: 'energy_wh', unit: 'Wh', label: 'Balanced', word: 'energy' },
  { id: 'energy', key: 'energy_wh', unit: 'Wh', label: 'Energy', word: 'energy' },
  { id: 'carbon', key: 'co2_g', unit: 'g', label: 'CO₂', word: 'CO₂' },
  { id: 'water', key: 'water_ml', unit: 'mL', label: 'Water', word: 'water' },
]
const ROWS_PER_COLUMN = 4

// Column = how many steps come before it. A long chain wraps onto a new row band every few columns
// so a 12-step plan stays readable.
function layout(steps) {
  const depth = {}
  const d = (s) => (depth[s.id] ??= s.after.length ? 1 + Math.max(...s.after.map((p) => d(steps.find((x) => x.id === p)))) : 0)
  steps.forEach(d)
  const rows = {}
  return steps.map((s) => {
    const col = depth[s.id] % ROWS_PER_COLUMN
    const band = Math.floor(depth[s.id] / ROWS_PER_COLUMN)
    const row = (rows[depth[s.id]] = (rows[depth[s.id]] ?? -1) + 1)
    return { x: col * 320, y: band * 300 + row * 260 }
  })
}

// Difference of one figure: "+1.2 Wh" / "−0.4 g".
function delta(v, unit) {
  if (v == null) return '—'
  if (Math.abs(v) < 1e-9) return `±0 ${unit}`
  return `${v > 0 ? '+' : '−'}${fmtQty(Math.abs(v), unit)}`
}

export default function App() {
  const [stage, setStage] = useState('home') // home → request → working (agents) → workflow; or home → wrapped (AI Wrapped)
  const [request, setRequest] = useState({ who: '', task: '', priorities: '' })
  const [priority, setPriority] = useState('balanced')
  const [result, setResult] = useState(null)
  const [steps, setSteps] = useState([])
  const [evaluation, setEvaluation] = useState(null)
  const [selectedId, setSelectedId] = useState(null)
  const [logOpen, setLogOpen] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const [baselineIdx, setBaselineIdx] = useState(0)
  const [chatOpen, setChatOpen] = useState(false)
  const [chat, setChat] = useState([]) // {role: 'user'|'assistant', text, trace?, cost?}
  const [chatBusy, setChatBusy] = useState(false)
  const pr = PRIORITIES.find((p) => p.id === priority)

  const planCall = useRef(0) // id of the latest /api/plan call: a cancelled one is ignored when it answers
  const buildPlan = async (e) => {
    e.preventDefault()
    const call = ++planCall.current
    setBusy(true)
    setError(null)
    setResult(null)
    setStage('working')
    try {
      // The first search is always balanced: the user doesn't choose what to save up front.
      const r = await plan(request, 'balanced')
      if (call !== planCall.current) return
      setPriority('balanced')
      setResult(r)
      setSteps(r.steps)
      setChat([])
    } catch (err) {
      if (call !== planCall.current) return
      setError(err.message)
      setStage('request')
    } finally {
      if (call === planCall.current) setBusy(false)
    }
  }
  const cancelPlan = () => {
    planCall.current++
    setBusy(false)
    setStage('request')
  }
  const showPlan = useCallback(() => setStage('workflow'), [])
  const goHome = () => { setError(null); setSelectedId(null); setLogOpen(false); setStage('home') }

  // New priority → the engine re-picks every step the user didn't pick by hand.
  const changePriority = async (next) => {
    setPriority(next)
    if (!steps.length) return
    setBusy(true)
    try {
      const fresh = await rebuild(steps, next)
      // A hand-picked model stays, but what it is compared with follows the new priority.
      setSteps((prev) => prev.map((s, i) => (s.overridden
        ? { ...s, recommended: fresh[i].recommended, alternatives: fresh[i].alternatives, raw: fresh[i].raw }
        : fresh[i])))
      setError(null)
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  // Every edit → engine only (instant, no LLM). Only the latest answer is shown:
  // an older request finishing last must not overwrite the totals of the steps on screen.
  // (The priority is not a dependency: totals don't depend on it; a priority change updates steps.)
  useEffect(() => {
    if (!steps.length) return
    let stale = false
    evaluate(steps)
      .then((r) => { if (!stale) { setEvaluation(r); setError(null) } })
      .catch((err) => { if (!stale) setError(err.message) })
    return () => { stale = true }
  }, [steps])

  const nodes = useMemo(() => {
    const pos = layout(steps)
    return steps.map((s, i) => ({ id: s.id, type: 'step', position: pos[i], data: { step: s, index: i, selected: s.id === selectedId } }))
  }, [steps, selectedId])
  const edges = useMemo(
    () => steps.flatMap((s) => s.after.map((p) => ({ id: `${p}-${s.id}`, source: p, target: s.id, animated: true }))),
    [steps],
  )

  const selected = steps.find((s) => s.id === selectedId)

  const setStepModel = (id, choice, overridden) =>
    setSteps((prev) => prev.map((s) => (s.id !== id ? s : {
      ...s,
      model: choice.model,
      company: choice.host ?? s.company,
      score: choice.score,
      threshold: choice.threshold ?? s.threshold,
      meets_need: choice.meets_need ?? (choice.score != null && choice.score >= s.threshold),
      impact: choice.impact,
      overridden,
      tool: null, // a picked model means the step runs on AI
    })))

  // Any model, priced by the engine for this step.
  const pickModel = async (model) => {
    if (!selected) return
    setBusy(true)
    try {
      const choice = await tryModel(selected, model, priority)
      setStepModel(selected.id, choice, model !== selected.recommended.model)
      setError(null)
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }
  const backToPick = () => setStepModel(selected.id, selected.recommended, false)

  // A chat message → the assistant agent; its changes replace the steps (re-priced by the engine).
  const sendChat = async (text) => {
    const conversation = chat.map(({ role, text: t }) => ({ role, text: t }))
    setChat((c) => [...c, { role: 'user', text }])
    setChatBusy(true)
    try {
      const r = await assistant(text, steps, priority, conversation)
      setChat((c) => [...c, { role: 'assistant', text: r.reply, trace: r.trace, cost: r.cost }])
      setSteps(r.steps.map((x, i) => ({ ...x, id: `s${i + 1}`, after: i ? [`s${i}`] : [] })))
      setPriority(r.priority)
      setSelectedId(null)
    } catch (err) {
      setChat((c) => [...c, { role: 'assistant', text: err.message, error: true }])
    } finally {
      setChatBusy(false)
    }
  }
  const useAI = () => setSteps((prev) => prev.map((s) => (s.id === selected.id ? asAI(s) : s)))
  const useTool = () => setSteps((prev) => prev.map((s) => (s.id === selected.id ? asFunction(s, s.suggestedTool) : s)))

  const t = evaluation?.totals
  const allBaselines = evaluation?.baselines ?? []
  const b = allBaselines[Math.min(baselineIdx, allBaselines.length - 1)]
  const pct = (key) => (t && b && b[key].mean ? Math.round((1 - t[key].mean / b[key].mean) * 100) : null)
  const saved = pct(pr.key)
  const sign = (v) => (v >= 0 ? `−${v}%` : `+${-v}%`)
  const below = steps.filter((s) => !s.meets_need).length
  const baselineName = (x) => (x.name === 'Best single model' ? 'the best single model' : x.name === 'Baseline' ? 'the baseline' : x.name)

  return (
    <div className={`app stage-${stage}`}>
      <div className="sky" aria-hidden="true" />

      {stage === 'home' && <Home onPlan={() => { setError(null); setStage('request') }} onWrapped={() => { setError(null); setStage('wrapped') }} />}

      {stage === 'request' && (
        <main className="intro">
          <Brand onHome={goHome} />
          <h1>Tell us the work. We keep the best models’ quality, at a fraction of the cost.</h1>
          <form className="ask" onSubmit={buildPlan}>
            <label>
              <span>What do you want AI to do?</span>
              <textarea value={request.task} onChange={(e) => setRequest({ ...request, task: e.target.value })} placeholder="Summarise my physics course for the exam, make a quiz from it, correct the answers" rows={2} required />
            </label>
            <div className="ask-row">
              <label>
                <span>Who are you?</span>
                <input value={request.who} onChange={(e) => setRequest({ ...request, who: e.target.value })} placeholder="A teacher" />
              </label>
              <label>
                <span>Anything that matters? (optional)</span>
                <input value={request.priorities} onChange={(e) => setRequest({ ...request, priorities: e.target.value })} placeholder="It's for a graded exam" />
              </label>
            </div>
            <button className="primary" disabled={busy}>{busy ? 'Planning your work…' : 'Plan my work'}</button>
            {error && <p className="error" role="alert">{error}</p>}
          </form>
          <button className="ghost wrapped-link" onClick={() => { setError(null); setStage('wrapped') }}>Or see what your past AI use cost: AI Wrapped</button>
        </main>
      )}
      {stage === 'request' && <BuildingFlow />}

      {stage === 'wrapped' && <Wrapped onHome={goHome} onBack={() => setStage('request')} />}

      {stage === 'working' && <AgentsAtWork log={result?.agent_log ?? null} onDone={showPlan} onCancel={cancelPlan} onHome={() => { cancelPlan(); goHome() }} />}

      {stage === 'workflow' && (
        <>
          <header className="bar">
            <Brand onHome={goHome} />
            <PrioritySwitch value={priority} onChange={changePriority} disabled={busy} />
            <div className="bar-actions">
              <button className="primary ask-toggle" onClick={() => setChatOpen((o) => !o)} aria-expanded={chatOpen}>Ask GreenFlow</button>
              <button className="ghost log-toggle" onClick={() => setLogOpen((o) => !o)} aria-expanded={logOpen}>How this plan was made</button>
            </div>
          </header>

          {error && <p className="error toast" role="alert">{error}</p>}

          <section className="flow" aria-label="Your workflow">
            <ReactFlow nodes={nodes} edges={edges} nodeTypes={nodeTypes} onNodeClick={(_, n) => setSelectedId(n.id)} onPaneClick={() => setSelectedId(null)} fitView fitViewOptions={{ padding: 0.2 }} proOptions={{ hideAttribution: true }} colorMode="light">
              <Background variant="dots" gap={22} size={1.6} color="#cbc3ae" />
              <Controls showInteractive={false} />
            </ReactFlow>
          </section>

          <aside className="side" aria-label="Your world">
            {saved !== null && (
              <div className="headline-saving">
                <strong>{sign(saved)}</strong>
                <span>
                  {pr.word}
                  {priority === 'balanced' && <> · {sign(pct('co2_g'))} CO₂ · {sign(pct('water_ml'))} water</>}
                  {' '}compared with {baselineName(b)}.{' '}
                  {below ? `${below} step${below > 1 ? 's are' : ' is'} below the bar you set by hand.` : 'Every step stays within 3 points of the best model.'}
                  {b.steps_meeting_need != null && b.steps_meeting_need < steps.length && (
                    <em> {b.name === 'Best single model' ? 'That model' : b.name} only reaches that quality on {b.steps_meeting_need}/{steps.length} steps.</em>
                  )}
                </span>
              </div>
            )}
            {allBaselines.length > 1 && (
              <label className="compare-with">
                <span>Compare with</span>
                <select value={Math.min(baselineIdx, allBaselines.length - 1)} onChange={(e) => setBaselineIdx(+e.target.value)}>
                  {allBaselines.map((x, i) => <option key={x.label} value={i}>{x.name}</option>)}
                </select>
              </label>
            )}
            <div className="world-card">
              <World totals={t} baseline={b} steps={steps} />
            </div>
          </aside>

          {selected && (
            <aside className="drawer" aria-label={`Edit ${selected.title}`}>
              <button className="close" onClick={() => setSelectedId(null)} aria-label="Close">×</button>
              <h2>{selected.title}</h2>
              <p className="why">{selected.why}</p>
              {selected.tool ? (
                <div className="no-ai-box">
                  <p><b>No AI needed.</b> The planning agent found that a plain tool does this step exactly, for almost no energy.</p>
                  <p className="tool-line">{selected.tool.name}: <code>{selected.tool.how}</code></p>
                  <button className="ghost" onClick={useAI}>Use AI anyway ({selected.recommended.model})</button>
                </div>
              ) : (
                <>
                  <p className="need">
                    {selected.model} scores <b>{selected.score ?? 'no score'}</b>; the bar (best model minus 3 points) is <b>{selected.threshold}</b>.
                  </p>
                  {selected.suggestedTool && (
                    <button className="ghost" onClick={useTool}>Do it without AI ({selected.suggestedTool.name})</button>
                  )}
                </>
              )}
              {!selected.meets_need && <p className="alt-warn">More than 3 points below the best model for this step.</p>}

              {selected.overridden && (
                <div className="vs-pick">
                  <h3>Compared with GreenFlow’s pick ({selected.recommended.model})</h3>
                  <dl>
                    <div><dt>Energy</dt><dd>{delta(selected.impact.energy_wh.mean - selected.recommended.impact.energy_wh.mean, 'Wh')}</dd></div>
                    <div><dt>CO₂</dt><dd>{delta(selected.impact.co2_g.mean - selected.recommended.impact.co2_g.mean, 'g')}</dd></div>
                    <div><dt>Water</dt><dd>{delta(selected.impact.water_ml.mean - selected.recommended.impact.water_ml.mean, 'mL')}</dd></div>
                    <div><dt>Quality</dt><dd>{selected.score == null || selected.recommended.score == null ? 'no score' : `${selected.score - selected.recommended.score >= 0 ? '+' : '−'}${Math.abs(Math.round((selected.score - selected.recommended.score) * 10) / 10)} pts`}</dd></div>
                  </dl>
                  <button className="ghost" onClick={backToPick}>Back to GreenFlow’s pick</button>
                </div>
              )}

              {selected.alternatives.length > 0 && (
                <>
                  <h3>Close alternatives</h3>
                  <ul className="alts">
                    {selected.alternatives.filter((a) => a.model !== selected.model).map((a) => (
                      <li key={a.model}>
                        <button onClick={() => pickModel(a.model)} disabled={busy} className="alt">
                          <span className="alt-name">{a.model}</span>
                          <span className="alt-meta">score {a.score}, {fmtQty(a.co2_g, 'g')} CO₂, {fmtQty(a.energy_wh, 'Wh')}</span>
                        </button>
                      </li>
                    ))}
                  </ul>
                </>
              )}
              <ModelPicker step={selected} onPick={pickModel} busy={busy} />
            </aside>
          )}

          {chatOpen && <Chat messages={chat} onSend={sendChat} busy={chatBusy} onClose={() => setChatOpen(false)} />}

          {logOpen && (
            <aside className="log" aria-label="How this plan was made">
              <button className="close" onClick={() => setLogOpen(false)} aria-label="Close">×</button>
              <h2>How this plan was made</h2>
              <ol>
                {result.agent_log.map((l, i) => <TraceLine key={i} line={l} />)}
              </ol>
              <p className="cost">
                Planning this cost {fmtQty(result.agent_footprint.energy_wh, 'Wh')}, {fmtQty(result.agent_footprint.co2_g, 'g')} of CO₂ and {fmtQty(result.agent_footprint.water_ml, 'mL')} of water, already counted from the dataset.
              </p>
            </aside>
          )}
        </>
      )}

    </div>
  )
}

function PrioritySwitch({ value, onChange, disabled }) {
  return (
    <div className="priority" role="radiogroup" aria-label="What to save first">
      <span>Save first</span>
      {PRIORITIES.map((p) => (
        <button key={p.id} type="button" role="radio" aria-checked={value === p.id} disabled={disabled} className={`prio-${p.id}`} onClick={() => value !== p.id && onChange(p.id)}>
          {p.label}
        </button>
      ))}
    </div>
  )
}
