// The brand in every top bar: back to the start page.
export default function Brand({ onHome, suffix }) {
  return <button type="button" className="brand brand-link" onClick={onHome} title="Back to the start page" aria-label={`GreenFlow${suffix ?? ''}, back to the start page`}>GreenFlow{suffix}</button>
}
