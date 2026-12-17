import { RefreshIcon } from "./RefreshIcon"
import { MatchedTickets } from "./MatchedTickets"
import { IncidentAnalysis } from "./IncidentAnalysis"
import { PageChat } from "./workbench/PageChat"
import { useEffect, useRef, useState } from "react"
import { api, RequestError, type Account } from "./api"

const timeZones = { Bengaluru: "Asia/Kolkata", NYC: "America/New_York" }
type City = keyof typeof timeZones
export function incidentCities(user: Account): City[] {
  const cities = Object.keys(timeZones) as City[]
  if (user.role === "Support Agent" && user.permissions.includes("support")) return cities
  if (user.role !== "Admin") return []
  return cities.filter(city => user.permissions.includes("incidents_" + city.toLowerCase()))
}

type Incident = {
  incident_id: string
  city: City
  service: string
  start: string
  end: string
  zone_totals: { zone: string | null; alerts: number; tickets: number }[]
  signal: string | null
  payment_events: number
  alert_count: number
  ticket_count: number
  news_count: number
  ranked_causes: { cause: string; score: number; evidence: string[] }[]
  uncertainty: "unknown" | "tie" | "hypothesis"
}
type SignalRow = {
  source: "alerts" | "news"
  city: City
  at: string
  service: string
  zone: string | null
  signal: string | null
  sample_headline: string | null
  incident_ids: string[]
}
type IncidentFeed = { total: number; items: SignalRow[]; has_more: boolean; incidents: Record<string, Incident> }
type GroupBatch = {
  city: City; service: string; start: string; end: string; zone: string | null
  source: "alerts" | "news"; count: number; signal: string; tickets: number
}
type Grouping = { model: "openai" | "local_slm" | "rules_only" | "insufficient"; groups: GroupBatch[][] }
type Affected = {
  rider_count: number
  potential_rider_count: number
  exposure_cents: Record<string, number>
  needs_review: number
  affected: { trip_id: string; payments: string[]; rider: string; currency: string; unresolved_cents: number }[]
}

type Members = { total: number; items: { zone: string | null; at: string }[] }
const evidenceSources = [
  { key: "alerts", label: "Platform alerts", count: "alert_count" },
  { key: "tickets", label: "Matched tickets", count: "ticket_count" },
  { key: "news", label: "News", count: "news_count" },
] as const
type EvidenceSource = typeof evidenceSources[number]["key"]

function IncidentMembers({ incident, source }: { incident: Incident; source: EvidenceSource }) {
  const [offset, setOffset] = useState(0)
  const [page, setPage] = useState<Members>()
  const [error, setError] = useState(false)
  const [retry, setRetry] = useState(0)
  useEffect(() => {
    let active = true
    setPage(undefined)
    setError(false)
    const params = new URLSearchParams({ source, offset: String(offset) })
    api<Members>(`/incidents/${encodeURIComponent(incident.incident_id)}/members?${params}`)
      .then(data => { if (active) setPage(data) })
      .catch(() => { if (active) setError(true) })
    return () => { active = false }
  }, [incident.incident_id, source, offset, retry])
  const clock = new Intl.DateTimeFormat("en-GB", { timeZone: timeZones[incident.city], timeStyle: "medium" })
  const news = source === "news"
  const noun = { alerts: "alert", tickets: "ticket", news: "article" }[source]
  const unit = page?.total === 1 ? noun : noun + "s"
  const empty = {
    alerts: "No platform alerts in this incident.",
    tickets: "No matching tickets.",
    news: "No news matched this incident window.",
  }[source]
  return <section className="incident-timeline" aria-label="Incident signal timeline">
    {news && <p>City-wide matches use the article’s publication time, shown in the incident city’s time zone.</p>}
    {error ? <p role="alert">Evidence unavailable. <button onClick={() => setRetry(retry + 1)}>Retry</button></p>
      : !page ? <p role="status">Loading evidence…</p>
      : !page.items.length ? <p>{empty}</p>
      : <>
        <div className="table-scroll"><table className="evidence-table" aria-label="Signal timeline">
          <thead><tr><th scope="col">Sequence</th>
            {source === "alerts" && <th scope="col">Alert title</th>}
            <th scope="col">{news ? "Publication time" : "Local time"}</th>
            <th scope="col">{news ? "Scope" : "Zone"}</th></tr></thead>
          <tbody>{page.items.map((row, i) => <tr key={offset + i}>
            <td>{offset + i + 1}</td>
            {source === "alerts" && <td>{alertTitle(incident.signal)}</td>}
            <td><time dateTime={row.at}>{clock.format(new Date(row.at))}</time></td>
            <td>{news ? "City-wide" : row.zone ?? "Withheld"}</td>
          </tr>)}</tbody>
        </table></div>
        <div className="filter-row">
          {offset > 0 && <button className="outline" onClick={() => { setPage(undefined); setOffset(offset - 20) }}>Previous</button>}
          <span>{offset + 1}–{offset + page.items.length} of {page.total} {unit}</span>
          {offset + page.items.length < page.total &&
            <button className="outline" onClick={() => { setPage(undefined); setOffset(offset + 20) }}>Next</button>}
        </div>
      </>}
  </section>
}

