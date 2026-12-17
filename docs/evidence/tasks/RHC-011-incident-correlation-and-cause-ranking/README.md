# RHC-011 · Incident correlation and root-cause ranking

[Current implementation](EXPLANATION.md) · [Pinecone verification and fallback](../RHC-015-hybrid-policy-retrieval-and-citations/operational-vectors.md)

## Ticket grouping · 17 December 2026

[Implementation, live Pinecone counts, examples and regression checks](ticket-clustering.md)

### Optional follow-up tickets

The [demo extension](../../../../scripts/demo/seed_alert_tickets.py) adds synthetic tickets to existing alert windows using the published trip links and zones from the original demo or NYC development import. The base export and prior measurements remain unchanged. Run from `capstone/` after loading the desired regions.

```sh
PYTHONPATH=backend backend/.venv/bin/python -m scripts.demo.seed_alert_tickets
```

With both regions loaded, the first run accepted 68 tickets. Replay recognised all 68 and inserted zero. Each city received six matched tickets and two unclassified candidates in each of Maps, Location, Pricing and Fares. Payments received only two candidates per city to preserve the existing payment reconciliation exercise. The [replay and grouping checks](../../../../tests/operations/test_alert_followups.py), [ticket cluster suite](../../../../tests/operations/test_ticket_clusters.py) and [policy regression suite](../../../../tests/evidence/test_policy_pdfs.py) passed together, 28 checks in total.

**Live verification.** Identical embeddings initially returned cosine scores up to 1.00012875. The original check rejected those results. The [transport](../../../../backend/app/services/evidence/pinecone.py) now clamps rounding deviations within 0.001 of the cosine bounds and rejects larger deviations and nonfinite scores. After publication, Pinecone held 2,914 Bengaluru vectors and 634 NYC vectors. All ten incident windows returned hosted scores with two additional candidates each. These follow-up counts are separate from the original 3,480-vector baseline.

