import { regionalTime } from "./regionalTime"
import { PageChat } from "./workbench/PageChat"
import { useEffect, useState } from "react"
import { api, RequestError } from "./api"
import { TicketTimestamp } from "./TicketTable"

const costUsd = new Intl.NumberFormat(undefined, { style: "currency", currency: "USD", maximumFractionDigits: 6 })

type Entry = {
  area: string; source: string; id: number; occurred_at: string; actor_id: string | null; event: string
  resource: string; outcome: string; reason: string | null; ticket_id: string | null
  action_id: string | null; review_id?: string | null; incident_id: string | null; trace_id: string | null
  provider: string | null; duration_ms: number | null; tokens?: number | null; cost_microusd?: number | null
}

type AuditResponse = { items: Entry[]; ticket_id: string | null }
const readable = (value: string) => value.replaceAll("_", " ")
const outcomes = [
  "accepted", "allowed", "bm25_only", "budget_blocked", "denied", "error", "fallback", "hybrid",
  "informational", "late", "matched", "met", "needs_review", "no_refund", "processed", "published",
  "recorded", "refund", "rejected", "rejected_records", "revealed", "route_consistent", "route_deviation",
  "rules_only", "unavailable",
]
const seconds = (ms: number | null) => ms === null ? "Unmeasured" : `${(ms / 1000).toFixed(2)} s`

export function Audit() {
  const [event, setEvent] = useState<Entry>()
  const [query, setQuery] = useState({ ticket: "", filters: "" })
  const [data, setData] = useState<AuditResponse>()
  const [error, setError] = useState("")

  useEffect(() => {
    let active = true
    const filter = query.ticket ? `&ticket_id=${encodeURIComponent(query.ticket)}` : query.filters
    api<AuditResponse>(`/audit?limit=100&include_metrics=false${filter}`)
      .then(result => {
        if (!active) return
        // Do not show a global feed as a ticket trace if an older API ignores the filter.
        const expectedTicket = query.ticket || new URLSearchParams(query.filters).get("ticket_id")
        if (result.ticket_id !== expectedTicket || result.items.some(row => !row.area)) {
          setError("Audit needs the updated API. Restart the local API, then select Retry.")
          return
        }
        setData(result)
      })
      .catch(err => {
        if (active) setError(err instanceof RequestError && err.status === 403
          ? "Audit access is unavailable." : "Unable to load the audit feed.")
      })
    return () => { active = false }
  }, [query])

  function load(ticket: string | null, filters = query.filters) {
    // Clear the old results while the server loads the selected trace or the recent feed.
    setEvent(undefined)
    setData(undefined)
    setError("")
    setQuery({ ticket: ticket ?? "", filters })
  }

  return <div className="audit-view">
    <h1>Audit</h1>
    <PageChat title={event ? `Audit · ${readable(event.event)}` : data?.ticket_id ? `Audit · ${data.ticket_id}` : "Audit"}
      contextId={event && `${event.source}-${event.id}`} ticketId={event?.ticket_id ?? data?.ticket_id ?? undefined}
      summary={event ? `${event.area} · ${readable(event.event)} · ${readable(event.outcome)}`
        : data ? `${data.items.length} events in this view.` : "Review recorded events and ticket traces."}
      next={query.ticket ? "Read the trace in chronological order. Compare each event with its outcome."
        : "Filter by tab, date or outcome. Use View trace to follow a ticket in chronological order."} />
    <form className="panel audit-filters" hidden={!!query.ticket} aria-label="Audit filters"
      onSubmit={e => {
        e.preventDefault()
        const params = new URLSearchParams()
        new FormData(e.currentTarget).forEach((value, key) => {
          const text = String(value).trim()
          if (text) params.set(key, text)
        })
        if (params.has("day")) params.set("local_day", "true")
        load(null, params.size ? `&${params}` : "")
      }} onReset={() => load(null, "")}>
      <label>Date ({regionalTime().label})<input type="date" name="day" /></label>
      <label>Tab<select name="area">
        <option value="">All tabs</option>
        {["Workbench", "Incidents", "Licence reviews", "Approvals", "Audit", "Rider report", "Driver records", "System"]
          .map(area => <option key={area}>{area}</option>)}
      </select></label>
      <label>Source<select name="source">
        <option value="">All sources</option>
        <option value="access">API access audit</option>
        <option value="action">Sensitive action audit</option>
        <option value="trace">Service telemetry</option>
      </select></label>
      <label>Actor<input name="actor_id" placeholder="OP-01" maxLength={64} /></label>
      <label>Event<input name="event" placeholder="Contains…" maxLength={80} /></label>
      <label>Outcome<select name="outcome">
        <option value="">All outcomes</option>
        {outcomes.map(value => <option key={value} value={value}>
          {value === "bm25_only" ? "BM25 only" : readable(value[0].toUpperCase() + value.slice(1))}
        </option>)}
      </select></label>
      <label>Ticket ID<input name="ticket_id" placeholder="TKT-101" pattern="TKT-[A-Za-z0-9_\-]{1,48}" /></label>
      <button type="submit">Apply filters</button>
      <button type="reset" className="outline secondary">Clear filters</button>
    </form>
    {error ? <div className="panel">
      <p role="alert">{error}</p>
      <button type="button" className="outline" onClick={() => load(query.ticket)}>Retry</button>
      {query.ticket && <button className="outline secondary" onClick={() => load(null)}>Back to recent events</button>}
    </div> : !data ? <p role="status">Loading audit events…</p> :
      <AuditEvents select={setEvent} items={data.items} ticket={query.ticket} load={load} />
    }
  </div>
}