function IncidentCard({ incident, related, selectIncident, openTicket }: {
  openTicket: (id: string) => void
  incident: Incident; related: Incident[]; selectIncident: (id: string) => void
}) {
  const [source, setSource] = useState<EvidenceSource>()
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

  return <article className="panel incident-review" aria-label="Incident details">
    <div className="page-heading ticket-detail-header">
      <div><h2>{incident.city} · {incident.service.replaceAll("_", " ")}</h2>
        <p><time dateTime={incident.start}>{localTime.format(new Date(incident.start))}</time>
          {" to "}<time dateTime={incident.end}>{localTime.format(new Date(incident.end))}</time></p></div>
      <span className="badge">{{ unknown: "Cause unknown", tie: "Top causes tied", hypothesis: "Ranked hypothesis" }[incident.uncertainty]}</span>
    </div>
    {related.length > 1 && <label>Related incident
      <select value={incident.incident_id} onChange={event => selectIncident(event.currentTarget.value)}>
        {related.map(item => <option key={item.incident_id} value={item.incident_id}>
          {item.zone_totals.map(group => group.zone ?? "Withheld").join(", ")} · {localTime.format(new Date(item.start))}
        </option>)}
      </select>
    </label>}
    <div className="badges">
      <span className="badge">{incident.signal?.replaceAll("_", " ") ?? "Unknown signal"}</span>
      {incident.service === "payments" && <span className="badge">{incident.payment_events} linked payment events</span>}
    </div>
    <IncidentAnalysis id={incident.incident_id} clock={localTime} signal={incident.signal} service={incident.service} />
    <section className="incident-details" aria-label="Incident evidence">
      <div className="incident-source-picker">
        {evidenceSources.map(item => <button type="button" className="outline" key={item.key}
          aria-pressed={source === item.key} onClick={() => setSource(source === item.key ? undefined : item.key)}>
          <span>{item.label}</span><strong>{incident[item.count].toLocaleString("en-IN")}</strong>
        </button>)}
      </div>
      {source === "tickets" && (incident.ticket_count
        ? <MatchedTickets openTicket={openTicket} id={incident.incident_id} timeZone={timeZones[incident.city]} />
        : <p>No matching tickets.</p>)}
      {source && source !== "tickets" && <IncidentMembers key={source} incident={incident} source={source} />}
    </section>
    <div className="incident-details incident-evidence">
      <section>
        <h3>Ranked causes</h3>
        {incident.ranked_causes.length ? <ol>{incident.ranked_causes.map(candidate =>
          <li key={candidate.cause}><strong>{candidate.cause.replaceAll("_", " ")} · {candidate.score} evidence {candidate.score === 1 ? "point" : "points"}</strong>
            <div>{candidate.evidence.map(value => value === "public_news_match" ? "news match" : value.replaceAll("_", " ")).join(" · ")}</div>
          </li>)}</ol>
          : <p>Insufficient evidence to rank a cause.</p>}
        <p>Each matching signal adds one point. A higher score does not confirm the cause.</p>
      </section>
      <section>
        <details className="zone-breakdown">
          <summary>Zone breakdown</summary>
          <table className="evidence-table" aria-label="Zone breakdown">
            <thead><tr><th>Zone</th><th>Platform alerts</th><th>Matched tickets</th></tr></thead>
            <tbody>{incident.zone_totals.map((row, i) => <tr key={i}>
              <td>{row.zone ?? "Withheld"}</td>
              <td>{row.alerts.toLocaleString("en-IN")}</td><td>{row.tickets.toLocaleString("en-IN")}</td>
            </tr>)}</tbody>
          </table>
        </details>
      </section>
    </div>
    {incident.service === "payments" && <section className="incident-details">
        <h3>Affected riders</h3>
        <p>Check for distinct duplicate settlements after credits. Pending charges and repeated events are excluded.</p>
        <button className="outline incident-action" disabled={loading}
          onClick={loadPayments}>{loading ? "Checking payments…" : "Check affected riders"}</button>
        {error && <p role="alert">{error}</p>}
        {payments && <div role="status">
          <dl className="payment-impact" aria-label="Payment impact">
            <div><dt>Potentially impacted riders</dt><dd>{payments.potential_rider_count.toLocaleString("en-IN")}</dd></div>
            <div><dt>Confirmed double-charged riders</dt><dd>{payments.rider_count.toLocaleString("en-IN")}</dd></div>
            <div><dt>Financial exposure</dt><dd>{Object.entries(payments.exposure_cents).map(([currency, cents]) =>
              new Intl.NumberFormat("en-IN", { style: "currency", currency }).format(cents / 100)
            ).join(" · ") || "0"}</dd></div>
          </dl>
          <p>Potential impact counts each rider once across linked tickets and confirmed cases.
            Financial exposure totals outstanding duplicate charges after credits.</p>
          {payments.affected.length > 0 && <div className="table-scroll payment-charges"><table className="evidence-table" aria-label="Unresolved duplicate charges">
            <thead><tr><th scope="col">Trip</th><th scope="col">Masked rider</th><th scope="col">Linked settlements</th><th scope="col">Unresolved amount</th></tr></thead>
            <tbody>{payments.affected.map((row, index) => <tr key={row.rider + index}>
              <td>{row.trip_id}</td><td>{row.rider}</td><td>{row.payments.length}</td><td>{new Intl.NumberFormat("en-IN", {
                style: "currency", currency: row.currency,
              }).format(row.unresolved_cents / 100)}</td>
            </tr>)}</tbody>
          </table></div>}
          <p>Payment groups needing manual review · {payments.needs_review}</p>
          <p>This check issues no refunds. Any correction requires independent approval.</p>
        </div>}
      </section>}
  </article>
}

