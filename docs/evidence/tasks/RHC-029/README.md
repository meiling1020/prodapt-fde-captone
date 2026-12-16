# RHC-029 · Quality evaluation

**Release gate blocked.** The [60-case golden regression](../RHC-030/ai-quality.md#safety-evidence) is the required Safety severity check. The release still needs completed OpenAI and local SLM reviews and a signed attestation. [PRD §10](../../../PRD.md#10-ai-quality-and-evaluation) · [RHC-028 dependency blocker](../RHC-028/README.md#release-blocker)

## Offline results

| Check | Result |
| --- | --- |
| Fare disputes | **Passed.** 50/50 USD dispositions and 15/15 applicable amounts matched. Twenty expected reviews matched. [Fare workflow](../../operations-dataset.md#deterministic-fare-dispute-workflow) |
| Policy retrieval | **Failed.** The expected policy was retrieved for 27/50 answerable prompts. Six of 20 unsupported prompts had no match. |
| Licence issue precision | **Passed.** Local OCR correctly flagged all 37 expected issues across 50 synthetic licence comparisons. |

The [archived reports](archived-results.json) preserve all five original reports with their filenames and SHA-256 checksums. The initial run records the January 2026 operations export and fixture checksums. Live model quality, production licence accuracy and performance under load remain untested.

## Safety severity follow-up

| Archived cohort replay | Exact severity | S1 received on time |
| --- | ---: | ---: |
| Original rules | 53/100 | 25/25 |
| Revised rules, same inputs | 57/100 | 25/25 |
| Verified trip context | 64/100 | 25/25 |
| Structured intake replay | 64/100 | 25/25 |
| Receipt follow-up and driving cues | 67/100 | 25/25 |

The latest archived replay had zero false S1 escalations. Fifteen S4-labelled reports lacked an owned prior-ticket link, capping the cohort at 85/100 under BR-08.

### Structured Rider intake

Chrome and API tests verified that current-safety and incident answers can support S2, and that S4 links require an owned prior safety ticket. The API rejected foreign links and kept urgent danger on the S1 path.

### Receipt follow-ups and driving descriptions

Chrome verified that the safety receipt pre-fills the follow-up reference. Expanded driving cues improved S3 from 19/25 to 22/25 with verified trip context. The browser, frontend build and 345 backend checks with OCR enabled passed.

## Fresh safety review cohort

Use the [blank review worksheet](safety-v2-review.csv) and the [BR-08 rubric](../../../PRD.md#63-safety-triage). Save a separate copy and fill only `confirmed_severity`. Leave cases with insufficient evidence blank and flag their IDs for adjudication. The separate independent cohort diagnostic expects 25 reviewed cases per severity. The release check now uses the frozen 60-case golden set described in [RHC-030](../RHC-030/ai-quality.md#safety-evidence).

### Draft result · for implementers after blind review

[Draft score](safety-v2-provisional-score.json) **84/100**. S1 21/25, S2 19/25, S3 19/25, S4 25/25. The 21 classified S1 cases arrived on time. Four draft S1 cases went to restricted review without an exact severity. All 25 S4 matches had verified prior links. This cohort differs from the archived one.

The [frozen predictions](safety-v2-predictions.json) were saved before the [draft labels](safety-v2-draft-labels.jsonl) were read. Draft labels keep acceptance blocked.

## Replay

From the capstone root, use the locked backend environment and the [local operations export](../../../DATA_GUIDE.md#generate-the-local-dataset). Add `--local-ocr` to the holdout command when LiteParse and OCRia-nano are available. Use fresh report paths.

```sh
mkdir -p .runtime
PYTHONPATH=backend backend/.venv/bin/python -W error -m scripts.evaluate_quality holdout --verified-safety-trips --output .runtime/quality-holdout.json
PYTHONPATH=backend backend/.venv/bin/python -W error -m scripts.evaluate_quality safety-cohort review-packet --output .runtime/safety-v2-review.csv
PYTHONPATH=backend backend/.venv/bin/python -W error -m scripts.evaluate_quality safety-cohort predict --output .runtime/safety-v2-predictions.json
PYTHONPATH=backend backend/.venv/bin/python -W error -m scripts.evaluate_quality safety-cohort score --predictions docs/evidence/tasks/RHC-029/safety-v2-predictions.json --reviewed-packet .runtime/safety-v2-review-completed.csv --reviewer reviewer-reference --output .runtime/safety-v2-reviewed-score.json
```

For provisional scoring, use `--draft-labels docs/evidence/tasks/RHC-029/safety-v2-draft-labels.jsonl` in place of the reviewed packet. Exit 1 indicates a failed or blocked gate. Exit 2 indicates the evaluation could not complete, including when the review worksheet has blank labels.

## Recent Safety development evidence

### Offline Random Forest comparison · 16 December 2026

The historical experiment compared the intake rules with a 400-tree Random Forest using either word and character TF-IDF or local MiniLM embeddings. Both forests used the same structured report answers and verified context, with missing answers carried as unknown. Text preprocessing replaced identifiers and numbers with placeholders. The experiment ran offline and left the intake rules in place.

The first split trained on the archived and SV2 draft labels and tested on all 60 human-reviewed SV3 cases. The second added the first 30 reviewed cases to training and scored the second 30 only. After exact deduplication, the two training sets contained 161 and 191 examples. The experiment checked for duplicate or near-duplicate training texts against the held-out inputs and loaded the held-out labels after predicting.

| Test split | Model | Exact | S1 detected | False S1 |
| --- | --- | ---: | ---: | ---: |
| All 60 SV3 | Rules | 60/60 | 14/14 | 0 |
| All 60 SV3 | Random Forest with TF-IDF | 41/60 | 6/14 | 1 |
| All 60 SV3 | Random Forest with MiniLM | 55/60 | 11/14 | 0 |
| Second 30 SV3 | Rules | 30/30 | 3/3 | 0 |
| Second 30 SV3 | Random Forest with TF-IDF | 19/30 | 3/3 | 8 |
| Second 30 SV3 | Random Forest with MiniLM | 24/30 | 2/3 | 3 |

The rules had already been refined on both SV3 batches, so their perfect score is development evidence. The split measured predictions and did not exercise live queue timing for the forests. The MiniLM forest was the strongest model on all 60 cases and still missed three S1 reports. The experiment leaves the live classifier and release gate unchanged.

### Offline Decision Tree comparison · 16 December 2026

A single class-balanced Decision Tree with depth limited to six used exactly the four worksheet inputs. The description used TF-IDF or MiniLM. Rider answers used one-hot values with unknowns retained. Verified trip completion and ownership of a prior receipt were separate inputs. The submitted category, case ID and expected severity were excluded from the features. The report records encoded columns and the columns the fitted estimator selected for splits.

| Test split | Model | Exact | S1 detected | False S1 |
| --- | --- | ---: | ---: | ---: |
| All 60 SV3 | Decision Tree with TF-IDF | 33/60 | 11/14 | 16 |
| All 60 SV3 | Decision Tree with MiniLM | 38/60 | 8/14 | 11 |
| All 60 SV3 | Random Forest with TF-IDF | 44/60 | 9/14 | 1 |
| All 60 SV3 | Random Forest with MiniLM | 55/60 | 12/14 | 1 |
| Second 30 SV3 | Decision Tree with TF-IDF | 19/30 | 3/3 | 5 |
| Second 30 SV3 | Decision Tree with MiniLM | 20/30 | 2/3 | 7 |
| Second 30 SV3 | Random Forest with TF-IDF | 19/30 | 3/3 | 8 |
| Second 30 SV3 | Random Forest with MiniLM | 24/30 | 2/3 | 3 |

The rules scored 60/60 and 30/30 on these two development splits with no S1 misses or false S1 escalations. The MiniLM trees selected description features and prior-receipt ownership for splits. The TF-IDF tree trained on the first reviewed batch selected features from all four fields. This table records the offline comparison results. The maintained [Random Forest evaluator](../../../../scripts/evaluate_safety_random_forest.py) uses all four worksheet fields.

### Rules with Random Forest review suggestions · 16 December 2026

The historical hybrid experiment measured Random Forest suggestions on cases the rules routed to review with severity blank. The leading label needs a mean class score of at least 0.60 and a lead of at least 0.15 over the runner-up. These scores have not been calibrated as probabilities of a correct decision.

| Test set | Rules exact | Forest exact | Eligible for a suggestion | Correct suggestions | Exact if reviewers accepted every suggestion |
| --- | ---: | ---: | ---: | ---: | ---: |
| 60 human-reviewed SV3 cases | 60/60 | 55/60 | 0 | 0 | 60/60 |
| 100 SV2 development cases with draft labels | 98/100 | 91/100 | 2 | 1 | 99/100 |

Both runs used local MiniLM and all four worksheet fields. The SV2 run excluded SV2 from training and trained on archived examples and both SV3 reviewed snapshots. The rules routed all 25 SV2 S1 reports on time with zero false S1 escalations. The forest suggested S3 for one unresolved report with a 0.625 score and abstained on the other at 0.395. The 99/100 result is a simulation against draft labels. Live routing and stored severities continue to come from the rules.

### Local reviewer rollout · 16 December 2026

The assigned Safety Admin can see a read-only suggestion in the ticket detail when the durable queue reason is `needs_review` and severity is blank. The API rechecks the active session, assignment, queue state and evidence before returning it. This implements reviewer assistance within [BR-08 and FR-05](../../../PRD.md#63-safety-triage). Rule-based intake remains responsible for severity, deadlines, prior-case links and routing.

The local forest receives all four worksheet inputs. MiniLM encodes a fixed safety vocabulary projected from the description. Rider answers retain unknown values. Verified trip completion and prior receipt ownership are recomputed from server records. The numeric export contains tree parameters and feature names. Runtime scoring uses NumPy and the existing local MiniLM. Missing assets, low scores and small margins all leave the suggestion blank.

| Protected SV2 development run | Outcome |
| --- | --- |
| Rules and queue receipt | 98/100 exact, all 25 S1 reports on time, zero false S1 escalations |
| Standalone forest | 83/100 exact |
| Restricted reviews | Two eligible, one correct S3 suggestion at 0.630 with a 0.435 margin, one abstention |
| If the reviewer accepted the suggestion | 99/100 against draft labels |
| Export verification | Numeric runtime scores matched scikit-learn on all 100 cases within `1e-12` |
| Authenticated API with the exported model | **Passed.** An isolated SQLite replay returned S3 for SV2-050 and abstained for SV2-060. Both stored severities stayed blank. |
| Regression checks | **Passed.** 45 backend Safety, denial, guardrail and privacy tests, the frontend build and the HTTPS browser workbench check. |

The initial vocabulary filter that dropped punctuation abstained on both eligible cases. The rollout projection preserves basic punctuation and uses the same 0.60 minimum score and 0.15 minimum margin as the earlier experiment. These runs used the development cohort with draft labels. The protected SV2 development scores remain separate from the golden regression and provider review checks. See the [release decision](#release-decision).

From the capstone root, use the two reviewed SV3 training snapshots and the pinned archive manifest digest. The evaluator reports the forest's own metrics. With `--hybrid`, it also measures suggestions on cases the intake rules leave eligible for review. Write each run to fresh paths. After checking the JSON report, install the exported file at the optional runtime path.

```sh
APPROVED_MANIFEST_SHA256=97cf41db6bb4af6f6e397b308a7ad41a75f61be8ff3cc6f5ff016daebcbcb70c
UV_PROJECT_ENVIRONMENT="$PWD/.runtime/safety-forest-venv" PYTHONPATH=backend \
  uv run --project backend --locked --with 'scikit-learn==1.10.0' \
  python -W error -m scripts.evaluate_safety_random_forest \
  --manifest-sha256 "$APPROVED_MANIFEST_SHA256" --draft-sv2-holdout \
  --train-review .runtime/quality-evidence/safety-gold-first-30-v2 \
  --train-review .runtime/quality-evidence/safety-sv3-follow-up-30 \
  --hybrid --minilm \
  --export-advisory .runtime/safety-forest-review/forest.npz \
  --output .runtime/safety-forest-review/evaluation.json

install -d -m 700 .runtime/safety-hybrid
install -m 600 .runtime/safety-forest-review/forest.npz .runtime/safety-hybrid/forest.npz
```

The consolidated retrieval command and its compatibility wrapper produced identical JSON for BM25 and local hybrid retrieval. The standalone Random Forest evaluator reproduced 83/100 exact on the protected SV2 run, one correct suggestion across two eligible reviews, and a byte-identical export of the installed model.
