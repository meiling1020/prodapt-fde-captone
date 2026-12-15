import { useEffect, useState } from "react"
import { AdminTickets } from "./Safety"
import { SupportTicketDetails } from "./SupportTicketDetails"
import { TicketCategoryTabs, TicketTableHead, TicketTableRow } from "./TicketTable"
import { TicketChat } from "./TicketChat"
import { api } from "./api"

type CaseRow = { ticket_id: string; type: string; title: string; status: string; created_at: string | null; has_trip: boolean }
type Access = { admin: boolean; canRevealPhone: boolean }

export function Workbench({ admin, canRevealPhone }: Access) {
  const [revision, setRevision] = useState(0)
  return <>
    <div className="page-heading">
      <h1>Workbench</h1>
      <button className="outline" onClick={() => setRevision(value => value + 1)}>
        {admin ? "Refresh queue" : "Refresh tickets"}
      </button>
    </div>
    {admin ? <AdminTickets key={revision} canRevealPhone={canRevealPhone} /> : <SupportCases key={revision} />}
  </>
}

function SupportCases() {
  const [items, setItems] = useState<CaseRow[]>()
  const [failed, setFailed] = useState(false)
  // Null means the reviewer closed the pane. An empty ID still allows manual lookup.
  const [caseRef, setCaseRef] = useState<string | null>("")
  const [category, setCategory] = useState("")
  useEffect(() => {
    let active = true
    api<{ items: CaseRow[] }>("/tickets")
      .then(({ items }) => {
        if (!active) return
        setItems(items)
        // The API lists the newest assigned ticket first.
        setCaseRef(items[0]?.ticket_id ?? "")
      })
      .catch(() => { if (active) setFailed(true) })
    return () => { active = false }
  }, [])

  if (failed) return <p role="alert">Tickets unavailable. Refresh tickets to retry.</p>
  if (!items) return <p role="status">Loading tickets…</p>
  const selected = items.find(item => item.ticket_id === caseRef)
  const visible = category ? items.filter(item => item.type === category) : items
  return <div className="workbench-split">
    <section className="panel case-list">
      <h2>Assigned to me <span className="count">{visible.length}</span></h2>
      <TicketCategoryTabs categories={items.map(item => item.type)} current={category} onSelect={value => {
        setCategory(value)
        if (value && selected?.type !== value) setCaseRef(items.find(item => item.type === value)?.ticket_id ?? null)
      }} />
      {visible.length ? <div className="table-scroll">
        <table aria-label="Assigned Support tickets">
          <TicketTableHead />
          <tbody>{visible.map(item => <TicketTableRow key={item.ticket_id} id={item.ticket_id}
            title={item.title} status={item.status} receipt={item.created_at} assignment="Me"
            selected={caseRef === item.ticket_id}
            onToggle={() => setCaseRef(previous => previous === item.ticket_id ? null : item.ticket_id)} />)}</tbody>
        </table>
      </div> : <p>No Support tickets assigned.</p>}
    </section>
    {caseRef !== null && <section className="panel workbench-detail ticket-detail" aria-label="Support ticket details">
      {selected && <header className="ticket-detail-header">
        <p className="eyebrow">{selected.ticket_id}</p><h2>{selected.title}</h2>
        <div className="badges">
          <span className="badge category">{selected.status.replaceAll("_", " ")}</span>
          <span className="badge muted">{selected.has_trip ? "Trip linked" : "Trip unavailable"}</span>
        </div>
      </header>}
      <label className="ticket-lookup">Ticket ID<input name="case" value={caseRef} maxLength={52}
        onChange={event => setCaseRef(event.currentTarget.value)} /></label>
      <SupportTicketDetails key={caseRef} ticketId={caseRef} category={selected?.type} />
    </section>}
    {selected && <TicketChat key={selected.ticket_id} ticketId={selected.ticket_id} agent="support"
      overviewOnly={selected.type !== "fare_dispute"} />}
  </div>
}