function alertTitle(signal: string | null) {
  return signal?.replaceAll("_", " ") ?? "Platform alert"
}

function signalTitle(item: SignalRow) {
  if (item.source === "news") {
    if (item.sample_headline) return item.sample_headline
    return item.service === "payments" ? "Payment disruption" : item.service === "maps" ? "Map data error" : "News"
  }
  return alertTitle(item.signal)
}

function signalKey(item: SignalRow) {
  return JSON.stringify([item.source, item.at, item.city, item.service, item.zone, item.signal, item.sample_headline])
}

// Grouping spans the whole scope, including incidents beyond the current feed page.
async function verifiedMatches(group: GroupBatch[], current: () => boolean) {
  const first = group[0]
  const params = new URLSearchParams({ city: first.city, service: first.service })
  const matches: Incident[] = []
  const start = Date.parse(first.start)
  for (let offset = 0; current(); offset += 50) {
    params.set("offset", String(offset))
    const page = await api<{ items: Incident[]; has_more: boolean }>("/incidents?" + params)
    for (const item of page.items) {
      if (Date.parse(item.start) < start) return matches
      if (item.city === first.city && item.service === first.service && Date.parse(item.start) === start &&
          Date.parse(item.end) === Date.parse(first.end) && group.some(batch =>
            batch.source === "alerts" && batch.signal === item.signal && batch.zone !== null &&
            item.zone_totals.some(row => row.zone === batch.zone))) matches.push(item)
    }
    if (!page.has_more || !page.items.length) break
  }
  return matches
}

