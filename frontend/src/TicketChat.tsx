import { useEffect, useId, useRef, useState, type FormEvent } from "react"
import { api, RequestError } from "./api"

const agents = {
  support: {
    name: "Support Agent",
    examples: ["Why was the fare higher?", "How much can I refund?", "Which fare policy applies?"],
    restricted: "This question is restricted. Ask about the fare, refund amount, or fare policy.",
  },
  safety: {
    name: "Safety Agent",
    examples: ["How urgent is this report?", "What should I do next?", "Has this been acknowledged?"],
    restricted: "Try one of the suggested questions about this report.",
  },
}

type Agent = keyof typeof agents
type FareTopic = "higher_fare" | "refund" | "refund_reason" | "policy"
type Turn = { question: string; answer: string; steps?: string[]; evidence?: string[]; topic?: FareTopic }
const overviewQuestions = ["What is this ticket about?", "What is the status?", "Who is assigned?"]
const routeQuestions = ["Did the trip take a detour?", "How long was the measured route?", "What is the status?"]

export function TicketChat({ ticketId, agent, supportCategory }: {
  ticketId: string; agent: Agent; supportCategory?: string
}) {
  const [open, setOpen] = useState(false)
  const [draft, setDraft] = useState("")
  const [turns, setTurns] = useState<Turn[]>([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<{ message: string; suggest?: boolean }>()
  const launcher = useRef<HTMLButtonElement>(null)
  const input = useRef<HTMLInputElement>(null)
  const transcript = useRef<HTMLDivElement>(null)
  const panelId = useId()
  const { name, examples, restricted } = agents[agent]
  const routeChat = agent === "support" && supportCategory === "route"
  const overviewOnly = agent === "support" && !routeChat && supportCategory !== "fare_dispute"
  const starters = routeChat ? routeQuestions : overviewOnly ? overviewQuestions : examples
  const restriction = routeChat ? "Ask about the detour, measured distance, or ticket status."
    : overviewOnly ? "Ask about the ticket summary, status, or assignment." : restricted

  useEffect(() => { if (open) input.current?.focus() }, [open])
  useEffect(() => {
    if (transcript.current) transcript.current.scrollTop = transcript.current.scrollHeight
  }, [open, turns, error])

  function close() {
    setOpen(false)
    launcher.current?.focus()
  }

  async function ask(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const question = draft.trim()
    if (!question || busy) return
    setDraft("")
    setError(undefined)
    setBusy(true)
    try {
      // Send only the current question and the last recognised topic, never the transcript.
      let turn: Turn
      if (agent === "support") {
        const reply = await api<{ ticket_id: string; chat_answer?: string; explanation: string; evidence: string[];
          chat_topic?: FareTopic }>("/chat", { ticket_id: ticketId, question, previous_topic: turns.at(-1)?.topic })
        if (reply.ticket_id !== ticketId) throw new Error("Mismatched ticket")
        turn = { question, answer: reply.chat_answer ?? reply.explanation, evidence: reply.evidence, topic: reply.chat_topic }
      } else {
        const reply = await api<{ answer: string; steps?: string[] }>(`/safety/${encodeURIComponent(ticketId)}/chat`, { question })
        turn = { question, ...reply }
      }
      // Keep a transcript for this open ticket only. Rejected questions stay out of it.
      setTurns(previous => [...previous, turn])
    } catch (err) {
      const status = err instanceof RequestError ? err.status : undefined
      if (agent === "safety" && (status === 403 || status === 404)) {
        setError({ message: "Safety chat requires access to the selected report. Refresh the queue to check your assignment." })
      } else {
        const rejected = status === 403 || status === 422 || (overviewOnly && status === 404)
        setError(rejected ? { message: restriction, suggest: agent === "safety" }
          : { message: `${name} chat is unavailable. Try again.` })
      }
    } finally {
      setBusy(false)
    }
  }

  return <div className="ticket-chat-widget" onKeyDown={event => {
    if (event.key === "Escape" && open) { event.stopPropagation(); close() }
  }}>
    {open && <section id={panelId} className="ticket-chat-panel" aria-label={`${name} chat`}>
      <header className="ticket-chat-header">
        <div><h2>{name}</h2><p>{ticketId}</p></div>
        <button className="outline" onClick={close} aria-label="Close agent chat">×</button>
      </header>
      <div className="ticket-chat-log" role="log" aria-label="Conversation" ref={transcript}>
        {turns.map(({ question, answer, steps, evidence }, index) => <div className="ticket-chat-turn" key={index}>
          <div className="ticket-chat-message from-reviewer"><strong>You</strong><p>{question}</p></div>
          <div className="ticket-chat-message"><strong>{name}</strong><p>{answer}</p>
            {steps?.length ? <ol>{steps.map((step, index) => <li key={index}>{step}</li>)}</ol> : null}
            {evidence?.length ? <div className="ticket-chat-sources"><strong>Sources</strong>
              <ul>{evidence.map(ref => <li key={ref}>{ref}</li>)}</ul>
            </div> : null}
          </div>
        </div>)}
        {(!turns.length || error?.suggest) && <div className="ticket-chat-starters">
          <p>{error?.suggest ? "Suggested questions" : "Ask about this ticket."}</p>
          {starters.map(question => <button key={question} className="outline" onClick={() => {
            setDraft(question); input.current?.focus()
          }}>{question}</button>)}
        </div>}
      </div>
      {error && <p className="ticket-chat-error" role="alert">{error.message}</p>}
      {busy && <p className="ticket-chat-pending" role="status">Checking ticket evidence…</p>}
      <form className="ticket-chat-form" onSubmit={ask}>
        <input ref={input} aria-label="Ticket question" value={draft} maxLength={1000}
          onChange={event => setDraft(event.currentTarget.value)} placeholder="Ask a question…" autoComplete="off" />
        <button className="primary" disabled={busy || !draft.trim()}>Send</button>
      </form>
    </section>}
    <button ref={launcher} className="ticket-chat-launcher" aria-label={`${open ? "Close" : "Open"} ${name} chat`}
      title={`${name} chat`} aria-expanded={open} aria-controls={open ? panelId : undefined}
      onClick={open ? close : () => setOpen(true)}>
      <svg aria-hidden="true" width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
        <path d="M12 5V2m-2 0h4M5 9v10h14V9a2 2 0 0 0-2-2H7a2 2 0 0 0-2 2Zm0 4H3m16 0h2M9 15v.01m6-.01v.01M7 19v3l4-3" />
      </svg>
    </button>
  </div>
}
