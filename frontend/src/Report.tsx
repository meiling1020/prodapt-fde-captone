import { useRef, useState, type FormEvent } from "react"
import { api, RequestError } from "./api"

type Receipt = { ticket_id: string; message: string }

const safetyQuestions = {
  immediate_danger: "Are you in immediate danger?",
  ongoing: "Is the incident still happening?",
  injury: "Was anyone injured?",
}

export const reportCategories: Record<string, string> = {
  fare_dispute: "Fare dispute",
  route: "Route complaint",
  payment: "Payment issue",
  lost_item: "Lost item",
  safety: "Safety concern",
}

export const safetyIndicatorLabels = {
  immediate_danger: "Immediate danger",
  ongoing: "Incident still happening",
  injury: "Injury reported",
}

export function Report() {
  const [category, setCategory] = useState("")
  const [receipt, setReceipt] = useState<Receipt>()
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)
  // Keep the timestamp and key for retries of the same report.
  const retry = useRef<{ key: string; time: string } | null>(null)

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    retry.current ??= { key: crypto.randomUUID(), time: new Date().toISOString() }
    const body = {
      type: category,
      description: String(data.get("description")).trim(),
      trip_id: String(data.get("trip_id")).trim() || null,
      follow_up_ticket_id: String(data.get("follow_up_ticket_id") ?? "").trim() || null,
      reported_at: retry.current.time,
      safety_indicators: Object.fromEntries(Object.keys(safetyQuestions).map(name => {
        const answer = data.get(name)
        return [name, answer ? answer === "yes" : null]
      })),
    }

    setError("")
    setBusy(true)
    try {
      setReceipt(await api<Receipt>("/reports", body, retry.current.key))
      retry.current = null
      setCategory("")
    } catch (err) {
      setError(err instanceof RequestError && err.status === 422
        ? "Check the description and reference formats." : "No receipt confirmed. Retry the same report.")
    } finally {
      setBusy(false)
    }
  }

  if (receipt) return <section className="panel narrow receipt" role="status">
    <h1>Report received</h1>
    <p>{receipt.message}</p>
    <div className="reference">Ticket ID <strong>{receipt.ticket_id}</strong></div>
    <button className="outline" onClick={() => setReceipt(undefined)}>Submit another report</button>
  </section>

  return <div className="report-page">
    <h1>Report a trip issue</h1>
    <form className="panel" onSubmit={submit} onChange={() => { retry.current = null; setError("") }}>
      <fieldset disabled={busy}>
        <label>Issue category
          <select name="type" value={category} required onChange={event => setCategory(event.target.value)}>
            <option value="" disabled>Choose a category</option>
            <option value="fare_dispute">Fare dispute</option>
            <option value="route">Route complaint</option>
            <option value="payment">Payment issue</option>
            <option value="lost_item">Lost item</option>
            <option value="safety">Safety concern</option>
          </select>
        </label>
        <label>Trip ID (optional)
          <input name="trip_id" placeholder="T-101" pattern={'T-[A-Za-z0-9_\\-]{1,48}'} maxLength={50} />
        </label>
        <p className="form-hint">Use the reference from your trip receipt if you have it.</p>
        <label>What happened?
          <textarea name="description" required maxLength={2000} rows={5} aria-describedby="report-hint" />
        </label>
        <p className="form-hint" id="report-hint">Include what happened and when. Leave out passwords, payment card numbers and home addresses.</p>
        {category === "safety" && <fieldset className="report-safety">
          <legend>Safety details</legend>
          <p>This form sends your report to the Safety team. If you need emergency help, contact your local emergency services directly.</p>
          {Object.entries(safetyQuestions).map(([name, question]) => <label key={name}>{question}
            <select name={name}>
              <option value="">Not sure</option><option value="yes">Yes</option><option value="no">No</option>
            </select>
          </label>)}
          <label>Previous safety ticket (optional)
            <input name="follow_up_ticket_id" placeholder="TKT-123" pattern={'TKT-[A-Za-z0-9_\\-]{1,48}'} maxLength={52} />
          </label>
        </fieldset>}
        {error && <p role="alert">{error}</p>}
        <button className="primary" disabled={busy}>{busy ? "Submitting…" : "Submit report"}</button>
      </fieldset>
    </form>
  </div>
}
