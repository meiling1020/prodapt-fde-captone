import type { ReactNode } from "react"

const columns = ["Ticket ID", "Ticket title", "Severity", "Status", "Queue receipt", "Assignment"]

const utcDateTime = new Intl.DateTimeFormat("en-GB", {
  timeZone: "UTC", day: "2-digit", month: "2-digit", year: "numeric",
  hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23",
})

export function TicketTableHead({ filters }: { filters?: ReactNode }) {
  return <thead>
    <tr>{columns.map(column => <th key={column} scope="col">{column}</th>)}</tr>
    {filters && <tr className="ticket-column-filters">{filters}</tr>}
  </thead>
}

export function TicketCategoryTabs({ categories, current, onSelect }: {
  categories: string[]; current: string; onSelect: (category: string) => void
}) {
  return <div className="ticket-category-tabs" role="group" aria-label="Ticket categories">
    <button aria-pressed={current === ""} onClick={() => onSelect("")}>All tickets</button>
    {[...new Set(categories)].sort().map(category => <button key={category} className="category"
      aria-pressed={current === category} onClick={() => onSelect(category)}>{category.replaceAll("_", " ")}</button>)}
  </div>
}

export function TicketTimestamp({ value, fallback = "Unavailable" }: { value: string | null; fallback?: string }) {
  if (!value) return fallback
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return fallback
  return <time className="ticket-time" dateTime={value} title="UTC">{utcDateTime.format(date).replace(",", "")}</time>
}
