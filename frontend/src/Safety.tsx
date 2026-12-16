import { ProposalButton, Reveal } from "./Review"
import { RiderReportFields, type RiderReportMetadata } from "./RiderReportFields"
import { SupportTicketDetails } from "./SupportTicketDetails"
import { TicketCategoryTabs, TicketTableHead, TicketTableRow, TicketTimestamp } from "./TicketTable"
import { TicketChat } from "./TicketChat"
import { TicketPolicy } from "./TicketPolicy"
import { TicketReply } from "./TicketReply"
import { useEffect, useId, useState } from "react"
import { api, RequestError } from "./api"

type Severity = "S1" | "S2" | "S3" | "S4"
type TicketListItem = {
  ticket_id: string
  title: string
  category: string
  status: string
  severity: Severity | null
  queue_received_at: string | null
  assignment: string
}
type QueueItem = TicketListItem & {
  kind: "safety"
  reason: string
  queue_deadline: string | null
  review_target: string | null
  follow_up_ticket_id: string | null
  advisory: "flagged" | "unavailable" | null
  assigned_to_me: boolean
  can_propose_suspension: boolean
  claimable: boolean
  human_acknowledged_at: string | null
  needs_trip_follow_up: boolean
  policy: string
  policy_summary: string
  next_15_minutes: string[]
}
type AdminTicket = QueueItem | (TicketListItem & { kind: "support"; assigned_to_me: boolean })

const emptyFilters = { id: "", title: "", severity: "", status: "", receipt: "", assignment: "" }
const severityLabel = (ticket: AdminTicket) => ticket.severity ?? (ticket.kind === "safety" ? "Review" : "None")
const severityBadge = (severity: Severity | null) => {
  if (severity === "S1") return "badge critical"
  if (severity === "S2") return "badge severity-s2"
  if (severity === "S3") return "badge severity-s3"
  return "badge"
}
const readable = (value: string) => value.charAt(0).toUpperCase() + value.slice(1).replaceAll("_", " ")

function ColumnSelect({ label, value, options, onChange }: {
  label: string; value: string; options: string[]; onChange: (value: string) => void
}) {
  return <select aria-label={label} value={value} onChange={event => onChange(event.currentTarget.value)}>
    <option value="">All</option>
    {options.map(option => <option key={option} value={option}>{readable(option)}</option>)}
  </select>
}

