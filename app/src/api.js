// One place for every backend call, and the only file that knows the backend's JSON shapes.
// Everything is converted here into the shapes the interface uses (see mock.json).
//
// Real API: calls /api/... on the same address. In dev, Vite forwards /api to http://localhost:8000
// (vite.config.js); with `python run.py` the backend serves the app itself.
// Mock data: add ?mock to the URL, or set VITE_MOCK=1, to run without the backend.
import mock from './mock.json'

const MOCK = import.meta.env.VITE_MOCK === '1' || new URLSearchParams(location.search).has('mock')
const wait = (ms) => new Promise((r) => setTimeout(r, ms))

// 502/503/504 come from the dev proxy when the Python backend is down or restarting.
const serverDown = (status) => (status >= 502 && status <= 504
  ? "Couldn't reach the GreenFlow server (it may be restarting). Try again in a few seconds."
  : `The server answered ${status}.`)

async function call(path, body) {
  const res = await fetch(`/api${path}`, body === undefined ? undefined : {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!res.ok) {
    let detail = serverDown(res.status)
    try { detail = (await res.json()).detail ?? detail } catch { /* not JSON */ }
    throw new Error(typeof detail === 'string' ? detail : 'The server rejected the request.')
  }
  return res.json()
}

// ---------- shape converters (backend → interface)

const pair = (mean, std) => ({ mean: mean ?? 0, std: std ?? 0 })
const impact = (i) => ({
  energy_wh: pair(i.energy_wh, i.energy_std),
  co2_g: pair(i.carbon_g, i.carbon_std),
  water_ml: pair(i.water_ml, i.water_std),
})
const flat = (i) => ({ energy_wh: i.energy_wh, co2_g: i.carbon_g, water_ml: i.water_ml })
const round = (v) => (v == null ? null : Math.round(v * 10) / 10)

// A model option for a step, as the edit drawer shows it.
function option(c) {
  return {
    model: c.model,
    host: c.host,
    score: round(c.score),
    threshold: round(c.threshold),
    meets_need: c.meets_need,
    impact: impact(c.impact),
    ...flat(c.impact),
  }
}

// A step done without AI (a spreadsheet, a script…): no model, impact taken as ~0.
const ZERO = impact({})
export const NO_AI = 'No AI'

// Fields that make a step run on a plain tool, or back on its AI pick.
export const asFunction = (s, tool) => ({ ...s, tool, model: NO_AI, company: tool.name, score: null, meets_need: true, impact: ZERO, overridden: false })
export const asAI = (s) => ({ ...s, tool: null, model: s.recommended.model, company: s.recommended.host, score: s.recommended.score, meets_need: s.recommended.meets_need, impact: s.recommended.impact, overridden: false })

function step(s, i) {
  const c = option(s.choice)
  const base = {
    id: `s${i + 1}`,
    after: i ? [`s${i}`] : [], // the backend plans a simple sequence
    title: s.title,
    why: s.why,
    labels: s.labels,
    say_less_prompt: s.say_less_prompt,
    model: c.model,
    company: c.host,
    score: c.score,
    threshold: c.threshold,
    meets_need: c.meets_need,
    impact: c.impact,
    alternatives: s.alternatives.map(option),
    recommended: c, // GreenFlow's pick: what a hand-picked model is compared with, and "Back to GreenFlow's pick"
    overridden: false,
    tool: null,
    suggestedTool: s.tool ?? null, // the agent's "no AI needed" suggestion, kept for "Back to the tool"
    raw: s, // the backend's own step, sent back unchanged when needed
  }
  return s.tool ? asFunction(base, s.tool) : base
}

// Three baselines; drop repeats (the best single model is sometimes GPT-5 mini).
function baselines(list) {
  const seen = new Set()
  return list
    .filter((b) => !seen.has(b.model) && seen.add(b.model))
    .map((b) => ({
      name: b.name,
      label: b.name === b.model ? `${b.model} for every step, long answers` : `${b.name} (${b.model}) for every step, long answers`,
      steps_meeting_need: b.steps_meeting_need,
      ...impact(b.impact),
    }))
}

const log = (events) => events.map((e) => ({ who: e.agent[0].toUpperCase() + e.agent.slice(1), text: e.message, kind: e.kind ?? null }))

// ---------- the calls the interface makes

// The request goes straight to the planner: no questions screen. The Planner reads how serious and
// how long the work is from the request itself.
export async function plan(request, priority = 'energy') {
  if (MOCK) return wait(600).then(() => ({ ...mock.plan, steps: mock.plan.steps.map((x) => ({ ...x, recommended: { ...x }, overridden: false })), baselines: [mock.plan.baseline] }))
  const r = await call('/plan', {
    who: request.who || 'Someone',
    task: request.priorities ? `${request.task}
What matters: ${request.priorities}.` : request.task,
    priority,
  })
  return {
    steps: r.steps.map(step),
    baselines: baselines(r.baselines),
    agent_log: log(r.agent_log),
    agent_footprint: flat(r.planning_footprint),
    break_even_runs: r.break_even_runs,
  }
}

// New priority → the engine re-picks each step's model (no AI call). Ids and links are kept.
export async function rebuild(steps, priority) {
  if (MOCK) return steps
  const r = await call('/rebuild', {
    steps: steps.map((s) => ({ title: s.title, why: s.why, say_less_prompt: s.say_less_prompt, labels: s.labels, tool: s.tool })),
    priority,
  })
  return r.steps.map((x, i) => ({ ...step(x, i), id: steps[i].id, after: steps[i].after, suggestedTool: steps[i].suggestedTool }))
}

// Every model the dataset has at a given answer length, for the "Change model" list.
const modelLists = {}
export function models(length) {
  if (MOCK) return Promise.resolve(mock.plan.steps.flatMap((x) => [x, ...x.alternatives]).map((x) => ({ model: x.model, host: x.company ?? x.host })))
  return (modelLists[length] ??= call(`/models?length=${encodeURIComponent(length)}`))
}

// Price one model on one step (scale 1) through the engine.
export async function tryModel(s, model, priority = 'energy') {
  if (MOCK) {
    const alt = s.alternatives.find((a) => a.model === model) ?? s.recommended
    return { ...alt, impact: alt.impact ?? s.impact }
  }
  const r = await call('/evaluate', { steps: [{ labels: s.labels, model }], priority, scale: 1 })
  return option(r.per_step[0])
}

// On every edit: the engine only (no AI call), answers in well under a second.
export async function evaluate(steps, scale = 1, priority = 'energy') {
  if (MOCK) return mockEvaluate(steps, scale)
  const r = await call('/evaluate', {
    steps: steps.map((s) => ({ labels: s.labels, model: s.tool ? null : s.model })),
    priority,
    scale,
  })
  return { totals: impact(r.totals), baselines: baselines(r.baselines), per_step: r.per_step.map(option) }
}

// Fake engine for ?mock: sums the per-step numbers already in the steps.
function mockEvaluate(steps, scale) {
  const sum = (key) => {
    const mean = steps.reduce((a, s) => a + s.impact[key].mean, 0) * scale
    const std = Math.sqrt(steps.reduce((a, s) => a + s.impact[key].std ** 2, 0)) * scale
    return { mean, std }
  }
  const b = mock.plan.baseline
  const scaleB = (v) => ({ mean: v.mean * scale, std: v.std * scale })
  return {
    totals: { energy_wh: sum('energy_wh'), co2_g: sum('co2_g'), water_ml: sum('water_ml') },
    baselines: [{ ...b, name: 'Baseline', energy_wh: scaleB(b.energy_wh), co2_g: scaleB(b.co2_g), water_ml: scaleB(b.water_ml) }],
  }
}

// ---------- Chat assistant

// One chat message. The assistant (a ReAct agent over the engine) answers from engine facts and may
// change the plan; the steps come back in full, re-priced. `conversation`: earlier {role, text}.
export async function assistant(message, steps, priority, conversation) {
  if (MOCK) return wait(700).then(() => ({ reply: 'Mock mode: the assistant needs the backend.', steps, priority, trace: [], cost: null }))
  const r = await call('/assistant', {
    message,
    steps: steps.map((s) => ({ ...s.raw, tool: s.tool ?? null })),
    priority,
    conversation,
  })
  return {
    reply: r.reply,
    priority: r.priority,
    steps: r.steps.map((x, i) => ({ ...step(x, i), suggestedTool: x.tool ?? steps[i]?.suggestedTool ?? null })),
    trace: log(r.agent_log),
    cost: r.cost ? flat(r.cost) : null,
  }
}

// ---------- AI Wrapped

// A chat export (conversations.json) → the Wrapped cards. The file is read by the backend and never
// stored. Without consent no AI reads the conversations: only the footprint of what was really used.
// Streams the agents' steps as they happen: onEvent({who, text}) for each line, then the cards.
export async function wrapped(file, consent, onEvent = () => {}) {
  if (MOCK) return mockStream(consent, onEvent)
  const form = new FormData()
  form.append('file', file)
  form.append('consent', consent ? 'true' : 'false')
  let res
  try {
    res = await fetch('/api/wrapped/stream', { method: 'POST', body: form })
  } catch {
    throw new Error('Couldn’t reach the GreenFlow server. Start it with python run.py, then try again.')
  }
  if (!res.ok || !res.body) throw new Error(serverDown(res.status))
  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader()
  let buffer = ''
  for (;;) {
    const { value, done } = await reader.read()
    if (done) break
    buffer += value
    const parts = buffer.split('\n')
    buffer = parts.pop()
    for (const part of parts) {
      if (!part.trim()) continue
      const line = JSON.parse(part)
      if (line.type === 'event') onEvent(log([line])[0])
      if (line.type === 'error') throw new Error(line.detail)
      if (line.type === 'result') return wrappedCards(line.data)
    }
  }
  throw new Error('The connection closed before the cards were ready. Try again.')
}

function wrappedCards(r) {
  const c = r.cards
  return {
    total: impact(c.total),
    phone_charges: c.equivalents.phone_charges,
    most_expensive: c.most_expensive && { title: c.most_expensive.title, impact: impact(c.most_expensive.impact) },
    habits: c.habits,
    profile: c.profile,
    saveable_pct: c.saveable_pct,
    smart: r.smart && impact(r.smart),
    labelling: r.labelling_footprint && flat(r.labelling_footprint),
    counts: r.counts,
    findings: c.findings ?? [],
    next_time: c.next_time ?? null,
    agent_log: log(r.agent_log ?? []),
  }
}

// ?mock: replays the sample log with pauses, like a real run.
async function mockStream(consent, onEvent) {
  const data = mockWrapped(consent)
  const lines = [{ who: 'Engine', text: 'Opened your export: 102 conversations, 204 answers.' },
    { who: 'Engine', text: 'Priced every answer on the dataset snapshot of its own day: 412 Wh in all.' }, ...data.agent_log]
  for (const l of lines) { await wait(700); onEvent(l) }
  await wait(500)
  return data
}

function mockWrapped(consent) {
  const i = (e, c, w) => impact({ energy_wh: e, carbon_g: c, water_ml: w, energy_std: e * 0.2, carbon_std: c * 0.2, water_std: w * 0.2 })
  return {
    total: i(412, 128, 1530),
    phone_charges: 27.5,
    most_expensive: { title: 'Debugging the payment webhook', impact: i(38, 11.8, 141) },
    habits: consent
      ? ['42% of your simple requests went to Opus, the heaviest Claude model', '35% of the answers were longer than the task needed']
      : ['48% of the answers were over 1,000 tokens'],
    profile: consent ? 'The Overkiller' : 'The Novelist',
    saveable_pct: consent ? 61.3 : null,
    smart: consent ? i(159, 47, 560) : null,
    labelling: consent ? { energy_wh: 3.2, co2_g: 0.74, water_ml: 4.4 } : null,
    counts: { conversations: 102, synthetic: 100, estimated: 102, skipped: 0 },
    findings: consent ? [
      { headline: 'Opus on everyday work', detail: 'Opus wrote 19% of your energy on tasks a lighter model clears; switching saves 38% on them.' },
      { headline: 'Your debugging chats are the heaviest', detail: 'Debug my code alone made 3% of your energy; o4-mini (high) would save 55%.' },
    ] : [],
    next_time: consent ? { title: 'Write a report section', original: 'Write the introduction of my report on Sfax', say_less_prompt: 'Write the introduction of my report on Sfax. One paragraph, no preamble.', model: 'Claude 4.5 Sonnet', saved_pct: 49.2 } : null,
    agent_log: consent ? [
      { who: 'Labeller', text: 'Labelled 102 conversations: what each one really needed.' },
      { who: 'Analyst', text: 'I need to find the top energy-consuming conversations first.' },
      { who: 'Engine', text: '“Debug my code” leads (2.8% of your energy); the top 5 make 12.7%.' },
      { who: 'Analyst', text: 'I will read conversation 12 to check its content and labels.' },
      { who: 'Engine', text: '“Write a report section”: Claude 4.1 Opus, 61.84 Wh; Claude 4.5 Sonnet would save 49.2%.' },
    ] : [],
  }
}
