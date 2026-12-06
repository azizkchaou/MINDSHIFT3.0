import { useEffect, useState } from 'react'
import { fmtQty } from './format.js'

// The living world: ONE scene that transforms when you compare. Each effect is sized by the real
// ratio between your plan and the baseline (the heavier side of each resource is 1):
//   CO2    → the sky turns grey and hides the sun; more smoke leaves the chimneys
//   Energy → more sparks race along the power line
//   Water  → the water held by the roots drops, the grass dries and the soil cracks
//   All    → the tree loses leaves as the total footprint grows
// Nothing ever stops moving; with prefers-reduced-motion the scene changes without motion.

const W = 1600
const H = 620
const GROUND = 418
const X0 = -2400
const X1 = 4000
const TREE_X = 1080

const rand = (i) => {
  const x = Math.sin(i * 127.1 + 311.7) * 43758.5453
  return x - Math.floor(x)
}
const clamp01 = (v) => Math.max(0, Math.min(1, v))

// ---------- tree
const BRANCHES = []
const TIPS = []
let seed = 1
function grow(x, y, angle, len, width, depth) {
  const x2 = x + Math.cos(angle) * len
  const y2 = y + Math.sin(angle) * len
  BRANCHES.push({ x, y, x2, y2, width })
  if (depth === 0) {
    TIPS.push({ x: x2, y: y2 })
    return
  }
  const spread = 0.38 + rand(seed++) * 0.22
  const kids = depth > 5 ? 2 : rand(seed++) > 0.35 ? 2 : 3
  for (let k = 0; k < kids; k++) {
    const t = kids === 2 ? (k ? 1 : -1) : k - 1
    const a = angle + t * spread + (rand(seed++) - 0.5) * 0.3
    grow(x2, y2, a, len * (0.72 + rand(seed++) * 0.1), width * 0.68, depth - 1)
  }
}
grow(TREE_X, GROUND, -Math.PI / 2, 98, 24, 7)

const GREENS = ['#4f8a3c', '#6fae55', '#86bd5f', '#3d7a3a', '#5e9c47']
const AUTUMN = ['#c9762f', '#b5483a', '#d9a93a', '#9a5a2a', '#e39b4f']
const LEAVES = TIPS.flatMap((t, i) =>
  [0, 1, 2].map((j) => {
    const k = i * 3 + j
    return {
      x: t.x + (rand(k + 50) - 0.5) * 44,
      y: t.y + (rand(k + 90) - 0.5) * 38,
      rot: rand(k + 130) * 360,
      green: GREENS[k % GREENS.length],
      dead: AUTUMN[k % AUTUMN.length],
      gx: TREE_X - 330 + rand(k + 170) * 660, // where it lands on the grass
      gy: GROUND - 3 + rand(k + 210) * 10,
      grot: rand(k + 250) * 360 + 360,
    }
  }),
)
// Leaves fall in a scattered order.
const FALL_RANK = new Array(LEAVES.length)
LEAVES.map((_, i) => i).sort((a, b) => rand(a + 999) - rand(b + 999)).forEach((leaf, rank) => { FALL_RANK[leaf] = rank })
const MAX_FALLEN = Math.floor(LEAVES.length * 0.85)
const FLUTTER_EVERY = 32
const LEAF_PATH = 'M-9 0 C-4 -6 4 -6 9 0 C4 6 -4 6 -9 0Z'
const ROOTS = [
  `M${TREE_X} 428 C${TREE_X - 20} 470 ${TREE_X - 70} 500 ${TREE_X - 130} 540`,
  `M${TREE_X} 428 C${TREE_X + 20} 480 ${TREE_X + 70} 510 ${TREE_X + 140} 535`,
  `M${TREE_X} 430 C${TREE_X - 2} 480 ${TREE_X - 8} 530 ${TREE_X - 20} 580`,
  `M${TREE_X} 430 C${TREE_X - 50} 450 ${TREE_X - 120} 460 ${TREE_X - 190} 490`,
  `M${TREE_X} 430 C${TREE_X + 50} 450 ${TREE_X + 120} 458 ${TREE_X + 190} 488`,
  `M${TREE_X - 60} 495 C${TREE_X - 80} 515 ${TREE_X - 95} 545 ${TREE_X - 100} 570`,
  `M${TREE_X + 60} 498 C${TREE_X + 85} 520 ${TREE_X + 95} 548 ${TREE_X + 92} 575`,
]
const CRACKS = Array.from({ length: 14 }, (_, i) => {
  const x = 520 + rand(i + 900) * 1000
  return `M${x} ${GROUND + 8} l${(rand(i + 920) - 0.5) * 30} 14 l${(rand(i + 940) - 0.5) * 24} 12 l${(rand(i + 960) - 0.5) * 20} 10`
})

