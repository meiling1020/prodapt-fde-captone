# RHC-011 · How a signal becomes an incident

A platform alert starts a group. Matching tickets describe customer impact. News and payment activity can strengthen a possible explanation. The [incident board](../RHC-023-support-workbench-and-incident-board/EXPLANATION.md) presents the evidence so an investigator can decide what to check next.

[Ticket clustering, alert groups and live index verification](ticket-clustering.md)

## Which records belong together?

The [correlator](../../../../backend/app/services/operations/incidents.py) reads [published events](../RHC-010-development-data-ingestion/EXPLANATION.md) and eligible reports. It uses event time, so a delayed record can revise an earlier incident. The default window spans 30 minutes aligned to the UTC epoch. A signal exactly at the end enters the next window.

1. Group alerts by city, service, error family, window and zone. Attach matching tickets and eligible reports. Restricted safety narratives stay outside ordinary correlation. A news headline alone can appear in the feed without creating an incident.
2. Keep zones separate except for payment `timeout_retry` bursts with ticket evidence in each zone. Merge their alert intervals when they overlap or the next starts within five minutes of the running end. Preserve the zone totals.
3. Link adjacent windows for the same local signature when their nearest member events are at most five minutes apart. Each window keeps its own counts.
4. Count distinct payment events for linked trips in the window. Match news by city, service, symptom family and window. Payment activity alone cannot establish a duplicate charge. [RHC-012](../RHC-012-duplicate-payment-detection/EXPLANATION.md) examines settlements separately.

The incident ID incorporates the window and anchor zone. A late zone can change the anchor. Recorded revisions retain evidence of membership changes. The [boundary and revision tests](../../../../tests/operations/test_incidents.py) exercise both a five-minute gap and a gap of 301 seconds.

## Why map error can outrank GPS spoofing

For a Maps alert with family `route_offset`, both hypotheses match the family. Only map error matches the service. Suppose a ticket and a news signal also match.

| Evidence counted by `rank()` | Map error | GPS spoofing ring |
| --- | ---: | ---: |
| Alert family | 1 | 1 |
| Expected service | 1 | 0 |
| Matching tickets | 1 | 0 |
| Matching news | 1 | 0 |
| **Rule score** | **4** | **1** |

A candidate must match the family. Further points require a service match. Payments can earn one additional point for linked payment activity. Each type contributes at most once, so a thousand retries cannot raise a score a thousand times. The score measures supporting evidence. No candidate yields `unknown`, equal leaders yield `tie`, and a single leader yields `hypothesis`.

## Why the screen can say “MiniLM + BM25” and “Rules only”

**MiniLM + BM25** tells you how RideDesk searched for evidence. **Rules only · no model decision** tells you how it chose the possible cause. MiniLM is a model, but its job here is to compare the meaning of symptom phrases. Neither OpenAI nor the local language model selected the cause in this example.

```mermaid
flowchart TD
    A[Maps alert with a route offset] --> B[Apply cause ranking rules]
    B --> C[Map error 4 points, GPS spoofing ring 1 point]
    C --> D[Search for supporting evidence]
    D --> E[BM25 compares keywords]
    D --> F[Local MiniLM and SQLite score symptoms]
    E --> G["Reciprocal Rank Fusion (RRF)"]
    F --> P{Complete hosted ticket scores?}
    P -->|Yes| G
    P -->|No| Q[Use SQLite scores throughout]
    Q --> G
    G --> H{Which selection mode did the API return?}
    H -->|Rules only| I{Did one cause lead on rule points?}
    I -->|Yes, in this example| J[Show map error as the possible cause]
    I -->|Tie or unknown| K[Show human review needed]
    H -->|Local Qwen| S[Generate analysis and a check for the leading cluster using the rule hypothesis]
    S --> T[Display validated wording beside the source counts]
    H -->|OpenAI| L{Did the model select an evidenced cause?}
    L -->|Yes| M[Show the selected possible cause]
    M --> T
    L -->|No| K
```

The semantic branch scores locally first. When the configured Pinecone ticket index returns a complete set of eligible ticket scores, those scores replace the local ticket scores. Prior incident symptoms and cause profiles continue to use SQLite scores. The API reports `vector_backend` alongside retrieval and generation modes. Keyword ranking remains available if the vector step fails. See [ticket index configuration and fallback evidence](../RHC-015-hybrid-policy-retrieval-and-citations/operational-vectors.md).

Follow the **Rules only** branch for the example above. The search can add “The symptoms resemble this failure pattern” to the evidence list. That sentence adds no fifth point. Map error still leads 4–1, even when the search finds no earlier incidents or additional ticket groups.

The [analysis service](../../../../backend/app/services/operations/incident_analysis.py) reports the search method and the [API](../../../../backend/app/routers/operations/incidents.py) reports the selection mode. The [incident panel](../../../../frontend/src/IncidentAnalysis.tsx) displays both labels side by side.

- **Retrieval** uses controlled symptom phrases from scoped evidence. BM25 finds keyword matches. When available, MiniLM adds semantic matches at cosine similarity at or above `THRESHOLD` (default 0.7). The service fuses the rankings, returns up to `TOP_K` earlier incidents (default 3) from the same city and service, and suggests additional ticket groups. A vector failure leaves keyword search available. Similarity and history add context without changing the rule points above.
- **Generation** asks OpenAI to choose a supported cause or abstain, cite a matched cluster or alert group, and write an interpretation and a recommended check. Local Qwen generates both sentences from the service, alert and largest eligible cluster’s symptom labels. The local path retains the rule-ranked cause. Raw complaints and identifiers stay out of both prompts. The [validator](../../../../backend/app/services/operations/incident_brief.py) checks the response before the board adds the actual counts. If generation fails, only the verified findings and any unique rule leader remain. See [verification results](../../incident-analysis.md).

## How Reciprocal Rank Fusion combines search results

The [incident service](../../../../backend/app/services/operations/incident_analysis.py#L145) combines rankings separately for earlier incidents, unmatched ticket phrases and cause profiles. Within each group, [RRF](../../../../backend/app/services/evidence/search.py#L40) uses each item's position in the BM25 and MiniLM lists. This lets the two searches contribute without comparing raw keyword scores with cosine similarities.

For each list containing the item, add `1 / (k + rank)`. Ranks start at 1, each item counts once per list, and a missing item contributes zero. The default `k` is 60.

Suppose three earlier Maps incidents from the same city match the current investigation. BM25 returns A, C, B. MiniLM returns B, A because C falls below the 0.7 cosine threshold.

| Earlier incident | BM25 rank | MiniLM rank | Calculation | RRF score |
| --- | ---: | ---: | --- | ---: |
| A | 1 | 2 | 1/61 + 1/62 | 0.03252 |
| B | 3 | 1 | 1/63 + 1/61 | 0.03227 |
| C | 2 | — | 1/62 + 0 | 0.01613 |

**A ranks first.** A and B each have one first-place result. A's second-place result contributes slightly more than B's third-place result. The example order was checked with `search.fuse()`. These scores order supporting evidence and leave the 4–1 cause score above unchanged.

The [analysis tests](../../../../tests/operations/test_incident_analysis.py) cover scoped retrieval, invalid suggestions, vector failure and permission changes. See [verification scope](../RHC-011A-intake-and-pipeline-test-consolidation/EXPLANATION.md) for how these checks differ from historical fixture results.

[Task evidence](README.md)