function SafetyReportDetails({ ticketId }: { ticketId: string }) {
  const [report, setReport] = useState<RiderReportMetadata>()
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

  return <section className="ticket-detail-section" aria-label="Rider report">
    <h3>Rider report</h3>
    {typeof statement === "string" ? <p className="report-description">{statement}</p>
      : <p role={statement === null ? "alert" : "status"}>
        {statement === null ? "Rider statement unavailable." : "Loading rider statement…"}
      </p>}
    {report ? <>
      <RiderReportFields report={report} ticketCategory="Safety report" />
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

function TicketAssignment({ ticketId, assignment, writing, onSave }: {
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
  return <>
    <dt id={selectId}>Assignment</dt>
    <dd className="ticket-assignment">
      <select aria-labelledby={selectId} value={assignee} disabled={writing || !choices}
        onChange={event => void save(event.currentTarget.value)}>
        {!choices?.reviewers.includes(assignee) &&
          <option value={assignee} disabled>{choices ? assignee || "Unassigned" : assignment}</option>}
        {choices?.reviewers.map(reviewer => <option key={reviewer} value={reviewer}>{reviewer}</option>)}
      </select>
      {error && <p role="alert">{error}</p>}
    </dd>
  </>
}

export function AdminTickets({ canRevealPhone }: { canRevealPhone: boolean }) {
  const [items, setItems] = useState<AdminTicket[]>()
  // Undefined selects the first visible result. Null keeps the detail pane closed.
  const [selected, setSelected] = useState<string | null>()
  const [category, setCategory] = useState("")
  const [filters, setFilters] = useState(emptyFilters)
  const [error, setError] = useState("")
  const [reviewError, setReviewError] = useState("")
  const [assignmentNotice, setAssignmentNotice] = useState("")
  const [writing, setWriting] = useState(false)

  useEffect(() => {
    let active = true
    // The server combines the permitted Support metadata and restricted Safety queue.
    api<{ items: AdminTicket[] }>("/tickets/admin-workbench")
      .then(data => { if (active) setItems(data.items) })
      .catch(err => {
        if (active) setError(err instanceof RequestError && err.status === 403
          ? "Workbench access is unavailable." : "Unable to load tickets. Try refreshing.")
      })
    return () => { active = false }
  }, [])

  if (error) return <p role="alert">{error}</p>
  if (!items) return <p role="status">Loading tickets…</p>

  const id = filters.id.trim().toLowerCase(), title = filters.title.trim().toLowerCase()
  const assignedToMe = filters.assignment === "Me"
  const visible = items.filter(item => item.ticket_id.toLowerCase().includes(id)
    && item.title.toLowerCase().includes(title)
    && (!filters.severity || severityLabel(item) === filters.severity)
    && (!category || item.category === category)
    && (!filters.status || item.status === filters.status)
    && (!filters.receipt || item.queue_received_at?.startsWith(filters.receipt))
    && (!filters.assignment || (assignedToMe ? item.assigned_to_me : item.assignment === filters.assignment)))
  const current = selected === null ? undefined : visible.find(item => item.ticket_id === selected) ?? visible[0]
  const options = (values: string[]) => [...new Set(values)].sort()

  function changeFilter(key: keyof typeof filters, value: string) {
    setFilters(previous => ({ ...previous, [key]: value }))
  }

  async function update(step: "claim" | "acknowledge", ticketId: string) {
    setWriting(true)
    setReviewError("")
    try {
      await api("/safety/" + encodeURIComponent(ticketId) + "/" + step, {})
      setItems((await api<{ items: AdminTicket[] }>("/tickets/admin-workbench")).items)
    } catch {
      setReviewError("Report update unavailable. Refresh the queue before retrying.")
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
        setItems((await api<{ items: AdminTicket[] }>("/tickets/admin-workbench")).items)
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
    <div className="workbench-split">
    <section className="panel case-list admin-ticket-list">
      <TicketCategoryTabs categories={items.map(item => item.category)} current={category} onSelect={setCategory} />
      <div className="filter-row">
        <button type="button" className="outline" aria-pressed={assignedToMe}
          onClick={() => changeFilter("assignment", assignedToMe ? "" : "Me")}>Assigned to me</button>
      </div>
      <div className="table-scroll" tabIndex={0} role="region" aria-label="Admin ticket list">
        <table aria-label="Admin tickets">
          <TicketTableHead filters={<>
            <td><input type="search" aria-label="Filter by Ticket ID" placeholder="Ticket ID" value={filters.id}
              maxLength={52} onChange={event => changeFilter("id", event.currentTarget.value)} /></td>
            <td><input type="search" aria-label="Filter by ticket title" placeholder="Ticket title" value={filters.title}
              onChange={event => changeFilter("title", event.currentTarget.value)} /></td>
            <td><ColumnSelect label="Filter by severity" value={filters.severity} options={options(items.map(severityLabel))}
              onChange={value => changeFilter("severity", value)} /></td>
            <td><ColumnSelect label="Filter by status" value={filters.status} options={options(items.map(item => item.status))}
              onChange={value => changeFilter("status", value)} /></td>
            <td><input type="date" aria-label="Filter by queue receipt date (UTC)" value={filters.receipt}
              onChange={event => changeFilter("receipt", event.currentTarget.value)} /></td>
            <td><ColumnSelect label="Filter by assignment" value={filters.assignment} options={options(["Me", ...items.map(item => item.assignment)])}
              onChange={value => changeFilter("assignment", value)} /></td>
          </>} />
          <tbody>{visible.map(item => <TicketTableRow key={item.ticket_id} id={item.ticket_id}
            title={item.title} status={item.status} receipt={item.queue_received_at} assignment={item.assignment}
            selected={item.ticket_id === current?.ticket_id}
            severity={item.kind === "safety"
              ? <span className={severityBadge(item.severity)}>{severityLabel(item)}</span>
              : undefined}
            onToggle={() => setSelected(item.ticket_id === current?.ticket_id ? null : item.ticket_id)} />)}
          {!visible.length && <tr><td colSpan={6}><p role="status">No tickets match the current filters.</p></td></tr>}
          </tbody>
        </table>
      </div>
    </section>
    {current?.kind === "support" && <section className="panel workbench-detail ticket-detail" aria-label="Support ticket overview">
      <header className="ticket-detail-header ticket-detail-heading">
        <div><p className="eyebrow">{current.ticket_id}</p><h2>{current.title}</h2></div>{deleteButton}
      </header>
      <dl className="facts">
        <dt>Category</dt><dd>{readable(current.category)}</dd>
        <dt>Status</dt><dd>{readable(current.status)}</dd>
        <dt>Queue receipt</dt><dd><TicketTimestamp value={current.queue_received_at} /></dd>
        <TicketAssignment key={current.ticket_id} ticketId={current.ticket_id} assignment={current.assignment}
          writing={writing} onSave={saveAssignment} />
      </dl>
      {current.assigned_to_me
        ? <SupportTicketDetails key={current.ticket_id}
            ticketId={current.ticket_id} category={current.category} writing={writing} />
        : <p>Only the assigned reviewer can open the rider report, analysis, and reply tools.
            Select your account under Assignment to review this ticket.</p>}
      {reviewError && <p role="alert">{reviewError}</p>}
    </section>}
    {current?.kind === "safety" && <section className="panel workbench-detail ticket-detail" aria-label="Safety ticket details" key={current.ticket_id}>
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
          {canRevealPhone && <Reveal reference={current.ticket_id} field="phone" />}
        </>}
      </section>
      {current.assigned_to_me && current.severity === null && current.reason === "needs_review" &&
        <SafetySeveritySuggestion ticketId={current.ticket_id} />}
      {current.assigned_to_me && <SafetyReportDetails ticketId={current.ticket_id} />}
      {/* Receiving a case and a person acknowledging it are distinct events. */}
      <section className="ticket-detail-section">
        <h3>Response timeline</h3>
        <dl className="facts">
          <dt>Queue receipt</dt><dd><TicketTimestamp value={current.queue_received_at} /></dd>
          <dt>Routing deadline</dt><dd><TicketTimestamp value={current.queue_deadline} /></dd>
          {current.review_target && <><dt>Human review target</dt><dd><TicketTimestamp value={current.review_target} /></dd></>}
          <dt>Human acknowledgement</dt><dd><TicketTimestamp value={current.human_acknowledged_at} fallback="Pending" /></dd>
          {current.follow_up_ticket_id && <><dt>Linked safety case</dt><dd>{current.follow_up_ticket_id}</dd></>}
          <TicketAssignment key={String(current.claimable)} ticketId={current.ticket_id} assignment={current.assignment}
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
      {current.assigned_to_me && <TicketReply ticketId={current.ticket_id} disabled={writing} />}
      {reviewError && <p role="alert">{reviewError}</p>}
    </section>}
    {current && (current.kind === "support" || current.assigned_to_me) &&
      <TicketChat key={`chat-${current.ticket_id}`} ticketId={current.ticket_id} agent={current.kind}
        supportCategory={current.assigned_to_me ? current.category : undefined} />}
    </div>
  </>
}
