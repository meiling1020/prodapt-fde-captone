import { regionalTime } from "./regionalTime"
import { RefreshIcon } from "./RefreshIcon"
import { PageChat } from "./workbench/PageChat"
import { useEffect, useRef, useState } from "react"
import { api, type Account } from "./api"
import { TicketTimestamp } from "./TicketTable"
import { reportCategories } from "./Report"
import { RiderReportFields, type RiderReportMetadata } from "./RiderReportFields"

const readable = (value: string) => value.replaceAll("_", " ")

type ActionType = "refund" | "deactivate_driver"
type ProposalStep = "approve" | "reject" | "withdraw"
type Action = {
  action_id: string; ticket_id: string; action_type: ActionType; status: string; version: string
  requested_by: string; decision_by: string | null; decision_reason: string | null; target: string; amount: string | null
  policy_version: string; evidence_version: string; created_at: string
  currency: string | null; reason: string; impact: string; policy: string; evidence: string[]
}

const actionLabels = { refund: "Refund", deactivate_driver: "Temporary suspension" }

type ReviewDetails = {
  version: string; status: string
  history: { event: string; actor_id: string; occurred_at: string }[]
  evidence: null | { reviewed_at: string; reviewed_by: string; policy_clauses: string[] } | {
    reported_at: string; submitted_type: string; pickup_zone: string | null; dropoff_zone: string | null
    pickup_time: string; dropoff_time: string; policy_clauses: string[]
    excess_km: number; excess_pct: number; samples: number; max_gap_seconds: number
    planned_seconds: number; actual_seconds: number
    components: { fixed_cents: number; rate_cents: number; unit_metres: number; billed_units: number; eligible_units: number }
    fare: { estimate: string; settled: string; verified: string; prior_correction: string; refundable_balance: string }
    explanation: string; expected_km: string; actual_km: string; coverage_pct: number
  }
}

async function approvalGuidance(action: Action, reviewer: boolean) {
  const details = await api<ReviewDetails>(`/actions/${encodeURIComponent(action.action_id)}/details`)
  if (details.version !== action.version || details.status !== action.status) {
    return "The proposal changed. Refresh approvals and reopen it before deciding."
  }
  const label = actionLabels[action.action_type]
  const subject = action.amount ? `${label} of ${action.amount} ${action.currency}` : label
  if (details.status === "verified") {
    return `No further approval is needed. ${subject} was already approved and the simulation was verified. See Action history for the recorded steps.`
  }
  if (details.status !== "proposed") {
    return `${subject} was ${readable(details.status)}. There is no pending approval. Check Action history for the latest decision.`
  }
  if (!reviewer) return "A different authorised reviewer must decide this proposal. You cannot approve it yourself."
  const evidence = details.evidence
  if (!evidence?.policy_clauses?.length) {
    return "Hold off on approval. The current evidence or policy could not be verified. Refresh approvals and request a review if it remains unavailable."
  }
  const reason = "fare" in evidence ? evidence.explanation : action.impact
  return `${subject} is pending. ${reason} Review ${action.policy} and the evidence in Approval details. Approve only if the evidence supports the proposed impact and the policy applies. Otherwise hold off and request clarification.`
}

// Approval access alone never grants access to the original report.
function AssignedReport({ action }: { action: Action }) {
  const [report, setReport] = useState<RiderReportMetadata & { description?: string }>()
  const [failed, setFailed] = useState(false)
  const safety = action.action_type === "deactivate_driver"
  useEffect(() => {
    let active = true
    api<RiderReportMetadata>(`/${safety ? "safety" : "tickets"}/${encodeURIComponent(action.ticket_id)}/report`)
      .then(data => { if (active) setReport(data) })
      .catch(() => { if (active) setFailed(true) })
    return () => { active = false }
  }, [action.ticket_id, safety])
  if (!report) return <p>{failed ? "Report unavailable." : "Loading report…"}</p>
  return safety ? <RiderReportFields report={report} safety /> : <p className="report-description">{report.description}</p>
}

