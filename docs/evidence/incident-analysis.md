# Hybrid incident analysis verification

This change supports [FR-02, FR-07 and FR-09](../PRD.md) for incident grouping, retrieval and the board.

## Incident analysis walkthrough

A platform alert starts an incident. Tickets describe rider impact. Payment events and public news can support a possible cause. An investigator decides what to verify next.

```mermaid
flowchart TD
    A[Platform alerts] --> C[Group by city, zone, service, error family and time]
    B[Eligible tickets] --> C
    C --> R[Rank causes by distinct evidence types]
    D[Linked payment events and matching news] --> R
    C --> S[Extract permitted symptoms]
    S --> H[Combine BM25 and MiniLM ranks with RRF]
    H --> T[Cluster matched and suggested tickets separately]
    R --> E[Prepare scoped evidence]
    T --> E
    E --> L[Request a supported interpretation and next check]
    L --> V[Validate evidence and recheck incident snapshot]
    V --> U[Human investigation]
```

### Payment example for the presentation

The following figures illustrate the algorithm. They are separate from the [recorded checks](#verification-results).

1. **Group alerts.** In Bengaluru, payment retries at 10:02, 10:12 and 10:25 UTC in zone A share the 10:00–10:30 window. A Maps alert at 10:26 belongs to another group. A retry at 10:35 starts a new window. The [correlator](../../backend/app/services/operations/incidents.py) can merge payment retry bursts across zones when each has matching tickets and the bursts overlap or are at most five minutes apart. Adjacent windows can link while retaining separate counts.
2. **Rank causes.** Suppose three qualifying zones contain 25 alerts, 100 matching tickets and 60 distinct linked payment events, with no matching news. Payment outage scores **4** for the error family, service, tickets and payment activity. Network timeout scores **1** for the family alone. All 100 tickets together contribute one point. The score counts evidence types. It does not estimate probability.
3. **Find repeated symptoms.** A possible breakdown across zones is 50 pending payments, 30 retries and 20 suspected duplicate charges. The [analysis service](../../backend/app/services/operations/incident_analysis.py) maps “payment pending” to `payment pending`, “trying again” to `repeated attempts` and “charged twice” to `duplicate charge`. It limits text to approved operational words and symptoms before embedding. Restricted safety reports stay out of ordinary incident search.
4. **Retrieve and cluster.** BM25 ranks keywords. MiniLM compares meaning using cosine similarity. Reciprocal Rank Fusion adds `1 / (60 + rank)` for each list containing a result. Within each zone, [clustering](tasks/RHC-011-incident-correlation-and-cause-ranking/ticket-clustering.md) compares ticket vectors with fixed cluster leaders at a default similarity cutoff of 0.70. Suggested matches stay separate from confirmed members. See the [worked ranking example](tasks/RHC-011-incident-correlation-and-cause-ranking/EXPLANATION.md#how-reciprocal-rank-fusion-combines-search-results).
5. **Investigate.** Check the payments service for timeouts, then check [settlement records](tasks/RHC-012-duplicate-payment-detection/EXPLANATION.md) before concluding anyone paid twice. A payment retry alone cannot establish a duplicate charge.

### Cause rules

The [ranking rules](../../backend/app/services/operations/incidents.py) require an error-family match. Only a matching service can earn further points for tickets, news and, for payments, linked payment activity. Each evidence type counts once. A unique leader yields `hypothesis`, equal leaders yield `tie` and no matching family yields `unknown`. See the [Maps versus GPS example](tasks/RHC-011-incident-correlation-and-cause-ranking/EXPLANATION.md#why-map-error-can-outrank-gps-spoofing).

| Root cause | Service | Error signal |
|---|---|---|
| Payment outage | Payments | Timeout, timeout retry |
| Network timeout | Network | Timeout, timeout retry |
| Map error | Maps | Route offset |
| GPS spoofing ring | Location | Position jump, route offset |
| GPS sensor error | Device | Position jump |
| Surge bug | Pricing | Multiplier spike |
| Fare rule error | Fares | Tariff mismatch, multiplier spike |
| Pricing configuration | Pricing | Tariff mismatch |

### Model checks and fallback

[POST /incidents/{incident_id}/analysis](../../backend/app/routers/operations/incidents.py) checks city access and captures the incident snapshot. When evidence exists, `model_facts()` prepares structured facts for [generation](../../backend/app/services/generation.py). The API checks the snapshot before generation and again before returning results. A changed snapshot returns HTTP 409 and prompts a refresh.

| Condition | Behaviour |
| --- | --- |
| Hosted ticket vectors unavailable | Use local vector scores when available. |
| Vector search unavailable | Keep BM25 keyword ranking. |
| No usable evidence | Skip generation and retain the rule findings for review. |
| OpenAI unavailable | Local Qwen can explain the rule-ranked cause. |
| Both models unavailable | Show verified findings and any unique rule leader. |
| Unsupported model selection | Discard the selection. The rule ranking stays intact. |

### Panel questions

**Why use rules for detection?** Investigators can replay the same events and verify group membership, counts and scores during a model outage. The separate [grouping assistant](../../backend/app/services/operations/incident_grouping.py) can suggest links between signals without changing membership.

**Why 30 minutes?** It is the prototype default. The correlator accepts 1–1,440 whole minutes. Compare missed links and unrelated events grouped together on labelled incidents before choosing a production window.

**Why limit model input?** Sending symptom labels and scoped evidence reduces disclosure risk, token use and exposure to instructions embedded in complaints. The model can highlight a supported cause or abstain. An investigator still needs service metrics and traces to confirm causality.

## Verification results

**Passed** on 16 December 2026 with 88 backend checks from the capstone directory.

```sh
LANGSMITH_MONITORING=false backend/.venv/bin/python -m pytest -c backend/pyproject.toml -q -W error --tb=short tests/operations/test_incident_analysis.py tests/operations/test_incidents.py tests/evidence/test_generation.py tests/evidence/test_search.py tests/security/test_privacy.py tests/operations/test_payments.py tests/operations/test_regions.py
```

- **Passed** with local MiniLM on an isolated synthetic payment incident. Hybrid search suggested two tickets including the long-wait paraphrase. Keyword search alone suggested one.
- **Passed** with offline provider fixtures for OpenAI abstention, local backup after a provider error, unsupported output rejection, stale evidence, access revocation and seeded privacy checks.
- **Passed** with rules alone for an unknown signal without supporting evidence. The result requested human review.
- **Passed** from `frontend/` with `npm run build` and `npm test`. Chrome exercised analysis and hiding the results with generation disabled.
- **Untested** with live OpenAI and local generation providers to avoid external calls and spend. These checks do not measure production precision or recall.

## Shared model configuration · 16 December 2026

**Passed** local configuration and fallback checks for FR-02 and FR-09. Incident analysis and grouping now use the same `OPENAI_MODEL` and `LOCAL_SLM_MODEL` as chat, replies, fare and safety assistance. Chat retains its own spend allowance. See [model settings](../reference/BACKEND_AND_MODELS.md#optional-model-assistance).

With hosted access disabled, the first synthetic map incident reached the four-second deadline and returned rules only. A warm retry with the same deadline received an accepted local Qwen response in 751 ms. This single check does not establish latency percentiles or model quality. Live OpenAI was **untested**.

**Passed** 529 backend and dataset checks and one Chrome workflow. The browser fixture disables both providers.

```sh
LANGSMITH_MONITORING=false OPENAI_MODEL='' LOCAL_SLM_MODEL='' COPILOT_VERIFY_LITEPARSE_OCR=1 backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests tests/verify_operations_dataset.py -q -W error --tb=short
(cd frontend && npm test)
```

## Dedicated local model endpoint · 16 December 2026

- **Passed** · `LANGSMITH_MONITORING=false COPILOT_VERIFY_LITEPARSE_OCR=1 backend/.venv/bin/python -m pytest -c backend/pyproject.toml -q -W error --tb=short tests` ran 531 tests. The provider fixtures verified the dedicated loopback URL, omission of hosted request fields from the local payload, fallback and output validation.
- **Passed** · The final health and generation checks ran 24 tests. The setup links, port and `git diff --check` passed.
- **Failed initially, passed on retry** · The training environment's Hugging Face Hub version was incompatible with its installed Transformers. With a compatible version from the local cache, a temporary server ran the original Qwen checkpoint at `127.0.0.1:8767/generate`. The backend accepted a generated note for a synthetic fare dispute. The legacy route was unavailable and a hosted-only request field was rejected. No dependencies were changed in the training environment.
- **Untested** · Live OpenAI and local generation for the other workflows. Those paths used test fixtures.

## Generated analyst brief · 17 December 2026

**Passed** — 94 generation, incident, privacy and regional checks ran from the project directory.

```sh
PYTHONPATH=backend LANGSMITH_MONITORING=false backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/evidence/test_generation.py tests/security/test_privacy.py tests/operations/test_regions.py tests/operations/test_{incident_analysis,incident_feeds,incidents,grouped_tickets,ticket_clusters}.py -q --tb=short
```

**Passed** — The frontend build and browser regression covered a simulated local recommendation and the absence of AI guidance in rules-only mode. The OpenAI fixture exercised evidence references, unsupported output rejection, abstention and access rechecks. Live OpenAI was **untested**.

**Local Qwen** — Early formatting trials failed validation. An initial ten-incident pass accepted two briefs. A separate cold-start check returned rules only while Qwen loaded. After warm-up, the final local generation path accepted 9 of 10 synthetic incidents using keyword retrieval with hosted search and OpenAI disabled. Bengaluru returned five briefs and NYC returned four. The NYC pricing response inferred increased demand without supporting data and was rejected. Rules remained available. The same cases informed prompt development, so this measures output acceptance on the demo set only. Independent factual accuracy and recommendation quality remain **untested**.
