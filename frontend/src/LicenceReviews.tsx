import { RefreshIcon } from "./RefreshIcon"
import { PageChat } from "./workbench/PageChat"
import { useEffect, useState } from "react"
import { api } from "./api"
import { Reveal } from "./Reveal"

const readable = (value: string) => value.replaceAll("_", " ")

type LicenceList = { review_id: string; document_count: number }
type LicenceApproval = { approved_by: string; approved_at: string }
type LicenceRejection = { rejected_by: string; rejected_at: string }
type LicenceDecision = "approve" | "reject"
type LicenceResult = {
  review_id: string; disposition: string; issues: string[]; current_expiry: string | null
  prior_expiry: string | null; next_step: string; document_status: { current: string; prior: string }
  evidence: { document_id: string; slot: string }[]
  evidence_version: string; approval: LicenceApproval | null; rejection: LicenceRejection | null
}

export function LicenceReviews({ region, canReveal }: { region: string; canReveal: boolean }) {
  const [items, setItems] = useState<LicenceList[]>()
  const [result, setResult] = useState<LicenceResult>()
  const [busy, setBusy] = useState(false)
  const [deciding, setDeciding] = useState<LicenceDecision | null>(null)
  const [notice, setNotice] = useState("")
  const [revision, setRevision] = useState(0)
  const loading = !items && !notice
  useEffect(() => {
    let active = true
    api<{ items: LicenceList[] }>("/compliance")
      .then(data => { if (active) setItems(data.items) })
      .catch(() => { if (active) setNotice("Licence queue unavailable.") })
    return () => { active = false }
  }, [revision])
  function refreshReviews() {
    setItems(undefined)
    setResult(undefined)
    setNotice("")
    setRevision(value => value + 1)
  }
  async function open(ref: string) {
    setResult(undefined)
    setBusy(true)
    setNotice("")
    try {
      setResult(await api<LicenceResult>("/compliance/" + encodeURIComponent(ref)))
    } catch {
      setNotice("Licence review unavailable.")
    } finally {
      setBusy(false)
    }
  }
  async function decideLicence(decision: LicenceDecision) {
    if (!result || result.approval || result.rejection || deciding) return
    if (decision === "approve" && result.disposition !== "checks_passed") return
    setDeciding(decision)
    setNotice("")
    try {
      const recorded = await api<LicenceApproval | LicenceRejection>(
        `/compliance/${encodeURIComponent(result.review_id)}/${decision}`, { evidence_version: result.evidence_version })
      setResult("approved_by" in recorded ? { ...result, approval: recorded } : { ...result, rejection: recorded })
    } catch {
      setNotice("Decision could not be saved. Reopen the review and check the latest findings.")
    } finally {
      setDeciding(null)
    }
  }
  return <>
    <PageChat reviewId={result?.review_id} title={result ? `Licence review · ${result.review_id}` : "Licence reviews"}
      summary={result ? `${result.approval ? "Approved" : result.rejection ? "Rejected" : readable(result.disposition)} · ${result.issues.length} issues`
        : items ? `${items.length} assigned reviews.` : "Review assigned licence documents here."}
      next={result?.approval || result?.rejection ? "The decision is recorded. Open another review to continue."
        : result ? "Compare the document checks and expiry dates. Resolve any issues before approval." : "Open a review ID to see its document checks."} />
    <div className="page-heading">
      <h1>Licence reviews</h1>
      <button className="outline secondary refresh-action" disabled={loading || busy || deciding !== null} onClick={refreshReviews}>
        <RefreshIcon />Refresh reviews
      </button>
    </div>
    <div className="workbench-split">
      {items?.length ? <section className="panel case-list"><div className="table-scroll">
        <table aria-label="Assigned licence reviews">
          <thead><tr><th>Review ID</th><th>Documents</th></tr></thead>
          <tbody>{items.map(item => <tr key={item.review_id}
            className={result?.review_id === item.review_id ? "selected" : undefined}>
            <td><button disabled={busy || deciding !== null} onClick={() => open(item.review_id)}>{item.review_id}</button></td>
            <td>{item.document_count}</td>
          </tr>)}</tbody>
        </table>
      </div></section> : items && <p>{region && region !== "Unknown"
        ? `No licence reviews in ${region}. Choose Unassigned / local to see assigned reviews.`
        : "No licence reviews assigned."}</p>}
      {busy ? <p className="workbench-detail" role="status">Checking licence evidence…</p> :
        result && <section className="panel workbench-detail" aria-label="Licence review details">
          <h2>{result.review_id} · {readable(result.disposition)}</h2>
          <dl className="facts">
            <dt>Current expiry</dt><dd>{result.current_expiry ?? "Unavailable"}</dd>
            <dt>Prior expiry</dt><dd>{result.prior_expiry ?? "Unavailable"}</dd>
            <dt>Current OCR</dt><dd>{readable(result.document_status.current)}</dd>
            <dt>Prior OCR</dt><dd>{readable(result.document_status.prior)}</dd>
          </dl>
          {result.issues.length > 0 && <ul>{result.issues.map(issue => <li key={issue}>{readable(issue)}</li>)}</ul>}
          <p>{result.next_step}</p>
          {canReveal && result.evidence.length > 0 && <div className="licence-reveal">
            <p>Available licence images are visible for 15 seconds after reveal.</p>
            <Reveal key={result.review_id} reference={result.review_id} field="licence" />
          </div>}
          <div className="licence-reveal">
            {result.approval ? <p role="status">Approved by {result.approval.approved_by}.</p> :
              result.rejection ? <p role="status">Rejected by {result.rejection.rejected_by}.</p> :
                <div className="licence-decisions" role="group" aria-label="Licence decision">
                  <button className="licence-approve" type="button"
                    disabled={deciding !== null || result.disposition !== "checks_passed"} onClick={() => decideLicence("approve")}>
                    {deciding === "approve" ? "Approving…" : "Approve"}
                  </button>
                  <button className="licence-reject" type="button" disabled={deciding !== null} onClick={() => decideLicence("reject")}>
                    {deciding === "reject" ? "Rejecting…" : "Reject"}
                  </button>
                </div>}
          </div>
        </section>}
    </div>
    {loading && <p role="status">Loading licence reviews…</p>}
    {notice && <p role="alert">{notice}</p>}
  </>
}