function ProposalDetails({ action, details, requester }: {
  action: Action; details?: ReviewDetails | null; requester: boolean
}) {
  const refund = action.action_type === "refund"
  const evidence = details?.evidence
  const trip = evidence && "fare" in evidence ? evidence : null
  const money = (value: string | number) => new Intl.NumberFormat("en-IN", {
    style: "currency", currency: action.currency ?? undefined,
  }).format(Number(value))

  return <>
    <div className="proposal-summary">
      <section>
        <h3>Request</h3>
        <dl className="facts">
          <dt>Status</dt><dd className="category">{readable(action.status)}</dd>
          <dt>Requester</dt><dd>{action.requested_by}</dd>
          <dt>Submitted ({regionalTime().label})</dt><dd><TicketTimestamp value={action.created_at} /></dd>
          <dt>{refund ? "Payment" : "Driver"}</dt><dd>{action.target}</dd>
          <dt>{refund ? "Trip" : "Safety review"}</dt><dd>{action.evidence[0]}</dd>
          <dt>Reason</dt><dd>{readable(action.reason)}</dd>
          <dt>Policy clause</dt><dd>{action.policy}</dd>
          <dt>Policy version</dt><dd>{action.policy_version}</dd>
          {action.decision_by && <><dt>{action.status === "rejected" ? "Rejected by" : "Approved by"}</dt>
            <dd>{action.decision_by}</dd></>}
          {action.status === "rejected" && action.decision_reason &&
            <><dt>Rejection reason</dt><dd>{readable(action.decision_reason)}</dd></>}
        </dl>
      </section>
      <section>
        <h3>{refund ? "Refund calculation" : "Suspension scope"}</h3>
        {evidence && "fare" in evidence && <dl className="facts">
          <dt>Booking estimate</dt><dd>{money(evidence.fare.estimate)}</dd>
          <dt>Amount settled</dt><dd>{money(evidence.fare.settled)}</dd>
          <dt>Verified fare</dt><dd>{money(evidence.fare.verified)}</dd>
          <dt>Prior corrections</dt><dd>{money(evidence.fare.prior_correction)}</dd>
          <dt>Refundable balance</dt><dd>{money(evidence.fare.refundable_balance)}</dd>
          <dt>Fixed fare</dt><dd>{money(evidence.components.fixed_cents / 100)}</dd>
          <dt>Rate per {evidence.components.unit_metres} m</dt><dd>{money(evidence.components.rate_cents / 100)}</dd>
          <dt>Billed / eligible units</dt><dd>{evidence.components.billed_units} / {evidence.components.eligible_units}</dd>
        </dl>}
        {evidence && "reviewed_at" in evidence && <>
          <p>Safety review recorded at <TicketTimestamp value={evidence.reviewed_at} /> {regionalTime().label} by {evidence.reviewed_by}.</p>
          <p>Review {action.evidence[0]} links driver {action.target} to a pending investigation.
            Check whether the documented review supports temporarily blocking new trips.</p>
          {!requester && <p>The rider statement and safety answers remain restricted to the assigned Safety reviewer.</p>}
        </>}
        {details === undefined ? <p role="status">Checking evidence…</p> :
          !details ? <p role="alert">Details unavailable. Refresh approvals to check the latest status.</p> :
          !evidence && <p>Current evidence no longer matches the original proposal or is unavailable.</p>}
        <div className="next">
          {refund && action.amount ? <><strong>Proposed refund · {money(action.amount)} {action.currency}</strong>
            <p>{evidence && "fare" in evidence ? evidence.explanation : action.impact}</p></>
            : <strong>{action.impact}</strong>}
          <p>{refund ? "Refund approval" : "Trust and Safety Lead authority"} required from a different Admin.
            Execution is a separate simulation.</p>
        </div>
      </section>
    </div>
    {trip && <div className="proposal-summary">
      <section className="ticket-detail-section" aria-label="Rider report">
        <h3>Rider report</h3>
        {requester ? <AssignedReport key={action.action_id} action={action} /> :
          <p>Fare dispute on {action.evidence[0]}. The recorded trip exceeded the planned distance by {trip.excess_km} km.
            The original statement is restricted to the assigned handler.</p>}
        <dl className="facts">
          <dt>Reported at ({regionalTime().label})</dt><dd><TicketTimestamp value={trip.reported_at} /></dd>
          <dt>Submitted category</dt><dd>{reportCategories[trip.submitted_type] ?? "Unavailable"}</dd>
          <dt>Trip reference</dt><dd>{action.evidence[0]}</dd>
        </dl>
        <h3>Trip details</h3>
        <div className="zone-map">
          <div>Pickup zone<strong>{trip.pickup_zone ?? "Unavailable"}</strong></div>
          <span aria-hidden="true">→</span>
          <div>Drop-off zone<strong>{trip.dropoff_zone ?? "Unavailable"}</strong></div>
        </div>
        <dl className="facts">
          <dt>Pickup ({regionalTime().label})</dt><dd><TicketTimestamp value={trip.pickup_time} /></dd>
          <dt>Drop-off ({regionalTime().label})</dt><dd><TicketTimestamp value={trip.dropoff_time} /></dd>
        </dl>
      </section>
      <section className="ticket-detail-section" aria-label="Supporting evidence">
        <h3>Supporting evidence</h3>
        <dl className="facts">
          <dt>Expected distance</dt><dd>{trip.expected_km} km</dd>
          <dt>Measured distance</dt><dd>{trip.actual_km} km</dd>
          <dt>Route excess</dt><dd>{trip.excess_km} km ({trip.excess_pct}%)</dd>
          <dt>Planned duration</dt><dd>{trip.planned_seconds} s</dd>
          <dt>Recorded duration</dt><dd>{trip.actual_seconds} s</dd>
          <dt>GPS coverage</dt><dd>{trip.coverage_pct}%</dd>
          <dt>GPS samples</dt><dd>{trip.samples}</dd>
          <dt>Longest GPS gap</dt><dd>{trip.max_gap_seconds} s</dd>
        </dl>
        <p>Compare the measured detour with the policy and check for previous credits before deciding.</p>
      </section>
    </div>}
    {requester && !refund && <section className="ticket-detail-section">
      <h3>Safety report</h3>
      <AssignedReport key={action.action_id} action={action} />
    </section>}
    {evidence && <section className="ticket-detail-section">
      <h3>{refund ? "Applicable policy" : "Suspension requirements"} · {action.policy}</h3>
      {evidence.policy_clauses.map((line, index) => <p key={index}>{line}</p>)}
    </section>}
    {details && details.history.length > 0 && <section>
      <h3>Action history ({regionalTime().label})</h3>
      <ol className="proposal-history">{details.history.map((entry, i) =>
        <li key={i}><strong className="category">{readable(entry.event)}</strong>
          <span>{entry.actor_id}</span><TicketTimestamp value={entry.occurred_at} /></li>)}</ol>
    </section>}
    <details className="proposal-refs">
      <summary>Proposal and evidence identifiers</summary>
      <dl className="facts">
        <dt>Evidence references</dt><dd>{action.evidence.join(", ")}</dd>
        <dt>Action ID</dt><dd>{action.action_id}</dd>
        <dt>Proposal version</dt><dd>{action.version}</dd>
        <dt>Evidence version</dt><dd>{action.evidence_version}</dd>
      </dl>
    </details>
  </>
}

