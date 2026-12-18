# RHC-023 · RideDesk Support Agent

17 December 2026 · [Architecture](../../../ARCHITECTURES.md#ridedesk-support-agent) · [Decision](../../../ADR.md#adr-08--four-scoped-langgraph-agents) · [FR-20 acceptance](../../../PRD.md#52-shared-ticket-context-and-four-agent-acceptance-fr-20)

## What changed

The [React conversation](../../../../frontend/src/workbench/TicketChat.tsx) posts the selected record, question and previous topic to [one FastAPI handler](../../../../backend/app/routers/ridedesk.py). The endpoint checks access and calls [Support.converse](../../../../backend/app/agents/support.py). Support selects the task, requests a fresh access check and coordinates the reply. The [routing contract](../../../../backend/app/services/support_routing.py) supplies descriptions of permitted tasks. The [generation adapter](../../../../backend/app/services/generation.py) checks model output against those choices. OpenAI returns a structured label. Local Qwen returns a single label. The local owner label maps to the read-only assignment lookup before validation.

The model-assisted path does not require exact question matches. Rules remain for access, privacy, approval advice and specialist fallback during an outage. Invalid model output prompts clarification. The browser keeps the transcript for the current selection. Only the prior topic carries forward. Pages without a selected record show local guidance.

## Handoff boundaries

RideDesk is the Support Agent throughout the conversation. A Safety or Compliance handoff uses the signed-in reviewer’s specialist access. [Driver Compliance](../../../../backend/app/agents/compliance.py) builds the permitted summary before returning it. Support keeps these answers out of ordinary ticket evidence and the routing prompt. The response identifies Support as the coordinator and the selected workspace as the specialist. The UI displays the handoff under the reply. Incident Analysis remains a service. Direct safety intake still bypasses conversation routing.

### Fare fraud concerns · 18 December 2026

The assigned fare-dispute workspace offers a scoped `gps_review` task. A protected fraud signal can recover a routing mistake such as `open_safety`. The separate Fraud graph checks the ticket, trip and evidence version and reads the route summary and GPS consistency. A negative jump check leaves other types of fraud undetermined.

- **Passed** 41 focused checks with `LANGSMITH_MONITORING=false backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/evidence/test_fraud.py tests/tickets/test_orchestrator.py -W error -q`. Simulated routing covered mistaken Safety and assignment suggestions, a route label, a GPS review and provider unavailability.
- **Passed** `npm test` from `frontend/`. With providers offline, “this is a fraud” on TKT-101 produced a real Fraud handoff and no implausible jumps. TKT-301 also exercised automatic jump detection.
- **Failed** in a direct local Qwen routing check. The short allegation received the assignment label. The fallback now checks for competing intent before correcting that label.
- **Passed** with local Qwen and OpenAI disabled through the chat endpoint in an isolated ADM-01 session. The short allegation reached Fraud through the fallback, the GPS manipulation question reached Fraud via Qwen, and an ordinary longer-route question stayed with Support.
- **Untested** live OpenAI routing for these prompts. These examples do not measure general classification accuracy.

### Payment fraud concerns · 18 December 2026

On an assigned Payment ticket, “is this a fraud” invokes the [Fraud Agent](../../../../backend/app/agents/fraud.py) through a payment-specific review. Only authorised payment statuses are considered. Without a verified trip, Fraud asks the reviewer to obtain the trip reference and verify ownership. Multiple settlements warrant checking for duplicates. Neither result establishes fraud.

- **Passed** 73 checks with `LANGSMITH_MONITORING=false backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/tickets/test_orchestrator.py tests/evidence/test_fraud.py tests/tickets/test_intake.py -W error -q`. Coverage includes assignment restrictions, missing trip links, partial payment history and switching back to Support.

- **Passed** `npm test` in `frontend/` with offline providers. OP-01 received the Fraud header and handoff label on a linked Payment ticket and on TKT-102 without a verified trip.

### Fraud handoff indicator

FR-16 and FR-20 · [Support](../../../../backend/app/agents/support.py) tracks each chat turn separately. The first [Fraud graph node](../../../../backend/app/agents/fraud.py) or the payment review function marks the invocation for the same ticket. RideDesk returns `handoff: "fraud"` only for that turn. The label confirms invocation even if the investigation is inconclusive. A GPS flag, a past review or a question about fraud cannot set it.

- **Passed** 44 backend checks with `PYTHONPATH=backend LANGSMITH_MONITORING=false backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/evidence/test_fraud.py tests/tickets/test_orchestrator.py tests/operations/test_agent_monitoring.py -q --tb=short`. A simulated failure before the Fraud graph started left the indicator absent.
- **Passed** in frontend with `npm run build && npm test`. Chrome checked a normal route, the **Support → Fraud** label on an anomalous route and a subsequent owner lookup that did not repeat the label. These cases used the isolated browser fixture.

## Walkthrough

| Selected record | Example question | Expected result |
| --- | --- | --- |
| Assigned fare dispute | Did the driver take a longer path? | Support checks the route. For this ordinary distance question, only a verified jump invokes [Fraud](../RHC-016-support-to-fraud-gps-handoff/README.md). |
| Assigned restricted report | How serious is the risk? | [Safety](../RHC-018-safety-triage-and-deadlines/README.md) reads the recorded severity without changing the queue or deadline. |
| Assigned licence review | Do the documents match? | [Driver Compliance](../RHC-019-licence-ocr-and-verification/README.md) compares protected findings and returns a decision summary. |
| Grouped incident | Why is this happening? | [Incident Analysis](../../../reference/INCIDENTS.md#ask-about-an-incident) uses aggregate evidence. The routing and answer providers can differ. |
| Grouped incident as an authorised Admin | Can I take over these tickets? | The preview requires human confirmation. Chat does not write ownership. |
| Fare dispute | Does their licence look valid? | RideDesk directs the user to an assigned licence review. No document lookup runs from Support. |

These checks cover FR-09 and FR-20. The [orchestrator tests](../../../../tests/tickets/test_orchestrator.py) cover permission changes during routing, disallowed tasks, misleading input, unknown references, restricted reports and preview isolation. The [GPS test](../../../../tests/evidence/test_fraud.py) checks the same question against a normal route and an anomalous one. The [licence test](../../../../tests/reviews/test_compliance.py) uses offline OCR fixtures. All tool permissions remain server-side under SEC-04 and SEC-06.

The header starts with Support Agent beside the record ID. It updates from the latest reply and resets to Support while a new request is pending. **Passed** frontend `npm run build` and `npm test`. Chrome verified Support → Fraud → Support in the header on the same synthetic ticket while the earlier reply retained its handoff label.

## Support Agent integration verification

The commands below were repeated after moving coordination into Support. The previous measurements remain below for comparison.

| Check | Result after the merge |
| --- | --- |
| Full backend suite | **Passed** 623 tests. The default run skipped ten opt-in local model probes and one OCR integration. |
| Local Qwen | **Passed** all ten opt-in routing probes separately with OpenAI disabled. These are the tuning examples. |
| Frontend | **Passed** `npm run build && npm test` in frontend. Chrome verified the RideDesk launcher, Safety handoff label and restricted question handling. |
| API and specialist boundaries | **Passed** the API health check after restart. The suite checked Support coordination for Safety, Compliance and Incident Analysis, ordinary versus anomalous GPS, and access revocation during routing. |
| External dependencies | **Untested** live OpenAI and live licence OCR. The suite used simulated provider responses and offline licence fixtures. |

**Passed** the three-question limit with frontend `npm run build` and `npm test`. Chrome checked fare disputes, lost items, Safety and linked Approvals. The initial assertion ran before ticket access resolved. The corrected test waits for the linked suggestions.

## Initial routing verification

Commands run from capstone unless otherwise stated.

| Check | Outcome |
| --- | --- |
| Backend suite during development | **Passed** 621 tests, one skipped before the final owner-label change and additional tests. |
| Final focused backend run | **Passed** 77 tests, one optional OCR integration **skipped** because it requires LiteParse and a locally provisioned OCRia-nano model. |
| Frontend build and Chrome regression | **Passed** with `npm run build && npm test` in frontend. The browser used synthetic records. |
| OpenAI | **Passed** simulated routing and output rejection. **Untested** with a live paid provider. |
| Local Qwen | **Failed** initial seven-question JSON run with four intended routes. A plain label improved routing. Intermediate ten-question checks reached nine intended routes, including a run with a wrong workspace suggestion. **Passed** all ten after refining descriptions and normalising the read-only owner label. |
| Rules only | **Passed** browser workflow with offline providers. No general natural-language accuracy claim for fallback. |
| Local API | **Passed** health check with HTTP 200 after restart. |

```sh
PYTHONPATH=backend LANGSMITH_MONITORING=false backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q --tb=short
PYTHONPATH=backend LANGSMITH_MONITORING=false backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/tickets/test_orchestrator.py tests/tickets/test_chat_routing.py tests/evidence/test_generation.py tests/evidence/test_fraud.py tests/reviews/test_compliance.py tests/operations/test_incident_review.py -q --tb=short -rs
```

With the [local Qwen service](../../../reference/BACKEND_AND_MODELS.md#run-the-local-qwen-model) running, reproduce the [ten synthetic routing checks](../../../../tests/tickets/test_orchestrator_local.py) with OpenAI disabled by the test.

```sh
RIDEDESK_TEST_LOCAL_ROUTER=1 PYTHONPATH=backend LANGSMITH_MONITORING=false backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/tickets/test_orchestrator_local.py -q --tb=short
```

The ten English questions were used during tuning. The result measures task selection on those examples only. Accuracy on unseen phrasing, multilingual input and multi-turn conversations remains unmeasured. Filtering can discard unfamiliar words. A valid label can still be the wrong choice, so no label alone authorises a write or a cross-record read.
