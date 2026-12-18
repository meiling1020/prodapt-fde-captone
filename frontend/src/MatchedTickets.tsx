import { withOffset } from "./regionalTime"
import { useEffect, useState } from "react"
import { api, RequestError } from "./api"

type TicketGroup = {
  zone: string | null
  symptoms: string[]
  summary: string | null
  members: { sequence: number; ticket_id: string | null; name: string | null; status?: string; assigned_to?: string | null; at: string }[]
}
type Groups = { groups: TicketGroup[]; retrieval: string }

type Navigation = { openTicket: (id: string) => void }

function TicketRows({ group, clock, openTicket }: Navigation & { group: TicketGroup; clock: Intl.DateTimeFormat }) {
  const [start, setStart] = useState(0)
  const end = Math.min(start + 20, group.members.length)
  const title = group.symptoms.join(" / ") || group.summary || "Unclassified"
  return <details className="matched-cluster">
    <summary>
      <strong>{title}</strong> · {group.members.length.toLocaleString("en-IN")} {group.members.length === 1 ? "ticket" : "tickets"}
    </summary>
    <div className="table-scroll"><table className="evidence-table" aria-label={title}>
      <thead><tr><th scope="col">Ticket ID</th><th scope="col">Ticket name</th><th scope="col">Status</th><th scope="col">Assignment</th><th scope="col">Local time</th></tr></thead>
      <tbody>{group.members.slice(start, end).map(row =>
        <tr key={row.sequence}><td>{row.ticket_id
          ? <button className="outline" onClick={() => openTicket(row.ticket_id!)}>{row.ticket_id}</button>
          : "Withheld"}</td><td>{row.name ?? "Restricted ticket"}</td>
          <td>{row.status?.replaceAll("_", " ") ?? "—"}</td>
          <td>{row.ticket_id ? row.assigned_to ?? "Unassigned" : "—"}</td>
          <td><time dateTime={row.at}>{withOffset(clock, row.at)}</time></td></tr>)}</tbody>
    </table></div>
    {group.members.length > 20 && <div className="filter-row">
      <button className="outline" disabled={!start} onClick={() => setStart(start - 20)}>Previous</button>
      <span>{start + 1}–{end} of {group.members.length}</span>
      <button className="outline" disabled={end === group.members.length} onClick={() => setStart(end)}>Next</button>
    </div>}
  </details>
}

export function MatchedTickets({ id, timeZone, openTicket }: Navigation & { id: string; timeZone: string }) {
  const [result, setResult] = useState<Groups>()
  const [error, setError] = useState("")
  const [retry, setRetry] = useState(0)
  useEffect(() => {
    let active = true
    setError("")
    api<Groups>(`/incidents/${encodeURIComponent(id)}/ticket-groups`, {})
      .then(data => { if (active) setResult(data) })
      .catch(err => {
        if (active) setError(err instanceof RequestError && err.status === 409
          ? "Incident changed. Refresh signals before trying again." : "Ticket groups unavailable.")
      })
    return () => { active = false }
  }, [id, retry])

  if (error) return <p role="alert">{error} <button onClick={() => setRetry(retry + 1)}>Retry</button></p>
  if (!result) return <p role="status">Grouping matched tickets…</p>
  if (!result.groups.length) return <p>No matching tickets.</p>

  const clock = new Intl.DateTimeFormat("en-GB", { timeZone, timeStyle: "medium" })
  const zones = new Map<string | null, TicketGroup[]>()
  for (const group of result.groups) {
    const groups = zones.get(group.zone) ?? []
    groups.push(group)
    zones.set(group.zone, groups)
  }
  return <section aria-label="Matched ticket groups" className="incident-timeline">
    <p className="form-hint">{result.retrieval === "hybrid" ? "MiniLM · Cosine clustering" : "Grouped by identical protected wording"}
      {" · "}Select a ticket ID to open its Workbench details.</p>
    {Array.from(zones, ([zone, groups]) => <div key={zone ?? "withheld"}>
      <h4>Zone {zone ?? "withheld"}</h4>
      {groups.map((group, index) => <TicketRows openTicket={openTicket} key={index} group={group} clock={clock} />)}
    </div>)}
  </section>
}
