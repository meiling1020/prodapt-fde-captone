import { useState, type FormEvent } from "react"
import { api, RequestError } from "./api"

const modelLabels = {
  openai: "OpenAI",
  local_slm: "Local SLM backup",
  rules_only: "Rules only",
}

type Result = {
  case_id: string
  recommendation: "refund" | "no_refund" | "needs_review"
  amount?: string
  currency?: string
  explanation: string
  generation_mode?: keyof typeof modelLabels
  generation_note?: string
  policy_summary?: string
  excess_km?: number
  excess_pct?: number
  evidence: string[]
  next_step: string
}
const headings = { refund: "Recommended refund", no_refund: "No refund due", needs_review: "Manual review needed" }

export function Workbench({ initialCase }: { initialCase: string }) {
  const [result, setResult] = useState<Result>()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")

  async function analyse(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const id = String(new FormData(event.currentTarget).get("case")).trim()
    setBusy(true)
    setError("")
    setResult(undefined)
    try {
      // The server checks assignment and loads its own trip, payment and policy.
      const data = await api<Result>("/cases/" + encodeURIComponent(id) + "/analysis",
        { task: "fare_dispute", version: "v1" })
      if (data.case_id !== id) throw new Error()
      setResult(data)
    } catch (err) {
      // A hidden case should look the same as a missing one.
      setError(err instanceof RequestError && [403, 404].includes(err.status)
        ? "Case unavailable. Check the reference and your assignment."
        : "Analysis unavailable. Please try again.")
    } finally {
      setBusy(false)
    }
  }

  // Use the mode returned for this analysis, including when the backend falls back.
  const mode = result?.generation_mode
  const modelLabel = mode && Object.hasOwn(modelLabels, mode) ? modelLabels[mode] : "Unavailable"

  return <>
    <div className="eyebrow">Support workbench</div>
    <h1>Fare dispute</h1>
    <p>Review the evidence for an assigned case. All recommendations use demo records.</p>
    <form className="panel search" onSubmit={analyse}>
      <label>Case reference<input name="case" defaultValue={initialCase} required pattern="C-[a-zA-Z0-9_\-]{1,48}"
        disabled={busy} onChange={() => { setResult(undefined); setError("") }} /></label>
      <button className="primary" disabled={busy}>{busy ? "Analysing…" : "Analyse dispute"}</button>
    </form>
    {error && <p role="alert">{error}</p>}
    {result && <div className="grid" role="status">
      <section className="panel">
        <div className="eyebrow">{result.case_id}</div>
        <h2>{headings[result.recommendation]}</h2>
        {result.amount && <strong className="amount">{new Intl.NumberFormat("en-IN",
          { style: "currency", currency: result.currency }).format(Number(result.amount))}</strong>}
        <p>{result.explanation}</p>
        <p><strong>Model status</strong> · <span>{modelLabel}</span></p>
        {mode === "rules_only" && <p>Showing rules-based findings.</p>}
        {/* Show only the reviewed note returned for a successful model response. */}
        {(mode === "openai" || mode === "local_slm") && result.generation_note &&
          <p>{result.generation_note}</p>}
        <div className="next"><strong>Next step</strong><br/><span>{result.next_step}</span></div>
      </section>
      <aside className="panel">
        <h2>Supporting evidence</h2>
        {result.excess_km !== undefined && <p>Route excess · {result.excess_km} km ({result.excess_pct}%)</p>}
        {result.evidence.length ? <ul>{result.evidence.map(ref => <li key={ref}>{ref}</li>)}</ul>
          : <p>No verified sources available.</p>}
        {result.policy_summary && <p>{result.policy_summary}</p>}
      </aside>
    </div>}
  </>
}
