# RHC-011 and RHC-015 · Operational vector search

**17 December 2026 · FR-07 partial.** Policy citation retrieval and incident-scoped ticket and incident analysis have local evidence. General historical support-case search remains open. [PRD implementation status](../../../PRD.md#fr-07-implementation-status)

## Index setup

Prepare [MiniLM and the policy corpus](../../../../data/samples/policy-rag/README.md#load-the-corpus). Hosted search requires `PINECONE_API_KEY` in the private environment and ready indexes that accept 384-dimensional cosine vectors.

| Setting | Default index | Traffic |
| --- | --- | --- |
| `PINECONE_INDEX` | `ridedesk-policy` | Bundled synthetic policy PDF clauses. Publication is explicit via the [policy indexer](../../../../data/samples/policy-rag/README.md#load-the-corpus). |
| `PINECONE_TICKETS_INDEX` | `ridedesk-tickets` | Eligible incident-window ticket vectors. Namespaces are `tickets-v1-bengaluru` and `tickets-v1-nyc`. |

With a seeded synthetic database, run this from the capstone directory to build the local incident ticket cache. The [indexer](../../../../scripts/evaluation/index_incident_tickets.py) uses the configured application database and needs local MiniLM.

```sh
PYTHONPATH=backend backend/.venv/bin/python -m scripts.evaluation.index_incident_tickets
```

Restart the API after a configuration change. Open a verified incident and select **Analyse incident**. The response reports `retrieval` and `vector_backend` separately. `pinecone` means the hosted service supplied the eligible ticket scores. Prior incident symptoms and cause profiles use local scores. The indexer also offers `--publish` for an explicit hosted run with synthetic data. The [live follow-up](../RHC-011-incident-correlation-and-cause-ranking/ticket-clustering.md#verification) verified publication of 3,480 synthetic ticket vectors and hosted retrieval in all ten incident windows.

## Scope, privacy and fallback

The [incident service](../../../../backend/app/services/operations/incident_analysis.py) selects published unrestricted ticket events for the incident's city, service, zones and interval, plus active Support reports that already match the incident. It excludes restricted reports before projection. The [ticket projection](../../../../backend/app/services/operations/ticket_clusters.py) retains recognised symptoms and allowlisted operational words. Cluster results surface counts and symptom summaries. Access and the incident snapshot are checked again before results are returned.

The [hosted transport](../../../../backend/app/services/evidence/pinecone.py) sends numeric embeddings, hashed ticket revision keys and metadata for service, window and zone. The namespace identifies the city. Ticket and rider identifiers, raw narratives and precise coordinates stay local. The query filters by the local ID set and scope. Missing vectors can be published in batches of 100. Hosted scoring accepts at most 5,000 eligible vectors and requires a complete set of expected IDs and valid scores after any publication. A timeout, incomplete response or unavailable hosted index leaves local SQLite scores in use. If the vector step fails, BM25 can still rank evidence.

## Verification

- **Passed.** 70 focused tests exercised scoped policy citations, access revocation, protected payloads, validation of hosted ticket scores, SQLite and keyword fallback, incident clustering, outage recovery, and pipeline replay. Hosted responses used fixtures.
- **Passed.** The local indexer ran with real MiniLM on a disposable database seeded with the five Bengaluru incident examples. It processed 2,400 payment tickets and 120 tickets each for Maps, Location, Pricing and Fares. ONNX Runtime reported that it used an in-memory telemetry identifier in the restricted environment. The command completed successfully.
- **Untested.** Production throughput and ranking relevance on unseen cases. Earlier live checks and 62 focused checks applied to the three-index configuration at `c6502de0`, which scored incident symptoms and case summaries separately.

```sh
LANGSMITH_MONITORING=false backend/.venv/bin/python -m pytest -c backend/pyproject.toml \
  tests/evidence/test_search.py tests/evidence/test_policy_pdfs.py tests/evidence/test_tools.py \
  tests/operations/test_incident_analysis.py tests/operations/test_ticket_clusters.py \
  tests/security/test_sinks.py tests/drills/test_outages.py tests/verify_pipeline.py \
  -q -W error --tb=short
```
