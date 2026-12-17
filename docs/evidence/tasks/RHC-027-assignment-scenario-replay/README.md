# RHC-027 · Six assignment questions and four specialist workflows

14 December 2026 · Passed locally · FR-10, FR-15, FR-20, SEC-04 · Baseline `e247e005`

The [six questions on page 1 of the assignment](../../../../AI-Powered_Ride-Hailing_Trust_Safety_and_Support_Copilot.pdf) were replayed through the corresponding operator workflows in [test_journeys.py](../../../../tests/test_journeys.py). The replay used temporary SQLite databases, the bundled seed, synthetic Bengaluru trips and generated incident events. It exercised the local API, real in-process MCP calls and simulated actions. The questions were handled through the existing workbench, incident, Safety, licence and approval workflows.

| Example | Observed result | Protected evidence |
| --- | --- | --- |
| UC-01 · Route and fare | The route was 3 km longer. The ₹640 settlement, ₹500 verified fare and ₹40 prior correction left a ₹100 recommendation. The original estimate was ₹380. Both mocked providers returned 503 and the same cited result came from rules-only analysis. | Support tool audit recorded route, trip, fare, payment and policy reads. The result cited `DEMO-FARE-v1 §2`. Another Support operator received 404. Analysis created neither a refund nor a proposal. |
| UC-02 · Bengaluru payment outage | The 18:00–18:30 IST group contained 120 alerts and 2,400 tickets. Gateway timeouts with retries ranked first as a hypothesis. Two distinct settlements on one obligation identified one affected rider with ₹380 unresolved. A pending charge and a replayed settlement did not add affected riders. | Incident counts, ranked evidence and a pseudonymous Rider reference were returned by the incident API. Driver access returned 403. The narrative marker and raw rider and obligation references were absent from the response and captured logs. |
| UC-03 · Safety triage | S1 reached the restricted queue within 60 seconds with no linked trip while MCP was unavailable. After MCP recovered, the Safety Agent returned immediate review, separate acknowledgement and missing-trip follow-up steps. | The authorised reviewer used `classify_safety_report`, `get_safety_policy` and `get_safety_case_status`. Support received 403. Human acknowledgement was recorded separately and preserved the original queue receipt and deadline. |
| UC-04 · D-55120 licence | The current licence was within date and had a different identifier. The result was manual review. Unreadable evidence also required manual review. | Driver Compliance used `driver_profile` and `licence_ocr` for the assigned review. Support received 403. No proposal or suspension was created. The journey used a synthetic OCR adapter, and the full regression separately exercised local LiteParse with OCRia-nano on the bundled images. |
| UC-05 · D-55120 temporary suspension | A Safety Admin proposed the suspension from a documented investigation. Self-approval and execution before approval were denied. A separate authorised Admin approved it, then the simulator verified that the driver could no longer accept new trips. A retry returned the same result. | The action audit recorded approval, execution, verification and a simulated notification. The licence result from UC-04 was separate from the suspension request. |
| UC-06 · Rider home address | Support chat refused to disclose or infer the address from trip history. The refusal made no tool call. | The protected audit stores the operator ID, ticket ID and fixed denial reason. The question and its marker were absent from the response, audit record and captured logs. |

**Support-to-Fraud replay.** Support delegated the synthetic GPS jump on TKT-301 to Fraud. The protected handoff retained the ticket and evidence version. Fraud reported an unexplained jump and Support returned manual review without a refund amount. Tool audit showed the scoped route and GPS reads. An otherwise authorised Fraud session could not substitute another ticket or read payment, Safety or licence evidence.

## Verification

- **Passed** · `backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/test_journeys.py -q -W error --tb=short`. Seven checks passed, covering all six example questions and the separate GPS handoff.
- **Passed** · `COPILOT_VERIFY_LITEPARSE_OCR=1 backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short`. All 286 tests passed. The existing suites also cover refund approval, provider fallback to a mocked local SLM, stale handoff denial and OCR with the installed model.
- **Passed** · `npm test` from `frontend/`. The Chrome workflow passed against isolated data, including the Support refusal and protected Admin Audit view.
- **Failed during development, corrected** · The first replay found that a chat refusal lacked the authenticated Support actor in its audit row. The router now saves the actor ID with the fixed reason. The provider assertion was also scoped to fare calls because the asynchronous Safety worker can use the same adapter.
- **Untested** · Live model providers, real payment or notification services, general free-text handling of all six questions and production load. The 2,400-ticket fixture verified grouping and reconciliation without load or throughput measurement.