// ---------- factories, power line, houses
const FACTORIES = [
  { x: 455, w: 130, h: 118 },
  { x: 595, w: 150, h: 150 },
  { x: 755, w: 105, h: 100 },
]
const CHIMNEYS = [
  { x: 482, top: 214 },
  { x: 640, top: 176 },
  { x: 790, top: 240 },
]
const MAX_PUFFS = 26
const SMOKE_S = 6
const CABLE = { p0: [866, 300], c: [1090, 380], p2: [1408, 316] }
const CABLE_D = `M${CABLE.p0} Q${CABLE.c} ${CABLE.p2}`
const cableAt = (t) => [0, 1].map((k) => (1 - t) ** 2 * CABLE.p0[k] + 2 * (1 - t) * t * CABLE.c[k] + t ** 2 * CABLE.p2[k])
const MAX_SPARKS = 30
const SPARK_S = 4
const HOUSES = [
  { x: 1400, w: 58, h: 52 },
  { x: 1466, w: 50, h: 70 },
  { x: 1524, w: 56, h: 46 },
]

// ---------- the water held by the roots
const LENS = { cx: TREE_X, cy: 528, rx: 240, ry: 64 }
const LENS_TOP = LENS.cy - LENS.ry + 6
const LENS_DEPTH = 2 * LENS.ry - 14

function useReducedMotion() {
  const query = '(prefers-reduced-motion: reduce)'
  const [reduced, setReduced] = useState(() => typeof matchMedia !== 'undefined' && matchMedia(query).matches)
  useEffect(() => {
    const m = matchMedia(query)
    const on = () => setReduced(m.matches)
    m.addEventListener('change', on)
    return () => m.removeEventListener('change', on)
  }, [])
  return reduced
}

// A world state from how heavy each resource is (0 = nothing, 1 = the heavier of the two sides).
function stateOf(s) {
  const overall = (s.co2 + s.energy + s.water) / 3
  return {
    smog: 0.9 * s.co2 ** 1.6,
    puffs: Math.max(2, Math.round(MAX_PUFFS * s.co2)),
    sparks: Math.max(2, Math.round(MAX_SPARKS * s.energy)),
    water: 1 - 0.92 * s.water, // share of the reserve still there
    dry: clamp01((s.water - 0.45) / 0.55),
    fallen: Math.round(MAX_FALLEN * overall ** 1.4),
  }
}
const CALM = stateOf({ co2: 0.1, energy: 0.1, water: 0.05 })

