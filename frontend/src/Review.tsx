import { useEffect, useState, type FormEvent } from "react"
import { api, type Account } from "./api"

const pathId = encodeURIComponent
const readable = (value: string) => value.replaceAll("_", " ")

type RevealedEvidence = { value: string | null; image_png_base64?: string }

export function Reveal({ reference, field }: { reference: string; field: "phone" | "licence" }) {
  const [evidence, setEvidence] = useState<RevealedEvidence>()
  const [reason, setReason] = useState("")
  const [notice, setNotice] = useState("")
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    if (!evidence) return
    // A reveal is transient and is hidden when the reviewer leaves the tab.
    const hide = () => setEvidence(undefined)
    const timer = window.setTimeout(hide, 15000)
    document.addEventListener("visibilitychange", hide)
    return () => {
      window.clearTimeout(timer)
      document.removeEventListener("visibilitychange", hide)
    }
  }, [evidence])

  async function show(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setEvidence(undefined)
    setNotice("")
    setBusy(true)
    try {
      const result = await api<RevealedEvidence>("/review/" + pathId(reference) + "/reveal",
        { field, purpose: reason, ...(field === "licence" && { include_image: true }) })
      if (!document.hidden) setEvidence(result)
    } catch {
      setNotice(field === "licence" ? "Licence reveal unavailable." : "Identifier unavailable.")
    } finally {
      setBusy(false)
    }
  }

  const label = field === "phone" ? "synthetic phone" : "licence number"
  return <form className="review-controls" onSubmit={show}>
    <label>Reason for reveal
      <select required value={reason} onChange={event => setReason(event.currentTarget.value)}>
        <option value="">Choose a reason</option>
        <option value={field === "phone" ? "verify_contact" : "verify_licence"}>
          {field === "phone" ? "Verify contact" : "Verify licence"}
        </option>
      </select>
    </label>
    <button className="outline" disabled={busy || !reason || !!evidence}>
      {field === "licence" ? "Reveal current licence" : `Reveal ${label}`}
    </button>
    {evidence && <div className={field === "licence" ? "revealed-licence" : undefined}>
      <output aria-label={label}>{evidence.value ?? "Licence number unreadable by OCR"}</output>{" "}
      <button className="outline" type="button" onClick={() => setEvidence(undefined)}>
        {field === "licence" ? "Hide licence" : "Hide identifier"}
      </button>
      {evidence.image_png_base64 && <figure className="masked-preview">
        <figcaption>Current synthetic licence</figcaption>
        <img src={`data:image/png;base64,${evidence.image_png_base64}`}
          alt="Revealed current synthetic licence" width={800} height={320} />
      </figure>}
    </div>}
    {notice && <p role="alert">{notice}</p>}
  </form>
}

type ActionType = "refund" | "deactivate_driver"
type Action = {
  action_id: string; ticket_id: string; action_type: ActionType; status: string; version: string
  requested_by: string; approved_by: string | null; target: string; amount: string | null
  currency: string | null; reason: string; impact: string; policy: string; evidence: string[]
}

const actionLabels = { refund: "Refund", deactivate_driver: "Temporary suspension" }

export function ProposalButton({ ticketId, actionType }: { ticketId: string; actionType: ActionType }) {
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState("")
  async function submit() {
    setBusy(true)
    setNotice("")
    try {
      // Submit only the draft prepared by the server from current evidence.
      const draft = await api<object>(`/actions/draft/${pathId(ticketId)}?action_type=${actionType}`)
      const result = await api<Action>("/actions", draft)
      setNotice(`Proposal recorded · ${readable(result.status)}. Open Approvals to review it.`)
    } catch {
      setNotice("Proposal unavailable. Check the assignment and current evidence.")
    } finally {
      setBusy(false)
    }
  }
  return <div className="review-controls">
    <button className="outline" disabled={busy} onClick={submit}>
      {actionType === "refund" ? "Propose refund" : "Propose temporary suspension"}
    </button>
    {notice && <p role="status">{notice}</p>}
  </div>
}

