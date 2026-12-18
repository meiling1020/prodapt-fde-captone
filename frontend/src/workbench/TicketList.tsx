import { localDay, regionalTime } from "../regionalTime"
import { useEffect, useRef, useState, type ReactNode } from "react"
import { TicketCategoryTabs, TicketTableHead, TicketTableRow, TicketTimestamp } from "../TicketTable"

export type Severity = "S1" | "S2" | "S3" | "S4"
export type TicketListItem = {
  kind: "support" | "safety"
  assigned_to_me: boolean
  ticket_id: string
  title: string
  category: string
  status: string
  severity: Severity | null
  queue_received_at: string | null
  assignment: string
}
const supportShortcuts = ["Me", "Unassigned"]
const adminShortcuts = [...supportShortcuts, "Assigned to others"]

function matchesAssignment(item: TicketListItem, filter: string) {
  if (!filter) return true
  if (filter === "Me") return item.assigned_to_me
  if (filter === "Assigned to others") return !item.assigned_to_me && item.assignment !== "Unassigned"
  return item.assignment === filter
}

export const emptyFilters = { id: "", title: "", severity: "", status: "", receipt: "", assignment: "" }
export const severityLabel = (ticket: TicketListItem) => ticket.severity ?? (ticket.kind === "safety" ? "Review" : "None")
export const severityOrder = ["S1", "S2", "S3", "S4", "Review", "None"]

