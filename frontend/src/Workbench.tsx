import { useEffect, useRef, useState, type FormEvent } from "react"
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
  fare_comparison?: { estimate: string; settled: string; verified: string; prior_correction: string }
  explanation: string
  chat_answer?: string
  generation_mode?: keyof typeof modelLabels
  generation_note?: string
  policy_summary?: string
  trip_map?: { pickup_zone: string; dropoff_zone: string }
  gps_review?: { reliability: "uncertain"; uncertainty: string }
  excess_km?: number
  excess_pct?: number
  evidence: string[]
  next_step: string
}
const headings = { refund: "Recommended refund", no_refund: "No refund due", needs_review: "Manual review needed" }

export function Workbench({ initialCase, focusChat }: { initialCase: string; focusChat: boolean }) {
  const [caseRef, setCaseRef] = useState(initialCase)
  const [result, setResult] = useState<Result>()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const questionInput = useRef<HTMLInputElement>(null)

  useEffect(() => {
    // The chat tab opens the same case and moves focus to its question field.
    if (focusChat) questionInput.current?.focus()
  }, [focusChat])

  async function analyse(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    await runAnalysis()
  }

  async function ask(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    const question = String(new FormData(form).get("question")).trim()
    form.reset()
    await runAnalysis(question)
  }

  async function runAnalysis(question?: string) {
    const id = caseRef.trim()
    setBusy(true)
    setError("")
    setResult(undefined)
    try {
      // The server checks assignment and loads its own trip, payment and policy.
      const task = { task: "fare_dispute", version: "v1" }
      const data = question === undefined
        ? await api<Result>("/cases/" + encodeURIComponent(id) + "/analysis", task)
        : await api<Result>("/chat", { ...task, case_id: id, question })
      if (data.case_id !== id) throw new Error()
      setResult(data)
    } catch (err) {
      // A hidden case should look the same as a missing one.
      if (err instanceof RequestError && err.status === 403 && question !== undefined) {
        setError("This question is restricted. Try asking why the fare was higher, how much can be refunded, or which fare policy applies.")
      } else {
        setError(err instanceof RequestError && [403, 404].includes(err.status)
          ? "Case unavailable. Check the reference and your assignment."
          : "Analysis unavailable. Please try again.")
      }
    } finally {
      setBusy(false)
    }
  }

  // Use the mode returned for this analysis, including when the backend falls back.
  const mode = result?.generation_mode
  const modelLabel = mode && Object.hasOwn(modelLabels, mode) ? modelLabels[mode] : "Unavailable"
  const comparison = result?.fare_comparison
  const currency = result?.currency
  const money = currency ? new Intl.NumberFormat("en-IN", { style: "currency", currency }) : null

  return <>
    <div className="page-heading">
      <div><div className="eyebrow">{focusChat ? "Copilot chat" : "Support workbench"}</div>
        <h1>Fare dispute</h1>
        <p>{focusChat ? "Ask a fare question about the selected case." : "Review the evidence for an assigned case."}</p>
      </div>
      {result && <span className="badge">{result.case_id}</span>}
    </div>
    <form className="panel search" onSubmit={analyse}>
      <label>Case reference<input name="case" value={caseRef} required pattern="C-[a-zA-Z0-9_\-]{1,48}"
        disabled={busy} onChange={event => { setCaseRef(event.currentTarget.value); setResult(undefined); setError("") }} /></label>
      <button className="primary" disabled={busy}>{busy ? "Analysing…" : "Analyse dispute"}</button>
    </form>
    {focusChat && <form className="panel search" onSubmit={ask}>
      <label>Case question<input ref={questionInput} name="question" placeholder="Why was the fare higher?" required maxLength={1000}
        disabled={busy} autoComplete="off" /></label>
      <button className="primary" disabled={busy || !/^C-[a-zA-Z0-9_-]{1,48}$/.test(caseRef)}>Ask about this case</button>
    </form>}
    {error && <p role="alert">{error}</p>}
    {result && <div className="grid" role="status">
      <section className="panel">
        <h2>{headings[result.recommendation]}</h2>
        {result.amount !== undefined && money &&
          <strong className="amount">{money.format(Number(result.amount))}</strong>}
        {comparison && money && <dl className="facts">
          <dt>Estimate</dt><dd>{money.format(Number(comparison.estimate))}</dd>
          <dt>Settled</dt><dd>{money.format(Number(comparison.settled))}</dd>
          <dt>Verified fare</dt><dd>{money.format(Number(comparison.verified))}</dd>
          <dt>Prior correction</dt><dd>{money.format(Number(comparison.prior_correction))}</dd>
        </dl>}
        {/* The server returns a verified answer for a recognised case question. */}
        <p>{result.chat_answer ?? result.explanation}</p>
        <p><strong>Model status</strong> · <span>{modelLabel}</span></p>
        {mode === "rules_only" && <p>Showing rules-based findings.</p>}
        {/* Show only the reviewed note returned for a successful model response. */}
        {(mode === "openai" || mode === "local_slm") && result.generation_note &&
          <p>{result.generation_note}</p>}
        <div className="next"><strong>Next step</strong><br/><span>{result.next_step}</span></div>
      </section>
      <aside className="panel">
        <h2>Supporting evidence</h2>
        {result.gps_review && <p><strong>GPS evidence needs review.</strong></p>}
        {result.trip_map && <>
          <h3>Coarse trip map</h3>
          {/* Fixed positions show the order of the zones without recreating the GPS path. */}
          <div className="zone-map">
            <div>Pickup<strong>{result.trip_map.pickup_zone}</strong></div>
            <span aria-hidden="true">→</span>
            <div>Drop-off<strong>{result.trip_map.dropoff_zone}</strong></div>
          </div>
          <p>Zone schematic, not to scale.</p>
        </>}
        {result.excess_km !== undefined && <p>Route excess · {result.excess_km} km ({result.excess_pct}%)</p>}
        {result.evidence.length ? <ul>{result.evidence.map(ref => <li key={ref}>{ref}</li>)}</ul>
          : <p>No verified sources available.</p>}
        {result.policy_summary && <p>{result.policy_summary}</p>}
      </aside>
    </div>}
  </>
}
