import { ProposalButton } from "../Approvals"
import { Reveal } from "../Reveal"
import { RiderReportFields, type RiderReportMetadata } from "../RiderReportFields"
import { SupportTicketDetails } from "./SupportTicketDetails"
import { TicketTimestamp } from "../TicketTable"
import {
  emptyFilters, filterTickets, severityBadge, severityLabel, severityOrder, TicketList, TicketOverview,
  type Severity, type TicketListItem,
} from "./TicketList"
import { TicketChat } from "./TicketChat"
import { TicketPolicy } from "./TicketPolicy"
import { TicketReply } from "./TicketReply"
import { useEffect, useId, useState } from "react"
import { api, RequestError } from "../api"

type QueueItem = TicketListItem & {
  kind: "safety"
  severity_version: number
  reason: string
  queue_deadline: string | null
  review_target: string | null
  follow_up_ticket_id: string | null
  advisory: "flagged" | "unavailable" | null
  can_propose_suspension: boolean
  claimable: boolean
  human_acknowledged_at: string | null
  needs_trip_follow_up: boolean
  policy: string
  policy_summary: string
  next_15_minutes: string[]
}
type AdminTicket = QueueItem | (TicketListItem & { kind: "support" })

async function loadAdminTickets() {
  const { items } = await api<{ items: AdminTicket[] }>("/tickets/admin-workbench")
  // Stable sorting keeps deadline and receipt order within each severity.
  return items.sort((a, b) => severityOrder.indexOf(severityLabel(a)) - severityOrder.indexOf(severityLabel(b)))
}

function SafetyReportDetails({ ticketId, canRevealPhone }: { ticketId: string; canRevealPhone: boolean }) {
  const [report, setReport] = useState<RiderReportMetadata & {
    phone_available?: boolean
    review_context?: {
      captured_at: string
      synthetic_answers: boolean
      verified_completed_trip: boolean
      owned_prior_receipt: boolean
    }
  }>()
  const [statement, setStatement] = useState<string | null>()
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    let active = true
    const id = encodeURIComponent(ticketId)
    api<RiderReportMetadata>(`/safety/${id}/report`)
      .then(data => { if (active) setReport(data) })
      .catch(() => { if (active) setFailed(true) })
    api<{ value: string }>(`/review/${id}/reveal`, { field: "statement", purpose: "review_safety_report" })
      .then(({ value }) => { if (active) setStatement(value) })
      .catch(() => { if (active) setStatement(null) })
    return () => { active = false }
  }, [ticketId])

  const context = report?.review_context
  return <section className="ticket-detail-section" aria-label="Rider report">
    <h3>Rider report</h3>
    {typeof statement === "string" ? <p className="report-description">{statement}</p>
      : <p role={statement === null ? "alert" : "status"}>
        {statement === null ? "Rider statement unavailable." : "Loading rider statement…"}
      </p>}
    {report ? <>
      {context?.synthetic_answers && <p><strong>Demo data</strong> · Missing rider answers are simulated.</p>}
      <RiderReportFields report={report} safety />
      {context && <>
        <h3>Trip and prior report checks</h3>
        <dl className="facts">
          <dt>Verified completed trip</dt><dd>{context.verified_completed_trip ? "Yes" : "Not verified"}</dd>
          <dt>Owned prior receipt</dt><dd>{context.owned_prior_receipt ? "Yes" : "Not verified"}</dd>
          <dt>Records checked</dt><dd><TicketTimestamp value={context.captured_at} /></dd>
        </dl>
      </>}
      {canRevealPhone && report.phone_available === true && <Reveal reference={ticketId} field="phone" />}
      {canRevealPhone && report.phone_available === false && <p>No phone number on file for this report.</p>}
      {report.submitted_type !== "safety" && <p>Safety triage routed this report to the Safety queue.</p>}
    </> : <p role={failed ? "alert" : "status"}>{failed ? "Report details unavailable." : "Loading report details…"}</p>}
  </section>
}