function AuditEvents({ items, ticket, load, select }: {
  select: (row: Entry) => void
  items: Entry[]; ticket: string; load: (ticket: string | null) => void
}) {
  // A trace reads chronologically. The recent feed starts with the latest entry.
  const entries = ticket ? [...items].reverse() : items
  return <section className="panel" aria-labelledby="audit-events">
    <div className="page-heading">
      <h2 id="audit-events">{ticket ? `Trace for ${ticket}` : "Events and traces"}</h2>
      {ticket && <button className="outline secondary" onClick={() => load(null)}>Back to recent events</button>}
    </div>
    {entries.length ? <div className="table-scroll"><table className="evidence-table" aria-label="Audit events">
      <colgroup>
        <col className="audit-time" /><col className="audit-area" /><col className="audit-actor" />
        <col className="audit-event" /><col className="audit-outcome" /><col className="audit-references" /><col />
      </colgroup>
      <thead><tr>{[`Time (${regionalTime().label})`, "Tab", "Actor", "Event", "Outcome", "References", "Detail"]
        .map(column => <th key={column} scope="col">{column}</th>)}</tr></thead>
      <tbody>{entries.map(row => <tr onClickCapture={() => select(row)} key={`${row.source}:${row.id}`}>
        <td><TicketTimestamp value={row.occurred_at} /></td>
        <td>{row.area}</td><td>{row.actor_id ?? "—"}</td>
        <td>{readable(row.event)}<small>{readable(row.resource)}</small></td>
        <td>{readable(row.outcome)}</td>
        <td>{row.ticket_id && <div>{row.ticket_id}</div>}{row.action_id && <div>Action {row.action_id}</div>}
          {row.incident_id && <div>Incident {row.incident_id}</div>}
          {row.review_id && <div>{row.review_id}</div>}
          {row.trace_id && <small>Trace <code>{row.trace_id}</code></small>}
          {!ticket && row.ticket_id && row.trace_id && <button type="button" className="outline"
            aria-label={`View trace for ${row.ticket_id}`} onClick={() => load(row.ticket_id)}>View trace</button>}
          {!(row.ticket_id || row.incident_id || row.action_id || row.review_id || row.trace_id) && "—"}</td>
        <td>{row.reason && <div>{readable(row.reason)}</div>}
          {row.provider && <div>{readable(row.provider)}</div>}
          {row.duration_ms !== null && <div>{seconds(row.duration_ms)}</div>}
          {row.tokens != null && <div>{row.tokens.toLocaleString()} tokens</div>}
          {row.cost_microusd != null && <div>{costUsd.format(row.cost_microusd / 1_000_000)} estimated</div>}
          {!row.reason && !row.provider && row.duration_ms === null && row.tokens == null && row.cost_microusd == null && "—"}</td>
      </tr>)}</tbody>
    </table></div> : <p>No audit events to display.</p>}
  </section>
}
