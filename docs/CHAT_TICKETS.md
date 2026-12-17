# Assigned chat walkthrough

Use **Workbench** and select the ticket under the account shown below.
ADM-01 can see other operators’ tickets in the list, but detailed checks require assignment.
For ADM-01 use **Assigned to me**. Open the chat bubble after selecting a ticket.

| ADM-01 | OP-01 | Question | Expected check |
| --- | --- | --- | --- |
| TKT-501 | TKT-511 | How much can I refund? | ₹100 recommendation after the ₹40 correction. No automatic refund. |
| TKT-502 | TKT-512 | What is the payment status? | Pending on 502. Settled on 512. Use **Check payments** to inspect both ₹640 settlements on 512. |
| TKT-503 | TKT-513 | What are the next steps for a lost item? | Return guidance citing RD-LOST-GLB-v1-02. |
| TKT-504 | TKT-514 | Did the trip take a detour? | Compare 13 km measured against 10 km planned on 504 and 13 km planned on 514. |
| TKT-505 | — | What is the payment status? | The latest attempt failed after a pending entry. |
| TKT-506 | — | How urgent is this report? | S1. The synthetic report has no trip link. Reading it does not acknowledge it. |

## Repeat and verify

Run from capstone after setting up the standard demo accounts. The seed targets
the configured local database. It skips previously seeded IDs, preserves later
reviewer changes and rolls back the batch on a conflicting ID.

```sh
PYTHONPATH=backend backend/.venv/bin/python -m scripts.demo.seed_chat_tickets
LANGSMITH_MONITORING=false backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/tickets/test_chat_tickets.py -q -W error
```

16 December 2026 · PRD FR-05 and FR-09. **Passed** two isolated API and
transaction tests, including assignment denials and rollback. Live seed added
10 tickets, then zero on replay. Chrome displayed answers for all ten questions
with HTTP 200. SQLite integrity and foreign keys passed. The original 26 active
tickets, reports, accounts and proposals were preserved. **Untested** live
provider quality and approval execution. All examples are synthetic.
