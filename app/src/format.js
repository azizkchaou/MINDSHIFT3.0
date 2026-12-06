// Shared helpers for numbers and step colours.

const STEP_COLORS = ['#d0782f', '#b5483a', '#d9a93a', '#9a5a2a', '#e39b4f', '#a63d2a']
export const stepColor = (i) => STEP_COLORS[i % STEP_COLORS.length]

// The unit a value is shown in: [divisor, name], e.g. 2417 Wh → [1000, 'kWh'].
export function unitFor(v, unit) {
  const scales = SCALES[unit]
  return scales.find(([d]) => v >= d) ?? scales[scales.length - 1]
}

// 0.37 g, 12.5 kWh, 219 mL, 50 L…
export function fmtQty(v, unit) {
  const scales = {
    g: [[1e6, 't'], [1e3, 'kg'], [1, 'g'], [1e-3, 'mg']],
    Wh: [[1e9, 'GWh'], [1e6, 'MWh'], [1e3, 'kWh'], [1, 'Wh'], [1e-3, 'mWh']],
    mL: [[1e6, 'm³'], [1e3, 'L'], [1, 'mL']],
  }[unit]
  const [div, name] = scales.find(([d]) => v >= d) ?? scales[scales.length - 1]
  const n = v / div
  return `${n >= 100 ? n.toFixed(0) : n >= 10 ? +n.toFixed(1) : +n.toPrecision(2)} ${name}`
}

const SCALES = {
  g: [[1e6, 't'], [1e3, 'kg'], [1, 'g'], [1e-3, 'mg']],
  Wh: [[1e9, 'GWh'], [1e6, 'MWh'], [1e3, 'kWh'], [1, 'Wh'], [1e-3, 'mWh']],
  mL: [[1e6, 'm³'], [1e3, 'L'], [1, 'mL']],
}
