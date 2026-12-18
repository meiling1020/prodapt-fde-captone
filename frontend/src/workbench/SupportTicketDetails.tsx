import { regionalTime } from "../regionalTime"
import { useEffect, useState } from "react"
import { ProposalButton } from "../Approvals"
import { RiderReportFields, type RiderReportMetadata } from "../RiderReportFields"
import { TicketPolicy } from "./TicketPolicy"
import { TicketReply } from "./TicketReply"
import { TicketTimestamp } from "../TicketTable"
import { api, RequestError } from "../api"

const modelLabels = {
  openai: "OpenAI",
  local_slm: "Local SLM backup",
  rules_only: "Rules only",
}

type Result = {
  ticket_id: string
  recommendation: "refund" | "no_refund" | "needs_review" | "route_deviation" | "route_consistent"
  amount?: string
  currency?: string
  fare_comparison?: {
    estimate: string; settled: string; verified: string; prior_correction: string; refundable_balance: string
  }
  explanation: string
  generation_mode?: keyof typeof modelLabels
  generation_note?: string
  trip_map?: { pickup_zone: string; dropoff_zone: string }
  gps_review?: { reliability: "uncertain"; uncertainty: string }
  route?: { expected_km: string; actual_km: string; coverage_pct: number }
  excess_km?: number
  excess_pct?: number
  evidence: string[]
  next_step: string
}
const headings = {
  refund: "Recommended refund", no_refund: "No refund due", needs_review: "Manual review needed",
  route_deviation: "Route deviation found", route_consistent: "Route within thresholds",
}

export function SupportTicketDetails({ ticketId, category, writing }: {
  ticketId: string; category?: string; writing?: boolean
}) {
  return <>
    {category && <RiderReportDetails ticketId={ticketId} />}
    {(!category || category === "fare_dispute" || category === "route") &&
      <section className="ticket-detail-section">
        <h3>{category === "route" ? "Route evidence" : "Fare review"}</h3>
        {category === "fare_dispute" && <p>Compare the settled fare with the verified fare and applicable policy.</p>}
        {category === "route" && <p>Compare the planned and measured distance and check GPS coverage.</p>}
        <TicketAnalysis caseRef={ticketId} routeOnly={category === "route"} />
      </section>}
    {category === "payment" && <PaymentActivity ticketId={ticketId} />}
    {category === "lost_item" && <section className="ticket-detail-section">
      <h3>Lost item follow-up</h3>
      <p>Use the report to confirm the item description and trip. Coordinate any return through Support.</p>
    </section>}
    {category && !["fare_dispute", "route", "payment", "lost_item"].includes(category) &&
      <p>This ticket needs manual review.</p>}
    {category && ["fare_dispute", "route", "payment", "lost_item"].includes(category) &&
      <TicketPolicy ticketId={ticketId} />}
    {category && <TicketReply key={ticketId} ticketId={ticketId} disabled={writing} />}
  </>
}

type SupportReport = RiderReportMetadata & {
  description: string
  trip_id: string | null
  trip: { pickup_zone: string | null; dropoff_zone: string | null; pickup_time: string; dropoff_time: string } | null
}

function RiderReportDetails({ ticketId }: { ticketId: string }) {
  const [report, setReport] = useState<SupportReport>()
  const [failed, setFailed] = useState(false)
  useEffect(() => {
    let active = true
    // This endpoint returns the narrative only to the assigned Support reviewer.
    api<SupportReport>(`/tickets/${encodeURIComponent(ticketId)}/report`)
      .then(result => { if (active) setReport(result) })
      .catch(() => { if (active) setFailed(true) })
    return () => { active = false }
  }, [ticketId])

  return <section className="ticket-detail-section" aria-label="Rider report">
    <h3>Rider report</h3>
    {report ? <>
      <p className="report-description">{report.description}</p>
      <RiderReportFields report={report} tripId={report.trip_id} />
      {report.trip && <section aria-label="Trip details">
        <h3>Trip details</h3>
        <dl className="facts">
          <dt>Pickup zone</dt><dd>{report.trip.pickup_zone ?? "Unavailable"}</dd>
          <dt>Drop-off zone</dt><dd>{report.trip.dropoff_zone ?? "Unavailable"}</dd>
          <dt>Pickup ({regionalTime().label})</dt><dd><TicketTimestamp value={report.trip.pickup_time} /></dd>
          <dt>Drop-off ({regionalTime().label})</dt><dd><TicketTimestamp value={report.trip.dropoff_time} /></dd>
        </dl>
      </section>}
    </> : <p role={failed ? "alert" : "status"}>{failed ? "Report details unavailable." : "Loading report details…"}</p>}
  </section>
}