export function Approvals({ account }: { account: Account }) {
  const [items, setItems] = useState<Action[]>([])
  const [selected, setSelected] = useState("")
  const [reason, setReason] = useState("")
  const [notice, setNotice] = useState("")
  const [busy, setBusy] = useState(false)
  const [loading, setLoading] = useState(true)

  async function refresh() {
    setLoading(true)
    setItems([])
    setNotice("")
    try {
      setItems((await api<{ items: Action[] }>("/actions")).items)
    } catch {
      setNotice("Approval queue unavailable.")
    } finally {
      setLoading(false)
    }
  }
  useEffect(() => { void refresh() }, [])
  const action = items.find(item => item.action_id === selected)
  const grant = action?.action_type === "refund" ? "refund_approval" : "trust_and_safety_lead"
  const reviewer = action && account.role === "Admin" && account.permissions.includes(grant)
    && action.requested_by !== account.account_id

  async function change(step: "approve" | "reject" | "execute" | "reverse") {
    if (!action) return
    const decision = step === "approve" || step === "reject"
    const body = decision ? { version: action.version, decision: step,
      reason: step === "approve" ? "evidence_and_policy_verified" : reason } : { version: action.version }
    setBusy(true)
    setNotice("")
    try {
      const result = await api<Action>(`/actions/${pathId(action.action_id)}/${decision ? "decision" : step}`, body)
      setItems(list => list.map(item => item.action_id === result.action_id ? result : item))
      setNotice(`Action ${readable(result.status)}.`)
    } catch {
      // Refresh before retrying, since another reviewer may have updated this action.
      setNotice("Action unavailable. Refresh approvals before retrying.")
    } finally {
      setBusy(false)
    }
  }

  return <>
    <div className="page-heading"><h1>Approvals</h1>
      <button className="outline" disabled={busy || loading} onClick={refresh}>Refresh approvals</button>
    </div>
    {loading && <p role="status">Loading approvals…</p>}
    {!loading && !items.length && !notice && <p>No proposals available.</p>}
    {items.length > 0 && <section className="panel case-list">
      <div className="table-scroll"><table aria-label="Approval queue">
        <thead><tr><th>Reference</th><th>Proposed action</th><th>Status</th></tr></thead>
        <tbody>{items.map(item => <tr key={item.action_id} className={item.action_id === selected ? "selected" : ""}>
          <td><button disabled={busy} aria-pressed={item.action_id === selected}
            onClick={() => { setSelected(item.action_id); setReason(""); setNotice("") }}>{item.ticket_id}</button></td>
          <td>{actionLabels[item.action_type]}</td><td className="category">{readable(item.status)}</td>
        </tr>)}</tbody>
      </table></div>
    </section>}
    {action && <section className="panel review-panel">
      <h2>{actionLabels[action.action_type]} · {action.ticket_id}</h2>
      <dl className="facts">
        <dt>Target</dt><dd>{action.target}</dd>
        <dt>Requester</dt><dd>{action.requested_by}</dd>
        <dt>Reason</dt><dd>{readable(action.reason)}</dd>
        <dt>Impact</dt><dd>{action.impact}</dd>
        <dt>Evidence</dt><dd>{action.evidence.join(", ")}</dd>
        <dt>Policy</dt><dd>{action.policy}</dd>
        <dt>Status</dt><dd className="category">{readable(action.status)}</dd>
        {action.approved_by && <><dt>Approved by</dt><dd>{action.approved_by}</dd></>}
      </dl>
      {reviewer && action.status === "proposed" && <div className="review-controls">
        <button className="outline" disabled={busy} onClick={() => change("approve")}>Approve</button>
        <label>Rejection reason
          <select value={reason} onChange={event => setReason(event.currentTarget.value)}>
            <option value="">Choose a reason</option>
            <option value="evidence_insufficient">Evidence insufficient</option>
            <option value="policy_not_applicable">Policy does not apply</option>
          </select>
        </label>
        <button className="outline" disabled={busy || !reason} onClick={() => change("reject")}>Reject</button>
      </div>}
      {reviewer && action.status === "approved" &&
        <button className="outline" disabled={busy} onClick={() => change("execute")}>Execute simulation</button>}
      {reviewer && action.status === "verified" &&
        <button className="outline" disabled={busy} onClick={() => change("reverse")}>Reverse simulation</button>}
    </section>}
    {notice && <p role="status">{notice}</p>}
  </>
}

