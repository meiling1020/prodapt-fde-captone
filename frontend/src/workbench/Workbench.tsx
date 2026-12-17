import { RefreshIcon } from "../RefreshIcon"
import { useEffect, useState } from "react"
import { AdminTickets } from "./AdminTickets"
import { SupportTicketDetails } from "./SupportTicketDetails"
import { emptyFilters, filterTickets, TicketList, TicketOverview, type TicketListItem } from "./TicketList"
import { TicketChat } from "./TicketChat"
import { api, RequestError } from "../api"

type QueueRow = { ticket_id: string; type: string; title: string; status: string; created_at: string | null }
type CaseRow = TicketListItem & { has_trip?: boolean }
type Access = { canReclassify: boolean; initialTicket?: string; adminId?: string; canRevealPhone: boolean }

export function Workbench({ canReclassify, adminId, canRevealPhone, initialTicket = "" }: Access) {
  const [running, setRunning] = useState(false)
  const [result, setResult] = useState("")
  const [failure, setFailure] = useState("")
  const [revision, setRevision] = useState(0)
  const [claiming, setClaiming] = useState(false)
  const [claimed, setClaimed] = useState("")
  function refresh(ticketId = "") {
    setResult("")
    setFailure("")
    setClaimed(ticketId)
    setRevision(value => value + 1)
  }
  async function reclassify() {
    setRunning(true)
    setResult("")
    setFailure("")
    try {
      const { checked, updated, unresolved, model_updates, unavailable } = await api<{
        checked: number; updated: number; unresolved: number; model_updates: number; unavailable: number
      }>("/safety/reclassify-review", {})
      setResult(checked
        ? `Severity check complete. Checked ${checked}, updated ${updated} (${model_updates} by local model), still in Review ${unresolved}.`
          + (unavailable ? ` Could not score ${unavailable} locally.` : "")
        : "No safety tickets awaiting severity review.")
    } catch (error) {
      if (error instanceof RequestError && (error.status === 404 || error.status === 405)) {
        setFailure("This API version does not support batch severity checks. Restart the API with the latest code.")
      } else {
        setFailure("Could not confirm the full severity check. Review the refreshed queue before retrying.")
      }
    } finally {
      setRunning(false)
      setRevision(value => value + 1)
    }
  }
  return <>
    <div className="page-heading">
      <h1>Workbench</h1>
      <div className="queue-actions">
        {adminId && canReclassify && <button className="outline" disabled={running} onClick={reclassify}>
          <svg aria-hidden="true" width="19" height="19" viewBox="0 0 24 24" fill="none"
            stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round">
            <path d="M3 6h14M3 12h10M3 18h6M16 17l2 2 4-5" />
          </svg>
          {running ? "Reclassifying…" : "Reclassify all review severity"}
        </button>}
        <button className="outline secondary refresh-action" disabled={claiming || running} onClick={() => refresh()}><RefreshIcon />Refresh queue</button>
      </div>
    </div>
    {result && <p role="status">{result}</p>}
    {failure && <p role="alert">{failure}</p>}
    {adminId ? <AdminTickets initialTicket={revision ? "" : initialTicket} key={revision} adminId={adminId} canRevealPhone={canRevealPhone} /> :
      <SupportCases initialTicket={revision ? "" : initialTicket} key={revision} claimed={claimed} claiming={claiming} setClaiming={setClaiming} onClaim={refresh} />}
  </>
}

async function loadSupportQueue(assigned: boolean): Promise<CaseRow[]> {
  const { items } = await api<{ items: (QueueRow & { has_trip?: boolean })[] }>(
    assigned ? "/tickets" : "/tickets/unassigned")
  return items.map(item => ({
    ticket_id: item.ticket_id, title: item.title, category: item.type, status: item.status,
    kind: "support", severity: null, queue_received_at: item.created_at, has_trip: item.has_trip,
    assignment: assigned ? "Me" : "Unassigned", assigned_to_me: assigned,
  }))
}