In **Incidents**, choose **Bengaluru**, **All time** and **Maps**. Refresh signals and open a platform alert from 12 December 2026, 17:00–17:30 IST. Select **Analyse incident**. The window has 120 alerts and 126 matched tickets. The six follow-ups describe detours, stalled navigation and repeated map errors. Two additional candidates remain outside the matched count. They appear separately when retrieved. The [ticket indexing instructions](ticket-clustering.md#verification) cover optional hosted publication.

## Earlier verification · 17 December 2026

**Passed locally.** The 55 backend checks covered ingestion, platform feeds, incident membership, retrieval, access, settlement reconciliation and development replay. The browser and live OpenAI and SLM providers were untested in this run. The historical five-incident comparison below used a different dataset and verifier.

```sh
PYTHONPATH=backend LANGSMITH_MONITORING=false backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/operations/test_{incidents,incident_analysis,incident_feeds,payments,regions,ingest}.py tests/verify_pipeline.py -q -W error --tb=short
```

## Historical verification

12 December 2026 · Passed locally · FR-02 and BR-05 · Deterministic rules on v4 development data

The [service](../../../../backend/app/services/operations/incidents.py) used published records in a temporary seeded SQLite database. The [offline verifier](../../../../tests/verify_pipeline.py) compared exact alert membership and leading hypotheses to the evaluation file after correlation. All five matched. These are synthetic development examples. They do not establish predictive accuracy on unseen incidents.

| Service | Leading hypothesis | Alerts | Tickets |
| --- | --- | ---: | ---: |
| Payments | Payment outage with gateway timeouts and retries | 120 | 2,400 |
| Maps | Map error | 120 | 100 |
| Fares | Fare-rule error | 120 | 100 |
| Pricing | Surge bug | 120 | 100 |
| Location | Possible GPS spoofing ring | 120 | 100 |
| **Total** | | **600** | **2,800** |

Bengaluru on 12 December 2026 from 18:00 inclusive to 18:30 exclusive IST reconciled to 70 alerts and 1,400 tickets in A and 50 alerts and 1,000 tickets in B. Five unique payment events supplied activity evidence. Settlement analysis and affected parties belong to RHC-012. The remaining 17,200 development tickets stayed outside the groups.

## Checks and decisions

- **Passed** · [Synthetic tests](../../../../tests/operations/test_incidents.py) covered the exact half-hour boundary, configurable 15-minute windows, five-minute links and a 301-second gap. Different cities, local map errors, uncorroborated payment zones, separated bursts, unrelated tickets, restricted narratives and pending records remained separate or excluded.
- **Passed** · Unknowns and ties were explicit. Evidence weights were capped by type. No hypothesis was confirmed. The [README](../../../reference/INCIDENTS.md#rank-incident-causes-locally) documents scoring and provisional Q-08 choices. Window starts use UTC epoch alignment.
- **Passed** · A late event revised the counts and a late zone could change the anchor of a merged incident. The protected [revision table](../../../../backend/app/models.py) stores an opaque incident ID, membership digest, time, reason and counts. Changes are observed on refresh. Running correlation twice on v4 left five revisions. Two CLI runs returned identical aggregate output.
- **Untested** · Hosted CI, load and production incident feeds. The protected workbench integration is scheduled for RHC-023. There were no model calls, customer notifications or financial actions.

## Replay

From the capstone directory, use [the local setup](../../../reference/API_AND_REGIONS.md#run-locally). The focused suite seeds and imports into temporary storage. The final command uses the configured database and requires the [v4 import](../../../DATA_GUIDE.md#import-v4-development-data).

```sh
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/operations/test_incidents.py tests/verify_pipeline.py::test_development_incidents -qs -W error --tb=short
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short
backend/.venv/bin/python ci/smoke.py
backend/.venv/bin/python ci/verify_smoke.py
git diff --check
PYTHONPATH=backend backend/.venv/bin/python -m app.services.operations.incidents
```

Eight focused checks and 137 regression tests passed, with overlapping coverage. Smoke passed. The temporary drill blocked the intentional failure with exit 1 and passed the corrected build with exit 0. Corrected digest was `9de7d67f8b0f481ada3d5d31eaed63bbcd35f7fffe48f065e7fe7b1fbb5b5a76`. See [the task checkpoint](../../../TASKS.md) and [EV-01](../../index.md).

## Incident board integration · 16 December 2026

FR-02, FR-09 and UC-02/13 passed locally on synthetic data. The [demo seed](../../../../scripts/demo/seed_incidents.py) published 3,492 unique records and recognised one replay. The [API checks](../../../../tests/operations/test_incidents.py) exercised repeat seeding, all five leading hypotheses, city-wide zone totals, protected member pages, filters and payment reconciliation. The demo database returned 120 alerts, 2,400 tickets, one affected rider and ₹380 outstanding. No refund was created.

- **Passed** · `LANGSMITH_MONITORING=false COPILOT_VERIFY_LITEPARSE_OCR=1 backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short` ran 492 tests.
- **Passed** · In `frontend/`, `npm run build` and `npm test`. The initial browser check timed out on the Service selector. Using the accessible combobox name fixed the test. Chrome verified filters, zone counts, alert and empty ticket timelines, the masked rider, trip and amount in a separate small fixture.
- **Untested** · Production-scale timeline queries and external billing. The board is read-only for Support. [Demo instructions](../../../reference/INCIDENTS.md#investigate-an-incident)

## Admin city assignments · 16 December 2026

FR-02, FR-09 and PRD §2.3 passed locally. The [API tests](../../../../tests/operations/test_incidents.py) verified Bengaluru-only access, exclusion of NYC counts, masked out-of-scope timeline and payment lookups (404), session invalidation (401) and audited denials after sign-in without city grants (403). ADM-01 has both demo cities. The [browser workflow](../../../../frontend/tests/workbench.test.mjs) checked the Admin timeline and affected trip, plus hidden navigation for an Admin with only suspension authority.

- **Failed initially** · The revocation test expected 403 on an invalidated session. Two SQLite connection cleanup warnings also failed the strict run. The test now checks 401 before signing in again and 403 afterwards.
- **Passed on rerun** · The backend command above passed 494 tests with warnings treated as errors. The cleanup warnings did not recur. Both incident and payment suites passed separately (22 tests). In `frontend/`, `npm run build` and `npm test` passed.

## Expanded payment impact exercise on 16 December 2026

FR-02 and FR-09 passed locally with 120 alerts and 2,400 contacts across 1,200 synthetic riders. The payment check found 123 riders with unresolved duplicates totalling ₹49,426 after credits. The earlier single-rider result above describes the original exercise. The expanded exercise covers failures, retries, pending charges, replayed settlements and full and partial credits.

From the capstone directory, 47 checks passed including replay, conflict rollback and payment reconciliation.

```sh
LANGSMITH_MONITORING=false backend/.venv/bin/python -m pytest -c backend/pyproject.toml -q -W error --tb=short tests/operations/test_incident_analysis.py tests/operations/test_incidents.py tests/operations/test_payments.py tests/test_journeys.py tests/operations/test_monitoring.py tests/operations/test_regions.py
```

From `frontend/`, `npm run build` passed. The first `npm test` failed on a duplicate test variable. After correction the Chrome suite passed with the isolated one-rider browser fixture. The expanded totals were checked in the backend and local database. Live generation was untested because these metrics use ledger records only.

## Incident split view on 16 December 2026

FR-09 passed in the isolated Chrome fixture. From `frontend/`, `npm run build` and `npm test` passed. The browser checked side-by-side panels at 1280px, a stacked layout at 375px, keyboard selection of pricing, pointer selection of payments, chat context, filters and rider impact. Backend checks were skipped for this layout change because the API and production data are unchanged.

The follow-up FR-09 alignment check passed with `npm run build` and `npm test` in `frontend/`. At 1280px, Chrome measured identical panel positions, widths and padding on Workbench and Incidents. Both used a 664.83px list, 20px gap and 543.95px detail pane. Closing the active incident restored the full list width. At 375px the panels stacked without horizontal page overflow.

## Platform and public-news feeds on 16 December 2026

FR-02, FR-09 and BR-05 were exercised against fresh SQLite databases. The [feed demo](../../../reference/INCIDENTS.md#pull-incident-feeds) seeded tickets, trips and payments, then fetched 600 alerts and two qualifying news reports over loopback HTTP. The rules produced five incidents. Bengaluru Payments had 120 alerts, 2,400 tickets and one news match, with payment outage ranked first. Bengaluru Maps had 120 alerts, 120 tickets and one news match, with map error ranked first. A second pull recognised all 602 observations as duplicates.

- **Passed** · `LANGSMITH_MONITORING=false .venv/bin/python -m pytest -q` in `backend/` ran 519 passing tests. The optional LiteParse integration was skipped because the OCR check was not enabled. The [feed test](../../../../tests/operations/test_incident_feeds.py) covered independent upstream failures, replay, late audit revisions, Workbench ticket matching, city and window controls, restricted tickets and sanitised news projections.
- **Passed after correction** · `npm test` in `frontend/` verified the updated cause score and the protected news timeline. The first attempt was blocked by loopback permissions. The first browser run expected the old score and timed out. The test passed after updating the expected score. `npm run build` passed.
- **Untested** · Live platform and NewsAPI credentials, scheduled operation and upstream pagination. The approved fixture and rules-only checks ran locally. OpenAI and local SLM generation were outside the scope of this change. The test checked the typed model input for the fixed news evidence label and absence of seeded private text.

## Incident board evidence controls on 16 December 2026

- **Passed** · `npm run build` and `npm test` in `frontend/`. For FR-02 and FR-09, Chrome verified the public news count on the board, direct access to all three timelines, an empty news result, publication time, keyboard selection, the public-news reason in cause analysis, and incident selection after refresh. All list columns fit at 375px. The browser fixture used the real local API with synthetic evidence and rules-only analysis.

## Alert and news feed on 16 December 2026

- **Passed** · `LANGSMITH_MONITORING=false .venv/bin/python -m pytest -q ../tests/operations ../tests/security/test_access.py` in `backend/` ran 86 tests. The FR-02 and FR-09 feed checks covered individual signal pagination, unpublished evidence, role and city scope, masked fields, news without an incident, and one news signal linked to two separate zone incidents.
- **Passed after correction** · `npm run build` and `npm test` in `frontend/`. The first browser run used an incident heading selector that also matched new feed rows. The corrected run verified the source filter, publication time and scope, an unlinked news report, incident details and payment impact, keyboard navigation, refresh and the 375px layout. It used the real local API with synthetic evidence and rules-only analysis.
- **Passed** · The running local API restarted on port 8765 with the same demo database. HTTPS health, the feed route in OpenAPI and the unauthenticated feed denial were verified.

## Bundled news samples

- **Passed** · The news-only seed published five synthetic headlines in the running demo database. Four matched existing Bengaluru and NYC incidents and one remained unlinked. A repeat accepted zero new records.
- **Passed after correction** · `LANGSMITH_MONITORING=false .venv/bin/python -m pytest -q --tb=short ../tests/operations ../tests/security/test_access.py` in `backend/` ran 87 passing tests. The first run exposed a missing import in the new seed test. The corrected run verified local replay, existing alert preservation, the platform-only HTTP transport with retired news settings present, and sample headline exclusion from model input.
- **Passed** · `npm run build` and `npm test` in `frontend/` verified the labelled sample headline and linked incident in Chrome. The restarted demo API passed its HTTPS health check and exposed the feed route.

## Model-assisted grouping on 16 December 2026

- **Passed** · For FR-02, FR-09 and BR-05, the grouping endpoint published model-selected candidates from scoped alert and news batches, supported by existing ticket counts. The model saw only fixed labels and aggregates. Verified memberships and audit revisions were unchanged by the grouping request.
- **Passed** · `LANGSMITH_MONITORING=false .venv/bin/python -m pytest -q --tb=short ../tests/operations ../tests/security/test_access.py` in `backend/` ran 93 passing tests. Offline transports covered the hosted-to-local fallback, scoped inputs, role and request checks, rejection of invented or repeated IDs, and preserved ticket membership. Live hosted generation was untested.
- **Passed after correction** · The initial local Qwen prompt returned an unsupported response format. With compact compatible candidates, the same local model selected four demo groups covering payments and maps in Bengaluru and NYC. The local model was configured for grouping in the demo environment.
- **Passed after correction** · `npm run build` and `npm test` passed in `frontend/` after correcting the primary button’s inherited width and margin. Chrome verified the grouping button, the model-unavailable state, the suggested group display, and refresh clearing suggestions. The restarted local API passed its HTTPS health check and exposed the grouping endpoint.

## Grouping and analysis layout

FR-02 and FR-09 passed in the isolated browser fixture. The full-width board replaces the earlier Workbench layout. Chrome verified grouping above LLM analysis, the signal feed below, unavailable grouping, a suggested payment group, selection of a map incident beyond the first page, clearing the previous analysis and narrow-screen layout.

- **Passed** in `frontend/` with `npm run build` and `npm test`.
- **Passed** from the capstone directory with `LANGSMITH_MONITORING=false backend/.venv/bin/python -m pytest -c backend/pyproject.toml -q --tb=short tests/operations/test_incidents.py tests/operations/test_incident_analysis.py tests/operations/test_incident_feeds.py` for 26 tests.
- **Untested** with live OpenAI or local generation. The browser used fixture grouping results and rules-only analysis to avoid live calls.

## Filtered feed and analysis panes

FR-02 and FR-09 passed with the revised layout. The desktop feed takes one third of the available panel width. Grouping and analysis take two thirds. Chrome checked the ratio at 1280px, the stacked view at 375px, keyboard selection, grouping with service and zone filters, clearing suggestions on time changes, and switching between verified incidents.

- **Passed** in `frontend/` with `npm run build` and `npm test`.
- **Passed** from the capstone directory with `LANGSMITH_MONITORING=false backend/.venv/bin/python -m pytest -c backend/pyproject.toml -q --tb=short tests/operations/test_incidents.py tests/operations/test_incident_analysis.py tests/operations/test_incident_feeds.py` for 26 checks.
- **Untested** with live model providers. Chrome used simulated model groups and rules-only analysis.