function Landscape({ state, reduced }) {
  const { puffs, sparks, water, dry, fallen } = state
  const level = LENS_TOP + (1 - water) * LENS_DEPTH
  const perChimney = Math.max(1, Math.ceil(puffs / CHIMNEYS.length))
  return (
    <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="xMidYMax meet" className="landscape" aria-hidden="true">
      <defs>
        <linearGradient id="soil" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#6d5138" />
          <stop offset="0.35" stopColor="#574030" />
          <stop offset="1" stopColor="#3b2c22" />
        </linearGradient>
        <linearGradient id="water" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#5fb3d2" />
          <stop offset="1" stopColor="#1f5f7d" />
        </linearGradient>
        <radialGradient id="smoke">
          <stop offset="0" stopColor="#7d8487" />
          <stop offset="1" stopColor="#7d8487" stopOpacity="0" />
        </radialGradient>
        <radialGradient id="spark">
          <stop offset="0" stopColor="#fff6c8" />
          <stop offset="0.35" stopColor="#f2c14e" />
          <stop offset="1" stopColor="#f2c14e" stopOpacity="0" />
        </radialGradient>
        <clipPath id="lens"><ellipse cx={LENS.cx} cy={LENS.cy} rx={LENS.rx} ry={LENS.ry} /></clipPath>
      </defs>

      {/* hills: they lose their green as the land dries */}
      <path d={`M${X0} 320 C-1400 270 -900 300 -500 310 C-250 280 -120 300 0 330 C200 280 380 300 560 320 C760 260 980 250 1180 300 C1340 270 1480 280 ${W} 300 C2000 260 2500 300 ${X1} 290 L${X1} ${GROUND} L${X0} ${GROUND}Z`} className="hill" style={{ fill: dry > 0.3 ? '#bdb89a' : '#a9c6b6' }} />
      <path d={`M${X0} 365 C-1300 340 -800 370 -400 360 C-200 345 -90 360 0 370 C240 330 420 360 640 365 C860 330 1060 340 1280 360 C1420 345 1520 350 ${W} 355 C2100 330 2700 370 ${X1} 350 L${X1} ${GROUND} L${X0} ${GROUND}Z`} className="hill" style={{ fill: dry > 0.3 ? '#b3a978' : '#8fb79a' }} />

      {/* smoke */}
      <g>
        {Array.from({ length: puffs }, (_, i) => {
          const ch = CHIMNEYS[i % CHIMNEYS.length]
          const phase = Math.floor(i / CHIMNEYS.length) / perChimney
          const drift = 40 + rand(i + 700) * 60
          return (
            <circle key={i} className="puff" cx={ch.x + 10} cy={ch.top} r="18" fill="url(#smoke)"
              style={{ animationDelay: `${-phase * SMOKE_S}s`, '--drift': `${drift}px`, '--sx': `${drift * phase}px`, '--sy': `${-230 * phase}px`, '--ss': 0.6 + 1.8 * phase }} />
          )
        })}
      </g>

      {/* factories */}
      {CHIMNEYS.map((c, i) => (
        <g key={i}>
          <rect x={c.x} y={c.top} width="20" height={GROUND - c.top} fill="#7a6a5c" />
          <rect x={c.x - 2} y={c.top} width="24" height="8" fill="#5d4f44" />
          <rect x={c.x} y={c.top + 22} width="20" height="7" fill="#c9b9a2" opacity="0.7" />
        </g>
      ))}
      {FACTORIES.map((f, i) => {
        const teeth = Math.floor(f.w / 30)
        const roof = Array.from({ length: teeth }, () => `l${f.w / teeth} -18 l0 18`).join(' ')
        return (
          <g key={i}>
            <path d={`M${f.x} ${GROUND - f.h} ${roof}Z`} fill="#6b5c50" />
            <rect x={f.x} y={GROUND - f.h} width={f.w} height={f.h} fill={i % 2 ? '#857263' : '#917d6c'} />
            {Array.from({ length: Math.floor(f.w / 26) }, (_, w) => (
              <rect key={w} x={f.x + 10 + w * 26} y={GROUND - f.h + 22} width="14" height="20" rx="2" fill="#f2c14e" opacity="0.6" />
            ))}
            <rect x={f.x + f.w / 2 - 12} y={GROUND - 40} width="24" height="40" fill="#5d4f44" />
          </g>
        )
      })}

      {/* power line */}
      <path d={`M${CABLE.p0[0]} ${GROUND} L${CABLE.p0[0]} ${CABLE.p0[1] - 8} M${CABLE.p0[0] - 14} ${CABLE.p0[1]} L${CABLE.p0[0] + 14} ${CABLE.p0[1]}`} stroke="#4b4f52" strokeWidth="4" />
      <path d={`M${CABLE.p2[0]} ${GROUND} L${CABLE.p2[0]} ${CABLE.p2[1] - 8} M${CABLE.p2[0] - 14} ${CABLE.p2[1]} L${CABLE.p2[0] + 14} ${CABLE.p2[1]}`} stroke="#4b4f52" strokeWidth="4" />
      <path d={CABLE_D} stroke="#3b3f42" strokeWidth="2.5" fill="none" />
      <g fill="url(#spark)">
        {Array.from({ length: sparks }, (_, i) => {
          const t = i / sparks
          if (reduced) {
            const [x, y] = cableAt(t)
            return <circle key={i} cx={x} cy={y} r="9" />
          }
          return (
            <circle key={i} r="9">
              <animateMotion dur={`${SPARK_S}s`} begin={`${-t * SPARK_S}s`} repeatCount="indefinite" path={CABLE_D} />
            </circle>
          )
        })}
      </g>

      {/* houses */}
      {HOUSES.map((h, i) => (
        <g key={i}>
          <path d={`M${h.x - 4} ${GROUND - h.h} L${h.x + h.w / 2} ${GROUND - h.h - 24} L${h.x + h.w + 4} ${GROUND - h.h}Z`} fill="#8a4f3c" />
          <rect x={h.x} y={GROUND - h.h} width={h.w} height={h.h} fill={i % 2 ? '#e3d6bd' : '#efe4cc'} />
          <rect x={h.x + 10} y={GROUND - h.h + 12} width="12" height="14" rx="1" fill="#f2c14e" className="house-light" style={{ animationDelay: `${-i * 1.3}s` }} />
          <rect x={h.x + h.w - 22} y={GROUND - h.h + 12} width="12" height="14" rx="1" fill="#f2c14e" className="house-light" style={{ animationDelay: `${-i * 0.7 - 0.4}s` }} />
        </g>
      ))}

      {/* the slab: soil, grass that yellows, cracks that open */}
      <rect x={X0} y={GROUND} width={X1 - X0} height={H - GROUND + 400} fill="url(#soil)" />
      <rect x={X0} y={GROUND - 6} width={X1 - X0} height="14" className="grass" style={{ fill: dry > 0.5 ? '#b49a4e' : dry > 0.15 ? '#8f9a47' : '#5f9548' }} />
      <rect x={X0} y={GROUND + 6} width={X1 - X0} height="5" fill="#3e6b34" className="grass-edge" style={{ opacity: 1 - dry }} />
      <g className="cracks" style={{ opacity: dry }}>
        {CRACKS.map((d, i) => <path key={i} d={d} stroke="#2a1d14" strokeWidth="2.2" fill="none" strokeLinecap="round" />)}
      </g>

      {/* the water held by the roots */}
      <ellipse cx={LENS.cx} cy={LENS.cy} rx={LENS.rx + 6} ry={LENS.ry + 5} fill="#3a2a1f" />
      <g clipPath="url(#lens)">
        <rect x={LENS.cx - LENS.rx} y={LENS.cy - LENS.ry} width={LENS.rx * 2} height={LENS.ry * 2} fill="#4a3627" />
        <g className="water-body" style={{ transform: `translateY(${level - LENS_TOP}px)` }}>
          <rect x={LENS.cx - LENS.rx} y={LENS_TOP} width={LENS.rx * 2} height={LENS.ry * 2} fill="url(#water)" />
          <path className="ripple" d={`M${LENS.cx - LENS.rx - 80} ${LENS_TOP} ${Array.from({ length: 16 }, () => 'q20 -5 40 0 t40 0').join(' ')} V${LENS_TOP + 6} H${LENS.cx - LENS.rx - 80}Z`} fill="#bfe6f2" opacity="0.75" />
        </g>
      </g>
      {ROOTS.map((d, i) => <path key={i} d={d} stroke="#3d2b1e" strokeWidth={6.5 - i * 0.6} fill="none" strokeLinecap="round" />)}

      {/* tree: sways; leaves turn and fall as the footprint grows, and fly back when it shrinks */}
      <g className="sway">
        {BRANCHES.map((b, i) => (
          <line key={i} x1={b.x} y1={b.y} x2={b.x2} y2={b.y2} stroke="#4e3a2b" strokeWidth={Math.max(1.2, b.width)} strokeLinecap="round" />
        ))}
      </g>
      {LEAVES.map((l, i) => {
        const rank = FALL_RANK[i]
        const down = rank < fallen
        return (
          <g key={i} className="leaf-slot"
            style={{
              transform: down ? `translate(${l.gx}px, ${l.gy}px) rotate(${l.grot}deg) scale(0.9, 0.55)` : `translate(${l.x}px, ${l.y}px) rotate(${l.rot}deg)`,
              transitionDelay: `${(rank % 80) * 14}ms`,
            }}>
            <path d={LEAF_PATH} style={{ fill: down ? l.dead : l.green }}
              className={!down && i % FLUTTER_EVERY === 0 ? 'leaf' : undefined} />
          </g>
        )
      })}
    </svg>
  )
}

