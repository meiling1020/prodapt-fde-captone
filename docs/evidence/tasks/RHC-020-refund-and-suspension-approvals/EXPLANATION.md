# Who can move a ₹100 refund forward?

OP-01 reviews the [TKT-101 calculation](../RHC-014-route-and-fare-reconstruction/EXPLANATION.md) against evidence version `v1`. The draft recommendation has no effect. Proposing the refund records the evidence, impact and policy for independent review.

```mermaid
stateDiagram-v2
    Draft --> Proposed: OP-01 proposes ₹100
    Proposed --> Withdrawn: Requester withdraws
    Proposed --> Rejected: Reviewer gives a reason
    Proposed --> Approved: Independent reviewer approves
    Approved --> Verified: Execute and verify simulated credit
    Verified --> Reversed: Authorised reversal
```

ADM-01 can review the proposal with refund authority. A temporary suspension requires trust and safety lead authority. The requester cannot approve or execute their own proposal. Approval alone leaves the balance unchanged.

Use the approved proposal version for execution. The server rechecks grants and version. After an interrupted response or restart, inspect the stored action and retry the same authorised request. A replay reuses the recorded effect. The next fare analysis counts the verified ₹100 credit alongside the earlier ₹40 correction.

Reversal is a separate audited operation. Repeating it preserves the reversed outcome. The [action API](../../../reference/APPROVALS.md) simulates credits, driver eligibility changes and notices.