function SafetySeveritySuggestion({ ticketId }: { ticketId: string }) {
  const [suggestion, setSuggestion] = useState<Severity | null>(null)

  useEffect(() => {
    let active = true
    api<{ suggestion: Severity | null }>(`/safety/${encodeURIComponent(ticketId)}/severity-suggestion`)
      .then(data => { if (active) setSuggestion(data.suggestion) })
      .catch(() => {})
    return () => { active = false }
  }, [ticketId])

  return suggestion && <p><strong>Model suggestion · {suggestion}</strong> (review only)</p>
}

type AssignmentOptions = { assigned_to: string | null; reviewers: string[] }
type AssignmentChange = { ticket_id: string; assigned_to: string; assigned_to_me: boolean }

function TicketAssignment({ adminId, ticketId, assignment, writing, onSave }: {
  adminId: string
  ticketId: string
  assignment: string
  writing: boolean
  onSave: (ticketId: string, assignedTo: string, expectedAssignee: string | null) => Promise<void>
}) {
  const selectId = useId()
  const [choices, setChoices] = useState<AssignmentOptions>()
  const [error, setError] = useState("")

  useEffect(() => {
    let active = true
    api<AssignmentOptions>(`/tickets/${encodeURIComponent(ticketId)}/assignment`)
      .then(data => { if (active) setChoices(data) })
      .catch(() => {
        if (active) setError("Assignment options unavailable. Refresh the queue and try again.")
      })
    return () => { active = false }
  }, [ticketId])

  async function save(reviewer: string) {
    if (!choices || !reviewer || reviewer === choices.assigned_to || writing) return
    setError("")
    try {
      await onSave(ticketId, reviewer, choices.assigned_to)
      setChoices({ ...choices, assigned_to: reviewer })
    } catch (err) {
      setError(err instanceof RequestError && err.status === 409 && err.detail
        ? err.detail : "Assignment unavailable. Refresh the queue and try again.")
    }
  }

  const assignee = choices?.assigned_to ?? ""
  const alternatives = choices?.reviewers.filter(id => id !== adminId && id !== assignee) ?? []

  function assignRandomly() {
    if (!alternatives.length) return
    void save(alternatives[Math.floor(Math.random() * alternatives.length)])
  }

  return <>
    <dt id={selectId}><span>Assignment</span></dt>
    <dd className="ticket-assignment">
      <select aria-labelledby={selectId} value={assignee} disabled={writing || !choices}
        onChange={event => void save(event.currentTarget.value)}>
        {!choices?.reviewers.includes(assignee) &&
          <option value={assignee} disabled>{choices ? assignee || "Unassigned" : assignment}</option>}
        {choices?.reviewers.map(reviewer => <option key={reviewer} value={reviewer}>{reviewer}</option>)}
      </select>
      <button type="button" className="outline" disabled={writing || !alternatives.length}
        onClick={assignRandomly}>Assign randomly</button>
      {choices && !alternatives.length && <p className="form-hint">No other eligible reviewers.</p>}
      {error && <p role="alert">{error}</p>}
    </dd>
  </>
}

function SeverityEditor({ ticket, writing, onSave }: {
  ticket: QueueItem
  writing: boolean
  onSave: (severity: Severity, reason: string) => void
}) {
  const [editing, setEditing] = useState(ticket.severity !== null)
  const [level, setLevel] = useState<Severity | "">(ticket.severity ?? "")
  const [reason, setReason] = useState("")
  if (!editing) return <section className="ticket-detail-section">
    <button type="button" className="outline" disabled={writing}
      onClick={() => setEditing(true)}>Reclassify severity</button>
  </section>
  return <section className="ticket-detail-section">
    <h3>{ticket.severity ? "Edit severity" : "Classify report"}</h3>
    <label>Safety severity
      <select autoFocus={ticket.severity === null} value={level} disabled={writing} onChange={e => setLevel(e.target.value as Severity)}>
        <option value="" disabled>Choose severity</option>
        <option value="S1">S1 · Immediate danger</option>
        <option value="S2">S2 · Serious past incident</option>
        <option value="S3">S3 · Concerning driving</option>
        <option value="S4">S4 · Follow-up</option>
      </select>
    </label>
    {level && level !== ticket.severity && <>
      <label>Decision reason
        <select value={reason} disabled={writing} onChange={e => setReason(e.target.value)}>
          <option value="">Choose a reason</option>
          <option value="report_review">Reviewed original report</option>
          <option value="rider_update">Rider provided an update</option>
          <option value="new_evidence">New evidence received</option>
          <option value="classification_correction">Corrected a classification error</option>
        </select>
      </label>
      {ticket.severity === "S1" && <p role="alert">This removes the ticket from immediate danger priority. Confirm the risk has been reviewed.</p>}
      {level === "S1" && <p role="alert">Saving S1 prioritises this report for immediate follow-up.</p>}
      <button type="button" disabled={writing || !reason} onClick={() => onSave(level, reason)}>Save severity</button>
    </>}
  </section>
}