type LicenceList = { review_id: string; document_count: number }
type LicenceResult = {
  review_id: string; disposition: string; issues: string[]; current_expiry: string | null
  prior_expiry: string | null; next_step: string; document_status: { current: string; prior: string }
  evidence: { document_id: string; slot: string }[]
}

export function LicenceReviews({ canReveal }: { canReveal: boolean }) {
  const [items, setItems] = useState<LicenceList[]>()
  const [result, setResult] = useState<LicenceResult>()
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState("")
  useEffect(() => {
    let active = true
    api<{ items: LicenceList[] }>("/compliance")
      .then(data => { if (active) setItems(data.items) })
      .catch(() => { if (active) setNotice("Licence queue unavailable.") })
    return () => { active = false }
  }, [])
  async function open(ref: string) {
    setResult(undefined)
    setBusy(true)
    setNotice("")
    try {
      setResult(await api<LicenceResult>("/compliance/" + pathId(ref)))
    } catch {
      setNotice("Licence review unavailable.")
    } finally {
      setBusy(false)
    }
  }
  return <>
    <h1>Licence reviews</h1>
    {items?.length ? <section className="panel case-list"><div className="table-scroll">
      <table aria-label="Assigned licence reviews">
        <thead><tr><th>Review ID</th><th>Documents</th></tr></thead>
        <tbody>{items.map(item => <tr key={item.review_id}>
          <td><button disabled={busy} onClick={() => open(item.review_id)}>{item.review_id}</button></td>
          <td>{item.document_count}</td>
        </tr>)}</tbody>
      </table>
    </div></section> : items && <p>No licence reviews assigned.</p>}
    {!items && !notice && <p role="status">Loading licence reviews…</p>}
    {busy && <p role="status">Checking licence evidence…</p>}
    {notice && <p role="alert">{notice}</p>}
    {result && <section className="panel review-panel">
      <h2>{result.review_id} · {readable(result.disposition)}</h2>
      <dl className="facts">
        <dt>Current expiry</dt><dd>{result.current_expiry ?? "Unavailable"}</dd>
        <dt>Prior expiry</dt><dd>{result.prior_expiry ?? "Unavailable"}</dd>
        <dt>Current OCR</dt><dd>{readable(result.document_status.current)}</dd>
        <dt>Prior OCR</dt><dd>{readable(result.document_status.prior)}</dd>
      </dl>
      {result.issues.length > 0 && <ul>{result.issues.map(issue => <li key={issue}>{readable(issue)}</li>)}</ul>}
      <p>{result.next_step}</p>
      <div className="licence-previews">{result.evidence.map(document =>
        <figure className="masked-preview" key={document.document_id}>
          <figcaption className="category">{document.slot} document</figcaption>
          {/* Preview only the redacted image served by the protected endpoint. */}
          <img src={`/api/compliance/${pathId(result.review_id)}/documents/${pathId(document.document_id)}/preview`}
            alt={`Masked ${document.slot} licence`} width={800} height={320} />
        </figure>)}</div>
      {canReveal && <div className="licence-reveal">
        <p>Reveal shows the current licence image and OCR result for 15 seconds.</p>
        <Reveal key={result.review_id} reference={result.review_id} field="licence" />
      </div>}
    </section>}
  </>
}
