import { ProposalButton } from "./Review"
import { useEffect, useState } from "react"
import { AdminTickets } from "./Safety"
import { TicketCategoryTabs, TicketTableHead, TicketTimestamp } from "./TicketTable"
import { TicketChat } from "./TicketChat"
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

type CaseRow = { ticket_id: string; type: string; title: string; status: string; created_at: string | null; has_trip: boolean }
type Access = { admin: boolean; canRevealPhone: boolean }

export function Workbench({ admin, canRevealPhone }: Access) {
  const [revision, setRevision] = useState(0)
  return <>
    <div className="page-heading">
      <h1>Workbench</h1>
      <button className="outline" onClick={() => setRevision(value => value + 1)}>
        {admin ? "Refresh queue" : "Refresh tickets"}
      </button>
    </div>
    {admin ? <AdminTickets key={revision} canRevealPhone={canRevealPhone} /> : <SupportCases key={revision} />}
  </>
}

function SupportCases() {
  const [items, setItems] = useState<CaseRow[]>()
  const [failed, setFailed] = useState(false)
  // Null means the reviewer closed the pane. An empty ID still allows manual lookup.
  const [caseRef, setCaseRef] = useState<string | null>("")
  const [category, setCategory] = useState("")
  useEffect(() => {
    let active = true
    api<{ items: CaseRow[] }>("/tickets")
      .then(({ items }) => {
        if (!active) return
        setItems(items)
        // The API lists the newest assigned ticket first.
        setCaseRef(items[0]?.ticket_id ?? "")
      })
      .catch(() => { if (active) setFailed(true) })
    return () => { active = false }
  }, [])

  if (failed) return <p role="alert">Tickets unavailable. Refresh tickets to retry.</p>
  if (!items) return <p role="status">Loading tickets…</p>
  const selected = items.find(item => item.ticket_id === caseRef)
  const visible = category ? items.filter(item => item.type === category) : items
  return <div className="workbench-split">
    <section className="panel case-list">
      <h2>Assigned to me <span className="count">{visible.length}</span></h2>
      <TicketCategoryTabs categories={items.map(item => item.type)} current={category} onSelect={value => {
        setCategory(value)
        if (value && selected?.type !== value) setCaseRef(items.find(item => item.type === value)?.ticket_id ?? null)
      }} />
      {visible.length ? <div className="table-scroll">
        <table aria-label="Assigned Support tickets">
          <TicketTableHead />
          <tbody>{visible.map(item =>
            <tr key={item.ticket_id} className={caseRef === item.ticket_id ? "selected" : ""}
              onClick={() => setCaseRef(previous => previous === item.ticket_id ? null : item.ticket_id)}>
              <td><button aria-expanded={caseRef === item.ticket_id}>{item.ticket_id}</button></td>
              <td>{item.title}</td>
              <td>—</td>
              <td className="category">{item.status.replaceAll("_", " ")}</td>
              {/* Queue receipt is the server's creation time, independent of the Rider's report time. */}
              <td><TicketTimestamp value={item.created_at} /></td>
              <td>Me</td>
            </tr>)}</tbody>
        </table>
      </div> : <p>No Support tickets assigned.</p>}
    </section>
    {caseRef !== null && <section className="panel workbench-detail ticket-detail" aria-label="Support ticket details">
      {selected && <>
        <header className="ticket-detail-header">
          <p className="eyebrow">{selected.ticket_id}</p><h2>{selected.title}</h2>
          <div className="badges">
            <span className="badge category">{selected.status.replaceAll("_", " ")}</span>
            <span className="badge muted">{selected.has_trip ? "Trip linked" : "Trip unavailable"}</span>
          </div>
        </header>
        <RiderReportDetails key={selected.ticket_id} ticketId={selected.ticket_id} />
      </>}
      <div className="case-tools">
        <label>Ticket ID<input name="case" value={caseRef} maxLength={50}
          onChange={event => setCaseRef(event.currentTarget.value)} /></label>
        {selected && selected.type !== "fare_dispute"
          ? <p>This ticket needs manual review.</p>
          : <FareReview key={caseRef} caseRef={caseRef} />}
      </div>
    </section>}
    {selected && <TicketChat key={selected.ticket_id} ticketId={selected.ticket_id} agent="support"
      overviewOnly={selected.type !== "fare_dispute"} />}
  </div>
}

function RiderReportDetails({ ticketId }: { ticketId: string }) {
  const [report, setReport] = useState<{ description: string; trip_id: string | null }>()
  const [failed, setFailed] = useState(false)
  useEffect(() => {
    let active = true
    // This endpoint returns the narrative only to the assigned Support reviewer.
    api<{ description: string; trip_id: string | null }>(`/tickets/${encodeURIComponent(ticketId)}/report`)
      .then(result => { if (active) setReport(result) })
      .catch(() => { if (active) setFailed(true) })
    return () => { active = false }
  }, [ticketId])

  return <section className="ticket-detail-section" aria-label="Rider report details">
    <h3>Rider report details</h3>
    {report ? <>
      <p className="report-description">{report.description}</p>
      <p>{report.trip_id ? `Linked trip ${report.trip_id}` : "No trip linked. Follow up with the rider if needed."}</p>
    </> : <p role={failed ? "alert" : "status"}>{failed ? "Report details unavailable." : "Loading report details…"}</p>}
  </section>
}

// Analysis results belong to the current ticket only.
function FareReview({ caseRef }: { caseRef: string }) {
  const [result, setResult] = useState<Result>()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const valid = /^TKT-[a-zA-Z0-9_-]{1,48}$/.test(caseRef)

  async function runAnalysis() {
    const id = caseRef.trim()
    setBusy(true)
    setError("")
    setResult(undefined)
    try {
      // The server checks assignment and loads its own trip, payment and policy.
      const task = { task: "fare_dispute", version: "v1" }
      const data = await api<Result>("/tickets/" + encodeURIComponent(id) + "/analysis", task)
      if (data.ticket_id !== id) throw new Error()
      setResult(data)
    } catch (err) {
      // A hidden case should look the same as a missing one.
      setError(err instanceof RequestError && [403, 404].includes(err.status)
        ? "Ticket unavailable. Check the ID and your assignment."
        : "Analysis unavailable. Please try again.")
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
        <p>{result.explanation}</p>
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