type PaymentEvidence = {
  status: "available" | "trip_unavailable"
  events: { status: string; amount: string; currency: string; occurred_at: string }[]
  has_more: boolean
}

function PaymentActivity({ ticketId }: { ticketId: string }) {
  const [evidence, setEvidence] = useState<PaymentEvidence>()
  const [busy, setBusy] = useState(false)
  const [failed, setFailed] = useState(false)

  async function loadPayments() {
    setBusy(true)
    setFailed(false)
    setEvidence(undefined)
    try {
      setEvidence(await api<PaymentEvidence>(`/tickets/${encodeURIComponent(ticketId)}/payments`))
    } catch {
      setFailed(true)
    } finally {
      setBusy(false)
    }
  }

  return <section className="ticket-detail-section" aria-label="Payment activity">
    <h3>Payment activity</h3>
    <p>Review recorded payment events for this trip.</p>
    <button className="outline ticket-review-button" disabled={busy} onClick={loadPayments}>
      {busy ? "Checking payments…" : "Check payments"}
    </button>
    {failed && <p role="alert">Payment activity unavailable. Try again.</p>}
    {evidence?.status === "trip_unavailable" && <p role="status">A verified trip is needed to check payments.</p>}
    {evidence?.status === "available" && evidence.events.length === 0 &&
      <p role="status">No payment events are recorded for this trip.</p>}
    {!!evidence?.events.length && <>
      <div className="payment-activity-scroll">
        <table className="payment-activity-table" aria-label="Recorded payment events">
          <thead><tr><th scope="col">Status</th><th scope="col">Amount</th><th scope="col">Time ({regionalTime().label})</th></tr></thead>
          <tbody>{evidence.events.map((event, index) => <tr key={index}>
            <td className="category">{event.status}</td>
            <td>{new Intl.NumberFormat("en-IN", { style: "currency", currency: event.currency }).format(Number(event.amount))}</td>
            <td><TicketTimestamp value={event.occurred_at} /></td>
          </tr>)}</tbody>
        </table>
      </div>
      {evidence.has_more && <p>Showing the 20 most recent events.</p>}
    </>}
    {evidence && <p>Manual review is required for payment corrections.</p>}
  </section>
}

// Analysis results belong to the current ticket only.
function TicketAnalysis({ caseRef, routeOnly }: { caseRef: string; routeOnly: boolean }) {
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
      const task = { task: routeOnly ? "route_complaint" : "fare_dispute", version: "v1" }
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
    <button className="primary ticket-review-button" disabled={busy || !valid} onClick={runAnalysis}>
      {busy ? "Analysing…" : routeOnly ? "Analyse route" : "Analyse dispute"}
    </button>
    {error && <p role="alert">{error}</p>}
    {result && <div className="ticket-analysis-results" role="status">
      <section className="ticket-result">
        <h3>{headings[result.recommendation]}</h3>
        {result.amount !== undefined && money &&
          <strong className="amount">{money.format(Number(result.amount))}</strong>}
        {comparison && money && <dl className="facts">
          <dt>Estimate</dt><dd>{money.format(Number(comparison.estimate))}</dd>
          <dt>Settled</dt><dd>{money.format(Number(comparison.settled))}</dd>
          <dt>Verified fare</dt><dd>{money.format(Number(comparison.verified))}</dd>
          <dt>Prior correction</dt><dd>{money.format(Number(comparison.prior_correction))}</dd>
          <dt>Refundable balance</dt><dd>{money.format(Number(comparison.refundable_balance))}</dd>
        </dl>}
        <p>{result.explanation}</p>
        {!routeOnly && <p><strong>Model status</strong> · <span>{modelLabel}</span></p>}
        {!routeOnly && mode === "rules_only" && <p>Showing rules-based findings.</p>}
        {/* Show only the reviewed note returned for a successful model response. */}
        {(mode === "openai" || mode === "local_slm") && result.generation_note &&
          <p>{result.generation_note}</p>}
        <div className="next"><strong>Next step</strong><br/><span>{result.next_step}</span></div>
        {!routeOnly && result.recommendation === "refund" && <ProposalButton ticketId={caseRef} actionType="refund" />}
      </section>
      <section className="ticket-detail-section">
        <h3>Supporting evidence</h3>
        {result.route && <dl className="facts">
          <dt>Expected distance</dt><dd>{result.route.expected_km} km</dd>
          <dt>Measured distance</dt><dd>{result.route.actual_km} km</dd>
          <dt>GPS coverage</dt><dd>{result.route.coverage_pct}%</dd>
        </dl>}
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
      </section>
    </div>}
  </>
}
