import { withOffset } from "./regionalTime"
import { useState } from "react"
import { api, RequestError } from "./api"

type Analysis = {
  incident_id: string
  retrieval: "hybrid" | "bm25_only" | "rules_only"
  model: "openai" | "local_slm" | "rules_only"
  hypothesis: string | null
  symptoms: Record<string, number>
  brief: {
    analysis: string
    recommendation: string
    evidence: { zone: string | null; alerts: number; tickets?: number; symptoms?: string[] }
  } | null
  evidence: Record<string, string[]>
  vector_backend: "pinecone" | "sqlite" | null
  alert_groups: { zone: string | null; alerts: number; tickets: number }[]
  ticket_groups: { zone: string; matched: boolean; tickets: number; symptoms: string[]; summary: string | null }[]
  history: { incident_id: string; start: string; symptoms: string; alerts: number; tickets: number }[]
}

const retrieval = { hybrid: "MiniLM + BM25", bm25_only: "BM25 only · vectors unavailable", rules_only: "No comparable symptoms" }
const model = { openai: "OpenAI", local_slm: "Local backup", rules_only: "Rules only · no model decision" }
const causes: Record<string, string> = {
  payment_outage: "Payment service disruption", network_timeout: "Network timeout",
  map_error: "Map data error", gps_spoofing_ring: "Coordinated GPS manipulation",
  gps_sensor_error: "GPS sensor error", surge_bug: "Surge pricing error",
  fare_rule_error: "Fare calculation error", pricing_configuration: "Pricing configuration error",
}

const signals: Record<string, string> = {
  timeout_retry: "Timeouts and retries", timeout: "Timeouts", route_offset: "Route deviations",
  position_jump: "Sudden GPS position changes", multiplier_spike: "Surge multiplier spikes",
  tariff_mismatch: "Fare discrepancies",
}

function count(value: number, label: string) {
  return `${value.toLocaleString("en-IN")} ${label}${value === 1 ? "" : "s"}`
}

function AnalystBrief({ data, signal, service }: { data: Analysis; signal: string | null; service: string }) {
  const { hypothesis, evidence, alert_groups: zones } = data
  const alerts = zones.reduce((sum, zone) => sum + zone.alerts, 0)
  const tickets = zones.reduce((sum, zone) => sum + zone.tickets, 0)
  const busiest = zones[0] // API sorts zones by descending alert count.
  const symptoms = Object.entries(data.symptoms).sort((a, b) => b[1] - a[1]).slice(0, 3)
  const alternatives = Object.keys(evidence).filter(key => key !== hypothesis)
  const reasons: Record<string, string> = {
    service: `The affected service (${service.replaceAll("_", " ")}) is consistent with this cause.`,
    alert_family: "This cause can produce the observed alert pattern.",
    matching_tickets: "Support tickets reported the same issue during the alert window.",
    payment_activity: "Payment records are available for trips linked to these tickets.",
    public_news_match: "News reports describe the same issue in this city during the incident window.",
    symptom_similarity: "The observed symptoms resemble the reference description for this cause.",
  }
  function supportingFacts(cause: string) {
    return evidence[cause].map(key => {
      const history = /^history_(\d+)$/.exec(key)
      return history ? `Earlier incident ${history[1]} had the same leading hypothesis.` : reasons[key]
    }).filter(Boolean)
  }
  const brief = data.brief
  return <>
    <h3>{hypothesis ? `Possible cause · ${causes[hypothesis]}` : "Cause undetermined"}</h3>
    <p>{signals[signal ?? ""] ?? "Service issues"} triggered {count(alerts, "platform alert")} during this window.
      {" "}{tickets ? `Support recorded ${count(tickets, "matching ticket")}.` : "No support tickets matched."}
      {tickets > 1 && " Multiple tickets may come from the same rider."}</p>
    {zones.length > 1 && busiest.zone && alerts > 0 && busiest.alerts > zones[1].alerts &&
      <p>Zone {busiest.zone} had the most alerts ({busiest.alerts} of {alerts}, {Math.round(100 * busiest.alerts / alerts)}%).
        {" "}It accounted for {count(busiest.tickets, "matching ticket")}.</p>}
    {symptoms.length > 0 && <>
      <h4>Most reported symptoms</h4>
      <ul>{symptoms.map(([label, n]) => <li key={label}>{label} · {count(n, "ticket")}</li>)}</ul>
      {symptoms.length > 1 && <small>A ticket can mention more than one symptom.</small>}
    </>}
    {hypothesis ? <>
      <h4>Why this cause is plausible</h4>
      <ul>{supportingFacts(hypothesis).map(fact => <li key={fact}>{fact}</li>)}</ul>
    </> : <p>No single cause was selected. Review the evidence before drawing a conclusion.</p>}
    {brief ? <>
      <h4>Analysis from {data.model === "openai" ? "OpenAI" : "the local model"}</h4>
      <p>{brief.analysis}</p>
      <p className="form-hint">Zone {brief.evidence.zone ?? "withheld"} · {count(brief.evidence.alerts, "alert")}
        {brief.evidence.tickets !== undefined && ` · ${count(brief.evidence.tickets, "ticket")} in this cluster`}
        {brief.evidence.symptoms?.length ? ` · ${brief.evidence.symptoms.join(", ")}` : ""}</p>
      <h4>Recommended check</h4>
      <p>{brief.recommendation}</p>
    </> : <p>Showing verified signals only. No AI recommendation is available.</p>}
    {alternatives.length > 0 && <details>
      <summary>{hypothesis ? "Other possible causes" : "Possible causes"} ({alternatives.length})</summary>
      {alternatives.map(key => <p key={key}><strong>{causes[key]}</strong> — {supportingFacts(key).join(" ")}</p>)}
    </details>}
    <p className="form-hint">{retrieval[data.retrieval]}{data.vector_backend && (data.vector_backend === "pinecone" ? " · Pinecone" : " · SQLite")} · {model[data.model]}</p>
  </>
}

