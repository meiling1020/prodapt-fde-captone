import { RefreshIcon } from "./RefreshIcon"
import { useEffect, useRef, useState, type FormEvent } from "react"
import { api, RequestError } from "./api"
import { TicketTimestamp } from "./TicketTable"
import type { Reply } from "./workbench/TicketReply"

type Receipt = { ticket_id: string; message: string }
type SubmittedReceipt = Receipt & { submittedCategory: string }

export const reportCategories: Record<string, string> = {
  fare_dispute: "Fare dispute",
  route: "Route complaint",
  payment: "Payment issue",
  lost_item: "Lost item",
  safety: "Safety concern",
}

export const safetyIndicatorLabels = {
  immediate_danger: "Immediate danger",
  ongoing: "Incident still happening",
  injury: "Injury reported",
  safe_now: "Are you somewhere safe now?",
  new_safety_concern: "Is there a new safety concern?",
}

export const safetyIncidentLabels = {
  physical_harm: "Physical harm or assault",
  threat: "Threat or intimidation",
  unsafe_driving: "Concerning driving",
  other: "Other safety concern",
}

export function Report() {
  return <>
    <ReportForm />
    <RiderReplies />
  </>
}

function ReplyDecision({ reply }: { reply: Reply }) {
  const [decision, setDecision] = useState(reply)
  const [editing, setEditing] = useState(false)
  const [comment, setComment] = useState("")
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState("")

  async function submit(resolved: boolean) {
    if (saving || (!resolved && !comment.trim())) return
    setSaving(true)
    setError("")
    try {
      setDecision(await api<Reply>(`/reports/${encodeURIComponent(reply.ticket_id)}/feedback`, {
        sent_at: reply.sent_at, resolved, comment: resolved ? "" : comment.trim(),
      }))
    } catch (err) {
      setError(err instanceof RequestError && err.status === 409
        ? "This reply has changed. Refresh replies to see the latest outcome."
        : "Could not confirm your response. Please try again.")
    } finally {
      setSaving(false)
    }
  }

  if (decision.resolved !== undefined) return <>
    <strong role="status">{decision.resolved ? "Resolved" : "Ticket reopened"}</strong>
    {decision.comment && <p className="report-description">{decision.comment}</p>}
  </>
  return <>
    {editing ? <form onSubmit={event => { event.preventDefault(); void submit(false) }}>
      <label>What still needs attention?
        <textarea required rows={3} maxLength={2000} disabled={saving} value={comment}
          onChange={event => setComment(event.target.value)} />
      </label>
      <div className="ticket-reply-actions">
        <button disabled={saving || !comment.trim()}>Reopen ticket</button>
        <button type="button" className="outline" disabled={saving}
          onClick={() => { setEditing(false); setError("") }}>Cancel</button>
      </div>
    </form> : <>
      <strong>Is your issue resolved?</strong>
      <div className="ticket-reply-actions">
        <button disabled={saving} onClick={() => submit(true)}>Resolved</button>
        <button className="outline" disabled={saving} onClick={() => setEditing(true)}>Not resolved</button>
      </div>
    </>}
    {error && <p role="alert">{error}</p>}
  </>
}

function RiderReplies() {
  const [items, setItems] = useState<Reply[]>([])
  const [revision, setRevision] = useState(0)
  const [busy, setBusy] = useState(true)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    let active = true
    api<{ items: Reply[] }>("/reports/replies")
      .then(result => { if (active) setItems(result.items) })
      .catch(() => { if (active) setFailed(true) })
      .finally(() => { if (active) setBusy(false) })
    return () => { active = false }
  }, [revision])

  return <section className="report-page" aria-label="Ticket replies">
    <div className="panel ticket-detail-section">
      <h2>Ticket replies</h2>
      {busy && <p role="status">Loading replies…</p>}
      {failed && <p role="alert">Replies unavailable. Try refreshing.</p>}
      {!busy && !failed && !items.length && <p>No replies yet.</p>}
      {items.map(reply => <article key={reply.ticket_id} className="ticket-detail-section">
        <h3>{reply.ticket_id}</h3>
        <p><TicketTimestamp value={reply.sent_at} /></p>
        <p className="report-description">{reply.message}</p>
        <ReplyDecision key={reply.sent_at + String(reply.resolved)} reply={reply} />
      </article>)}
      <button className="outline secondary refresh-action ticket-review-button" disabled={busy} onClick={() => {
        setBusy(true)
        setFailed(false)
        setRevision(previous => previous + 1)
      }}><RefreshIcon />Refresh replies</button>
    </div>
  </section>
}