function SuggestedGroups({ result, selected, select, retry }: {
  retry: () => void
  result: Grouping; selected?: GroupBatch[]; select: (group: GroupBatch[]) => void
}) {
  const status = {
    openai: "Suggested by OpenAI",
    local_slm: "Suggested by the local model",
    rules_only: "Rule-based grouping active. AI suggestions are unavailable. You can still review verified incident links.",
    insufficient: "No compatible batches of alerts and news were found in this scope.",
  }[result.model]
  return <section className="incident-grouping" aria-label="Suggested incident groups">
    <h2>Suggested incident groups</h2>
    <p role="status">{status}</p>
    {result.model === "rules_only" && <button className="outline" onClick={retry}>Retry AI grouping</button>}
    {result.groups.length ? <ul>{result.groups.map(group => {
      const first = group[0]
      const clock = new Intl.DateTimeFormat("en-GB", {
        timeZone: timeZones[first.city], dateStyle: "medium", timeStyle: "short",
      })
      return <li key={JSON.stringify(group)} className={selected === group ? "active-group" : undefined}>
        <h3>{first.city} · {first.service} · {first.signal.replaceAll("_", " ")}</h3>
        <p>{clock.formatRange(new Date(first.start), new Date(first.end))}</p>
        <ul>{group.map((batch, index) => <li key={index}>
          {batch.source === "news"
            ? `City-wide news · ${batch.count.toLocaleString("en-IN")}`
            : `Zone ${batch.zone} · ${batch.count.toLocaleString("en-IN")} alerts · ${batch.tickets.toLocaleString("en-IN")} matched tickets`}
        </li>)}</ul>
        <button className="outline" aria-pressed={selected === group} onClick={() => select(group)}>
          {selected === group ? "Selected for review" : "Review group"}
        </button>
      </li>
    })}</ul> : (result.model === "openai" || result.model === "local_slm") &&
      <p>The model found no groups it could suggest.</p>}
  </section>
}