// A side's totals; with `against`, how far it is from the other side.
function Readout({ title, data, against }) {
  const rows = [['CO₂', 'co2_g', 'g'], ['Energy', 'energy_wh', 'Wh'], ['Water', 'water_ml', 'mL']]
  return (
    <div className="readout">
      <div className="readout-title">{title}</div>
      <dl>
        {rows.map(([label, key, unit]) => {
          const d = against && data[key].mean - against[key].mean
          return (
            <div key={key}>
              <dt>{label}</dt>
              <dd>{fmtQty(data[key].mean, unit)}<small>±{fmtQty(data[key].std, unit)}</small></dd>
              {against && <dd className={d > 0 ? 'diff worse' : 'diff'}>{Math.abs(d) < 1e-9 ? 'same' : `${d > 0 ? '+' : '−'}${fmtQty(Math.abs(d), unit)}`} vs your plan</dd>}
            </div>
          )
        })}
      </dl>
    </div>
  )
}

const severity = (side, other) => {
  const r = (k) => {
    const max = Math.max(side[k].mean, other[k].mean)
    return max > 0 ? side[k].mean / max : 0
  }
  return { co2: r('co2_g'), energy: r('energy_wh'), water: r('water_ml') }
}

// Without totals the world is calm (no AI used yet). With a plan, "See it with …" transforms the
// same world into the baseline's, in front of you. The first time, it plays baseline → your plan.
export default function World({ totals, baseline }) {
  const compare = Boolean(totals && baseline)
  const [showBase, setShowBase] = useState(false)
  const reduced = useReducedMotion()

  useEffect(() => {
    if (!compare) return
    setShowBase(true)
    const t = setTimeout(() => setShowBase(false), 1800)
    return () => clearTimeout(t)
  }, [compare])

  const state = !compare ? CALM : stateOf(showBase ? severity(baseline, totals) : severity(totals, baseline))
  const name = baseline?.name === 'Best single model' ? (baseline.label?.match(/\((.*)\) for /)?.[1] ?? 'the best single model') : baseline?.name

  return (
    <div className={`world ${compare ? 'compare' : 'calm'} ${showBase ? 'base' : 'plan'}`}>
      <div className="sky-sun" aria-hidden="true" />
      <div className="clouds" aria-hidden="true"><i /><i /><i /></div>
      <div className="smog" aria-hidden="true" style={{ opacity: state.smog }} />
      <Landscape state={state} reduced={reduced} />

      {compare && (
        <>
          <div className="overlay">
            {showBase
              ? <Readout title={baseline.label ?? 'Baseline'} data={baseline} against={totals} />
              : <Readout title="Your plan" data={totals} />}
          </div>
          <button className="flip" onClick={() => setShowBase((b) => !b)} aria-pressed={showBase}>
            {showBase ? '← Back to your plan' : `See it with ${name} →`}
          </button>
          <p className="world-caption" aria-live="polite">
            {showBase ? <>With <b>{name}</b> on every step</> : <>With your <b>GreenFlow</b> plan</>}
          </p>
        </>
      )}
    </div>
  )
}
