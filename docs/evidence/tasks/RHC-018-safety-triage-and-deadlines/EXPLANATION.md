# RHC-018 · How RideDesk classifies and reviews Safety reports

[Verification results](README.md) · [Safety policy](../../../PRD.md#63-safety-triage) · [Model evaluation](../RHC-029-ai-quality-evaluation/README.md#local-reviewer-rollout--16-december-2026)

**Rules decide where a report goes. A local Random Forest can suggest a severity when those rules leave a restricted case unclassified. The assigned Safety Admin decides whether to save a classification or correct an existing one.** A single Decision Tree was evaluated offline. The reviewer feature uses the forest.

When the initial rules identify S1, [RHC-004 · Immediate S1 routing](../RHC-004-immediate-s1-routing/EXPLANATION.md#how-the-deadline-is-measured) explains how RideDesk measures delivery through database commit. The reviewer’s later acknowledgement or severity correction leaves that original deadline unchanged.

## Follow a report through the system

```mermaid
flowchart TD
    A[Validated report] --> B[Deterministic triage]
    B -->|S1| C[Commit urgent restricted receipt within 60 seconds]
    B -->|S2 to S4| D[Commit classified Safety item]
    B -->|Unclear Safety signal| E[Commit restricted item with reason needs_review]
    B -->|No Safety signal| F[Ordinary Support routing]
    E --> G[Assigned Safety Admin opens the case]
    G --> H{Still unclassified and eligible?}
    H -->|Yes| I[Local MiniLM and Random Forest]
    H -->|No| J[Review without a suggestion]
    I -->|Score ≥ SAFETY_THRESHOLD and margin ≥ SAFETY_MARGIN| K[Display a read-only suggestion]
    I -->|Insufficient evidence or unavailable| J
    K --> L[Admin reviews evidence and selects severity]
    J --> L
    L --> M[Recheck permissions and version, then audit the change]
```

The diagram follows the intake and reviewer paths. A separate background worker can flag a non-S1 report for additional review after commit. It cannot delay initial routing.

## 1. Initial severity and deadlines

The [triage rules](../../../../backend/app/services/tickets/triage.py) check current danger before considering the submitted category. The [intake service](../../../../backend/app/services/tickets/intake.py) verifies trip completion or ownership of a prior Safety report when relevant. A rider-supplied reference alone cannot establish either fact.

| Initial result | Example | Routing target | Human review target |
| --- | --- | --- | --- |
| S1 | Rider cannot exit safely now | Within 60 seconds | Immediate follow-up, with acknowledgement recorded separately |
| S2 | Serious past harm and the rider is now safe | 5 minutes | 15 minutes |
| S3 | Concerning driving on a completed trip without signs of serious harm | 15 minutes | 4 hours |
| S4 | Clear follow-up on an earlier Safety report with no new risk | 15 minutes | 24 hours |
| Awaiting classification | Safety concern with insufficient information for S1–S4 | Restricted queue at intake | Human classification required |

Targets run from server validation. Only the S1 routing deadline is the assignment’s 60-second requirement. The other deadlines follow the prototype policy. A clear text-only S4 follow-up can remain unlinked. When a supplied reference fails ownership verification, intake keeps the case restricted for review.

The [Grafana Safety SLA charts](../../../MONITORING.md#track-safety-deadlines) plot measured routing and human response times by severity with target lines, plus the age of the oldest report awaiting human action.

## 2. Why the reviewer sees a Random Forest suggestion

The [offline comparison](../RHC-029-ai-quality-evaluation/README.md#offline-decision-tree-comparison--16-december-2026) evaluated a single depth-limited Decision Tree and a Random Forest. Both used the same four input groups. The table shows the MiniLM variants on the 60 human-labelled SV3 development cases.

| Method | Exact severity | S1 recognised | False S1 escalations |
| --- | ---: | ---: | ---: |
| Decision Tree with MiniLM | 38/60 | 8/14 | 11 |
| Random Forest with MiniLM | 55/60 | 12/14 | 1 |
| Intake rules | 60/60 | 14/14 | 0 |

The forest performed better than the single tree but missed two critical reports in this comparison. The rules had already been refined using these examples. Their score measures regression performance on familiar cases. **None of the 60 cases qualified for a reviewer suggestion**, so this comparison cannot measure the benefit of suggestions in live review.

### Training and export

The [offline evaluator](../../../../scripts/evaluation/evaluate_safety_random_forest.py) trains 400 trees with class balancing per bootstrap sample. It checks for overlapping case IDs, filters duplicate and conflicting examples and requires training examples for all four levels. The protected SV2 experiment trained on archived examples and two human-reviewed SV3 batches while holding out SV2. The trained model is exported as numeric arrays and feature names in a private local file at `.runtime/safety-hybrid/forest.npz`.

The [local scorer](../../../../backend/app/services/tickets/severity_suggestion.py) reconstructs four input groups.

| Input | Runtime preparation |
| --- | --- |
| Description | Remove contact and reference patterns, retain approved Safety vocabulary and basic punctuation, then encode locally with MiniLM into 384 values. |
| Rider answers | Encode structured indicators while preserving unknown values. |
| Verified completed trip | Check ownership and completion against server records and report timing. |
| Prior Safety receipt | Check that the earlier restricted ticket belongs to the same rider, is still available and differs from the current ticket. |

The runtime uses NumPy to traverse the exported trees and average their class scores. It does not train on live reports. The class scores are uncalibrated and should not be interpreted as the probability that a recommendation is correct.

## 3. When the suggestion appears

The [Admin Workbench](../../../../frontend/src/workbench/AdminTickets.tsx) requests `GET /safety/{ticket_id}/severity-suggestion`. The [API](../../../../backend/app/routers/tickets/safety.py) checks the current session, Safety permissions, assignment and case state. Both conditions must hold.

- The stored severity is blank.
- The queue reason is exactly `needs_review`.

### How the two score checks work

The [reviewer](../../../../backend/app/services/tickets/severity_suggestion.py#L113-L119) sorts the four class scores from highest to lowest. It suggests the leading severity only when **both** checks pass.

1. **Score** — the highest score must be at least `SAFETY_THRESHOLD` (default 0.60).
2. **Margin** — subtract the second-highest score from the highest. The difference must be at least `SAFETY_MARGIN` (default 0.15).

| S1 | S2 | S3 | S4 | Margin calculation | Reviewer result |
| ---: | ---: | ---: | ---: | --- | --- |
| 0.05 | 0.10 | 0.75 | 0.10 | 0.75 − 0.10 = 0.65 | Suggest S3 |
| 0.10 | 0.25 | 0.55 | 0.10 | 0.55 − 0.25 = 0.30 | Abstain because 0.55 is below 0.60 |
| 0.00 | 0.40 | 0.60 | 0.00 | 0.60 − 0.40 = 0.20 | Suggest S3 at the score threshold |

These illustrative inputs were checked against `review_suggestion()`. The second row shows why a wide lead alone is insufficient.

**Can the margin check reject a score that passes the first check?** At the default cutoff, no. A lower configured cutoff can make the margin decisive. All 8,016 leaves in the locally verified export had nonnegative scores summing to 1. Averaging those scores preserves that total. If the leader scores 0.60, the other three classes share 0.40, so the runner-up can score at most 0.40. The smallest possible margin is therefore **0.60 − 0.40 = 0.20**. A higher leading score only widens that minimum. The default 0.15 margin therefore excludes no additional suggestions at 0.60.

The scorer abstains if either check fails, the filtered text is empty, the scorer is busy or a local model is unavailable. The API checks the evidence again before returning the result. Reading a suggestion never writes a severity or changes the deadline.

**[Recorded replay at the dedicated 0.60 cutoff](README.md#safety-threshold-comparison).** The 0.630 score qualifies at 0.60 and falls short at 0.70. In the [protected SV2 replay](../RHC-029-ai-quality-evaluation/README.md#local-reviewer-rollout--16-december-2026), two of 100 reports were eligible. One received an S3 suggestion with a score of 0.630 and a margin of 0.435. The other received no suggestion. Both stored severities stayed blank. The rules matched 98/100 draft labels and the standalone protected forest matched 83/100. The reported 99/100 assumes a reviewer accepted the one correct suggestion. It is a simulation against draft labels.

## 4. What the Admin and the advisory worker can change

The assigned Safety Admin can set or correct a level using `POST /safety/{ticket_id}/severity`. The request includes the chosen level, reason, expected severity and expected version. A stale edit returns HTTP 409. Saving an unchanged level returns HTTP 422. A successful edit records the actor, time, previous level, new level and reason. It changes the current priority and review target while preserving the original routing evidence. Acknowledgement remains a separate action.

The [Safety advisory worker](../../../../backend/app/agents/safety.py) has a different purpose. It can screen pending non-S1 reports after commit using configured model assistance. A flagged Support case can enter the restricted queue with reason `advisory_review`. That reason excludes the case from the single-ticket suggestion path even with blank severity. S1 intake never needs the worker, MiniLM, Random Forest, an LLM or MCP to deliver the initial receipt.

### When a batch can save severity

**Reclassify all review severity** calls the [batch endpoint](../../../../backend/app/routers/tickets/safety.py) for accessible unclassified cases in the selected region, including advisory flags. Existing S1–S4 decisions stay intact. Rules take priority. For unresolved cases the batch can save a qualifying model result without a separate confirmation for each ticket. An uncertain or unavailable prediction leaves the case in Review.

Before writing, the server checks access and compares the evidence with the snapshot used for classification. It skips stale results and audits each change. Original receipt, routing deadline and acknowledgement stay intact. See the [reviewer controls](../../../reference/RIDER_REPORTS_AND_SAFETY.md).

## Verification and limits

**17 December 2026 · 139 tests passed locally.** The [review tests](../../../../tests/tickets/test_safety_review.py) cover suggestion privacy, abstention, assignment and manual changes. The [intake tests](../../../../tests/tickets/test_intake.py) and [outage drills](../../../../tests/drills/test_outages.py) cover durable delivery and dependency failures.

```sh
PYTHONPATH=backend LANGSMITH_MONITORING=false backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/tickets/test_intake.py tests/tickets/test_triage.py tests/tickets/test_safety_review.py tests/drills/test_outages.py -q -W error --tb=short
```

The model scores above come from the recorded development experiments. This documentation check did not retrain the models, call live providers or measure reviewer decisions on unseen cases.
