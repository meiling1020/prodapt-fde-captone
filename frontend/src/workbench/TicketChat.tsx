import { useEffect, useId, useRef, useState, type FormEvent } from "react"
import { api, RequestError } from "../api"

export type PageInfo = { reviewId?: string; title: string; summary: string; next: string
  approvalGuidance?: () => Promise<string>
  incident?: { canAssign: boolean; id?: string; window?: string; onAssigned: () => void }
}
type Preview = { matched: number; changes: number; blocked: number; version: string | null }
const pageQuestions = ["Summarise this view", "What should I do here?"]
const agents = {
  page: { examples: pageQuestions, restricted: "Ask about this view or the next step." },
  support: {
    examples: ["What should I do?", "Why was the fare higher?", "How much can I refund?"],
    restricted: "I couldn’t match that question. Try asking about next steps, the fare, a refund or the policy.",
  },
  safety: {
    examples: ["How urgent is this report?", "What should I do next?", "Has this been acknowledged?"],
    restricted: "Try one of the suggested questions about this report.",
  },
}

type Agent = keyof typeof agents
type ChatTool = { name: string; description: string; question: string }
const specialists = { support: "Support", safety: "Support → Safety", compliance: "Support → Driver Compliance", incident: "Support → Incident Analysis" }
type Turn = { assignee?: string; handoff?: "fraud"; specialist?: keyof typeof specialists; routing_mode?: string; model?: string; question: string; answer: string; steps?: string[]; evidence?: string[]; topic?: string; clarify?: boolean; version?: string | null }
const overviewQuestions = ["What is this ticket about?", "What is the status?", "Who is assigned?"]
const routeQuestions = ["Did the trip take a detour?", "How long was the measured route?", "What is the status?"]

export type ChatTicket = { ticketId: string; agent: Agent; supportCategory?: string }

export function ChatIcon({ open = false }: { open?: boolean }) {
  return <svg aria-hidden="true" width="28" height="28" viewBox="0 0 24 24" fill="none"
    stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
    {open ? <path d="m6 9 6 6 6-6" /> : <>
      <path d="M12 3H8a5 5 0 0 0-5 5v6a5 5 0 0 0 4 4.9V22l5-3h4a5 5 0 0 0 5-5v-3M8 10h5m-5 4h8" />
      <path d="M18 1q.5 4.5 5 5-4.5.5-5 5-.5-4.5-5-5 4.5-.5 5-5Z" fill="currentColor" stroke="none" />
    </>}
  </svg>
}

