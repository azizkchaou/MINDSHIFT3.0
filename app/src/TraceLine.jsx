// One line of the agents' log. The planning agent's ReAct loop marks each line as a thought,
// an action (a tool call) or an observation (what the engine answered).
const KIND = { thought: 'Thinks', action: 'Acts', observation: 'Engine' }
export default function TraceLine({ line }) {
  const label = line.kind ? KIND[line.kind] : line.who
  return (
    <li className={`${line.who === 'Engine' ? 'engine' : 'agent'} ${line.kind ?? ''}`}>
      <b>{label}</b> {line.text}
    </li>
  )
}
