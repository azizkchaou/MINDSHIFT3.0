import { useState } from 'react'
import { Handle, Position } from '@xyflow/react'
import { fmtQty, stepColor } from './format.js'

// One workflow step, floating in the sky above the world.
export default function StepNode({ data }) {
  const s = data.step
  const [copied, setCopied] = useState(false)
  const copy = (e) => {
    e.stopPropagation()
    navigator.clipboard.writeText(s.tool ? s.tool.how : s.say_less_prompt)
    setCopied(true)
    setTimeout(() => setCopied(false), 1400)
  }
  return (
    <div className={`step ${s.meets_need ? '' : 'below'} ${s.tool ? 'no-ai' : ''} ${data.selected ? 'selected' : ''}`}>
      <Handle type="target" position={Position.Left} />
      <div className="step-head">
        <i className="step-swatch" style={{ background: stepColor(data.index) }} title="This step's colour" />
        <h3>{s.title}</h3>
      </div>
      {s.tool
        ? <p className="step-model"><span className="no-ai-badge">No AI needed</span> {s.tool.name}</p>
        : <p className="step-model">{s.model}</p>}
      {!s.meets_need && <p className="step-warn">Below the quality this step needs</p>}
      {s.tool ? (
        <div className="step-figures"><span>≈ 0 <small>CO₂, energy and water: no model runs</small></span></div>
      ) : (
        <div className="step-figures">
          <span>{fmtQty(s.impact.co2_g.mean, 'g')} <small>CO₂</small></span>
          <span>{fmtQty(s.impact.energy_wh.mean, 'Wh')}</span>
          <span>{fmtQty(s.impact.water_ml.mean, 'mL')} <small>water</small></span>
        </div>
      )}
      {s.tool ? (
        <blockquote className="say-less tool-how">
          <code>{s.tool.how}</code>
          <button className="nodrag copy" onClick={copy}>{copied ? 'Copied' : 'Copy'}</button>
        </blockquote>
      ) : (
        <blockquote className="say-less">
          {s.say_less_prompt}
          <button className="nodrag copy" onClick={copy}>{copied ? 'Copied' : 'Copy prompt'}</button>
        </blockquote>
      )}
      <Handle type="source" position={Position.Right} />
    </div>
  )
}
