import { useEffect, useState } from "react"
import { api, RequestError } from "./api"

type Severity = "S1" | "S2" | "S3" | "S4"
type QueueItem = {
  case_id: string
  severity: Severity | null
  queue_received_at: string
  queue_deadline: string | null
  review_target: string | null
  follow_up_case_id: string | null
  advisory: "flagged" | "unavailable" | null
  assigned_to_me: boolean
  human_acknowledged_at: string | null
  needs_trip_follow_up: boolean
  policy: string
  next_15_minutes: string[]
}

const utc = new Intl.DateTimeFormat("en-GB", {
  timeZone: "UTC", timeZoneName: "short",
  day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", second: "2-digit",
})
const severities = ["S1", "S2", "S3", "S4", "Review"] as const
type Filter = "All" | typeof severities[number]

function received(value: string | null, fallback: string) {
  return value ? <time dateTime={value}>{utc.format(new Date(value))}</time> : fallback
}

function SafetyGuidance({ caseId }: { caseId: string }) {
  const [state, setState] = useState<"idle" | "loading" | "available" | "unavailable">("idle")
  async function check() {
    setState("loading")
    try {
      await api("/safety/" + encodeURIComponent(caseId) + "/guidance")
      setState("available")
    } catch {
      setState("unavailable")
    }
  }
  return <>
    <button className="outline" onClick={check} disabled={state === "loading"}>
      {state === "loading" ? "Checking guidance…" : "Verify Safety Agent guidance"}
    </button>
    {state === "available" && <p role="status">Safety Agent guidance checked for this case.</p>}
    {state === "unavailable" && <p role="status">Safety Agent guidance unavailable. Use the local checklist.</p>}
  </>
}

function QueueView() {
  const [items, setItems] = useState<QueueItem[]>()
  const [selected, setSelected] = useState<string>()
  const [filter, setFilter] = useState<Filter>("All")
  const [error, setError] = useState("")

  useEffect(() => {
    let active = true
    // The server scopes this read to assigned cases and cases awaiting assignment.
    api<{ items: QueueItem[] }>("/safety")
      .then(data => { if (active) setItems(data.items) })
      .catch(err => {
        if (active) setError(err instanceof RequestError && err.status === 403
          ? "Safety queue access is unavailable." : "Unable to load the safety queue. Try refreshing.")
      })
    return () => { active = false }
  }, [])

  if (error) return <p role="alert">{error}</p>
  if (!items) return <p role="status">Loading safety queue…</p>

  const visible = items.filter(item => filter === "All" || (item.severity ?? "Review") === filter)
  const current = visible.find(item => item.case_id === selected) ?? visible[0]

  return <div className="grid">
    <section className="panel">
      <h2>Reports for review</h2>
      <div className="filter-row" role="group" aria-label="Filter by severity">
        {(["All", ...severities] as const).map(option => <button key={option} className="outline"
          aria-pressed={filter === option} onClick={() => { setFilter(option); setSelected(undefined) }}>{option}</button>)}
      </div>
      {visible.length ? <ul className="queue-list">
        {visible.map(item => <li key={item.case_id}>
          <button className="queue-button" aria-pressed={item.case_id === current?.case_id}
            onClick={() => setSelected(item.case_id)}>
            <strong>{item.case_id}</strong>
            <span className={item.severity === "S1" ? "badge critical" : "badge"}>{item.severity ?? "Review"}</span>
            <span className="queue-time">{received(item.queue_received_at, "Receipt unavailable")}</span>
          </button>
        </li>)}
      </ul> : <p role="status">No reports for this selection.</p>}
    </section>
    {current && <section className="panel">
      <h2>{current.case_id} · {current.severity === "S1" ? "Immediate danger" : "Safety review"}</h2>
      <div className="badges"><span className="badge">Read-only</span>
        {current.needs_trip_follow_up && <span className="badge">Trip link unavailable</span>}</div>
      {/* Receiving a case and a person acknowledging it are distinct events. */}
      <dl className="facts">
        <dt>Queue receipt</dt><dd>{received(current.queue_received_at, "Unavailable")}</dd>
        <dt>Routing deadline</dt><dd>{received(current.queue_deadline, "Unavailable")}</dd>
        {current.review_target && <><dt>Human review target</dt><dd>{received(current.review_target, "Unavailable")}</dd></>}
        {current.follow_up_case_id && <><dt>Linked safety case</dt><dd>{current.follow_up_case_id}</dd></>}
        <dt>Human acknowledgement</dt><dd>{received(current.human_acknowledged_at, "Pending")}</dd>
        <dt>Policy</dt><dd>{current.policy}</dd>
      </dl>
      {current.advisory === "flagged" && <p><strong>Advisory flag · human review requested</strong></p>}
      {current.advisory === "unavailable" && <p>Advisory screening unavailable. Follow the local checklist.</p>}
      <h3>Next 15 minutes</h3>
      <ol>{current.next_15_minutes.map(action => <li key={action}>{action}</li>)}</ol>
      {current.assigned_to_me && <SafetyGuidance key={current.case_id} caseId={current.case_id} />}
    </section>}
  </div>
}

export function Safety() {
  const [revision, setRevision] = useState(0)
  return <>
    <div className="page-heading">
      <div><div className="eyebrow">Safety team</div><h1>Safety queue</h1>
        <p>Review restricted cases and their current routing status.</p></div>
      <button className="outline" onClick={() => setRevision(value => value + 1)}>Refresh queue</button>
    </div>
    <QueueView key={revision} />
  </>
}
