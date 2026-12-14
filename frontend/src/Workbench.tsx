import { ProposalButton } from "./Review"
import { useEffect, useState, type FormEvent } from "react"
import { Safety } from "./Safety"
import { api, RequestError } from "./api"

const modelLabels = {
  openai: "OpenAI",
  local_slm: "Local SLM backup",
  rules_only: "Rules only",
}

type Result = {
  ticket_id: string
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

type CaseRow = { ticket_id: string; type: string; title: string; status: string; reported_at: string | null; has_trip: boolean }
type Access = { initialCase: string; support: boolean; safety: boolean; canRevealPhone: boolean }

export function Workbench({ initialCase, support, safety, canRevealPhone }: Access) {
  const [restricted, setRestricted] = useState(safety)
  const [revision, setRevision] = useState(0)
  return <>
    <div className="page-heading">
      <h1>Workbench</h1>
      <button className="outline" onClick={() => setRevision(value => value + 1)}>
        {restricted ? "Refresh queue" : "Refresh tickets"}
      </button>
    </div>
    <div className="queues" role="group" aria-label="Workbench queues">
      {support && <button aria-pressed={!restricted} onClick={() => setRestricted(false)}>Support tickets</button>}
      {safety && <button aria-pressed={restricted} onClick={() => setRestricted(true)}>Safety queue</button>}
    </div>
    {/* Switching queues unmounts the previous case and clears its private content. */}
    {restricted ? <Safety key={revision} canRevealPhone={canRevealPhone} /> : <SupportCases key={revision} initialCase={initialCase} />}
  </>
}

function SupportCases({ initialCase }: { initialCase: string }) {
  const [items, setItems] = useState<CaseRow[]>()
  const [failed, setFailed] = useState(false)
  const [caseRef, setCaseRef] = useState("")
  useEffect(() => {
    let active = true
    api<{ items: CaseRow[] }>("/tickets")
      .then(({ items }) => {
        if (!active) return
        setItems(items)
        // Only preselect a case returned for this account.
        setCaseRef(items.find(item => item.ticket_id === initialCase)?.ticket_id ?? items[0]?.ticket_id ?? "")
      })
      .catch(() => { if (active) setFailed(true) })
    return () => { active = false }
  }, [initialCase])

  if (failed) return <p role="alert">Tickets unavailable. Refresh tickets to retry.</p>
  if (!items) return <p role="status">Loading tickets…</p>
  const selected = items.find(item => item.ticket_id === caseRef)
  return <>
    <section className="panel case-list">
      <h2>Assigned to me <span className="count">{items.length}</span></h2>
      {items.length ? <div className="table-scroll">
        <table aria-label="Assigned Support tickets">
          <thead><tr><th>Ticket ID</th><th>Title</th><th>Status</th><th>Reported · UTC</th><th>Trip reference</th></tr></thead>
          <tbody>{items.map(item =>
            <tr key={item.ticket_id} className={caseRef === item.ticket_id ? "selected" : ""}
              onClick={() => setCaseRef(item.ticket_id)}>
              <td><button aria-pressed={caseRef === item.ticket_id}>{item.ticket_id}</button></td>
              <td>{item.title}</td>
              <td className="category">{item.status.replaceAll("_", " ")}</td>
              <td>{item.reported_at ? new Date(item.reported_at).toLocaleString("en-GB", {
                timeZone: "UTC", day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit",
              }) : "Unavailable"}</td>
              <td><span className={item.has_trip ? "badge" : "badge muted"}>{item.has_trip ? "Provided" : "Missing"}</span></td>
            </tr>)}</tbody>
        </table>
      </div> : <p>No Support tickets assigned.</p>}
    </section>
    <section className="panel case-tools">
      <label>Ticket ID<input name="case" value={caseRef} maxLength={50}
        onChange={event => setCaseRef(event.currentTarget.value)} /></label>
      {selected && selected.type !== "fare_dispute"
        ? <p>Manual review needed. Copilot chat currently supports fare disputes.</p>
        : <FareReview key={caseRef} caseRef={caseRef} />}
    </section>
  </>
}

// Each case owns its own chat and analysis, including any request still in flight.
function FareReview({ caseRef }: { caseRef: string }) {
  const [result, setResult] = useState<Result>()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const valid = /^TKT-[a-zA-Z0-9_-]{1,48}$/.test(caseRef)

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
        ? await api<Result>("/tickets/" + encodeURIComponent(id) + "/analysis", task)
        : await api<Result>("/chat", { ...task, ticket_id: id, question })
      if (data.ticket_id !== id) throw new Error()
      setResult(data)
    } catch (err) {
      // A hidden case should look the same as a missing one.
      if (err instanceof RequestError && err.status === 403 && question !== undefined) {
        setError("This question is restricted. Try asking why the fare was higher, how much can be refunded, or which fare policy applies.")
      } else {
        setError(err instanceof RequestError && [403, 404].includes(err.status)
          ? "Ticket unavailable. Check the ID and your assignment."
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
    <button className="primary analyse" disabled={busy || !valid} onClick={() => runAnalysis()}>
      {busy ? "Analysing…" : "Analyse dispute"}
    </button>
    <form className="search chat" onSubmit={ask}>
      <label>Copilot chat<input aria-label="Ticket question" name="question" placeholder="Why was the fare higher?" required
        maxLength={1000} disabled={busy} autoComplete="off" /></label>
      <button className="primary" disabled={busy || !valid}>Ask about this ticket</button>
    </form>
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
        {result.recommendation === "refund" && <ProposalButton ticketId={caseRef} actionType="refund" />}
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