export function AdminTickets({ adminId, canRevealPhone, initialTicket = "" }: { initialTicket?: string; adminId: string; canRevealPhone: boolean }) {
  const [items, setItems] = useState<AdminTicket[]>()
  // Undefined selects the first visible result. Null keeps the detail pane closed.
  const [selected, setSelected] = useState<string | null | undefined>(initialTicket || undefined)
  const [category, setCategory] = useState("")
  const [filters, setFilters] = useState({ ...emptyFilters, id: initialTicket })
  const [error, setError] = useState("")
  const [reviewError, setReviewError] = useState("")
  const [assignmentNotice, setAssignmentNotice] = useState("")
  const [writing, setWriting] = useState(false)

  useEffect(() => {
    let active = true
    // The server combines the permitted Support metadata and restricted Safety queue.
    loadAdminTickets()
      .then(items => { if (active) setItems(items) })
      .catch(err => {
        if (active) setError(err instanceof RequestError && err.status === 403
          ? "Workbench access is unavailable." : "Unable to load tickets. Try refreshing.")
      })
    return () => { active = false }
  }, [])

  if (error) return <p role="alert">{error}</p>
  if (!items) return <p role="status">Loading tickets…</p>

  const visible = filterTickets(items, category, filters).filter(item =>
    !initialTicket || filters.id !== initialTicket || item.ticket_id === initialTicket)
  const current = selected === null ? undefined : visible.find(item => item.ticket_id === selected) ?? visible[0]

  function changeFilter(key: keyof typeof filters, value: string) {
    setFilters(previous => ({ ...previous, [key]: value }))
  }

  async function update(step: "claim" | "acknowledge", ticketId: string) {
    setWriting(true)
    setReviewError("")
    try {
      await api("/safety/" + encodeURIComponent(ticketId) + "/" + step, {})
      setItems(await loadAdminTickets())
    } catch {
      setReviewError("Report update unavailable. Refresh the queue before retrying.")
    } finally {
      setWriting(false)
    }
  }

  async function saveSeverity(ticket: QueueItem, severity: Severity, reason: string) {
    setWriting(true)
    setReviewError("")
    setAssignmentNotice("")
    try {
      await api("/safety/" + encodeURIComponent(ticket.ticket_id) + "/severity", {
        severity, reason, expected_version: ticket.severity_version, expected_severity: ticket.severity,
      })
      setItems(await loadAdminTickets())
      changeFilter("severity", "")
      setSelected(ticket.ticket_id)
      setAssignmentNotice(ticket.ticket_id + " severity saved as " + severity + ".")
    } catch (err) {
      setError(err instanceof RequestError && err.status === 409
        ? "Severity has changed. Refresh the queue and review the latest decision."
        : "Unable to confirm the severity update. Refresh the queue before retrying.")
    } finally {
      setWriting(false)
    }
  }

  async function saveAssignment(ticketId: string, assignedTo: string, expectedAssignee: string | null) {
    setWriting(true)
    setAssignmentNotice("")
    setReviewError("")
    try {
      const change = await api<AssignmentChange>(`/tickets/${encodeURIComponent(ticketId)}/assignment`,
        { assigned_to: assignedTo, expected_assigned_to: expectedAssignee })
      // Clear restricted details immediately when the server confirms a handoff.
      setItems(previous => previous?.flatMap(item => {
        if (item.ticket_id !== change.ticket_id) return [item]
        if (item.kind === "safety" && !change.assigned_to_me) return []
        return [{ ...item, assigned_to_me: change.assigned_to_me,
          assignment: change.assigned_to_me ? "Me" : change.assigned_to }]
      }))
      setAssignmentNotice(`${change.ticket_id} assigned to ${change.assigned_to}.`)
      try {
        setItems(await loadAdminTickets())
      } catch {
        setAssignmentNotice(`${change.ticket_id} assigned to ${change.assigned_to}. Refresh the queue to update the list.`)
      }
    } finally {
      setWriting(false)
    }
  }

  async function remove(ticketId: string) {
    if (!window.confirm(`Delete ${ticketId} from the Workbench? Its audit history will be kept.`)) return
    setWriting(true)
    setReviewError("")
    try {
      await api(`/tickets/${encodeURIComponent(ticketId)}/delete`, {})
      setItems(previous => previous?.filter(item => item.ticket_id !== ticketId))
      setSelected(previous => previous === undefined || previous === ticketId ? null : previous)
    } catch (err) {
      if (err instanceof RequestError && (err.status === 405 || (err.status === 404 && err.detail === "Not Found"))) {
        setReviewError("The running API does not have ticket deletion yet. Restart the API, then refresh the Workbench.")
      } else if (err instanceof RequestError && err.status === 409) {
        setReviewError(err.detail === "Acknowledge the Safety report before deleting it"
          ? "Acknowledge the Safety report before deleting it."
          : "Finish the pending approval or active action before deleting this ticket.")
      } else if (err instanceof RequestError && (err.status === 403 || err.status === 404)) {
        setReviewError("This ticket is no longer available for deletion. Refresh the Workbench.")
      } else {
        setReviewError("Unable to delete the ticket. Try again when the API is reachable.")
      }
    } finally {
      setWriting(false)
    }
  }

  const deleteButton = current && (current.kind === "support" || current.assigned_to_me)
    ? <button className="outline ticket-delete" onClick={() => remove(current.ticket_id)}
        disabled={writing || (current.kind === "safety" && !current.human_acknowledged_at)}
        title={current.kind === "safety" && !current.human_acknowledged_at ? "Acknowledge the report first" : undefined}>
        Delete ticket
      </button> : null

  return <>
    {assignmentNotice && <p role="status">{assignmentNotice}</p>}
    <div className="workbench-split ticket-split">
    <TicketList admin items={items} visible={visible} category={category} filters={filters}
      selectedTicketId={current?.ticket_id} onCategoryChange={value => { setCategory(value); setSelected(undefined) }}
      onFilterChange={(key, value) => { changeFilter(key, value); setSelected(undefined) }}
      onToggleTicket={ticketId => setSelected(ticketId === current?.ticket_id ? null : ticketId)} />
    {current?.kind === "support" && <section className="panel workbench-detail ticket-detail" aria-label="Support ticket overview">
      <TicketOverview ticket={current} action={deleteButton}>
        <TicketAssignment adminId={adminId} key={current.ticket_id} ticketId={current.ticket_id} assignment={current.assignment}
          writing={writing} onSave={saveAssignment} />
      </TicketOverview>
      {current.assigned_to_me
        ? <SupportTicketDetails key={current.ticket_id}
            ticketId={current.ticket_id} category={current.category} writing={writing} />
        : <p>Only the assigned reviewer can open the rider report, analysis, and reply tools.
            Select your account under Assignment to review this ticket.</p>}
      {reviewError && <p role="alert">{reviewError}</p>}
    </section>}
    {current?.kind === "safety" && <section className="panel workbench-detail ticket-detail" aria-label="Safety ticket details" key={current.ticket_id + ":" + current.severity_version}>
      <header className="ticket-detail-header">
        <div className="ticket-detail-heading">
          <div><p className="eyebrow">{current.ticket_id}</p>
            <h2>{current.severity === "S1" ? "Immediate danger" : "Safety review"}</h2></div>{deleteButton}
        </div>
        <div className="badges">
          <span className={severityBadge(current.severity)}>{current.severity ?? "Awaiting classification"}</span>
          <span className="badge muted category">{current.status.replaceAll("_", " ")}</span>
          {current.needs_trip_follow_up && <span className="badge muted">Trip link unavailable</span>}
        </div>
      </header>
      <section className={current.severity === "S1" ? "ticket-detail-section urgent-rider-follow-up" : "ticket-detail-section"}>
        <h3>{current.severity === "S1" ? "Urgent rider follow-up" : "Next 15 minutes"}</h3>
        <ol>{current.next_15_minutes.map(action => <li key={action}>{action}</li>)}</ol>
        {current.claimable && <button className="outline ticket-review-button" disabled={writing}
          onClick={() => update("claim", current.ticket_id)}>Claim report</button>}
        {current.assigned_to_me && <>
          {!current.human_acknowledged_at && <button className="outline ticket-review-button" disabled={writing}
            onClick={() => update("acknowledge", current.ticket_id)}>Acknowledge</button>}
        </>}
      </section>
      {current.assigned_to_me && current.severity === null && current.reason === "needs_review" &&
        <SafetySeveritySuggestion ticketId={current.ticket_id} />}
      {current.assigned_to_me && <SafetyReportDetails ticketId={current.ticket_id} canRevealPhone={canRevealPhone} />}
      {current.assigned_to_me && <SeverityEditor ticket={current} writing={writing}
        onSave={(level, reason) => saveSeverity(current, level, reason)} />}
      {/* Receiving a case and a person acknowledging it are distinct events. */}
      <section className="ticket-detail-section">
        <h3>Response timeline</h3>
        <dl className="facts">
          <dt>Queue receipt</dt><dd><TicketTimestamp value={current.queue_received_at} /></dd>
          <dt>{current.severity_version ? "Original routing deadline" : "Routing deadline"}</dt><dd><TicketTimestamp value={current.queue_deadline} /></dd>
          {current.review_target && <><dt>Human review target</dt><dd><TicketTimestamp value={current.review_target} /></dd></>}
          <dt>Human acknowledgement</dt><dd><TicketTimestamp value={current.human_acknowledged_at} fallback="Pending" /></dd>
          {current.follow_up_ticket_id && <><dt>Linked safety case</dt><dd>{current.follow_up_ticket_id}</dd></>}
          <TicketAssignment adminId={adminId} key={String(current.claimable)} ticketId={current.ticket_id} assignment={current.assignment}
            writing={writing} onSave={saveAssignment} />
        </dl>
      </section>
      {current.assigned_to_me ? <TicketPolicy key={current.ticket_id} ticketId={current.ticket_id}
        heading="Applicable safety policy" fallback={<>
          <p><strong>{current.policy}</strong></p>
          <p>{current.policy_summary}</p>
        </>} /> : <section className="ticket-detail-section">
          <h3>Local safety policy</h3>
          <p><strong>{current.policy}</strong></p>
          <p>{current.policy_summary}</p>
        </section>}
      {current.advisory === "flagged" && <p><strong>Advisory flag · human review requested</strong></p>}
      {current.advisory === "unavailable" && <p>Advisory screening unavailable. Follow the local checklist.</p>}
      {current.can_propose_suspension && <section className="ticket-detail-section">
        <h3>Driver review</h3>
        <ProposalButton ticketId={current.ticket_id} actionType="deactivate_driver" />
      </section>}
      {current.assigned_to_me && <TicketReply key={current.ticket_id} ticketId={current.ticket_id} disabled={writing} />}
      {reviewError && <p role="alert">{reviewError}</p>}
    </section>}
    {current && (current.kind === "support" || current.assigned_to_me) &&
      <TicketChat key={`chat-${current.ticket_id}-${current.kind === "safety" ? current.severity_version : 0}`} ticketId={current.ticket_id} agent={current.kind}
        supportCategory={current.assigned_to_me ? current.category : undefined} />}
    </div>
  </>
}
