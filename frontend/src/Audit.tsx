import { useEffect, useState } from "react"
import { api, RequestError } from "./api"
import { TicketTimestamp } from "./TicketTable"

type Entry = {
  source: string; id: number; occurred_at: string; actor_id: string | null; event: string
  resource: string; outcome: string; reason: string | null; ticket_id: string | null
  action_id: string | null; review_id?: string | null; incident_id: string | null; trace_id: string | null
  provider: string | null; duration_ms: number | null
}

type Metrics = {
  cities: { city: string; contacts: number; refunded_tickets: number; refund_rate: number }[]
  pipeline: { pending: number; oldest_pending_seconds: number | null; last_published_at: string | null; storage_errors: number }
  mean_safety_receipt_ms: number | null
  mean_first_resolution_ms: number | null
  models: { provider: string; outcome: string; count: number; tokens: number | null; estimated_cost_usd: string | null }[]
}

type AuditResponse = { items: Entry[]; metrics?: Metrics }
type AuditData = AuditResponse & { metrics: Metrics }
const readable = (value: string) => value.replaceAll("_", " ")
const seconds = (ms: number | null) => ms === null ? "Unmeasured" : `${(ms / 1000).toFixed(2)} s`

export function Audit() {
  const [query, setQuery] = useState({ ticket: "" })
  const [data, setData] = useState<AuditData>()
  const [error, setError] = useState("")

  useEffect(() => {
    let active = true
    const filter = query.ticket ? `&ticket_id=${encodeURIComponent(query.ticket)}` : ""
    api<AuditResponse>(`/audit?limit=100${filter}`)
      .then(result => {
        if (!active) return
        // An older API ignores the ticket filter and omits the metrics.
        if (!result.metrics) {
          setError("Audit needs the updated API. Restart the local API, then select Retry.")
          return
        }
        setData({ items: result.items, metrics: result.metrics })
      })
      .catch(err => {
        if (active) setError(err instanceof RequestError && err.status === 403
          ? "Audit access is unavailable." : "Unable to load the audit feed.")
      })
    return () => { active = false }
  }, [query])

  function load(ticket: string | null) {
    // Clear the old results while the server loads the selected trace or the recent feed.
    setData(undefined)
    setError("")
    setQuery({ ticket: ticket ?? "" })
  }

  // Read a single trace in the order it happened. The recent feed starts with the latest entry.
  const entries = query.ticket ? [...(data?.items ?? [])].reverse() : data?.items ?? []

  return <section className="panel audit-view">
    <h1>Audit</h1>
    {query.ticket && <button type="button" className="outline" onClick={() => load(null)}>Back to recent events</button>}
    {error ? <div>
      <p role="alert">{error}</p>
      <button type="button" className="outline" onClick={() => load(query.ticket)}>Retry</button>
    </div> : !data ? <p role="status">Loading audit events…</p> : <>
      <h2>{query.ticket ? `Trace for ${query.ticket}` : "Events and traces"}</h2>
      {entries.length ? <div className="table-scroll"><table className="evidence-table" aria-label="Audit events">
        <thead><tr>{["Time (UTC)", "Event", "Outcome", "Actor", "References", "Detail"]
          .map(column => <th key={column} scope="col">{column}</th>)}</tr></thead>
        <tbody>{entries.map(row => <tr key={`${row.source}:${row.id}`}>
          <td><TicketTimestamp value={row.occurred_at} /></td>
          <td>{readable(row.event)}<small>{readable(row.resource)}</small></td>
          <td>{readable(row.outcome)}</td><td>{row.actor_id ?? "—"}</td>
          <td>{row.ticket_id && <div>{row.ticket_id}</div>}{row.action_id && <div>Action {row.action_id}</div>}
            {row.incident_id && <div>Incident {row.incident_id}</div>}
            {row.review_id && <div>{row.review_id}</div>}
            {row.trace_id && <small>Trace <code>{row.trace_id}</code></small>}
            {!query.ticket && row.ticket_id && row.trace_id && <button type="button" className="outline"
              aria-label={`View trace for ${row.ticket_id}`} onClick={() => load(row.ticket_id)}>View trace</button>}
            {!(row.ticket_id || row.incident_id || row.action_id || row.review_id) && "—"}</td>
          <td>{row.reason && <div>{readable(row.reason)}</div>}
            {row.provider && <div>{readable(row.provider)}</div>}
            {row.duration_ms !== null && <div>{seconds(row.duration_ms)}</div>}
            {!row.reason && !row.provider && row.duration_ms === null && "—"}</td>
        </tr>)}</tbody>
      </table></div> : <p>No audit events to display.</p>}
      <AuditMetrics metrics={data.metrics} />
    </>}
  </section>
}

function AuditMetrics({ metrics }: { metrics: Metrics }) {
  return <section aria-label="Operational metrics" className="audit-metrics">
    <h2>Operational metrics</h2>
    <p>All stored records. City is unknown when a ticket has no registered trip source.</p>
    <dl className="facts">
      <dt>Pipeline</dt><dd>{metrics.pipeline.last_published_at ? "Events published" : "No published events"}</dd>
      <dt>Last published</dt><dd><TicketTimestamp value={metrics.pipeline.last_published_at} /></dd>
      <dt>Pending events</dt><dd>{metrics.pipeline.pending}</dd>
      <dt>Oldest pending event</dt><dd>{metrics.pipeline.oldest_pending_seconds === null ? "—" : `${metrics.pipeline.oldest_pending_seconds} s`}</dd>
      <dt>Ingestion storage errors</dt><dd>{metrics.pipeline.storage_errors}</dd>
      <dt>Mean Safety queue receipt</dt><dd>{seconds(metrics.mean_safety_receipt_ms)}</dd>
      <dt>Mean first verified resolution</dt><dd>{seconds(metrics.mean_first_resolution_ms)}</dd>
    </dl>
    <h3>Contacts and refunds</h3>
    <table className="evidence-table" aria-label="Contacts and refunds by city">
      <thead><tr><th scope="col">City</th><th scope="col">Contacts</th><th scope="col">Refunded tickets</th><th scope="col">Refund rate</th></tr></thead>
      <tbody>{metrics.cities.map(city => <tr key={city.city}>
        <td>{city.city}</td><td>{city.contacts}</td><td>{city.refunded_tickets}</td><td>{(city.refund_rate * 100).toFixed(1)}%</td>
      </tr>)}</tbody>
    </table>
    <h3>Model usage</h3>
    {metrics.models.length ? <table className="evidence-table" aria-label="Model usage">
      <thead><tr><th scope="col">Provider</th><th scope="col">Outcome</th><th scope="col">Count</th><th scope="col">Known tokens</th><th scope="col">Estimated USD</th></tr></thead>
      <tbody>{metrics.models.map(model => <tr key={`${model.provider}:${model.outcome}`}>
        <td>{readable(model.provider)}</td><td>{readable(model.outcome)}</td><td>{model.count}</td>
        <td>{model.tokens ?? "Unmeasured"}</td><td>{model.estimated_cost_usd ?? "Unmeasured"}</td>
      </tr>)}</tbody>
    </table> : <p>No model activity recorded.</p>}
  </section>
}
