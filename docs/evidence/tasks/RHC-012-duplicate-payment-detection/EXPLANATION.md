# RHC-012 · From payment alerts to outstanding duplicate charges

The [incident score](../RHC-011-incident-correlation-and-cause-ranking/EXPLANATION.md) uses payment activity as one signal. When an investigator selects **Check affected riders**, the [reconciler](../../../../backend/app/services/operations/payments.py) starts from published payments joined to published trips. A rider can have an outstanding charge even if they never opened a ticket.

## Which amount is still outstanding?

1. Restrict trips to the incident city and pickup zones. Group events by trip, payment obligation and currency.
2. Use the earliest settlement per payment ID. Repeated notifications for the same ID count once. Pending payments cannot establish a duplicate.
3. Keep the first distinct settlement as the original. An additional settlement belongs to the incident when its first settlement time falls inside the window. The original can predate the window.
4. Send ambiguous groups for review, including conflicting amounts, unequal charges, unknown correction targets and excessive credits.
5. Apply corrections even if they arrive later. Offset credits against the original only once across extra charges. Report remaining positive balances by currency.

For example, a ₹500 original and a separate ₹500 settlement in the window leave ₹500 outstanding. A later ₹120 correction against the extra charge reduces that to ₹380. Replaying its settlement notification leaves the balance unchanged.

## How to read the board

**Potential riders** combines people linked to member tickets or reports with riders who have confirmed outstanding duplicates. **Affected riders** counts distinct riders with outstanding balances. **Needs review** counts ambiguous payment groups. These measures have different denominators. The [board](../RHC-023-support-workbench-and-incident-board/EXPLANATION.md) uses rider aliases and tokenised payment references. Running this check creates no refund or proposal.

[Reconciliation tests](../../../../tests/operations/test_payments.py) cover ledger cases. The [demo guide](../../../reference/INCIDENTS.md#investigate-an-incident) gives the Bengaluru fixture totals.

[Task evidence](README.md)
