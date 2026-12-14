import { useState, useRef, type FormEvent } from "react"
import { api, RequestError } from "./api"

type Receipt = { ticket_id: string; message: string }
type Props = { operator: boolean; onSubmitted: (id: string) => void }

function CustomFields() {
  return <>
    <div className="pair">
      <label>Rider ID<input name="rider_id" placeholder="R-123" required pattern="R-[A-Za-z0-9_\-]{1,48}" /></label>
      <label>Trip ID (optional)<input name="trip_id" placeholder="T-123" pattern="T-[A-Za-z0-9_\-]{1,48}" /></label>
    </div>
    <label>Category<select name="type">
      <option value="fare_dispute">Fare dispute</option><option value="route">Route</option>
      <option value="payment">Payment</option><option value="lost_item">Lost item</option>
      <option value="safety">Safety</option>
    </select></label>
    <label>Prior safety case (optional)<input name="follow_up_ticket_id" placeholder="TKT-123" /></label>
    <label>Description<textarea name="description" required maxLength={2000} rows={3} /></label>
    {Object.entries({ immediate_danger: "Immediate danger?", ongoing: "Still happening?", injury: "Any injuries?" })
      .map(([name, text]) => <label key={name} className="indicator">{text}
        <select name={name}><option value="">Unknown</option>
          <option value="yes">Yes</option><option value="no">No</option></select>
      </label>)}
  </>
}

export function Report({ operator, onSubmitted }: Props) {
  const [choice, choose] = useState("TKT-101")
  const [receipt, setReceipt] = useState<Receipt>()
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)
  // Reuse the exact timestamp and key if a response is lost during submission.
  const retry = useRef<{ key: string; time: string } | null>(null)
  const custom = operator && choice === "custom"

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    let body: object = { fixture: choice }
    if (custom) {
      retry.current ??= { key: crypto.randomUUID(), time: new Date().toISOString() }
      // Keep unanswered safety questions unknown. The backend decides urgency.
      function answer(name: string) {
        return data.get(name) ? data.get(name) === "yes" : null
      }
      body = {
        rider_id: data.get("rider_id"), trip_id: data.get("trip_id") || null,
        type: data.get("type"), description: data.get("description"),
        reported_at: retry.current.time,
        follow_up_ticket_id: data.get("follow_up_ticket_id") || null,
        safety_indicators: {
          immediate_danger: answer("immediate_danger"), ongoing: answer("ongoing"), injury: answer("injury"),
        },
      }
    }
    setError("")
    setBusy(true)
    try {
      const result = await api<Receipt>("/reports", body, retry.current?.key)
      setReceipt(result)
      onSubmitted(result.ticket_id)
      retry.current = null
    } catch (err) {
      setError(err instanceof RequestError && err.status === 422
        ? "Check the references and description." : "No receipt confirmed. Retry the same report.")
    } finally {
      setBusy(false)
    }
  }

  // The report screen displays only the acknowledgement, even for an urgent case.
  if (receipt) return <section className="panel narrow receipt" role="status">
    <span className="tick">✓</span><h1>Report received</h1>
    <p>{receipt.message}</p><div className="reference">Ticket reference <strong>{receipt.ticket_id}</strong></div>
    <button className="outline" onClick={() => setReceipt(undefined)}>Submit another report</button>
  </section>

  return <>
    <div className="page-heading">
      <div><div className="eyebrow">Rider simulation</div><h1>Report a trip issue</h1>
        <p>Choose a sample report to see how a rider gets a case reference.</p></div>
    </div>
    <div className="grid">
      <form className="panel" onSubmit={submit} onChange={() => { retry.current = null; setError("") }}>
        <fieldset disabled={busy}>
          <legend>Report type</legend>
          <div className="choices">
            {Object.entries({ "TKT-101": "Fare dispute", "TKT-202": "Safety concern",
              ...(operator ? { custom: "Custom" } : {}) }).map(([id, title]) =>
              <label key={id} className="choice"><input type="radio" name="sample" value={id}
                checked={choice === id} onChange={() => choose(id)} />{title}</label>)}
          </div>
          {custom ? <CustomFields /> : <>
            <h2>Rider message</h2>
            <blockquote>{choice === "TKT-101"
              ? "The driver took a longer route. I was quoted ₹380 but charged ₹640."
              : "I cannot get out of the vehicle safely right now."}</blockquote>
          </>}
          {error && <p role="alert">{error}</p>}
          <button className="primary" disabled={busy}>{busy ? "Submitting…" : "Submit report"} <span aria-hidden="true">→</span></button>
        </fieldset>
      </form>
      <aside className="panel trip">
        <img src="/route.svg" alt="" />
        <div><h2>{custom ? "Custom report" : "Sample trip"}</h2>
          {!custom && <dl><dt>Trip reference</dt><dd>{choice === "TKT-101" ? "T-101" : "Unavailable"}</dd></dl>}
          <p>Demo only. Use synthetic information. This form does not contact a live support or emergency service.</p>
        </div>
      </aside>
    </div>
  </>
}