export function TicketChat({ ticketId, agent, supportCategory, onClose, page, checking }: ChatTicket & {
  onClose?: () => void; page?: PageInfo; checking?: boolean
}) {
  const [tools, setTools] = useState<ChatTool[]>([])
  const [open, setOpen] = useState(!!onClose)
  const [expanded, setExpanded] = useState(false)
  const resizeLabel = expanded ? "Restore chat size" : "Enlarge chat"
  const [draft, setDraft] = useState("")
  const [turns, setTurns] = useState<Turn[]>([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<{ message: string; suggest?: boolean }>()
  const launcher = useRef<HTMLButtonElement>(null)
  const input = useRef<HTMLInputElement>(null)
  const transcript = useRef<HTMLDivElement>(null)
  const panelId = useId()
  const name = "RideDesk"
  const latest = busy || error || checking ? undefined : turns.at(-1)
  const currentAgent = latest?.specialist === "support" && latest.handoff === "fraud" ? "Fraud Agent"
    : latest?.specialist === "safety" ? "Safety Agent"
    : latest?.specialist === "compliance" ? "Driver Compliance Agent"
    : latest?.specialist === "incident" ? "Incident Analysis" : "Support Agent"
  const { examples, restricted } = agents[agent]
  const routeChat = agent === "support" && supportCategory === "route"
  const generalChat = agent === "support" && !routeChat && supportCategory !== "fare_dispute"
  const oversight = agent === "support" && !supportCategory
  const payment = agent === "support" && supportCategory === "payment"
  const lostItem = agent === "support" && supportCategory === "lost_item"
  const incident = page?.incident
  const starters = incident?.canAssign && incident.id ? [...examples, "Assign all matched tickets to me"]
    : payment ? [overviewQuestions[0], "What is the payment status?", "Which payment policy applies?"]
    : lostItem ? [overviewQuestions[0], "What are the next steps for a lost item?", overviewQuestions[2]]
    : routeChat ? routeQuestions : generalChat ? overviewQuestions : examples
  const restriction = oversight ? "This view only includes ticket details. Payment and trip checks require assignment."
    : routeChat ? "Ask about the detour, measured distance, or ticket status."
    : payment ? "I can check payment activity, the applicable policy or ticket details."
    : lostItem ? "I can check the lost-item policy or ticket details."
    : generalChat ? "I can check the recorded title, current status and assignee for this ticket." : restricted

  useEffect(() => {
    let active = true
    setTools([])
    if (open && ticketId) {
      api<{ tools: ChatTool[] }>(`/tickets/${encodeURIComponent(ticketId)}/chat-tools`)
        .then(reply => { if (active) setTools(reply.tools) })
        .catch(() => { if (active) setTools([]) })
    }
    return () => { active = false }
  }, [open, ticketId, agent, supportCategory])

  useEffect(() => { if (open) input.current?.focus() }, [open])
  useEffect(() => {
    if (transcript.current) transcript.current.scrollTop = transcript.current.scrollHeight
  }, [open, turns, error])

  function close() {
    setExpanded(false)
    if (onClose) return onClose()
    setOpen(false)
    launcher.current?.focus()
  }

  function assignmentPath(assignee?: string) {
    const path = assignee ? `assign/${encodeURIComponent(assignee)}` : "assign-to-me"
    return `/incidents/${encodeURIComponent(incident?.id ?? "")}/${path}`
  }

  async function previewAssignment(question: string, assignee?: string) {
    let answer = "Only admins with Support and city access can reassign matched tickets."
    let version: string | null = null
    if (incident?.canAssign && !incident.id) answer = "Group incidents and select an alert first."
    if (incident?.canAssign && incident.id) {
      setBusy(true)
      try {
        const preview = await api<Preview>(assignmentPath(assignee), {})
        version = preview.version
        answer = !preview.matched ? "This incident has no matched tickets."
          : !preview.changes ? `All matched tickets are already assigned to ${assignee ?? "you"}.`
          : preview.blocked ? `Pending approval or simulation blocks ${preview.blocked} of ${preview.matched} tickets. Resolve those first. No assignments changed.`
          : `${page?.title} · ${incident.window}. Assign ${preview.changes} of ${preview.matched} matched tickets to ${assignee ?? "you"}? This includes tickets owned by other reviewers.`
      } catch (error) {
        answer = assignee && error instanceof RequestError && error.status === 422
          ? `Cannot assign to ${assignee}. Choose an active Support agent.`
          : "Preview unavailable. Refresh the incident and check your access."
      } finally {
        setBusy(false)
      }
    }
    setTurns(previous => [...previous, { question, answer, version, assignee }])
  }

  async function finishAssignment(version?: string, assignee?: string) {
    if (busy) return
    let answer = "Cancelled. No assignments changed."
    if (version) {
      setBusy(true)
      try {
        const result = await api<{ assigned: number }>(assignmentPath(assignee), { confirm_version: version })
        answer = `Assigned ${result.assigned} matched ticket(s) to ${assignee ?? "you"} in Workbench.`
        incident?.onAssigned()
      } catch (error) {
        answer = error instanceof RequestError && error.status === 409
          ? "Ticket assignments or approvals changed. Request another preview."
          : "Could not verify assignment. Check Workbench before retrying."
      } finally {
        setBusy(false)
      }
    }
    setTurns(previous => [...previous.slice(0, -1), { question: previous.at(-1)!.question, answer }])
  }

  async function ask(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const question = draft.trim()
    if (!question || busy || checking) return
    setDraft("")
    setError(undefined)
    if (page?.approvalGuidance && /\b(approv(e|al|ing|ed)|reject(ion)?|proposal|decision)\b|^what should i do|^summarise this view/i.test(question)) {
      setBusy(true)
      try {
        const answer = await page.approvalGuidance()
        setTurns(previous => [...previous, { question, answer }])
      } catch {
        setError({ message: "Approval details are unavailable. Refresh approvals and check your access before deciding." })
      } finally {
        setBusy(false)
      }
      return
    }
    const record_id = incident?.id || page?.reviewId || ticketId
    if (!record_id && page) {
      setTurns(previous => [...previous, { question, answer: page.summary + " " + page.next, clarify: true }])
      return
    }
    setBusy(true)
    try {
      const previous_topic = turns.slice().reverse().find(turn => turn.topic)?.topic
      const reply = await api<Omit<Turn, "question"> & { preview?: boolean }>(
        "/ridedesk/chat", { record_id, question, previous_topic })
      if (reply.preview && incident?.id) return await previewAssignment(question, reply.assignee)
      setTurns(previous => [...previous, { ...reply, question }])
    } catch (err) {
      const status = err instanceof RequestError ? err.status : undefined
      if (status === 403 || status === 404) setTools([])
      if (agent === "safety" && (status === 403 || status === 404)) {
        setError({ message: "Safety chat requires access to the selected report. Refresh the queue to check your assignment." })
      } else {
        if (err instanceof RequestError && err.detail === "I can’t disclose or infer a rider’s home address or location history.") {
          setError({ message: err.detail })
          return
        }
        const unsupported = err instanceof RequestError && err.detail === "This question is unavailable for the selected ticket."
        if (status === 404 || (status === 403 && !unsupported)) {
          setError({ message: "Ticket details are unavailable. Refresh the queue and check your access or assignment." })
          return
        }
        const rejected = unsupported || status === 422
        setError(rejected ? { message: restriction, suggest: true }
          : { message: `${name} chat is unavailable. Try again.` })
      }
    } finally {
      setBusy(false)
    }
  }

  return <div className="ticket-chat-widget" onKeyDown={event => {
    if (event.key === "Escape" && open) {
      event.stopPropagation()
      if (expanded) setExpanded(false)
      else close()
    }
  }}>
    {open && <section id={panelId} className={expanded ? "ticket-chat-panel expanded" : "ticket-chat-panel"} aria-label={`${name} chat`}>
      <header className="ticket-chat-header">
        <div>
          <h2>{name}</h2>
          <p><span>{page?.title ?? ticketId}</span> · <span aria-live="polite">{currentAgent}</span></p>
        </div>
        <div className="ticket-chat-controls">
          <button type="button" className="outline" title={resizeLabel} aria-label={resizeLabel}
            onClick={() => setExpanded(value => !value)}>
            <svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none"
              stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <path d={expanded ? "M21 9h-6V3m0 6 6-6M3 15h6v6m0-6-6 6" : "M15 3h6v6m0-6-7 7M9 21H3v-6m0 6 7-7"} />
            </svg>
          </button>
          <button type="button" className="outline" onClick={close} aria-label="Close agent chat">
            <svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
              <path d="M5 5l14 14M19 5 5 19" />
            </svg>
          </button>
        </div>
      </header>
      <div className="ticket-chat-log" role="log" aria-label="Conversation" ref={transcript}>
        {turns.map(({ question, answer, steps, evidence, version, assignee, model, specialist, handoff, routing_mode }, index) => <div className="ticket-chat-turn" key={index}>
          <div className="ticket-chat-message from-reviewer"><strong>You</strong><p>{question}</p></div>
          <div className="ticket-chat-message"><strong>{name}</strong><p>{answer}</p>
            {specialist && <small>{specialist === "support" && handoff === "fraud" ? "Support → Fraud" : specialists[specialist]} · {routing_mode === "local_slm" ? "Local SLM"
              : routing_mode === "openai" ? "OpenAI" : "Rules"} routing{model ? " · " : ""}</small>}
            {model && <small>{model === "openai" ? "OpenAI" : model === "local_slm" ? "Local SLM"
              : model === "restricted" ? "Restricted" : "Rules only"}</small>}
            {version && index === turns.length - 1 && <div className="ticket-chat-starters">
              <button type="button" className="primary" disabled={busy} onClick={() => finishAssignment(version, assignee)}>Confirm assignment</button>
              <button type="button" className="outline secondary" disabled={busy} onClick={() => finishAssignment()}>Cancel</button>
            </div>}
            {steps?.length ? <ol>{steps.map((step, index) => <li key={index}>{step}</li>)}</ol> : null}
            {evidence?.length ? <div className="ticket-chat-sources"><strong>Sources</strong>
              <ul>{evidence.map(ref => <li key={ref}>{ref}</li>)}</ul>
            </div> : null}
          </div>
        </div>)}
        {(!turns.length || error?.suggest || turns.at(-1)?.clarify) && <div className="ticket-chat-starters">
          <p>{error?.suggest ? "Suggested questions" : page ? page.summary : oversight
            ? "You can check the title, status and assignee. Further checks require assignment."
            : "Ask about this ticket."}</p>
          {(page?.approvalGuidance ? ["Should I approve?", ...pageQuestions] : page && ticketId ? [...pageQuestions, ...starters] : starters).slice(0, 3).map(question => <button key={question} className="outline" onClick={() => {
            setDraft(question); input.current?.focus()
          }}>{question}</button>)}
        </div>}
      </div>
      {tools.length > 0 && <details className="chat-tools">
        <summary>Available MCP tools ({tools.length})</summary>
        <p>Choose a read-only check to draft a question.</p>
        {tools.map(tool => <button type="button" className="outline" key={tool.name} disabled={busy}
          onClick={event => {
            event.currentTarget.closest("details")?.removeAttribute("open")
            setDraft(tool.question)
            input.current?.focus()
          }}>
          <strong>{tool.name}</strong> {tool.description}
        </button>)}
      </details>}
      {error && <p className="ticket-chat-error" role="alert">{error.message}</p>}
      {checking && <p role="status">Checking ticket access…</p>}
      {busy && <p className="ticket-chat-pending" role="status">Checking ticket evidence…</p>}
      <form className="ticket-chat-form" onSubmit={ask}>
        <input ref={input} aria-label="Ticket question" value={draft} maxLength={1000}
          onChange={event => setDraft(event.currentTarget.value)} placeholder="Ask a question…" autoComplete="off" />
        <button className="primary" disabled={checking || busy || !draft.trim()}>Send</button>
      </form>
    </section>}
    <button ref={launcher} className="ticket-chat-launcher" aria-label={`${open ? "Close" : "Open"} ${name} chat`}
      title={`${name} chat`} aria-expanded={open} aria-controls={open ? panelId : undefined}
      onClick={open ? close : () => setOpen(true)}>
      <ChatIcon open={open} />
    </button>
  </div>
}