export function IncidentAnalysis({ id, clock, signal, service }: {
  id: string; clock: Intl.DateTimeFormat; signal: string | null; service: string
}) {
  const [result, setResult] = useState<Analysis>()
  const [expanded, setExpanded] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")

  async function analyse() {
    setExpanded(false)
    setBusy(true)
    setError("")
    setResult(undefined)
    try {
      const data = await api<Analysis>(`/incidents/${encodeURIComponent(id)}/analysis`, {})
      if (data.incident_id !== id) throw new Error("Incident changed")
      setResult(data)
    } catch (err) {
      setError(err instanceof RequestError && err.status === 409
        ? "The incident changed. Refresh signals before analysing again."
        : "Analysis unavailable. Refresh signals to check your access and the latest evidence.")
    } finally {
      setBusy(false)
    }
  }

  return <div className="incident-analysis">
    <button type="button" className="outline" disabled={busy} onClick={analyse}>
      {busy ? "Comparing signals…" : result ? "Analyse again" : "Analyse incident"}
    </button>
    {result && <button type="button" className="outline" onClick={() => setResult(undefined)}>Hide analysis</button>}
    {error && <p role="alert">{error}</p>}
    {result && <section aria-label="Incident analysis" className="next">
      <AnalystBrief data={result} signal={signal} service={service} />
      <h4>Grouped alerts and tickets</h4>
      {result.alert_groups.slice(0, expanded ? undefined : 3).map((zone, index) => {
        const groups = result.ticket_groups.filter(group => group.zone === zone.zone && group.matched)
        const remaining = zone.tickets - groups.reduce((sum, group) => sum + group.tickets, 0)
        return <div className="incident-cluster" key={zone.zone ?? index}>
          <strong>Zone {zone.zone ?? "withheld"} · {zone.alerts} {zone.alerts === 1 ? "alert" : "alerts"} · {zone.tickets} matched {zone.tickets === 1 ? "ticket" : "tickets"}</strong>
          <ul>
            {groups.map((group, i) => <li key={i}>
              {group.symptoms.join(" / ") || group.summary} · {group.tickets} {group.tickets === 1 ? "ticket" : "tickets"}
            </li>)}
            {remaining > 0 && <li>{remaining} without usable ticket content</li>}
          </ul>
        </div>
      })}
      {result.alert_groups.length > 3 && <button type="button" className="outline" aria-expanded={expanded}
        onClick={() => setExpanded(!expanded)}>
        {expanded ? "Show fewer zones" : `Show all ${result.alert_groups.length} zones`}
      </button>}
      {(result.alert_groups.length > 12 || result.ticket_groups.length > 12) && result.model !== "rules_only" &&
        <p>The model received totals and up to 12 ticket groups from the 12 zones with the most alerts.</p>}
      {result.ticket_groups.some(group => !group.matched) && <>
        <h4>Additional ticket groups</h4>
        <p>These tickets may be related. They are excluded from incident totals and payment checks.</p>
        <ul>{result.ticket_groups.filter(group => !group.matched).map((group, index) =>
          <li key={index}>Zone {group.zone} · {group.symptoms.join(" / ") || group.summary} · {group.tickets} {group.tickets === 1 ? "ticket" : "tickets"}</li>)}</ul>
      </>}
      <h4>Earlier incidents in this city and service</h4>
      {result.history.length ? <ol>{result.history.map(item =>
        <li key={item.incident_id}>{withOffset(clock, item.start)} · {item.symptoms} · {item.alerts} alerts · {item.tickets} tickets</li>)}</ol>
        : <p>No matching earlier incidents found.</p>}
    </section>}
  </div>
}
