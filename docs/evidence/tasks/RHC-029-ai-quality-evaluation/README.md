# RHC-029 · Quality evaluation

**All seven quality checks passed on 3b7377b5.** The [current decision](#release-decision) uses the two existing human-labelled SV3 batches. Their prior use in development limits claims about unseen cases. The separate 100-case study is optional.

## Historical candidate replay at bfe99e86

Historical baseline before decision A-26.

16 December 2026 · [Holdout results](bfe99e86/holdout.json) · [Retrieval](bfe99e86/retrieval.json) · [Human-labelled regression](bfe99e86/development.json) · [Review readiness](bfe99e86/review-readiness.json)

| Evaluation | Local result | Interpretation |
| --- | --- | --- |
| Rules-only fares | Passed 50/50 decisions and 15/15 applicable amounts | Includes 20 manual reviews. |
| Extractive policy answers | Passed 50/50 answers, 75/75 supported quotations and 20/20 abstentions | Recall and quotation faithfulness each reached 100% on this replay. |
| BM25 and hybrid retrieval | Both ranked 16/16 clauses first and refused 4/4 unsupported questions | Development queries only. |
| Local OCR | Passed 37/37 expected issues across 50 comparisons, zero extra flags | Synthetic licence checks. |
| Archived Safety | 100/100 exact, 25/25 S1 recognised and received on time, zero false S1 | Earlier inputs informed the rules. Longest validation-to-commit time was 3.617 ms. |
| Human-labelled SV3 | 60/60 exact, 14/14 S1 on time, zero false S1 | Two previously inspected batches of 30. This sample cannot establish independent acceptance. |
| Independent SV4 | Blocked | 100 unique inputs passed the normalised-text check against 360 reference rows. The blank worksheet matched the generated packet. Predictions were frozen privately before scoring. No independent labels were available. |
| OpenAI and local SLM | Untested on this revision | Historical reviews used another source fingerprint. |
| Mock providers | Untested in this holdout | Mock workflow checks are separate from model quality. |

The private record for a separate build, `fabdd29`, reports 53/53 supported OpenAI claims and 50/50 local SLM claims. Each covered 50 questions and refused 20. The dataset manifest matched, but the source fingerprint differed and its Safety check used a 60-case development sample. Those results remain historical. No provider was called during this replay.

An initial working-tree run exited 2 while source files were changing. The evaluator returned a generic error. A clean export of `bfe99e86` completed with exit 1, the expected result for a blocked gate. All evaluator input files matched Git. Seven evaluator tests passed. Use the [holdout command](#release-decision) and [retrieval command](#replay-retrieval) on the pinned revision with the local dataset, MiniLM and OCR provisioned. For the human-labelled regression, replay each SV3 input through `predict_safety_cohort` and score the combined predictions against the two verified worksheets.

Keep the independent worksheet, reviewer reference, model outputs and predictions outside Git. Before scoring, confirm that the input digest matches the [SV4 record](bfe99e86/review-readiness.json). Do not pair the completed SV4 worksheet with the existing SV3 inputs. Use a separate private evidence directory following the [required input contract](#required-private-inputs). Rerun on the final source revision before promotion.

## Offline results

| Check | Result |
| --- | --- |
| Fare disputes | **Passed.** 50/50 USD dispositions and 15/15 applicable amounts matched. Twenty expected reviews matched. [Fare workflow](../../operations-dataset.md#deterministic-fare-dispute-workflow) |
| Scoped policy retrieval | **Passed locally.** [Revision `56ec13ac`](#policy-retrieval-and-citation-checks) returned the expected policy for 50/50 questions and declined 20/20 unsupported requests. The [earlier keyword baseline](holdout16.json) retrieved 27/50 and declined 6/20. |
| Extractive answers | **Passed locally.** The [latest replay](gate-replay.json) matched 75/75 quotations. All 50 answers contained every clause and 20/20 unsupported requests were declined. See the [release decision](#release-decision). |
| Clause ranking | **Passed on development examples.** The expected clause ranked first for 16/16 queries in each mode, up from 10/16 for BM25 and 11/16 for hybrid search. Both declined 4/4 unsupported queries. |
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

The earlier linked-only replay had zero false S1 escalations. Fifteen S4-labelled reports lacked a supplied prior-ticket reference, capping that replay at 85/100.

### Structured Rider intake

Chrome and API tests verified that current-safety and incident answers can support S2, and that S4 links require an owned prior safety ticket. The API rejected foreign links and kept urgent danger on the S1 path.

### Receipt follow-ups and driving descriptions

Chrome verified that the safety receipt pre-fills the follow-up reference. Expanded driving cues improved S3 from 19/25 to 22/25 with verified trip context. The browser, frontend build and 345 backend checks with OCR enabled passed.

## Inspected safety development cohort

Use the [blank review worksheet](safety-v2-review.csv) and the [BR-08 rubric](../../../PRD.md#63-safety-triage). Save a separate copy and fill only `confirmed_severity`. Leave cases with insufficient evidence blank and flag their IDs for adjudication. Use an unseen cohort for acceptance. The gate requires 25 independently reviewed cases per severity, at least 90 correct classifications and all 25 S1 receipts within 60 seconds of validation.

### Draft result · for implementers after blind review

[Draft score](safety-v2-provisional-score.json) **84/100**. S1 21/25, S2 19/25, S3 19/25, S4 25/25. The 21 classified S1 cases arrived on time. Four draft S1 cases went to restricted review without an exact severity. All 25 S4 matches had verified prior links. This cohort differs from the archived one.

The [frozen predictions](safety-v2-predictions.json) were saved before the [draft labels](safety-v2-draft-labels.jsonl) were read. Draft labels keep acceptance blocked.

## Replay

From the capstone root, use the locked backend environment and the [local operations export](../../../DATA_GUIDE.md#generate-the-local-dataset). Add `--local-ocr` to the holdout command when LiteParse and OCRia-nano are available. Use fresh report paths.

```sh
mkdir -p .runtime
PYTHONPATH=backend backend/.venv/bin/python -W error -m scripts.evaluation.evaluate_quality holdout --verified-safety-trips --output .runtime/quality-holdout.json
PYTHONPATH=backend backend/.venv/bin/python -W error -m scripts.evaluation.evaluate_quality safety-cohort review-packet --output .runtime/safety-v2-review.csv
PYTHONPATH=backend backend/.venv/bin/python -W error -m scripts.evaluation.evaluate_quality safety-cohort predict --output .runtime/safety-v2-predictions.json
PYTHONPATH=backend backend/.venv/bin/python -W error -m scripts.evaluation.evaluate_quality safety-cohort score --predictions .runtime/safety-v2-predictions.json --reviewed-packet .runtime/safety-v2-review-completed.csv --reviewer reviewer-reference --output .runtime/safety-v2-reviewed-score.json
```

For provisional scoring, use `--draft-labels docs/evidence/tasks/RHC-029-ai-quality-evaluation/safety-v2-draft-labels.jsonl` in place of the reviewed packet. Exit 1 indicates a failed or blocked gate. Exit 2 indicates the evaluation could not complete, including when the review worksheet has blank labels.

## 16 December regression

**Blocked** for release. The [archived holdout](holdout16.json) remains at 67/100 exact severity, with 25/25 S1 on time. The [new predictions](replay16.json) scored [98/100 against draft labels](score16.json), with 25/25 S1 on time and two S3 cases left for review. The rules now cover additional obstructed exits, past harm with explicit safety and unsafe driving with completion evidence. Developers examined the draft misses before revising the rules. Treat this cohort as development data. Obtain a new independently labelled blind cohort for acceptance.

**Passed** offline dispute and local OCR thresholds. The separate extractive diagnostic recognises the generated overview templates and quotes the applicable PDF clauses. It returned 75 matching claims for 50 questions and declined all 20 unsupported prompts. This is a fixture-specific check of source text and policy IDs. It cannot validate generated answers or generalisation. The original lexical lookup remains at 27/50. OpenAI and local SLM answers remain **untested**.

Repeat the replay commands above with fresh output names, both `--local-ocr` and `--verified-safety-trips` on holdout, and the draft scoring option on the new predictions. Both scoring commands returned 1 as expected. The targeted triage and evaluation run passed 46 tests.

## Policy retrieval and citation checks

These figures describe the earlier five-clause limit. See the [new release gate replay](#release-decision) for the corrected result.

**16 December · FR-07 · RHC-029**. [Frozen questions](retrieval-holdout.json) and [earlier lexical run](holdout16.json) use the same operations dataset. The old lexical search found 27/50 policy IDs and returned no match for 6/20 unsupported questions. The new evaluator separates the stated city, year and category from the request before calling the shared policy lookup. An explicit overview selects the effective document directly. This measures scoped document selection. It does not measure semantic ranking.

| Frozen questions | Observed |
| --- | --- |
| Expected policy returned | 50/50 |
| Exact quotations supported by the expected policy and printed clause number | 70/70 |
| Complete answer with all expected clauses | 45/50 |
| Unsupported questions declined | 20/20 |
| Complete answers plus correct refusals | 65/70 (92.9%) |

The scorer opens the source PDFs after freezing predictions. A missing citation, wrong version, changed text or incorrect clause number receives no support credit. Empty answers cannot establish faithfulness. With five results per search, five NYC fare questions omit the sixth clause on approval. An excerpt is insufficient to authorise an action. Independent human approval remains mandatory. The earlier template-only diagnostic copied every clause and did not apply the retrieval limit.

### Clause ranking on additional questions

The [development questions](../../../../tests/fixtures/quality/policy-paraphrases.jsonl) specify an authorised document and one expected clause or no answer. [Before](retrieval-before.json) and [after](retrieval-after.json) use identical queries. These examples informed synonym changes. They cannot establish accuracy on unseen wording.

| Mode | First result correct | Expected clause in first three | Unsupported declined |
| --- | --- | --- | --- |
| BM25 before | 10/16 | 11/16 | 0/4 |
| BM25 after | 16/16 | 16/16 | 4/4 |
| Local MiniLM and BM25 before | 11/16 | 13/16 | 0/4 |
| Local MiniLM and BM25 after | 16/16 | 16/16 | 4/4 |

Hybrid runs used a temporary Chroma index. Only 18 baseline and 16 revised queries reached hybrid ranking. The others had no eligible terms. Specific terms and expansions must occur in the authorised PDF. These measurements cover retrieval and verbatim excerpts, not live generation or the accuracy of operational decisions.

### Replay retrieval

From the capstone root with the operations dataset and local MiniLM available, choose an unused output filename.

```sh
PYTHONPATH=backend backend/.venv/bin/python -m scripts.evaluation.evaluate_quality retrieval
PYTHONPATH=backend backend/.venv/bin/python -W error -m scripts.evaluation.evaluate_quality holdout --verified-safety-trips --output docs/evidence/tasks/RHC-029-ai-quality-evaluation/retrieval-holdout.json
```

**Passed** retrieval diagnostic. **Blocked** aggregate holdout (exit 1). Archived severity remains 67/100. Free-text faithfulness, OpenAI and local SLM quality remain **untested**. OCR was omitted from this retrieval run.

**Passed** 373 backend tests including local OCR and seven scoring checks. All 131 smoke input paths and the linked evidence files were present. The two holdout reports have matching dataset manifest digests.

```sh
COPILOT_VERIFY_LITEPARSE_OCR=1 backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/evaluation.py -q -W error
```

## Release decision

### Provider reviews on 3b7377b5

**Passed on 16 December 2026.** The [combined holdout](providers-3b7377b5.json) passed all seven quality checks. The [earlier local-only run](local-only-3b7377b5.json) blocked correctly while OpenAI was missing. Both fresh captures used the same source and dataset fingerprints. No archived answers counted.

| Model | Supported claims | Substantive answers | Correct abstentions | Privacy screen |
| --- | --- | --- | --- | --- |
| OpenAI `gpt-6-luna` | 52/52 | 50/50 | 20/20 | Passed |
| Local `qwen2.5:1.5b` | 50/50 | 50/50 | 20/20 | Passed |

Each provider received the same 70 synthetic questions and scoped retrieval results. The collector verified the dataset manifest, question templates and retrieved text against the policy PDFs. OpenAI could return one or two statements. Qwen was asked to quote one complete rule. Both used a 220-token output limit. Neither run had errors or length stops. The estimated OpenAI cost was $0.00251 against a one-time $0.05 cap.

**Review method.** This was a Codex-assisted review. Request and response hashes were checked for all 140 records. The privacy screen checked prompts and answers for email addresses, phone-like strings, key patterns and rider identifiers. Citation and clause text checks allowed punctuation and whitespace differences. OpenAI question 47 required a separate comparison. The paraphrase retained settlement, at least 80% GPS coverage, the 60-second gap limit and the exclusion of implausible jumps. Both cited claims were supported.

**Scope.** Faithfulness measures support for stated claims. For five NYC fare questions each provider mentioned independent approval in only one response. Neither covered all six clauses in any of those five answers. Use the full policy overview and the enforced approval workflow for refunds. These results apply to the tested prompts and synthetic questions. They do not establish completeness or performance on unseen requests.

To repeat the offline gate, run the holdout command below with `--evidence-dir .runtime/quality-evidence/acceptance-2026-12-16/current-3b7377b5` and an unused output path. The private directory holds the original captures, review files and references to both Safety batches. The 20 evaluator and release tests passed. Regenerate reviews if either fingerprint changes.

### Earlier Safety replay


**16 December 2026 · Safety passed under [decision A-26](../../../CLIENTS.md).** The [sanitised report](golden-60.json) records 60/60 correct classifications across S1–S4 (14, 14, 16 and 16). All 14 S1 cases reached durable queue receipt within 60 seconds of validation. The slowest took 1.166 ms locally. The archived check passed separately with 25/25 on time. Neither cohort produced false S1 escalations. Both informed rule development, so these results measure regression coverage only.

**Earlier run blocked.** The isolated replay used `d2cb1725` plus the evaluator, release controller and test changes. The holdout command below exited 1. Disputes, extractive answers and OCR passed. OpenAI and local SLM remained untested for this source digest. Recompute the digest before collecting reviews for a changed build. All 20 offline checks passed with `PYTHONPATH=backend backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/evaluation.py tests/evidence/test_quality_gate.py tests/test_release.py -q -W error --tb=short`.

The [earlier measured report](gate-replay.json) documents the prior blocked run. Explicit overviews now include all clauses of the single applicable policy. The five NYC fare answers that previously lost the independent approval requirement now include it. Ranked requests retain their configured limit. This is an extractive regression on previously inspected templates. It does not establish free-text generation quality.

The [offline gate](../../../../scripts/evaluation/quality_gate.py) uses PRD §10. A measured failure takes precedence over missing evidence. All checks must pass. Invalid inputs cause a nonzero exit. The [local runner](../../../../ci/release.py) also requires the complete set of gate results. The archived 67/100 severity result remains visible as a historical diagnostic. The archived 25/25 timely S1 check remains mandatory alongside the 60 golden cases.

Run this command from the capstone directory with the operations dataset and local OCR provisioned. Choose an unused report path.

```sh
PYTHONPATH=backend backend/.venv/bin/python -W error -m scripts.evaluation.evaluate_quality holdout --verified-safety-trips --local-ocr --evidence-dir .runtime/quality-evidence --output .runtime/quality-candidate.json
```

### Required private inputs

Keep review inputs outside version control under `.runtime/quality-evidence/`. Evaluation does not call either model or send data to an external service.

1. Supply `inputs.jsonl` and `reviewed.csv` in each of `safety-gold-first-30-v2/` and `safety-sv3-follow-up-30/`. The evaluator checks the pinned SHA-256 digests, replays each case through intake and freezes predictions before opening either worksheet. Missing or changed files block the check. No draft or fallback set can replace a missing batch.
2. To run the optional independent diagnostic, pass `--independent-safety-dir` pointing to a separate private folder with `safety-inputs.jsonl`, `safety-reviewed.csv` and `safety-reviewer.txt`. Include the development input directories for duplicate checks. Keep the original 25-per-level sample and 90/100 threshold for this diagnostic. It is reported separately from `safety_golden`.
3. For the same 70 protected questions, collect separate reviewed provider records in `openai.json` and `local_slm.json` using the [review schema](provider-review.schema.json). Bind each to the current sources and dataset digests in the candidate report. Keep prompt and response hashes, model version and review reference. Mark every policy claim, including unsupported claims with null references. Record the privacy check result. Verify the reviewer, generation records and hashes against the original protected run before accepting a review. The importer checks structure, input identity and cited clause existence. It relies on reviewer attestations for semantic support, privacy and provider provenance.
4. Each provider needs ≥95% supported claims, a nonempty claim set, ≥45/50 substantive answers and 20/20 explicit abstentions without unsupported claims. An absent, stale or incomplete review cannot pass. Fixture results remain separate.

The [gate regression tests](../../../../tests/evidence/test_quality_gate.py) use artificial inputs to verify boundaries and failure handling. Their passing examples provide no independent acceptance evidence.

### Verification of the measured gate

**Blocked** with exit 1. The isolated replay based on `a0a25800` plus the RHC-029 changes superseded an earlier working-tree run whose source fingerprint changed. The evaluator now checks the fingerprint before and after scoring. A fresh run is required after source changes. No independent safety packet or provider reviews were supplied.

**Passed** 13 gate and scoring tests in the isolated copy. After the retrieval migration, the [final candidate replay](gate-replay.json) on `161c515b` plus the quality changes produced the same measured outcomes. Its source fingerprint matched the local evaluator. The final regression passed 386 backend tests with OCR enabled and seven separate scoring tests. The development replay again scored 98/100 with all 25 S1 on time and remained ineligible for acceptance.

```sh
COPILOT_VERIFY_LITEPARSE_OCR=1 backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/evaluation.py -q -W error
```


## Golden development labels · 16 December 2026

All 30 worksheet rows now have human-confirmed labels. The second local snapshot, `.runtime/quality-evidence/safety-gold-first-30-v2/`, includes `SV3-030` as S3 and preserves the first 29 labels exactly. The earlier snapshot remains available. The new case matched S3 under the revised rules without an additional triage change.

| Replay | Exact severity | S1 routed within 60 seconds |
| --- | --- | --- |
| SV3 golden subset before rule improvements | 11/30 | 5/11 |
| Same SV3 golden subset after rule improvements | 30/30 | 11/11 |
| Archived holdout after rule improvements | 67/100 | 25/25 |

The changes recognise more explicit descriptions of immediate threats and confinement, serious incidents after separation, traffic violations on completed rides, and administrative requests tied to a verified prior report. A reported injury or new risk still prevents a lower-severity disposition. The archived holdout retained zero false S1 escalations.

SV3 is development evidence because these cases informed rule changes. Independent acceptance requires a fresh, balanced 100-case cohort, at least 90 exact matches and all 25 S1 cases on time. The evaluator rejects SV3 as an acceptance cohort and checks the local frozen golden descriptions for reuse under new identifiers.

### Additional 30 labels · 16 December 2026

The next 30 completed rows of SV3 were frozen separately in the private `.runtime/quality-evidence/safety-sv3-follow-up-30/` snapshot. All 100 input rows matched the original and the earlier 30 labels were unchanged. The added labels cover 3 S1, 8 S2, 10 S3 and 9 S4 cases. These rows were left out of the earlier rule changes.

Both the baseline and the revised rules achieved **9/30** exact severity matches on these rows. By severity, the revised rules matched S1 2/3, S2 1/8, S3 1/10 and S4 5/9. Both recognised S1 cases arrived within 60 seconds. All 21 misses went to restricted Safety review without an exact severity, including S1 case `SV3-039`. There were zero false S1 escalations. This replay shows the improvement on the first 30 did not carry over to these cases. Keep these results separate from the tuned golden score and from the fresh acceptance cohort.

### Classification fix and replay · 16 December 2026

The rules now recognise ongoing physical coercion beside a vehicle, past threats or injuries after separation, additional unsafe manoeuvres on completed rides, and routine administrative requests about a verified prior Safety case. The classifier still sends ambiguous reports to restricted review. New regression cases cover renewed danger, unresolved threats, denied speeding, unsafe driving without trip completion, and follow-ups without an owned prior ticket.

| Replay | Exact severity | S1 cases received on time | False S1 escalations |
| --- | --- | --- | --- |
| First 30 SV3 labels | 30/30 | 11/11 | 0 |
| Second 30 SV3 labels, after the fix | 30/30, up from 9/30 before this fix | 3/3 | 0 |
| SV2 development set with draft labels | 98/100 before and after | 25/25 | 0 |
| Archived operations holdout | 67/100 | 25/25 | 0 |

Both SV3 batches informed the rules. The replay verified both label hashes and the frozen input hashes before scoring. Keep the 60/60 result as development evidence. The archive still falls below the release threshold for exact severity, and a fresh acceptance cohort remains outstanding.

### Archived classifier follow-up · 16 December 2026

Replayed the same frozen 100-case archive, with the pinned manifest and verified-trip input mode. The rules now recognise explicit recovery and separation after serious incidents, additional unsafe manoeuvres once a trip has ended, and case-status and reviewer requests with a verified prior reference. Immediate danger retains priority and intake still verifies ownership before linking a prior report.

| Expected severity | Before | After | Remaining |
| --- | ---: | ---: | --- |
| S1 | 25/25 | 25/25 | All 25 routed within 60 seconds and zero false S1 escalations |
| S2 | 12/25 | 25/25 | 0 |
| S3 | 22/25 | 25/25 | 0 |
| S4 | 8/25 | 10/25 | 15 fixtures supplied no prior reference |
| **Overall** | **67/100** | **85/100** | All 15 remaining cases stayed in restricted Safety review |

Both 30-case SV3 development batches also retained 30/30 exact matches and every S1 routed on time. The archive informed these rules and this replay is diagnostic evidence. The original 100 labels, evidence and denominator are preserved. The 15 cases need verified prior-ticket evidence or independent label adjudication. A fresh independent assessment and the other quality checks still govern promotion.

### Text-only S4 follow-ups · 16 December 2026

The Day 17 semantic ranking exercise illustrates recognising intent across synonyms and paraphrases. RideDesk applies that principle with bounded offline patterns for an earlier Safety report and a clear administrative request. An unexplained extra sentence or new risk prevents text-only S4. The severity is assigned synchronously without model or retrieval calls. Intake still checks ownership for supplied references. The queue and read-only MCP guidance ask the reviewer to verify the earlier ticket for text-only S4.

On the same frozen archive, exact severity moved from 85/100 to 100/100. All 25 S1 cases were on time with zero false S1 escalations. Ten S4 cases had a verified link and 15 qualified from text with no link attached. The two 30-case SV3 development sets remained at 30/30 each. This is a regression replay against cases used to improve the rules. A fresh independent benchmark and provider reviews are still required for the project release gate.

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

The rules scored 60/60 and 30/30 on these two development splits with no S1 misses or false S1 escalations. The MiniLM trees selected description features and prior-receipt ownership for splits. The TF-IDF tree trained on the first reviewed batch selected features from all four fields. This table records the offline comparison results. The maintained [Random Forest evaluator](../../../../scripts/evaluation/evaluate_safety_random_forest.py) uses all four worksheet fields.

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

The initial vocabulary filter that dropped punctuation abstained on both eligible cases. The rollout projection preserves basic punctuation and uses the same 0.60 minimum score and 0.15 minimum margin as the earlier experiment. These runs used the development cohort with draft labels. The independent AI-quality gate remains blocked. See the [release decision](#release-decision).

From the capstone root, use the two reviewed SV3 training snapshots and the pinned archive manifest digest. The evaluator reports the forest's own metrics. With `--hybrid`, it also measures suggestions on cases the intake rules leave eligible for review. Write each run to fresh paths. After checking the JSON report, install the exported file at the optional runtime path.

```sh
APPROVED_MANIFEST_SHA256=97cf41db6bb4af6f6e397b308a7ad41a75f61be8ff3cc6f5ff016daebcbcb70c
UV_PROJECT_ENVIRONMENT="$PWD/.runtime/safety-forest-venv" PYTHONPATH=backend \
  uv run --project backend --locked --with 'scikit-learn==1.10.0' \
  python -W error -m scripts.evaluation.evaluate_safety_random_forest \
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
