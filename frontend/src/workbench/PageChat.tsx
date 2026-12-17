import { createContext, useContext, useEffect, useRef, useState } from "react"
import { api } from "../api"
import { ChatIcon, TicketChat, type ChatTicket, type PageInfo } from "./TicketChat"

export const ChatAccess = createContext<"admin" | "support" | null>(null)

type AdminRow = { ticket_id: string; kind: "support" | "safety"; assigned_to_me: boolean; category: string }

// Resolve only the linked ticket. Never substitute another record from the queue.
async function linkedTicket(ticketId: string, access: "admin" | "support"): Promise<ChatTicket | undefined> {
  if (access === "support") {
    const { items } = await api<{ items: { ticket_id: string; type: string }[] }>("/tickets")
    const row = items.find(item => item.ticket_id === ticketId)
    if (row) return { ticketId, agent: "support", supportCategory: row.type }
    return
  }
  const { items } = await api<{ items: AdminRow[] }>("/tickets/admin-workbench")
  const row = items.find(item => item.ticket_id === ticketId)
  if (row && (row.kind === "support" || row.assigned_to_me)) {
    return { ticketId, agent: row.kind, supportCategory: row.assigned_to_me ? row.category : undefined }
  }
}

export function PageChat({ ticketId, contextId, ...info }: PageInfo & { ticketId?: string; contextId?: string }) {
  const access = useContext(ChatAccess)
  const [open, setOpen] = useState(false)
  const launcher = useRef<HTMLButtonElement>(null)
  if (!access) return null
  if (!open) return <div className="ticket-chat-widget">
    <button ref={launcher} className="ticket-chat-launcher" aria-label="Open ticket chat"
      title="Ask about this page" onClick={() => setOpen(true)}><ChatIcon /></button>
  </div>

  // Remount on selection changes so an earlier response cannot appear under a new heading.
  return <PageConversation key={JSON.stringify([access, contextId, ticketId, info.title, info.summary])}
    access={access} ticketId={ticketId} info={info} close={() => {
      setOpen(false)
      requestAnimationFrame(() => launcher.current?.focus())
    }} />
}

function PageConversation({ access, ticketId, info, close }: {
  access: "admin" | "support"; ticketId?: string; info: PageInfo; close: () => void
}) {
  const [ticket, setTicket] = useState<ChatTicket>()
  const [checking, setChecking] = useState(!!ticketId)
  useEffect(() => {
    if (!ticketId) return
    let active = true
    linkedTicket(ticketId, access).then(result => { if (active) setTicket(result) })
      .catch(() => { /* Page guidance stays local when the queue is unavailable. */ })
      .finally(() => { if (active) setChecking(false) })
    return () => { active = false }
  }, [access, ticketId])

  return <TicketChat {...(ticket ?? { agent: "page", ticketId: "" })} page={info}
    checking={checking} onClose={close} />
}
