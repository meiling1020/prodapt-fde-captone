# RHC-004 · Immediate safety escalation

12 December 2026 · Passed locally · Python 3.14.7, temporary SQLite files, in-process HTTPS and synthetic fixtures. Escalation mode was `rules_only`.

[How immediate S1 routing works](EXPLANATION.md)

[RHC-018 · Safety triage and review](../RHC-018-safety-triage-and-deadlines/README.md) tests the broader S1–S4 policy. Its S1 cases use the same immediate queue delivery and 60-second deadline verified here.

## Replay

Follow the [project setup](../../../reference/API_AND_REGIONS.md#run-locally). From the capstone directory run the following checks.

```sh
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/tickets/test_intake.py::test_s1_offline_once_with_durable_deadline -q -W error --log-cli-level=INFO --log-cli-format='%(message)s'
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short
backend/.venv/bin/python ci/smoke.py
backend/.venv/bin/python ci/verify_smoke.py
```

The focused run passed. All 21 tests passed, including six [queue tests](../../../../tests/tickets/test_intake.py). The smoke check passed. The temporary broken build exited 1 as expected and the corrected build exited 0. Build 0.1.0 input SHA-256 was `68d5228dc15c4e232a0d5ce08e1b2dec5bb12043297f54b6d4f9c014d745cc51`.

## Observations

| Requirement | Result |
| --- | --- |
| FR-05, BR-08 | With outbound connections blocked, the tripless C-202 fixture was recognised as S1. The current fixture is labelled Safety. A separate test covers a mislabelled fare report. One durable queue entry, one intake event and one escalation event survived connection disposal and replay. Reading the checklist left acknowledgement empty. |
| NFR-02 | One focused C-202 run measured 3.420 ms from middleware entry to validated handler entry and 1.838 ms from there through commit. A fresh connection confirmed visibility within 60 seconds. The deadline was exactly 60 seconds after server validation. Simulating a 61-second delay triggered an error log and retained the entry. |
| SEC-09 | Anonymous access returned 401. Both Support accounts, a Driver and an Admin without the grant received 403. Revocation invalidated the session. Reassignment hid the item. Neither the synthetic narrative nor the Rider reference appeared in captured logs or queue output. |
| Recovery | A forced queue failure returned 503 and rolled back the report, case and audits. Retrying after recovery succeeded. Three concurrent keyed submissions produced one case and one escalation. Changed input under the same key returned 409. |

## Scope

Under `backend/app/`, changed `main.py`, `models.py`, `routers/tickets/intake_reports.py` and `services/tickets/intake.py`. Added `routers/tickets/safety.py` and `services/tickets/triage.py`. Updated the report tests to count the intake event separately, added the S1 checks (now combined in `tests/tickets/test_intake.py`) and updated the README, task list and evidence index.

The timing sample covers local SQLite only. It does not establish load performance or 25/25 S1 recognition. Live OpenAI, local SLM, MCP, retrieval outages in an integrated system, external alert delivery and hosted CI were untested. Recovery requires replay from the source. Full severity policy and Safety Agent review remain in RHC-018.
