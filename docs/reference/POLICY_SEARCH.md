# Policy search

[Developer index](../DEVELOPER_GUIDE.md)

Run commands from the capstone directory unless specified.

## Hybrid policy search

![The backend scopes the applicable policy before combining BM25 and MiniLM ranks. It rechecks access and policy freshness before returning citations.](../images/hybrid-policy-retrieval.svg)

To replay the [RHC-029 retrieval checks](../evidence/tasks/RHC-029-ai-quality-evaluation/README.md#policy-retrieval-and-citation-checks), run the following command from the capstone root.

```sh
PYTHONPATH=backend backend/.venv/bin/python -m scripts.evaluation.evaluate_quality retrieval
```

The diagnostic runs BM25 first. When local MiniLM weights are available it also builds a temporary SQLite vector index and repeats the same questions. Compare `top1` and `top3` against the 16 answerable questions and `refused` against the four unsupported questions. A missing hybrid result means the hybrid path was untested. Document selection, exact quotation support and answer completeness are separate [holdout measurements](../evidence/tasks/RHC-029-ai-quality-evaluation/README.md#replay-retrieval).

The earlier command, `python -m scripts.evaluation.evaluate_retrieval`, still runs the same diagnostic.

After installing the backend dependencies, run this optional command once from the project root with internet access.

```sh
PYTHONPATH=backend backend/.venv/bin/python -m app.services.evidence.search
```

The MiniLM setup command verifies the model archive and extracts it into `.runtime/minilm/`. Expect 384 dimensions. The app stores local vectors in a separate `.vectors/` directory beside the application database. Keep both out of Git. The optional Pinecone index covers bundled synthetic policy PDFs. Local retrieval requires no hosted key.

Build or refresh the [policy PDF search index](../../data/samples/policy-rag/README.md#load-the-corpus) from the capstone root after provisioning local MiniLM. The authenticated `POST /policies/search` endpoint returns ranked clauses with PDF citations. Specific questions use protected policy terms and synonyms. For an explicit overview such as “Explain the policy”, `scoped_overview` returns all clauses from the applicable version in source order, with a null similarity score. [Retrieval results and replay](../evidence/tasks/RHC-029-ai-quality-evaluation/README.md#policy-retrieval-and-citation-checks)

```sh
PYTHONPATH=backend backend/.venv/bin/python -m app.services.evidence.policy_pdfs
```

Run [TKT-101](FARE_AND_GPS.md#analyse-the-sample-fare-dispute) and inspect the analysis response. The fare analysis ranks clauses from verified ledger policy records using its local index. With local weights and a working index, expect `retrieval_mode` to be `hybrid`. A missing model, vector error or configured timeout yields `bm25_only`. The same access and citation checks apply in both modes.

In the Workbench, **Search policy** shows the top authorised PDF citation if there is a match. The ticket API reports `minimum_relevance` and `meets_threshold`. Matches below `THRESHOLD` (default 0.7) can be reviewed in the panel. Generated rider replies use a retrieved clause only when it meets that threshold. The relevance value is a ranking signal.

1. The Support Agent calls `policy_search` with the ticket ID and evidence version. The server derives the trip, city, category and event time. The seeded trip resolves a synthetic clause for the Demo city through the same policy search. Imported fares use the reviewed NYC clauses in force at pickup. Missing, ambiguous or unverified coverage requires manual review.
2. With the default settings, BM25 ranks keyword matches. SQLite exact cosine search ranks semantic matches using local MiniLM embeddings. The query uses verified facts about a route change, detour or standard fare. All six reviewed NYC clauses compete for relevance. Reciprocal Rank Fusion adds `1 / (60 + rank)` per branch, with up to 12 candidates each and three finalists. Stable IDs break ties. Support displays up to three clauses and uses the first as the summary.
3. The server rechecks the session, assignment and current policy before returning citations. The meter and policy must agree. Ranking never determines the refund amount.

[Search evidence](../evidence/tasks/RHC-015-hybrid-policy-retrieval-and-citations/README.md) covers policy fallback and access checks. [Incident analysis](INCIDENTS.md#hybrid-incident-analysis) compares eligible tickets within a selected incident and shows earlier incident references. General historical support-case search is pending under [FR-07](../PRD.md#fr-07-implementation-status).

## Relevance for generated replies

The API compares the top verified clause’s full-precision relevance with `THRESHOLD` (0–1, default 0.7). The score is cosine similarity for hybrid retrieval or keyword coverage for BM25-only retrieval. These measures differ and the common default is a configurable starting point. Reciprocal rank fusion orders results. Its rank does not determine eligibility.

A score equal to the cutoff qualifies. A lower, missing or invalid score leaves an otherwise verified clause visible for human review. The API omits the clause ID and summary from model input, uses ticket-based wording and returns a null citation. An absent applicable document, tampered citation, lost assignment or changed evidence still stops drafting. Deterministic refund checks and emergency routing remain independent of retrieval scores.

Both providers receive the category, status, trip-link and follow-up flags and, where available, Safety severity or a recognised issue label such as pending payment. Support descriptions are matched locally against fixed terms. Matches are reported concerns, not confirmed findings. Safety narratives, raw descriptions, identifiers, contact information, locations, dates, amounts and refund status stay out of the prompt. The server rechecks the ticket summary before returning a draft.
