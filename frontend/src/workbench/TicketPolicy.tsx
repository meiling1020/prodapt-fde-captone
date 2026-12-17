import { useState, type ReactNode } from "react"
import { api } from "../api"

export type PolicyCitation = { clause_id: string; page: number; file: string }
type PolicyMatch = {
  minimum_relevance?: number
  meets_threshold?: boolean
  mode?: "hybrid" | "bm25_only"
  vector_backend?: "pinecone" | "sqlite" | null
  citations: (PolicyCitation & { passage: string; retrieval_score?: number; rank?: number })[]
}

type PolicySearch = { status: "idle" | "loading" | "failed" } | { status: "complete"; result: PolicyMatch }

export function TicketPolicy({ ticketId, heading = "Applicable policy", fallback }: {
  ticketId: string
  heading?: string
  fallback?: ReactNode
}) {
  const [search, setSearch] = useState<PolicySearch>({ status: "idle" })

  async function searchPolicy() {
    setSearch({ status: "loading" })
    try {
      const result = await api<PolicyMatch>(`/tickets/${encodeURIComponent(ticketId)}/policy`)
      setSearch({ status: "complete", result })
    } catch {
      setSearch({ status: "failed" })
    }
  }

  const result = search.status === "complete" ? search.result : undefined
  const citation = result?.citations[0]
  return <section className="ticket-detail-section" aria-label={heading}>
    <div className="page-heading">
      <h3>{heading}</h3>
      <button type="button" className="outline" disabled={search.status === "loading"} onClick={searchPolicy}>
        Search policy
      </button>
    </div>
    {search.status === "loading" && <p role="status">Finding applicable policy…</p>}
    {citation ? <>
      {result?.meets_threshold === false && <p className="form-hint">
        For review only. This match does not meet the minimum relevance of {result.minimum_relevance} for generated replies.
      </p>}
      <p>{citation.passage}</p>
      <p><strong>{citation.clause_id}</strong> · {citation.file.split("/").pop()} · Page {citation.page}
        {result?.mode === "hybrid" ? " · Hybrid search" : result?.mode === "bm25_only" ? " · Keyword search" : ""}
        {result?.vector_backend === "pinecone" ? " · Pinecone" : result?.vector_backend === "sqlite" ? " · Local SQLite" : ""}</p>
      {typeof citation.retrieval_score === "number" && <p>
        RAG relevance <strong>{citation.retrieval_score.toFixed(4)}</strong>
        {result?.mode === "hybrid" ? " (cosine similarity)" : result?.mode === "bm25_only" ? " (keyword coverage)" : ""}
        {" rank #"}{citation.rank ?? 1}
      </p>}
    </> : (search.status === "failed" || search.status === "complete") && <>
      <p role="status">{search.status === "failed" ? "Policy search is unavailable." : "No applicable policy was found for this ticket."}</p>
      {fallback}
    </>}
  </section>
}
