import { ProposalButton, Reveal } from "./Review"
import { useEffect, useState } from "react"
import { api, RequestError } from "./api"

type Severity = "S1" | "S2" | "S3" | "S4"
type QueueItem = {
  ticket_id: string
  title: string
  status: string
  severity: Severity | null
  queue_received_at: string
  queue_deadline: string | null
  review_target: string | null
  follow_up_ticket_id: string | null
  advisory: "flagged" | "unavailable" | null
  assigned_to_me: boolean
  claimable: boolean
  human_acknowledged_at: string | null
  needs_trip_follow_up: boolean
  policy: string
  next_15_minutes: string[]
}

const utc = new Intl.DateTimeFormat("en-GB", {
  timeZone: "UTC", timeZoneName: "short",
  day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", second: "2-digit",
})
const severities = ["S1", "S2", "S3", "S4", "Review"] as const
type Filter = "All" | typeof severities[number]

function received(value: string | null, fallback: string) {
  return value ? <time dateTime={value}>{utc.format(new Date(value))}</time> : fallback
}

function SafetyGuidance({ caseId }: { caseId: string }) {
  const [state, setState] = useState<"idle" | "loading" | "available" | "unavailable">("idle")
  async function check() {
    setState("loading")
    try {
      await api("/safety/" + encodeURIComponent(caseId) + "/guidance")
      setState("available")
    } catch {
      setState("unavailable")
    }
  }
  return <>
    <button className="outline" onClick={check} disabled={state === "loading"}>
      {state === "loading" ? "Checking guidance…" : "Verify Safety Agent guidance"}
    </button>
    {state === "available" && <p role="status">Safety Agent guidance checked for this case.</p>}
    {state === "unavailable" && <p role="status">Safety Agent guidance unavailable. Use the local checklist.</p>}
  </>
}

export function Safety({ canRevealPhone }: { canRevealPhone: boolean }) {
  const [items, setItems] = useState<QueueItem[]>()
  const [selected, setSelected] = useState<string>()
  const [filter, setFilter] = useState<Filter>("All")
  const [error, setError] = useState("")
  const [reviewError, setReviewError] = useState("")
  const [writing, setWriting] = useState(false)

  useEffect(() => {
    let active = true
    // The server scopes this read to assigned cases and cases awaiting assignment.
    api<{ items: QueueItem[] }>("/safety")
      .then(data => { if (active) setItems(data.items) })
      .catch(err => {
        if (active) setError(err instanceof RequestError && err.status === 403
          ? "Safety queue access is unavailable." : "Unable to load the safety queue. Try refreshing.")
      })
    return () => { active = false }
  }, [])

  if (error) return <p role="alert">{error}</p>
  if (!items) return <p role="status">Loading safety queue…</p>

  const visible = items.filter(item => filter === "All" || (item.severity ?? "Review") === filter)
  const current = visible.find(item => item.ticket_id === selected) ?? visible[0]

  async function update(step: "claim" | "acknowledge", ticketId: string) {
    setWriting(true)
    setReviewError("")
    try {
      await api("/safety/" + encodeURIComponent(ticketId) + "/" + step, {})
      setItems((await api<{ items: QueueItem[] }>("/safety")).items)
    } catch {
      setReviewError("Report update unavailable. Refresh the queue before retrying.")
    } finally {
      setWriting(false)
    }
  }

  return <div className="safety-view">
    <section className="panel case-list">
      <h2>Reports for review <span className="count">{visible.length}</span></h2>
      <div className="filter-row" role="group" aria-label="Filter by severity">
        {(["All", ...severities] as const).map(option => <button key={option} className="outline"
          aria-pressed={filter === option} onClick={() => { setFilter(option); setSelected(undefined) }}>{option}</button>)}
      </div>
      {visible.length ? <div className="table-scroll">
        <table aria-label="Safety reports">
          <thead><tr><th>Safety report</th><th>Severity</th><th>Status</th><th>Queue receipt</th><th>Assignment</th><th>Acknowledgement</th></tr></thead>
          <tbody>{visible.map(item => <tr key={item.ticket_id}
            className={item.ticket_id === current?.ticket_id ? "selected" : ""} onClick={() => setSelected(item.ticket_id)}>
            <td><button aria-pressed={item.ticket_id === current?.ticket_id}>{item.ticket_id}</button></td>
            <td><span className={item.severity === "S1" ? "badge critical" : "badge"}>{item.severity ?? "Review"}</span></td>
            <td className="category">{item.status.replaceAll("_", " ")}</td>
            <td>{received(item.queue_received_at, "Unavailable")}</td>
            <td>{item.assigned_to_me ? "Me" : "Unassigned"}</td>
            <td>{item.human_acknowledged_at ? "Received" : "Pending"}</td>
          </tr>)}</tbody>
        </table>
      </div> : <p role="status">No reports for this selection.</p>}
    </section>
    {current && <section className="panel" key={current.ticket_id}>
      <h2>{current.ticket_id} · {current.severity === "S1" ? "Immediate danger" : "Safety review"}</h2>
      <div className="badges">
        {current.needs_trip_follow_up && <span className="badge">Trip link unavailable</span>}</div>
      {/* Receiving a case and a person acknowledging it are distinct events. */}
      <dl className="facts">
        <dt>Queue receipt</dt><dd>{received(current.queue_received_at, "Unavailable")}</dd>
        <dt>Routing deadline</dt><dd>{received(current.queue_deadline, "Unavailable")}</dd>
        {current.review_target && <><dt>Human review target</dt><dd>{received(current.review_target, "Unavailable")}</dd></>}
        {current.follow_up_ticket_id && <><dt>Linked safety case</dt><dd>{current.follow_up_ticket_id}</dd></>}
        <dt>Human acknowledgement</dt><dd>{received(current.human_acknowledged_at, "Pending")}</dd>
        <dt>Policy</dt><dd>{current.policy}</dd>
      </dl>
      {current.advisory === "flagged" && <p><strong>Advisory flag · human review requested</strong></p>}
      {current.advisory === "unavailable" && <p>Advisory screening unavailable. Follow the local checklist.</p>}
      <h3>Next 15 minutes</h3>
      <ol>{current.next_15_minutes.map(action => <li key={action}>{action}</li>)}</ol>
      {current.claimable && <button className="outline" disabled={writing}
        onClick={() => update("claim", current.ticket_id)}>Claim report</button>}
      {current.assigned_to_me && <>
        {!current.human_acknowledged_at && <button className="outline" disabled={writing}
          onClick={() => update("acknowledge", current.ticket_id)}>Acknowledge</button>}
        <SafetyGuidance key={current.ticket_id} caseId={current.ticket_id} />
        <ProposalButton ticketId={current.ticket_id} actionType="deactivate_driver" />
        {canRevealPhone && <Reveal reference={current.ticket_id} field="phone" />}
      </>}
      {reviewError && <p role="alert">{reviewError}</p>}
    </section>}
  </div>
}