function ReportForm() {
  const [category, setCategory] = useState("")
  const [followUp, setFollowUp] = useState(false)
  const [priorTicket, setPriorTicket] = useState("")
  const [receipt, setReceipt] = useState<SubmittedReceipt>()
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)
  // Keep the timestamp and key for retries of the same report.
  const retry = useRef<{ key: string; time: string } | null>(null)

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    retry.current ??= { key: crypto.randomUUID(), time: new Date().toISOString() }
    const body = {
      type: category,
      description: String(data.get("description")).trim(),
      trip_id: String(data.get("trip_id")).trim() || null,
      follow_up_ticket_id: String(data.get("follow_up_ticket_id") ?? "").trim() || null,
      reported_at: retry.current.time,
      safety_indicators: {
        ...Object.fromEntries(Object.keys(safetyIndicatorLabels).map(name => {
          const answer = data.get(name)
          return [name, answer ? answer === "yes" : null]
        })),
        incident_kind: data.get("incident_kind") || null,
      },
    }

    setError("")
    setBusy(true)
    try {
      const response = await api<Receipt>("/reports", body, retry.current.key)
      setReceipt({ ...response, submittedCategory: body.type })
      retry.current = null
      setCategory("")
      setFollowUp(false)
      setPriorTicket("")
    } catch (err) {
      setError(err instanceof RequestError && err.status === 422
        ? "Check the description and reference formats." : "No receipt confirmed. Retry the same report.")
    } finally {
      setBusy(false)
    }
  }

  if (receipt) return <section className="panel report-page receipt" role="status">
    <h1>Report received</h1>
    <p>{receipt.message}</p>
    <div className="reference">Ticket ID <strong>{receipt.ticket_id}</strong></div>
    <div className="receipt-actions">
      <button className="outline" onClick={() => setReceipt(undefined)}>Submit another report</button>
      {receipt.submittedCategory === "safety" && <button className="outline" onClick={() => {
        setCategory("safety")
        setFollowUp(true)
        setPriorTicket(receipt.ticket_id)
        setReceipt(undefined)
      }}>Follow up on this safety ticket</button>}
    </div>
  </section>

  return <div className="report-page">
    <h1>Report a trip issue</h1>
    <form className="panel" onSubmit={submit} onChange={() => { retry.current = null; setError("") }}>
      <fieldset disabled={busy}>
        <label>Issue category
          <select name="type" value={category} required onChange={event => {
            setCategory(event.target.value)
            setFollowUp(false)
            setPriorTicket("")
          }}>
            <option value="" disabled>Choose a category</option>
            {Object.entries(reportCategories).map(([value, label]) =>
              <option key={value} value={value}>{label}</option>)}
          </select>
        </label>
        <label>Trip ID (optional)
          <input name="trip_id" placeholder="T-101" pattern={'T-[A-Za-z0-9_\\-]{1,48}'} maxLength={50} />
        </label>
        <p className="form-hint">Use the reference from your trip receipt if you have it.</p>
        <label>What happened?
          <textarea name="description" required maxLength={2000} rows={5} aria-describedby="report-hint" />
        </label>
        <p className="form-hint" id="report-hint">Include what happened and when. Leave out passwords, payment card numbers and home addresses.</p>
        {category === "safety" && <fieldset className="report-safety">
          <legend>Safety details</legend>
          <p>If you need emergency help, contact your local emergency services directly.</p>
          <label>Safety report type
            <select value={followUp ? "follow-up" : "new"} onChange={event => {
              setFollowUp(event.target.value === "follow-up")
              setPriorTicket("")
            }}>
              <option value="new">Report a safety concern</option>
              <option value="follow-up">Follow up on a previous safety ticket</option>
            </select>
          </label>
          {followUp && <label>Previous safety ticket (optional)
            <input name="follow_up_ticket_id" placeholder="TKT-123" pattern={'TKT-[A-Za-z0-9_\\-]{1,48}'} maxLength={52}
              value={priorTicket} onChange={event => setPriorTicket(event.target.value)} />
          </label>}
          {Object.entries(safetyIndicatorLabels).filter(([name]) => name !== "new_safety_concern" || followUp).map(([name, label]) => <div key={name}>
            <label htmlFor={name}>{label}</label>
            <select id={name} name={name}>
              <option value="">{name === "safe_now" || name === "new_safety_concern" ? "Unsure or unanswered" : "Unknown"}</option>
              <option value="yes">Yes</option><option value="no">No</option>
            </select>
          </div>)}
          <label>What kind of incident was it? (optional)
            <select name="incident_kind">
              <option value="">Unsure or unanswered</option>
              {Object.entries(safetyIncidentLabels).map(([value, label]) =>
                <option key={value} value={value}>{label}</option>)}
            </select>
          </label>
        </fieldset>}
        {error && <p role="alert">{error}</p>}
        <button className="primary" disabled={busy}>{busy ? "Submitting…" : "Submit report"}</button>
      </fieldset>
    </form>
  </div>
}
