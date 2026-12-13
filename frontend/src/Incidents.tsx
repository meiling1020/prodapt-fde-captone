import { useEffect, useState } from "react"
import { api, RequestError } from "./api"

const timeZones = { Bengaluru: "Asia/Kolkata", NYC: "America/New_York" }
type City = keyof typeof timeZones
type Incident = {
  incident_id: string
  city: City
  service: string
  start: string
  end: string
  zones: string[]
  alert_count: number
  ticket_count: number
  ranked_causes: { cause: string; score: number }[]
  uncertainty: "unknown" | "tie" | "hypothesis"
}
type IncidentList = { items: Incident[]; has_more: boolean }
type Affected = {
  rider_count: number
  needs_review: number
  affected: { rider: string; currency: string; unresolved_cents: number }[]
}

function IncidentCard({ incident }: { incident: Incident }) {
  const [payments, setPayments] = useState<Affected>()
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState("")
  // Format in the affected city's timezone, regardless of the operator's browser.
  const localTime = new Intl.DateTimeFormat("en-GB", {
    timeZone: timeZones[incident.city], timeZoneName: "short",
    day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit",
  })

  async function loadPayments() {
    setPayments(undefined)
    setError("")
    setLoading(true)
    try {
      // The API determines the window from the incident and returns pseudonyms.
      setPayments(await api<Affected>("/incidents/" + encodeURIComponent(incident.incident_id) + "/payments"))
    } catch (err) {
      setError(err instanceof RequestError && err.status === 503
        ? "Payment details unavailable. Ask an operator to check the server configuration."
        : "Payment details unavailable. Refresh the incident board and try again.")
    } finally {
      setLoading(false)
    }
  }

  return <article className="panel">
    <div className="page-heading">
      <div><h2>{incident.city} · {incident.service.replaceAll("_", " ")}</h2>
        <p><time dateTime={incident.start}>{localTime.format(new Date(incident.start))}</time>
          {" to "}<time dateTime={incident.end}>{localTime.format(new Date(incident.end))}</time></p></div>
      <span className="badge">{{ unknown: "Cause unknown", tie: "Top causes tied", hypothesis: "Ranked hypothesis" }[incident.uncertainty]}</span>
    </div>
    <div className="badges">
      <span className="badge">{incident.alert_count} alerts</span>
      <span className="badge">{incident.ticket_count} tickets</span>
      {incident.zones.length > 0 && <span className="badge">Zones {incident.zones.join(", ")}</span>}
    </div>
    <div className="grid incident-details">
      <section>
        <h3>Ranked causes</h3>
        {incident.ranked_causes.length ? <ol>{incident.ranked_causes.map(candidate =>
          <li key={candidate.cause}>{candidate.cause.replaceAll("_", " ")} · {candidate.score} evidence points</li>)}</ol>
          : <p>Insufficient evidence to rank a cause.</p>}
      </section>
      {incident.service === "payments" && <section>
        <h3>Affected riders</h3>
        <button className="outline incident-action" disabled={loading}
          onClick={loadPayments}>{loading ? "Checking payments…" : "Check affected riders"}</button>
        {error && <p role="alert">{error}</p>}
        {payments && <div role="status">
          <p>{payments.rider_count} {payments.rider_count === 1 ? "rider" : "riders"} affected</p>
          {payments.affected.length > 0 && <table className="evidence-table">
            <thead><tr><th scope="col">Masked rider</th><th scope="col">Unresolved amount</th></tr></thead>
            <tbody>{payments.affected.map((row, index) => <tr key={row.rider + index}>
              <td>{row.rider}</td><td>{new Intl.NumberFormat("en-IN", {
                style: "currency", currency: row.currency,
              }).format(row.unresolved_cents / 100)}</td>
            </tr>)}</tbody>
          </table>}
          {payments.needs_review > 0 && <p>Payment records needing review · {payments.needs_review}</p>}
        </div>}
      </section>}
    </div>
  </article>
}

function IncidentListPanel({ city }: { city: string }) {
  const [result, setResult] = useState<IncidentList>()
  const [error, setError] = useState("")
  useEffect(() => {
    let active = true
    // Ignore a response after leaving the board or switching the selected city.
    api<IncidentList>("/incidents" + (city ? "?city=" + encodeURIComponent(city) : ""))
      .then(data => { if (active) setResult(data) })
      .catch(() => { if (active) setError("Incident board unavailable. Try refreshing.") })
    return () => { active = false }
  }, [city])
  if (error) return <p role="alert">{error}</p>
  if (!result) return <p role="status">Loading incidents…</p>
  if (!result.items.length) return <p role="status">No published incidents for this selection.</p>
  return <div className="incident-list">
    {result.has_more && <p>Showing the 50 most recent incidents.</p>}
    {result.items.map(item => <IncidentCard key={item.incident_id} incident={item} />)}
  </div>
}

export function Incidents() {
  const [city, setCity] = useState("")
  const [revision, setRevision] = useState(0)
  return <>
    <div className="page-heading">
      <div><div className="eyebrow">Support</div><h1>Incident board</h1>
        <p>Review published signals and their potential customer impact.</p></div>
    </div>
    <form className="panel search" onSubmit={event => {
      event.preventDefault()
      setRevision(value => value + 1)
    }}>
      <label>City<select value={city} onChange={event => setCity(event.currentTarget.value)}>
        <option value="">All cities</option>
        <option value="Bengaluru">Bengaluru</option>
        <option value="NYC">NYC</option>
      </select></label>
      <button className="primary">Refresh incidents</button>
    </form>
    <IncidentListPanel key={city + revision} city={city} />
  </>
}