function SupportCases({ claimed, claiming, setClaiming, onClaim, initialTicket }: {
  initialTicket: string
  claimed: string; claiming: boolean; setClaiming: (busy: boolean) => void; onClaim: (id: string) => void
}) {
  const [items, setItems] = useState<CaseRow[]>()
  const [error, setError] = useState("")
  const [category, setCategory] = useState("")
  const [filters, setFilters] = useState({ ...emptyFilters, id: initialTicket, assignment: "Me" })
  const [selected, setSelected] = useState<string | null>(claimed || initialTicket)

  useEffect(() => {
    let active = true
    Promise.allSettled([loadSupportQueue(true), loadSupportQueue(false)]).then(([mine, available]) => {
      if (!active) return
      if (mine.status === "rejected") {
        setError("Tickets unavailable. Refresh the queue to retry.")
        return
      }
      if (available.status === "rejected") setError("Unassigned tickets unavailable. Refresh the queue to retry.")
      // A claim between the requests must never produce two rows for the same ID.
      const combined = new Map(mine.value.map(item => [item.ticket_id, item]))
      if (available.status === "fulfilled") {
        for (const item of available.value) combined.set(item.ticket_id, item)
      }
      setItems([...combined.values()])
    })
    return () => { active = false }
  }, [])

  async function claim(id: string) {
    setClaiming(true)
    setError("")
    try {
      await api("/tickets/" + encodeURIComponent(id) + "/claim", {})
      onClaim(id)
    } catch (err) {
      if (err instanceof RequestError && err.status === 404) {
        setItems(rows => rows?.filter(row => row.ticket_id !== id))
        setError("This ticket is no longer available. Choose another ticket.")
      } else {
        setError(err instanceof RequestError && err.status === 409
          ? "An approval is pending for this ticket." : "Could not confirm assignment. Refresh the queue and check your tickets.")
      }
    } finally {
      setClaiming(false)
    }
  }

  if (!items) return error ? <p role="alert">{error}</p> : <p role="status">Loading tickets…</p>
  const visible = filterTickets(items, category, filters).filter(item =>
    !initialTicket || filters.id !== initialTicket || item.ticket_id === initialTicket)
  const current = selected === null ? undefined : visible.find(item => item.ticket_id === selected) ?? visible[0]
  return <>
    {claimed && <p role="status">{claimed} assigned to you.</p>}
    {error && <p role="alert">{error}</p>}
    <div className="workbench-split ticket-split">
      <TicketList items={items} visible={visible} category={category} filters={filters}
        selectedTicketId={current?.ticket_id}
        onCategoryChange={value => { setCategory(value); setSelected("") }}
        onFilterChange={(key, value) => {
          setFilters(previous => ({ ...previous, [key]: value }))
          setSelected("")
        }}
        onToggleTicket={id => setSelected(id === current?.ticket_id ? null : id)} />
      {current && <section className="panel workbench-detail ticket-detail" aria-label="Support ticket details">
        <TicketOverview ticket={current}>
          <dt>Assignment</dt><dd>{current.assignment}</dd>
          {current.assigned_to_me && <><dt>Trip</dt><dd>{current.has_trip ? "Trip linked" : "Trip unavailable"}</dd></>}
        </TicketOverview>
        {current.assigned_to_me
          ? <SupportTicketDetails key={current.ticket_id} ticketId={current.ticket_id} category={current.category} />
          : <div className="ticket-detail-section">
            <p>Assign this ticket to yourself to open the rider report, chat and reply tools.</p>
            <button className="primary ticket-review-button" disabled={claiming} onClick={() => claim(current.ticket_id)}>
              {claiming ? "Assigning…" : "Assign to me"}
            </button>
          </div>}
      </section>}
      {current?.assigned_to_me && <TicketChat key={current.ticket_id} ticketId={current.ticket_id}
        agent="support" supportCategory={current.category} />}
    </div>
  </>
}