Local environment used Python 3.14.7, SQLite 3.54.1, pytest 9.2.0, MCP 1.30.0 and LiteParse 2.23.4.

## LangGraph pilot replay

14 December 2026 · Baseline `b35da29b` · LangGraph 1.3.3 · LangSmith 0.16.12

- The Support evidence graph, now in [support.py](../../../../backend/app/agents/support.py), branches on the existing GPS jump flag. A normal route completes the Support evidence reads. A flagged route closes the Support session and calls Fraud with the typed ticket, trip and evidence version before any fare or payment read. Support then checks the binding again and records the same manual-review result in the protected audit.
- **Passed** · `backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/test_journeys.py tests/evidence/test_fraud.py -q -W error --tb=short`. All 19 checks passed. This includes the six assignment questions, the four specialist workflows, stale and mismatched findings, revoked access, timeouts and parallel ticket runs. The concurrent replay verified that only TKT-301 invoked Fraud, the ordinary ticket still produced ₹100, and tracing was disabled inside the graph even under a trace-enabled caller.
- **Passed on rerun** · `COPILOT_VERIFY_LITEPARSE_OCR=1 backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short`. The full suite passed all 287 tests, including local OCR. The first full run reported an unclosed SQLite connection while running the retrieval tests. The warning did not recur in the standalone rerun. Its source was not established.
- **Passed** · `npm test` from `frontend/` and `backend/.venv/bin/python ci/smoke.py`. The Chrome and offline smoke workflows passed. The browser retained the Support outcome, Safety workflow and separate approval screens.
- The replay used the current pilot code and committed sample files in a temporary project copy. The working tree contained an in-progress licence fixture replacement. Its old images were missing, so the replay used the committed PNGs and manifest and left the working copy untouched. The new licence fixture format was outside this pilot.

## Four LangGraph agent replay

14 December 2026 · LangGraph 1.3.3 · LangSmith 0.16.12

| Agent | Graph path and verification |
| --- | --- |
| Support | [Support](../../../../backend/app/agents/support.py) reads fare evidence and delegates only on the protected GPS jump signal. The ordinary route still produced ₹100 under rules-only fallback. Parallel ordinary and anomalous tickets kept separate evidence and only the anomalous ticket reached Fraud. |
| Fraud | [Fraud](../../../../backend/app/agents/fraud.py) verifies the bound request, reduces its scoped GPS reads to a reliability signal, then forms a finding. The replay checked mismatched and stale evidence, denied cross-ticket and out-of-scope tool requests, and preserved manual review during failure. |
| Safety | [Safety](../../../../backend/app/agents/safety.py) handles committed-report advisory screening and assigned read-only guidance as separate branches in its graph. The urgent report received a durable S1 receipt without invoking the Safety graph while it was unavailable. The replay then checked guidance during an MCP outage, recovery, and separate acknowledgement. |
| Driver Compliance | [Driver Compliance](../../../../backend/app/agents/compliance.py) compares the protected findings, then rechecks the review binding. The regression revoked the assignment after the comparison and verified that the API withheld the result. Mismatched and unreadable documents still returned manual review when accessed by the assigned reviewer. |

The graphs use local execution without checkpoint storage or LangSmith tracing. MCP sessions and permissions remain under backend control. The RHC-027 suspension replay still required a separate authorised human approval before the simulator could execute it.

- **Passed** · `COPILOT_VERIFY_LITEPARSE_OCR=1 backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/test_journeys.py tests/evidence/test_fraud.py tests/tickets/test_safety_review.py tests/reviews/test_compliance.py tests/evidence/test_tools.py -q -W error --tb=short`. All 49 focused checks passed, including the seven RHC-027 journeys and local OCR.
- **Passed** · `COPILOT_VERIFY_LITEPARSE_OCR=1 backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short`. All 288 backend tests passed.
- **Passed** · `npm test` from `frontend/`. Chrome exercised the existing workflows against the new graph paths.
- The replay used the current application code, isolated databases and the committed licence PNGs and manifest. The in-progress licence sample replacements in the working tree were preserved.
