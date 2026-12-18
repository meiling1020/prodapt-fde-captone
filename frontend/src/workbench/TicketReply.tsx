import { useEffect, useState, type FormEvent } from "react"
import { api, RequestError } from "../api"
import type { PolicyCitation } from "./TicketPolicy"
import { TicketTimestamp } from "../TicketTable"

export type Reply = { ticket_id: string; message: string; sent_at: string; resolved?: boolean; comment?: string }
type ReplyState = { available: boolean; reply: Reply | null; history?: (Reply & { created_at: string })[] }
const draftSources = {
  openai: "OpenAI + Bitext draft.",
  local_slm: "Local model + Bitext draft.",
}
type Draft = { message: string; generation_mode: keyof typeof draftSources; policy_citation: PolicyCitation | null }

export function TicketReply({ ticketId, disabled = false }: { ticketId: string; disabled?: boolean }) {
  const [state, setState] = useState<ReplyState>()
  const [message, setMessage] = useState("")
  const [sending, setSending] = useState(false)
  const [generating, setGenerating] = useState(false)
  const [draftSource, setDraftSource] = useState("")
  const [citation, setCitation] = useState<PolicyCitation>()
  const [previousDraft, setPreviousDraft] = useState<{
    message: string; source: string; citation?: PolicyCitation
  } | null>(null)
  const [error, setError] = useState("")
  const [sent, setSent] = useState(false)
  const [revision, setRevision] = useState(0)
  const path = `/tickets/${encodeURIComponent(ticketId)}/reply`

  useEffect(() => {
    let active = true
    api<ReplyState>(path)
      .then(result => { if (active) setState(result) })
      .catch(err => {
        if (!active) return
        if (err instanceof RequestError && err.status === 404 && err.detail === "Not Found") {
          setError("The running API does not support ticket replies yet. Restart the API, then select Retry.")
        } else if (err instanceof RequestError && (err.status === 403 || err.status === 404)) {
          setError("Reply access is unavailable. Refresh the queue to check this ticket's assignment.")
        } else {
          setError("Replies could not be loaded. Try again.")
        }
      })
    return () => { active = false }
  }, [path, revision])

  async function generate() {
    if (disabled || sending || generating) return
    setGenerating(true)
    setError("")
    try {
      const draft = await api<Draft>(path + "/draft", {})
      setPreviousDraft(message ? { message, source: draftSource, citation } : null)
      setMessage(draft.message)
      setDraftSource(draftSources[draft.generation_mode])
      setCitation(draft.policy_citation ?? undefined)
    } catch (err) {
      if (err instanceof RequestError && err.status === 404 && err.detail === "Not Found") {
        setError("The running API needs an update to generate replies. Restart the API and try again.")
      } else {
        setError(err instanceof RequestError && (err.status === 409 || err.status === 503) && err.detail
          ? err.detail : "Draft unavailable. Check the ticket assignment and try again.")
      }
    } finally {
      setGenerating(false)
    }
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (disabled || sending || generating || !message.trim()) return
    setSending(true)
    setError("")
    try {
      const reply = await api<Reply>(path, { message: message.trim(), responding_to: state?.history?.[0]?.sent_at })
      setState({ ...state, available: true, reply })
      setMessage("")
      setSent(true)
    } catch (err) {
      setError(err instanceof RequestError && err.status === 409 && err.detail
        ? err.detail : "Reply unconfirmed. Check your access or retry the same message.")
    } finally {
      setSending(false)
    }
  }

  if (state?.available === false) return null
  return <section className="ticket-detail-section" aria-label="Reply to rider">
    {state?.history?.length ? <section aria-label="Rider comments" className="ticket-detail-section">
      <h3>Rider comments</h3>
      {state.history.map((item, index) => <article key={item.sent_at} className="feedback-entry">
        <strong>{item.resolved ? "Resolved by rider" : index ? "Earlier comment" : "Latest comment"}</strong>
        <p><TicketTimestamp value={item.created_at} /></p>
        {item.comment && <p className="report-description">{item.comment}</p>}
        {!item.resolved && <details>
          <summary>Previous reply · <TicketTimestamp value={item.sent_at} /></summary>
          <p className="report-description">{item.message}</p>
        </details>}
      </article>)}
    </section> : null}
    <h3>Reply to rider</h3>
    {state?.reply ? <>
      <p role={sent ? "status" : undefined}>Reply sent (simulated) · <TicketTimestamp value={state.reply.sent_at} /></p>
      <p className="report-description">{state.reply.message}</p>
    </> : state && <form onSubmit={submit}>
      <label>Outcome message
        <textarea rows={7} maxLength={2000} required disabled={disabled || sending || generating} value={message}
          onChange={event => {
            setMessage(event.currentTarget.value)
            setDraftSource("")
            if (!event.currentTarget.value.trim()) setCitation(undefined)
            setPreviousDraft(null)
          }} />
      </label>
      <p className="form-hint">Visible to the rider. Omit others’ private details.</p>
      {draftSource && <p className="form-hint" role="status">{draftSource} Review before sending.</p>}
      {draftSource && !citation && <p className="form-hint">
        Draft based on ticket details only. The policy match did not meet the relevance threshold.
      </p>}
      {citation && <p className="form-hint">
        Policy: <strong>{citation.clause_id}</strong> · Page {citation.page}
      </p>}
      <div className="ticket-reply-actions">
        <button type="button" className="outline ticket-review-button" onClick={generate}
          disabled={disabled || sending || generating}>
          {generating ? "Generating…" : "Generate reply"}
        </button>
        {previousDraft && <button type="button" className="outline ticket-review-button"
          disabled={disabled || sending || generating} onClick={() => {
            setMessage(previousDraft.message)
            setDraftSource(previousDraft.source)
            setCitation(previousDraft.citation)
            setPreviousDraft(null)
            setError("")
          }}>Undo generation</button>}
        <button className="outline ticket-review-button" disabled={disabled || sending || generating || !message.trim()}>
          {sending ? "Sending…" : "Send reply"}
        </button>
      </div>
    </form>}
    {error && <p role="alert">{error}</p>}
    {!state && error && <button className="outline ticket-review-button" onClick={() => {
      setError("")
      setRevision(value => value + 1)
    }}>Retry</button>}
  </section>
}
