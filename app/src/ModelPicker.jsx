import { useEffect, useMemo, useState } from 'react'
import { models } from './api.js'

// Any model in the dataset for this step's answer length, filtered as you type.
export default function ModelPicker({ step, onPick, busy }) {
  const [all, setAll] = useState([])
  const [query, setQuery] = useState('')
  const [error, setError] = useState(null)

  useEffect(() => {
    models(step.labels.output_length).then(setAll).catch((e) => setError(e.message))
  }, [step.labels.output_length])

  const shown = useMemo(() => {
    const q = query.trim().toLowerCase()
    return all.filter((m) => !q || m.model.toLowerCase().includes(q) || m.host.toLowerCase().includes(q))
  }, [all, query])

  return (
    <div className="picker">
      <label className="picker-search">
        <span>Change model</span>
        <input
          type="search"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder={`Search ${all.length || ''} models`}
          aria-describedby="picker-hint"
        />
      </label>
      <p id="picker-hint" className="picker-hint">Pick any model: the engine prices it and shows what changes.</p>
      {error && <p className="alt-warn">{error}</p>}
      <ul className="picker-list" aria-label="Models">
        {shown.map((m) => (
          <li key={`${m.model}@${m.host}`}>
            <button
              className={m.model === step.model ? 'picker-item current' : 'picker-item'}
              aria-current={m.model === step.model}
              disabled={busy}
              onClick={() => onPick(m.model)}
            >
              <span>{m.model}</span>
              <small>{m.host}</small>
            </button>
          </li>
        ))}
        {!shown.length && all.length > 0 && <li className="picker-empty">No model matches “{query}”.</li>}
      </ul>
    </div>
  )
}
