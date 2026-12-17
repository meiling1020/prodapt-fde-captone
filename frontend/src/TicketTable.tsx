import type { ReactNode } from "react"

const columns = ["Ticket ID", "Ticket title", "Severity", "Status", "Queue receipt", "Assignment"]

const utcDateTime = new Intl.DateTimeFormat("en-GB", {
  timeZone: "UTC", day: "2-digit", month: "2-digit", year: "numeric",
  hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23",
})

export function TicketTableHead({ filters, severitySorted }: { filters?: ReactNode; severitySorted?: boolean }) {
  return <thead>
    <tr>{columns.map(column => <th key={column} scope="col"
      aria-sort={severitySorted && column === "Severity" ? "ascending" : undefined}>{column}</th>)}</tr>
    {filters && <tr className="ticket-column-filters">{filters}</tr>}
  </thead>
}

export function TicketCategoryTabs({ categories, current, onSelect }: {
  categories: string[]; current: string; onSelect: (category: string) => void
}) {
  const orderedCategories = [...new Set(categories)].filter(category => category !== "safety").sort()
  if (categories.includes("safety")) orderedCategories.unshift("safety")

  return <div className="ticket-category-tabs" role="group" aria-label="Ticket categories">
    <button aria-pressed={current === ""} onClick={() => onSelect("")}>All tickets</button>
    {orderedCategories.map(category => <button key={category} className="category"
      aria-pressed={current === category} onClick={() => onSelect(category)}>{category.replaceAll("_", " ")}</button>)}
  </div>
}

export function TicketTableRow({ id, title, severity = "—", status, receipt, assignment, selected, onToggle }: {
  id: string; title: string; severity?: ReactNode; status: string; receipt: string | null
  assignment: string; selected: boolean; onToggle: () => void
}) {
  return <tr className={selected ? "selected" : ""} onClick={onToggle}>
    <td><button aria-expanded={selected}>{id}</button></td>
    <td>{title}</td>
    <td>{severity}</td>
    <td className="category">{status.replaceAll("_", " ")}</td>
    <td><TicketTimestamp value={receipt} /></td>
    <td>{assignment}</td>
  </tr>
}

export function TicketTimestamp({ value, fallback = "Unavailable" }: { value: string | null; fallback?: string }) {
  if (!value) return fallback
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return fallback
  return <time className="ticket-time" dateTime={value} title="UTC">{utcDateTime.format(date).replace(",", "")}</time>
}