export function Incidents({ openTicket, canAssign }: { canAssign: boolean; openTicket: (id: string) => void }) {
  const [source, setSource] = useState("all")
  const [period, setPeriod] = useState("all")
  const [service, setService] = useState("")
  const [zone, setZone] = useState("")
  const [revision, setRevision] = useState(0)
  const [offset, setOffset] = useState(0)
  const [result, setResult] = useState<IncidentFeed>()
  const [selection, setSelection] = useState<{ index: number; key: string } | null>()
  const [relatedId, setRelatedId] = useState("")
  const [error, setError] = useState("")
  const [grouping, setGrouping] = useState<Grouping>()
  const [hasGrouped, setHasGrouped] = useState(false)
  const [groupingBusy, setGroupingBusy] = useState(false)
  const [groupingError, setGroupingError] = useState("")
  const groupRequest = useRef(0)
  const [group, setGroup] = useState<GroupBatch[]>()
  const [matches, setMatches] = useState<Incident[]>()
  const [matchError, setMatchError] = useState(false)

  function chooseGroup(next?: GroupBatch[]) {
    setGroup(next)
    setMatches(undefined)
    setMatchError(false)
    setRelatedId("")
  }

  useEffect(() => {
    if (!group) return
    let current = true
    verifiedMatches(group, () => current)
      .then(items => { if (current) setMatches(items) })
      .catch(() => { if (current) setMatchError(true) })
    return () => { current = false }
  }, [group])

  function refresh(nextOffset = 0, keepSelection = false) {
    groupRequest.current += 1
    chooseGroup()
    setGrouping(undefined)
    setGroupingBusy(false)
    setGroupingError("")
    setError("")
    setResult(undefined)
    if (!keepSelection) {
      setHasGrouped(false)
      setSelection(undefined)
    }
    setOffset(nextOffset)
    setRevision(value => value + 1)
  }

  async function groupIncidents() {
    const request = ++groupRequest.current
    chooseGroup()
    setGrouping(undefined)
    setGroupingError("")
    setHasGrouped(true)
    setGroupingBusy(true)
    try {
      const result = await api<Grouping>("/incidents/group", {
        window: period, service: service || null, zone: source === "news" ? null : zone || null,
      })
      if (request === groupRequest.current) {
        setGrouping(result)
        chooseGroup(result.groups[0])
      }
    } catch (err) {
      if (request === groupRequest.current) setGroupingError(err instanceof RequestError && err.status === 409
        ? "Signals changed. Refresh the feed and try again." : "Could not group incidents. Try again.")
    } finally {
      if (request === groupRequest.current) setGroupingBusy(false)
    }
  }

  useEffect(() => {
    let active = true
    // Ignore a response after leaving the board or switching the selected city.
    const params = new URLSearchParams({ source, window: period })
    if (service) params.set("service", service)
    if (zone && source !== "news") params.set("zone", zone)
    params.set("offset", String(offset))
    api<IncidentFeed>("/incidents/feed?" + params)
      .then(data => { if (active) setResult(data) })
      .catch(() => { if (active) setError("Alert and news feed unavailable. Try refreshing.") })
    return () => { active = false }
  }, [source, period, service, zone, offset, revision])
  const previousRow = selection && result?.items[selection.index]
  const matchingIndex = selection && result?.items.findIndex(item => signalKey(item) === selection.key)
  const activeIndex = selection === null || (!hasGrouped && !selection) ? -1
    : selection && previousRow && signalKey(previousRow) === selection.key ? selection.index
    : Math.max(0, matchingIndex ?? 0)
  const selectedSignal = result?.items[activeIndex]
  const related = group ? matches ?? [] : result && selectedSignal ? selectedSignal.incident_ids.map(id => result.incidents[id]) : []
  const incident = hasGrouped && !groupingBusy ? related.find(item => item.incident_id === relatedId) ?? related[0] : undefined
  const [assignmentRevision, setAssignmentRevision] = useState(0)
  const chat = <PageChat contextId={incident?.incident_id}
      incident={{ canAssign, id: incident?.incident_id, onAssigned: () => setAssignmentRevision(n => n + 1),
        window: incident && new Intl.DateTimeFormat("en-GB", {
          timeZone: timeZones[incident.city], dateStyle: "medium", timeStyle: "short",
        }).formatRange(new Date(incident.start), new Date(incident.end)) }}
      title={incident ? `${incident.city} · ${incident.service.replaceAll("_", " ")}` : "Incidents"}
      summary={incident ? `${incident.alert_count} platform alerts, ${incident.ticket_count} matched tickets and ${incident.news_count} news matches. Cause assessment: ${incident.uncertainty}.`
        : result ? `${result.total} signals match these filters.` : "Review platform alerts and news by city and service."}
      next={!incident ? "Group incidents and select an alert to review its matches."
        : "Compare the ranked causes with the signal timeline and zone totals. A higher score does not confirm the cause."
          + (canAssign ? " Review Matched tickets, then ask me to assign them to you." : "")} />
  return <>
    {chat}
    <div className="page-heading">
      <h1>Incident board</h1>
      <button className="outline secondary refresh-action" onClick={() => refresh(offset, true)}><RefreshIcon />Refresh signals</button>
    </div>
    <div className="incident-board">
      <section className="panel incident-feed">
        <div className="page-heading">
          <h2>Alerts and news {result && <span className="count" role="status">
            {result.total.toLocaleString("en-IN")} {result.total === 1 ? "signal" : "signals"}
          </span>}</h2>
        </div>
        <form className="incident-filters" onChange={() => refresh()}
          onSubmit={event => { event.preventDefault(); refresh() }}>
          <label>Source<select value={source} onChange={event => setSource(event.currentTarget.value)}>
            <option value="all">All sources</option>
            <option value="alerts">Platform alerts</option>
            <option value="news">News</option>
          </select></label>
          <label>Service<select value={service} onChange={event => setService(event.currentTarget.value)}>
            <option value="">All services</option>
            {["payments", "maps", "location", "pricing", "fares", "network", "device", "other"].map(value =>
              <option key={value} value={value}>{value[0].toUpperCase() + value.slice(1)}</option>)}
          </select></label>
          <label>Zone<input value={zone} placeholder="All zones" maxLength={32}
            disabled={source === "news"} onChange={event => setZone(event.currentTarget.value.trim().toUpperCase())} /></label>
          <label>Signal time<select value={period} onChange={event => setPeriod(event.currentTarget.value)}>
            <option value="all">All time</option>
            <option value="1h">Last hour</option>
            <option value="24h">Last 24 hours</option>
            <option value="7d">Last 7 days</option>
          </select></label>
        </form>
        {error ? <p role="alert">{error}</p>
          : !result ? <p role="status">Loading signals…</p>
          : !result.items.length ? <p role="status">No published signals match these filters.</p>
          : <ul className="signal-list" aria-label="Alerts and news">
            {result.items.map((item, index) => {
              const selected = !group && index === activeIndex
              const timeZone = timeZones[item.city]
              return <li key={index}>
                <button type="button" aria-pressed={selected} onClick={() => {
                  groupRequest.current += 1
                  setGroupingBusy(false)
                  chooseGroup()
                  setSelection(selected ? null : { index, key: signalKey(item) })
                  if (hasGrouped && !selected && window.matchMedia("(max-width: 900px)").matches) {
                    requestAnimationFrame(() => document.getElementById("incident-review")?.focus())
                  }
                }}>
                  <span className="signal-meta">
                    <span className={item.source === "news" ? "signal-news" : "signal-alert"}>
                      {item.sample_headline ? "Sample news" : item.source === "news" ? "News" : "Platform alert"}
                    </span>
                    <time dateTime={item.at}>{new Date(item.at).toLocaleString("en-GB", {
                      day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit", timeZone,
                    })}</time>
                  </span>
                  <strong>{signalTitle(item)}</strong>
                  <span className="signal-scope">{item.city} · {item.service} · {item.source === "news"
                    ? "City-wide" : item.zone ? `Zone ${item.zone}` : "Withheld"}</span>
                </button>
              </li>
            })}
          </ul>}
        {result && (offset > 0 || result.has_more) && <div className="filter-row">
          <span>{offset + 1}–{offset + result.items.length} of {result.total}</span>
          {offset > 0 && <button onClick={() => refresh(offset - 50)} aria-label="Previous signals">Previous</button>}
          {result.has_more && <button onClick={() => refresh(offset + 50)} aria-label="Next signals">Next</button>}
        </div>}
      </section>
      <div className="incident-insights">
        <section className="panel incident-scope" aria-label="Incident grouping">
          <div className="page-heading">
            <div><h2>Group alerts and news</h2>
              <p>Compare alerts and news across all pages for the selected region, service, zone and time.</p></div>
            <button className="primary" disabled={groupingBusy || !result} onClick={groupIncidents}>
              {groupingBusy ? "Grouping incidents…" : "Group incidents"}
            </button>
          </div>
          {groupingError && <p role="alert">{groupingError}</p>}
          {grouping && <SuggestedGroups result={grouping} selected={group} retry={groupIncidents}
            select={next => { if (group !== next) chooseGroup(next) }} />}
        </section>
        {hasGrouped && <section id="incident-review" tabIndex={-1} aria-labelledby="analysis-title">
          <h2 id="analysis-title">Grouped incident</h2>
          <p className="form-hint">Rule-based alerts · MiniLM + BM25 · Cosine clustering · Pinecone / SQLite · OpenAI / local SLM</p>
          {groupingBusy ? <p role="status">Comparing alert and news batches…</p>
            : incident ? <IncidentCard openTicket={openTicket} key={incident.incident_id + ":" + assignmentRevision} incident={incident} related={related}
                selectIncident={setRelatedId} />
            : <div className="panel" role="status">
              {group ? matchError ? "Could not load verified incidents. Refresh signals to retry."
                : !matches ? "Finding verified incidents…" : "No verified incident matches this group. Select a linked signal in the feed."
                : selectedSignal ? "No correlated incident for this signal."
                : "Select a group or a linked signal to analyse an incident."}
            </div>}
        </section>}
      </div>
    </div>
  </>
}
