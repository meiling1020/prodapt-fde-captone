# RHC-011 · Ticket clusters alongside alert groups

**17 December 2026 · FR-02, FR-07, SEC-09.** Open **Incidents**, select a payment alert and choose **Analyse incident**. The [panel](../../../../frontend/src/IncidentAnalysis.tsx) shows groups within the selected alert window. It starts with the three zones with the most alerts. Expand the list for the remaining zones. The existing member timeline remains the source for exact membership.

```mermaid
flowchart TD
    A[Published alerts] --> B[Group by city, service, error family, zone and time]
    B --> C[Select incident and check city access]
    C --> D[Scope eligible tickets and exclude Safety]
    D --> E[Keep operational words and recognised symptoms]
    E --> F[Local MiniLM embeddings and SQLite cache]
    F --> G[Rank ticket vectors in Pinecone or SQLite]
    G --> H[Combine semantic and BM25 ranks for additional candidates]
    F --> I[Cluster matched tickets within each zone]
    H --> J[Cluster tentative tickets separately]
    B --> K[Rule scores and alert counts by zone]
    I --> L[Aggregate counts and approved symptom labels]
    J --> L
    K --> L
    L --> M[OpenAI or local backup when available]
    L --> N[Rule leader or human review]
    M --> O[Recheck permissions and snapshot before display]
    N --> O
```

## Why the number of groups varies

A burst of 100 identical reports should form one cluster. A different burst may include timeouts, failed retries and pending charges. The [clustering code](../../../../backend/app/services/operations/ticket_clusters.py) uses a deterministic leader algorithm so it needs no fixed number of clusters.

1. Count identical projections independently for each zone and membership type. Start with the most frequent projection. Break frequency ties by relevance to the incident, then by the projected text.
2. Compare each remaining normalised vector with the existing group leaders. Join the nearest leader at cosine similarity at or above `THRESHOLD` (default 0.7). Otherwise start another group. Leaders stay fixed to prevent a chain of weak matches. Singletons are possible.
3. Preserve the original ticket counts. Without embeddings, only identical projections group together. The same retrieval threshold applies to semantic matches for additional candidates. The [RRF explanation](EXPLANATION.md#how-reciprocal-rank-fusion-combines-search-results) covers how these compete with keyword matches.

For example, in the earlier local Bengaluru payment replay at a 0.80 clustering cutoff 2,400 matched tickets formed ten groups across zones A and B. The largest group in A contained 714 timeout tickets. A repeated ticket contributes another report, even if the same rider reported it twice. Use [settlement reconciliation](../RHC-012-duplicate-payment-detection/EXPLANATION.md) for affected riders and outstanding amounts.

## What the model sees

The [analysis service](../../../../backend/app/services/operations/incident_analysis.py) passes totals, possible causes and evidence labels, alert counts for up to 12 zones and up to 12 ticket clusters in those zones. The model sees zone ordinals, matched status, ticket counts and at most three approved symptom labels per cluster. It receives no ticket text, vector IDs or actual zone codes. The [generation service](../../../../backend/app/services/generation.py) restricts the response to an evidenced cause or uncertainty. A suggestion cannot merge alerts, confirm a root cause or change a refund.

## Verification

**Passed live.** The new `ridedesk-tickets` index contained 3,480 vectors from ten synthetic incident windows. The [indexer](../../../../scripts/evaluation/index_incident_tickets.py) published one vector per eligible ticket revision. A 120-ticket NYC pricing batch initially treated “price jumped” as a location symptom. After correcting the projection, the replacement vectors were verified before retiring the superseded batch. The final Pinecone namespace counts were 600 for NYC and 2,880 for Bengaluru. Live retrieval returned `pinecone` for all ten windows. The NYC payment example produced 54 clusters across its zones. All were available to the UI, and 12 entered the validated model input. Identical ticket content can share the same numerical embedding even when the keys differ.

| Window | Tickets indexed | Distinct protected texts in the initial run |
| --- | ---: | ---: |
| Bengaluru payments | 2,400 | 9 |
| Bengaluru maps, location, pricing and fares | 120 per service | 1 per service |
| NYC payments, fares, maps, pricing and location | 120 per service | 10, 16, 6, 13 and 6 respectively |

From the capstone directory, the following command publishes missing vectors from the configured synthetic database. It writes to the hosted index. The importer does not remove old revisions automatically. Searches filter by the current local revision keys.

```sh
PYTHONPATH=backend LANGSMITH_MONITORING=false backend/.venv/bin/python -m scripts.evaluation.index_incident_tickets --publish
```

**Passed locally.** The [regression checks](../../../../tests/operations/test_ticket_clusters.py) include privacy, membership separation, hosted failures and the price versus location distinction. The frontend build and Chrome Workbench regression passed. An earlier browser attempt could not bind the isolated HTTPS server inside the sandbox. One backend run raised an unclosed SQLite connection warning during the legacy demo test. The rerun passed 137 checks with warnings promoted to errors. The warning's cause remains unverified.

```sh
PYTHONPATH=backend LANGSMITH_MONITORING=false backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/operations/test_{incident_analysis,incidents,incident_feeds,ticket_clusters,payments,regions}.py tests/evidence/test_{search,policy_pdfs,generation}.py tests/security/test_guardrails.py tests/verify_pipeline.py -q -W error --tb=short
(cd frontend && npm run build && npm test)
```

**Untested.** Live language-model quality, cluster accuracy on independently labelled complaints, the effect of ticket vector refresh lag on suggested groups and cause evidence, and production load. The demo repeats templates. Vector counts measure coverage and cannot establish semantic diversity. This workflow only searches tickets related to selected incident windows. It provides no general historical case lookup. [Vector freshness limitation](../../../reference/INCIDENTS.md#ticket-vector-freshness-limitation)
