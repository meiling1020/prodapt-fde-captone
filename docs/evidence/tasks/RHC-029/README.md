# RHC-029 · Quality evaluation

**Release gate blocked.** The archived safety cohort scored **67/100** against the 90/100 target. The fresh cohort still needs independent labels. Policy answers and live OpenAI and local SLM runs remain untested. [PRD §10](../../../PRD.md#10-ai-quality-and-evaluation) · [RHC-028 dependency blocker](../RHC-028/README.md#release-blocker)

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

Use the [blank review worksheet](safety-v2-review.csv) and the [BR-08 rubric](../../../PRD.md#63-safety-triage). Save a separate copy and fill only `confirmed_severity`. Leave cases with insufficient evidence blank and flag their IDs for adjudication. The gate requires 25 independently reviewed cases per severity, at least 90 correct classifications and all 25 S1 receipts within 60 seconds of validation.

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