export function ProposalButton({ ticketId, actionType }: { ticketId: string; actionType: ActionType }) {
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState("")
  async function submit() {
    setBusy(true)
    setNotice("")
    try {
      // Submit only the draft prepared by the server from current evidence.
      const draft = await api<object>(`/actions/draft/${encodeURIComponent(ticketId)}?action_type=${actionType}`)
      const result = await api<Action>("/actions", draft)
      if (result.status === "withdrawn") {
        setNotice("This proposal was withdrawn. New evidence is required to submit a different version.")
        return
      }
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
  const [actions, setActions] = useState<Action[]>([])
  const [confirmationStep, setConfirmationStep] = useState<ProposalStep>()
  const [selectedActionId, setSelectedActionId] = useState("")
  const [rejectionReason, setRejectionReason] = useState("")
  const [notice, setNotice] = useState("")
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [isLoading, setIsLoading] = useState(true)

  async function loadActions() {
    setIsLoading(true)
    setActions([])
    setConfirmationStep(undefined)
    setSelectedActionId("")
    setNotice("")
    try {
      setActions((await api<{ items: Action[] }>("/actions")).items)
    } catch {
      setNotice("Approval queue unavailable.")
    } finally {
      setIsLoading(false)
    }
  }
  useEffect(() => { void loadActions() }, [])
  const action = actions.find(item => item.action_id === selectedActionId)
  const [review, setReview] = useState<{ action: Action; data: ReviewDetails | null }>()
  const details = review && review.action === action ? review.data : undefined
  useEffect(() => {
    if (!action) return
    let active = true
    api<ReviewDetails>(`/actions/${encodeURIComponent(action.action_id)}/details`)
      .then(data => {
        const current = data.version === action.version && data.status === action.status
        const compatible = !data.evidence || Array.isArray(data.evidence.policy_clauses)
        if (active) setReview({ action, data: current && compatible ? data : null })
      })
      .catch(() => { if (active) setReview({ action, data: null }) })
    return () => { active = false }
  }, [action])
  const heading = useRef<HTMLHeadingElement>(null)
  function canReview(item: Action) {
    const grant = item.action_type === "refund" ? "refund_approval" : "trust_and_safety_lead"
    return account.role === "Admin" && account.permissions.includes(grant)
      && item.requested_by !== account.account_id
  }
  const isReviewer = action && canReview(action)
  const isRequester = action?.requested_by === account.account_id
  const isProposed = action?.status === "proposed"
  const hasEvidence = Boolean(details?.evidence)
  function renderProposalButtons(item: Action, inDetails = false) {
    function selectStep(step: ProposalStep) {
      if (!inDetails) return openReview(item, step)
      setNotice("")
      setRejectionReason("")
      setConfirmationStep(step)
    }
    if (item.status !== "proposed") return null
    if (item.requested_by === account.account_id) {
      return <button className="withdraw-button" disabled={isSubmitting} onClick={() => selectStep("withdraw")}>Withdraw</button>
    }
    return canReview(item) && <div className="proposal-actions">
      <button className="approval-button" disabled={isSubmitting} onClick={() => selectStep("approve")}>Approve</button>
      <button className="reject-button" disabled={isSubmitting} onClick={() => selectStep("reject")}>Reject</button>
    </div>
  }
  const pending = actions.some(item => item.status === "proposed")

  function openReview(item: Action, step?: ProposalStep) {
    setConfirmationStep(step)
    setSelectedActionId(item.action_id)
    setRejectionReason("")
    setNotice("")
    requestAnimationFrame(() => {
      heading.current?.focus()
      heading.current?.scrollIntoView({ block: "start" })
    })
  }

  async function submitAction(step: ProposalStep | "execute" | "reverse") {
    if (!action || isSubmitting) return
    const actionUrl = `/actions/${encodeURIComponent(action.action_id)}`
    let endpoint = `${actionUrl}/${step}`
    let body: { version: string; decision?: "approve" | "reject"; reason?: string } = { version: action.version }
    if (step === "approve" || step === "reject") {
      endpoint = `${actionUrl}/decision`
      body = {
        version: action.version,
        decision: step,
        reason: step === "approve" ? "evidence_and_policy_verified" : rejectionReason,
      }
    }
    setIsSubmitting(true)
    setNotice("")
    try {
      const result = await api<Action>(endpoint, body)
      setActions(list => list.map(item => item.action_id === result.action_id ? result : item))
      setNotice(`Action ${readable(result.status)}.`)
    } catch {
      // Refresh before retrying, since another reviewer may have updated this action.
      setNotice("Action unavailable. Refresh approvals before retrying.")
    } finally {
      setConfirmationStep(undefined)
      setIsSubmitting(false)
    }
  }

  return <>
    <PageChat ticketId={action?.ticket_id} contextId={action?.action_id}
      approvalGuidance={action ? () => approvalGuidance(action, canReview(action)) : undefined}
      title={action ? `Approvals · ${action.ticket_id}` : "Approvals"}
      summary={action ? `${actionLabels[action.action_type]} · ${readable(action.status)}`
        : isLoading ? "Loading proposals…" : `${actions.length} proposals in this queue.`}
      next={action ? "Check the impact, policy and evidence in Approval details. Only a different authorised reviewer can approve."
        : "Open a reference to review its evidence, history and available decisions."} />
    <div className="page-heading"><h1>Approvals</h1>
      <button className="outline secondary refresh-action" disabled={isSubmitting || isLoading} onClick={loadActions}><RefreshIcon />Refresh approvals</button>
    </div>
    {isLoading && <p role="status">Loading approvals…</p>}
    {!isLoading && !actions.length && !notice && <p>No proposals available.</p>}
    {actions.length > 0 && <section className="panel case-list">
      <div className="table-scroll"><table aria-label="Approval queue">
        <thead><tr><th>Reference</th><th>Proposed action</th><th>Requester</th><th>Status</th>{pending && <th>Actions</th>}</tr></thead>
        <tbody>{actions.map(item => <tr key={item.action_id} className={item.action_id === selectedActionId ? "selected" : ""}>
          <td><button disabled={isSubmitting} aria-pressed={item.action_id === selectedActionId}
            onClick={() => openReview(item)}>{item.ticket_id}</button></td>
          <td>{actionLabels[item.action_type]}{item.amount && ` · ${item.amount} ${item.currency}`}</td>
          <td>{item.requested_by}</td><td className="category">{readable(item.status)}</td>
          {pending && <td>{renderProposalButtons(item)}</td>}
        </tr>)}</tbody>
      </table></div>
    </section>}
    {action && <section className="panel review-panel proposal-details" aria-label="Approval details">
      <h2 ref={heading} tabIndex={-1}>{actionLabels[action.action_type]} · {action.ticket_id}</h2>
      <ProposalDetails action={action} details={details} requester={isRequester} />
      {isProposed && !confirmationStep &&
        <div className="review-controls">{renderProposalButtons(action, true)}</div>}
      {isProposed && confirmationStep && <div className="review-controls">
        {isReviewer && confirmationStep === "approve" &&
          <button className="approval-button" disabled={isSubmitting || !hasEvidence} onClick={() => submitAction("approve")}>Confirm approval</button>}
        {isReviewer && confirmationStep === "reject" && <>
          <label>Rejection reason
            <select value={rejectionReason} onChange={event => setRejectionReason(event.currentTarget.value)}>
              <option value="">Choose a reason</option>
              <option value="evidence_insufficient">Evidence insufficient</option>
              <option value="policy_not_applicable">Policy does not apply</option>
            </select>
          </label>
          <button className="reject-button" disabled={isSubmitting || !rejectionReason || !hasEvidence}
            onClick={() => submitAction("reject")}>Confirm rejection</button>
        </>}
        {confirmationStep === "withdraw" && isRequester && <>
          <p>This closes your proposal. You cannot submit the same version again.</p>
          <button className="reject-button" disabled={isSubmitting} onClick={() => submitAction("withdraw")}>Confirm withdrawal</button>
        </>}
        <button className="outline secondary" disabled={isSubmitting} onClick={() => setConfirmationStep(undefined)}>Cancel</button>
      </div>}
      {isReviewer && action.status === "approved" &&
        <button className="outline" disabled={isSubmitting || !hasEvidence} onClick={() => submitAction("execute")}>Execute simulation</button>}
      {isReviewer && action.status === "verified" &&
        <button className="outline" disabled={isSubmitting} onClick={() => submitAction("reverse")}>Reverse simulation</button>}
    </section>}
    {notice && <p role="status">{notice}</p>}
  </>
}