export const severityBadge = (severity: Severity | null) => {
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

export function filterTickets<T extends TicketListItem>(items: T[], category: string, filters: typeof emptyFilters) {
  const id = filters.id.trim().toLowerCase(), title = filters.title.trim().toLowerCase()
  return items.filter(item => item.ticket_id.toLowerCase().includes(id)
    && item.title.toLowerCase().includes(title)
    && (!filters.severity || severityLabel(item) === filters.severity)
    && (!category || item.category === category)
    && (!filters.status || item.status === filters.status)
    && (!filters.receipt || localDay(item.queue_received_at) === filters.receipt)
    && matchesAssignment(item, filters.assignment))
}

const pageSize = 50

export function TicketList({
  admin = false,
  items, visible, category, filters, selectedTicketId, onCategoryChange, onFilterChange, onToggleTicket,
}: {
  admin?: boolean
  items: TicketListItem[]
  visible: TicketListItem[]
  category: string
  filters: typeof emptyFilters
  selectedTicketId: string | undefined
  onCategoryChange: (category: string) => void
  onFilterChange: (key: keyof typeof emptyFilters, value: string) => void
  onToggleTicket: (ticketId: string) => void
}) {
  // Follow the selection after a claim or re-sort, and keep the page when details close.
  const [collapsedStart, setCollapsedStart] = useState(0)
  const scroll = useRef<HTMLDivElement>(null)
  const index = selectedTicketId === undefined
    ? Math.min(collapsedStart, visible.length - 1)
    : visible.findIndex(item => item.ticket_id === selectedTicketId)
  const start = Math.floor(Math.max(0, index) / pageSize) * pageSize
  const end = Math.min(start + pageSize, visible.length)
  useEffect(() => {
    if (scroll.current) scroll.current.scrollTop = 0
  }, [start, category, filters])

  const assignedCount = filters.assignment === "Me" ? visible.length
    : filterTickets(items, category, { ...filters, assignment: "Me" }).length
  const assignmentShortcuts = admin ? adminShortcuts : supportShortcuts
  const tableName = admin ? "Admin tickets" : filters.assignment === "Me" ? "Assigned Support tickets"
    : filters.assignment === "Unassigned" ? "Unassigned Support tickets" : "Support tickets"
  const empty = !admin && filters.assignment === "Me" && !items.some(item => item.assigned_to_me)
    ? "No Support tickets assigned."
    : !admin && filters.assignment === "Unassigned" && !items.some(item => !item.assigned_to_me)
    ? "No unassigned Support tickets." : "No tickets match the current filters."
  const options = (values: string[]) => [...new Set(values)].sort()

  return <section className="panel case-list workbench-ticket-list">
    <TicketCategoryTabs categories={items.map(item => item.category)} current={category} onSelect={onCategoryChange} />
    <div className="filter-row assignment-tabs" role="group" aria-label="Assignment shortcuts">
      {assignmentShortcuts.map(value =>
        <button key={value} type="button" className="outline" aria-pressed={filters.assignment === value}
          aria-description={value === "Me" ? `${assignedCount} matching tickets assigned to you` : undefined}
          onClick={() => onFilterChange("assignment", filters.assignment === value ? "" : value)}>
          {value === "Me" ? <>Assigned to me <span className="count" aria-hidden="true">{assignedCount.toLocaleString("en-IN")}</span></> : value}
        </button>)}
    </div>
    <div ref={scroll} className="table-scroll" tabIndex={0} role="region" aria-label={admin ? "Admin ticket list" : "Support ticket list"}>
      <table aria-label={tableName}>
        <TicketTableHead severitySorted={admin} filters={<>
          <td><input type="search" aria-label="Filter by Ticket ID" placeholder="Ticket ID" value={filters.id}
            maxLength={52} onChange={event => onFilterChange("id", event.currentTarget.value)} /></td>
          <td><input type="search" aria-label="Filter by ticket title" placeholder="Ticket title" value={filters.title}
            onChange={event => onFilterChange("title", event.currentTarget.value)} /></td>
          <td><ColumnSelect label="Filter by severity" value={filters.severity} options={severityOrder.filter(level => items.some(item => severityLabel(item) === level))}
            onChange={value => onFilterChange("severity", value)} /></td>
          <td><ColumnSelect label="Filter by status" value={filters.status} options={options(items.map(item => item.status))}
            onChange={value => onFilterChange("status", value)} /></td>
          <td><input type="date" aria-label={`Filter by queue receipt date (${regionalTime().label})`} value={filters.receipt}
            onChange={event => onFilterChange("receipt", event.currentTarget.value)} /></td>
          <td><ColumnSelect label="Filter by assignment" value={filters.assignment} options={options([...assignmentShortcuts, ...items.map(item => item.assignment)])}
            onChange={value => onFilterChange("assignment", value)} /></td>
        </>} />
        <tbody>{visible.slice(start, end).map(item => <TicketTableRow key={item.ticket_id} id={item.ticket_id}
          title={item.title} status={item.status} receipt={item.queue_received_at} assignment={item.assignment}
          selected={item.ticket_id === selectedTicketId}
          severity={item.kind === "safety"
            ? <span className={severityBadge(item.severity)}>{severityLabel(item)}</span>
            : undefined}
          onToggle={() => { setCollapsedStart(start); onToggleTicket(item.ticket_id) }} />)}
        {!visible.length && <tr><td colSpan={6}><p role="status">{empty}</p></td></tr>}
        </tbody>
      </table>
    </div>
    {visible.length > pageSize && <div className="filter-row ticket-pages" role="group" aria-label="Ticket pages">
      <span aria-live="polite">{start + 1}–{end} of {visible.length}</span>
      {start > 0 && <button onClick={() => onToggleTicket(visible[start - pageSize].ticket_id)}>Previous</button>}
      {end < visible.length && <button onClick={() => onToggleTicket(visible[end].ticket_id)}>Next</button>}
    </div>}
  </section>
}

export function TicketOverview({ ticket, action, children }: {
  ticket: TicketListItem; action?: ReactNode; children: ReactNode
}) {
  return <>
    <header className="ticket-detail-header ticket-detail-heading">
      <div><p className="eyebrow">{ticket.ticket_id}</p><h2>{ticket.title}</h2></div>{action}
    </header>
    <dl className="facts">
      <dt>Category</dt><dd>{readable(ticket.category)}</dd>
      <dt>Status</dt><dd>{readable(ticket.status)}</dd>
      <dt>Queue receipt</dt><dd><TicketTimestamp value={ticket.queue_received_at} /></dd>
      {children}
    </dl>
  </>
}
