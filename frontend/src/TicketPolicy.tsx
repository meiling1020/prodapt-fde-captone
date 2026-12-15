import { useEffect, useState, type ReactNode } from "react"
import { api } from "./api"

type PolicyMatch = {
  mode?: "hybrid" | "bm25_only"
  citations: { clause_id: string; page: number; passage: string; file: string }[]
}

export function TicketPolicy({ ticketId, heading = "Applicable policy", fallback }: {
  ticketId: string
  heading?: string
  fallback?: ReactNode
}) {
  const [result, setResult] = useState<PolicyMatch | null>()

  useEffect(() => {
    let active = true
    api<PolicyMatch>(`/tickets/${encodeURIComponent(ticketId)}/policy`)
      .then(policy => { if (active) setResult(policy) })
      .catch(() => { if (active) setResult(null) })
    return () => { active = false }
  }, [ticketId])

  const citation = result?.citations[0]
  return <section className="ticket-detail-section" aria-label={heading}>
    <h3>{heading}</h3>
    {citation ? <>
      <p>{citation.passage}</p>
      <p><strong>{citation.clause_id}</strong> · {citation.file.split("/").pop()} · Page {citation.page}
        {result?.mode === "hybrid" ? " · Hybrid search" : result?.mode === "bm25_only" ? " · Keyword search" : ""}</p>
    </> : result === undefined ? <p role="status">Finding applicable policy…</p> : <>
      <p role="status">{result === null ? "Policy search is unavailable." : "No applicable policy was found for this ticket."}</p>
      {fallback}
    </>}
  </section>
}
