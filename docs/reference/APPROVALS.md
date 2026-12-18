# Refund and suspension approvals

[Developer index](../DEVELOPER_GUIDE.md)

Run commands from the capstone directory unless specified.

## Review licences and approvals

For the licence workflow, see [Driver records and licence review](DRIVER_AND_LICENCES.md#try-driver-licence-review).

As **OP-01**, analyse TKT-101 and choose **Propose refund**. In **Approvals**, OP-01 can **Withdraw** the pending request. To continue instead, switch to **ADM-01**, choose **Approve** or **Reject**, review the evidence, impact and policy, then confirm. Rejection requires a reason. Approval permits a separate simulated execution. To try suspension approval, hand off TKT-302 to another Safety reviewer. Have that reviewer propose and sign in as ADM-01 for the independent decision.

## Try sensitive action approval

![An authorised Admin other than the requester must approve the proposal before a separate simulated execution. Rejection, withdrawal and reversal are audited.](../images/sensitive-action-approval.svg)

The [standard seed](API_AND_REGIONS.md#try-the-protected-case) includes the fare ticket and synthetic Safety review E-302. The approval API runs offline without OCR or a model.

1. Sign in to RideDesk as **OP-01** to propose the TKT-101 refund.
2. On the RideDesk origin, run this in the browser console to fetch and submit a draft. Inspect the draft in the network response before submitting if you want to review its fields separately.

   ```js
   {
     const draft = await fetch("/api/actions/draft/TKT-101?action_type=refund")
     if (!draft.ok) throw new Error("Draft unavailable")
     const response = await fetch("/api/actions", {
       method: "POST",
       headers: { "Content-Type": "application/json", "X-Copilot-Request": "1" },
       body: JSON.stringify(await draft.json())
     })
     console.log(await response.json())
   }
   ```

3. Sign out and sign in as **ADM-01**. Open `/api/actions` on the same RideDesk origin to review the action and copy its `action_id` and `version`. In the browser console post the review, replacing both placeholders with those values:

   ```js
   {
     const response = await fetch("/api/actions/ACTION_ID/decision", {
       method: "POST",
       headers: { "Content-Type": "application/json", "X-Copilot-Request": "1" },
       body: JSON.stringify({
         version: "PROPOSAL_VERSION", decision: "approve", reason: "evidence_and_policy_verified"
       })
     })
     console.log(await response.json())
   }
   ```

   Expect `status: "approved"` and `approved_by: "ADM-01"`. To reject a pending request, use `decision: "reject"` with `reason: "evidence_insufficient"` or `"policy_not_applicable"`.

For the suspension, sign in as **ADM-01**, the initial Safety assignee for TKT-302, and fetch the draft with action type `deactivate_driver`. The decision requires a different Admin with the `trust_and_safety_lead` grant. A refund decision requires a different Admin with the `refund_approval` grant. The [isolated approval tests](../../tests/reviews/test_actions.py) exercise both accounts and verify that ADM-01 cannot approve their own proposal.

The API extends the assignment record with an array of evidence references, an evidence version and a proposal version. It derives the requester and approver from separate authenticated sessions and requires the relevant approval grant. The refund draft rechecks the reconciled settlement, route and effective policy. The synthetic `DEMO-SUSPENSION-v1 §3` requires a documented Safety investigation and limits the proposed effect to blocking new trips while preserving history. E-302 supplies that evidence independently of the licence example. The queue exposes controlled summaries and reason codes. The decision endpoint records `approved` or `rejected`. The simulator requires a separate request. The **Approvals** screen uses these same routes and shows controls according to the signed-in reviewer’s grant.

### Inspect proposal details

Select a ticket reference in **Approvals**. For refunds, compare trip times, approximate zones, planned and actual distances and durations, GPS quality, fare components and policy text. Only the assigned Support requester can load the original rider statement here. The panel footer offers **Withdraw** to the eligible requester or **Approve** and **Reject** to an independent authorised Admin while the proposal is pending. The panel shows the requester, submission time, policy clause and version, decision and action history in the selected region’s time zone. Expand **Proposal and evidence identifiers** to compare versions. For the sample refund, the ₹640 settlement exceeds the ₹500 verified fare by ₹140. A previous ₹40 correction leaves ₹100 to refund. The ₹380 booking estimate is shown for context.

`GET /actions/{action_id}/details` uses the queue's current access checks. It returns successful workflow events and revalidates the original proposal before showing fare figures, route distances and GPS coverage or a suspension review timestamp. The endpoint excludes rider narratives, raw GPS points and denial records. When the original evidence cannot be confirmed, the panel keeps the proposal summary and withholds the new calculation. Approval, rejection and execution require matching evidence.

### Withdraw a pending proposal

In **Approvals**, the requester can select **Withdraw**, check the proposal and select **Confirm withdrawal**. The API accepts `POST /actions/{action_id}/withdraw` with `{"version":"PROPOSAL_VERSION"}` and the same origin header as a decision. It rechecks the requester, grant, ticket assignment, access label and version. An Admin cannot approve or reject their own proposal, even with the matching approval grant.

Withdrawal leaves the ticket under review and records a `withdrawn` audit event without a reviewer decision or simulated effect. A retry returns the existing result. Identical submissions remain withdrawn. Changed evidence can produce a new version. If another reviewer already acted, refresh the queue to see their decision.

### Execute or reverse an approved action

Use the authorised reviewer session, the same origin header and the approved proposal version. Send the following through the local API. Both operations are simulations.

| Request | Expected result |
| --- | --- |
| `POST /actions/{action_id}/execute` with `{"version":"PROPOSAL_VERSION"}` | Returns `verified` after applying and checking the effect. Replaying the request reuses the effect. |
| `POST /actions/{action_id}/reverse` with the same version | Returns `reversed`. Replaying the request preserves that outcome. |

A refund records the verified settlement and approved amount locally. The Workbench fare analysis accounts for the credit on its next run. A suspension records the driver as ineligible for new trips in the simulator. The audit records execution, verification, simulated notices and reversal. This workflow requires a reviewer with the relevant grant and denies requester execution.
