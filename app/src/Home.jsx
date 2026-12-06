import { useEffect, useRef } from 'react'
import './Home.css'

// The start page: what GreenFlow is, and its two features. Picking one opens it.
// Every figure here comes from the dataset findings in AGENTS.md or the Revision 2 results.
const PROBLEMS = [
  { big: '250×', text: 'Energy per answer, from the lightest model in the dataset (0.11 Wh) to the heaviest (27.9 Wh).' },
  { big: '2×', text: 'The energy GPT-5 spends going from medium to high reasoning, for 3 more points of quality.' },
  { big: '8×', text: 'The carbon of the same model, DeepSeek V3, on its own servers compared with Azure.' },
]
const STEPS = [
  { who: 'You', text: 'Describe the work in one sentence. No model names, no settings.' },
  { who: 'Planner', text: 'An agent splits it into 2 to 12 steps and reads what each one needs.' },
  { who: 'Engine', text: 'For each step, code picks the lightest model within 3 points of the best, from 59,926 dataset rows.' },
  { who: 'Reviewer', text: 'A second agent checks the plan, then every step gets a short “Say Less” prompt.' },
]

// Sections fade up once they scroll into view.
function useReveal() {
  const root = useRef(null)
  useEffect(() => {
    const els = root.current?.querySelectorAll('.reveal') ?? []
    if (!('IntersectionObserver' in window)) { els.forEach((el) => el.classList.add('in')); return }
    const io = new IntersectionObserver((entries) => entries.forEach((e) => {
      if (e.isIntersecting) { e.target.classList.add('in'); io.unobserve(e.target) }
    }), { threshold: 0.15 })
    els.forEach((el) => io.observe(el))
    return () => io.disconnect()
  }, [])
  return root
}

export default function Home({ onPlan, onWrapped }) {
  const root = useReveal()
  return (
    <div className="home" ref={root}>
      <header className="home-bar">
        <span className="brand">GreenFlow</span>
        <nav aria-label="Sections">
          <a href="#problem">Problem</a>
          <a href="#how">How it works</a>
        </nav>
        <button className="primary small" onClick={onPlan}>Plan my work</button>
      </header>

      <main>
        <section className="hero">
          <p className="badge"><i aria-hidden="true" /> AI and sustainability · MindShift 3.0</p>
          <h1>Get the best AI’s quality, <em>without its footprint.</em></h1>
          <p className="lede">
            GreenFlow picks the right model for every step of your work, keeps quality within 3 points of the best,
            and cuts the energy, CO₂ and water behind it.
          </p>
        </section>

        <section className="features" aria-label="Choose a feature">
          <button className="feature feature-plan" onClick={onPlan}>
            <span className="feature-art" aria-hidden="true">
              <span className="mini-flow">
                {[0, 1, 2].map((i) => (
                  <span key={i} className="mini-node" style={{ '--i': i }}>
                    <i className="mini-swatch" />
                    <i className="mini-line" />
                    <i className="mini-bar"><b /></i>
                  </span>
                ))}
              </span>
            </span>
            <span className="kicker">Feature 1</span>
            <span className="feature-title">Plan a workflow</span>
            <span className="feature-text">
              Describe your work. Agents split it into steps, and the engine gives each one the lightest model that keeps quality.
            </span>
            <span className="feature-proof"><b>−44%</b> energy vs the best single model, 0 steps below the quality bar <small>(10 test requests)</small></span>
            <span className="feature-go">Start planning <span aria-hidden="true">→</span></span>
          </button>

          <button className="feature feature-wrapped" onClick={onWrapped}>
            <span className="feature-art" aria-hidden="true">
              <span className="mini-deck">
                <i /><i />
                <span className="mini-card"><small>Your AI year</small><b>Wrapped</b></span>
              </span>
            </span>
            <span className="kicker">Feature 2</span>
            <span className="feature-title">AI Wrapped</span>
            <span className="feature-text">
              Drop your ChatGPT or Claude export. See what your past AI use cost, your habits, and what you could have saved.
            </span>
            <span className="feature-proof">Read once, never stored. Every answer priced on the day it was written.</span>
            <span className="feature-go">Open my Wrapped <span aria-hidden="true">→</span></span>
          </button>
        </section>

        <section id="problem" className="home-section reveal">
          <p className="eyebrow">The problem</p>
          <h2>Most people use the heaviest model for everything.</h2>
          <ul className="problems">
            {PROBLEMS.map((p) => (
              <li key={p.big}><strong>{p.big}</strong><span>{p.text}</span></li>
            ))}
          </ul>
        </section>

        <section id="how" className="home-section reveal">
          <p className="eyebrow">How it works</p>
          <h2>AI understands. Code calculates.</h2>
          <ol className="how">
            {STEPS.map((s, i) => (
              <li key={s.who}><span className="how-n">{i + 1}</span><b>{s.who}</b><span>{s.text}</span></li>
            ))}
          </ol>
          <button className="primary" onClick={onPlan}>Plan my work</button>
        </section>
      </main>

      <footer className="home-foot">
        Built on <code>master_environmental_dataset.csv</code> (59,926 rows, 82 models). All impact figures are modelled estimates, with their uncertainty.
      </footer>
    </div>
  )
}
