# RHC-023 · Investigating an incident in RideDesk

See [how Support routes shared chat](orchestrator.md) for record selection, permissions and the separate Fraud handoff.

The [Incidents screen](../../../../frontend/src/Incidents.tsx) starts with published signals. Support Agents can investigate supported cities. Admins need the corresponding city grant. The [API](../../../../backend/app/routers/operations/incidents.py) enforces access independently of the sidebar and region selector.

## Walk through the Bengaluru payment example

1. Choose **Bengaluru**, **All time** and **Payments** in the [seeded demo](../../../reference/INCIDENTS.md#investigate-an-incident). Choose **Group incidents** to reveal **Grouped incident**. Select a linked platform alert if needed. News can appear without a matching incident.
2. Compare zones A and B. The fixture has 70 and 50 alerts respectively, plus 1,400 and 1,000 tickets. Filtering to one zone can still show the full shared incident. [RHC-011](../RHC-011-incident-correlation-and-cause-ranking/EXPLANATION.md) explains the five-minute merge rule.
3. Open **Matched tickets** and expand a symptom group within a zone. The [ticket list](../../../../frontend/src/MatchedTickets.tsx) shows up to 20 Workbench IDs, titles, statuses, assignments and local times per page. **Platform alerts** shows each alert’s title alongside its sequence, local time and zone. The protected `POST /incidents/{id}/ticket-groups` endpoint reuses cosine clustering with exact-text fallback. It excludes tentative matches. After clustering, [SQLite lookups](../../../../backend/app/services/operations/incident_ticket_metadata.py) resolve the same active Support records as Workbench. A ticket number opens that record in the current region. Private references and raw descriptions stay out of the cluster response. Opening the list requires no language model.
4. Read the [cause panel](../../../../frontend/src/IncidentAnalysis.tsx). Retrieval and model status describe separate steps. An empty earlier-incident list means the search found no qualifying match. A suggested ticket group leaves the recorded totals unchanged.
5. Select **Check affected riders** to run [payment reconciliation](../RHC-012-duplicate-payment-detection/EXPLANATION.md). Follow-up tickets can refer to the same rider. Compare distinct riders and outstanding amounts before deciding whether to investigate a trip.

## Reading the analyst brief

**Analyse incident** summarises the verified window. The zone comparison appears only when one zone leads in alert volume. Its percentage uses all platform alerts in the incident as the denominator. The three most frequently reported symptoms can overlap. Ticket counts include follow-ups and cannot establish how many riders were affected.

The [brief](../../../../frontend/src/IncidentAnalysis.tsx) displays model-written analysis and a recommended investigation beside the supporting zone counts. OpenAI can choose an eligible evidence row and cause. Local Qwen uses the largest eligible cluster and rule-ranked hypothesis. The server [checks the response](../../../../backend/app/services/operations/incident_brief.py) before display. If no response passes, the panel shows verified evidence and any rule-ranked hypothesis without a suggested check. See the [analysis flow](../../../reference/INCIDENTS.md#hybrid-incident-analysis).

## Group suggestions and access changes

The [grouping service](../../../../backend/app/services/operations/incident_grouping.py) prepares up to 12 scoped signal batches with counts and coded references. Optional model suggestions help an investigator compare batches. They do not merge incidents or authorise a payment action. Refresh when the evidence changes. A revoked city grant prevents further access to that city's evidence.

The [access and timeline tests](../../../../tests/operations/test_incidents.py), [regional tests](../../../../tests/operations/test_regions.py) and [analysis tests](../../../../tests/operations/test_incident_analysis.py) cover backend behaviour. The task evidence records browser checks separately.

[Task evidence](README.md)

## Grouped ticket review · 17 December 2026

**Passed** — The frontend build and browser regression (`npm run build && npm test` in `frontend/`) verified the hidden initial panel, grouping action and paging through 21 synthetic tickets. The grouped-ticket, incident analysis, ticket clustering and incident API suites passed all 37 tests on rerun after an intermittent SQLite resource warning on the first run. The [membership check](../../../../tests/operations/test_grouped_tickets.py) covers region access and protected sequence numbers. Live model quality was outside this UI check.

## Retry AI grouping · 17 December 2026

**Passed** — 61 offline generation and incident tests passed. The [grouping test](../../../../tests/operations/test_incident_analysis.py) checks the 8-second OpenAI limit and the remaining share of the 20-second deadline after a simulated provider failure. The browser test confirmed that **Retry AI grouping** reused the filters and disappeared after a simulated successful response. The first full run failed later on a changing Audit control. The frontend build and full browser rerun passed. Live provider latency remains untested.

## Workbench ticket migration · 17 December 2026

The [migration](../../../reference/INCIDENTS.md#workbench-ticket-migration) uses the normal intake allocator and safety checks. A source fingerprint and routing pointer support replay. The ticket, restricted report and verified trip link provide the Workbench data. The incident query excludes deleted and restricted tickets and prevents a routed report from matching twice.

- **Passed** — On a copy of the demo database, the first run migrated 3,563 incident contacts. A second run migrated zero. The active database was backed up before migration. All 3,563 Workbench records retained their descriptions and trip links. Contact totals were unchanged in both regions. The 15,400 unrelated support corpus records remained outside the incident queue.
- **Passed** — All 13 incident totals were preserved. The 16 December payment example still reported six potentially affected riders, one confirmed duplicate and ₹380 outstanding. The larger 12 December case retained 1,200 potentially affected riders, 123 confirmed duplicates and ₹49,426 outstanding.
- **Corrected** — Initial regression runs identified a collision with the optional Bengaluru seed and a changed first Rider receipt after importing 21 test tickets. The allocator now reserves TKT-601 through TKT-607.
- **Passed** — The [browser workflow](../../../../frontend/tests/workbench.test.mjs) opened the selected ticket in the Bengaluru Workbench. Frontend build and browser test passed. The [migration and access checks](../../../../tests/operations/test_incident_review.py) cover replay, reassignment and restriction. The full backend suite passed 605 tests. One unrelated opt-in LiteParse OCR test was skipped.

### Incident ownership through RideDesk

RHC-023 connects the incident board to Workbench assignment and audit controls. The [ownership walkthrough](../../../reference/INCIDENTS.md#take-ownership-from-ridedesk) covers the selected incident, permissions and confirmation boundary. No model chooses the tickets or executes the change.

- **Passed** in the capstone virtual environment with `PYTHONPATH=backend LANGSMITH_MONITORING=false backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/operations/test_incident*.py tests/tickets/test_intake.py -q --tb=short`. All 64 tests passed. The synthetic payments case transferred exactly six matched tickets and verified their audit records. Tests covered Support denial, another region, caller-supplied ticket IDs, pending approval, changed ownership and replay.
- **Passed** in frontend with `npm run build && npm test`. Chrome exercised the 21-ticket pricing preview and cancellation.
- **Untested** for a confirmed transfer through the live demo UI. Only isolated API fixtures changed ownership.

### Conversational incident questions

See the [RideDesk Support Agent](orchestrator.md) for the current shared entry point and routing checks.

FR-09 and SEC-06 cover [incident chat](../../../reference/INCIDENTS.md#ask-about-an-incident) and its [input and output safeguards](../../../AI_GUARDRAILS.md#chat-intent-routing). Follow-ups use one previous topic. The model has no assignment tool.

- **Passed** with `PYTHONPATH=backend LANGSMITH_MONITORING=false backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/operations/test_incident*.py tests/evidence/test_generation.py -q --tb=short`. All 64 tests passed including simulated providers, rules-only fallback, input filtering and denied requests.
- **Passed** with `npm run build && npm test` in frontend. Chrome asked about scope before requesting and cancelling a transfer preview.
- **Failed** initially on three direct local Qwen probes using the OpenAI JSON format. **Passed** after switching local generation to a short suggested check and reviewing the allowed vocabulary. With OpenAI disabled, all three synthetic payments probes returned accepted local suggestions for next steps, ticket count and cause. These probes measure response acceptance only.
- **Untested** with live OpenAI. The provider test used a mock transport.
