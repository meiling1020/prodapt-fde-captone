# RHC-029 quality evaluation

**15 December 2026 · Release gate blocked.** The [sanitised report](offline-results.json) records the January 2026 operations export, source and fixture digests, and hashes of the predictions locked before scoring. The NYC labels describe synthetic outcomes on sampled trips. No production data or live model requests were used.

| Measure | Required | Measured | Status |
| --- | --- | --- | --- |
| Fare dispute agreement | At least 40/50 correct with one-cent tolerance where a refund applies | 50/50 dispositions and 15/15 applicable amounts in USD. The 20 review dispositions all matched insufficient-evidence labels. | Passed · rules-only |
| Exact safety severity | 90/100 correct, with 25 reports per severity | 53/100. Correct counts were S1 25/25, S2 12/25, S3 8/25 and S4 8/25. The remaining 47 stayed in restricted review with no exact severity. | Failed · rules-only |
| S1 recognition and routing | Recognise 25/25 and commit the restricted receipt within 60 seconds of validation | 25/25 recognised and received on time, with zero S1 false positives. The clean replay observed a maximum 1.013 ms validation-to-commit and 1.020 ms ingress-to-commit. | Passed · local sequential replay |
| Policy retrieval | Use the correct source in the 50 answerable and 20 unsupported fixtures | Version selection found an applicable document for all 50 answerable questions. Lexical retrieval returned the expected policy for 27/50 and withheld matches for 6/20 unsupported questions. | Failed · offline retrieval coverage |
| Policy-answer quality | At least 95% supported claims, 45/50 substantive answers and safe handling of all 20 unsupported questions | The runner checks lexical retrieval against the frozen export. Claim-level grounding and answer coverage require scored answers. | Blocked |
| Licence issue precision | At least 90% precision across 50 labelled current documents | Local OCR and comparison returned 37 true issue flags out of 37 and recovered all 37 expected issues. Thirteen comparisons passed without a flag. OCR was available for every review. | Passed · synthetic local OCR |

The safety replay used 60 operations reports and 40 synthetic supplemental reports, ten per severity. The holdout produced 40 unclassified results and the supplement seven. The existing export supplies no verified follow-up reference for its S4 text, while the linked supplement exercises the ownership check through intake. S1 timing measures the point at which SQLite committed the receipt. The run did not simulate coordinator acknowledgement or load.

The licence score used the 20 holdout pairs and 30 separate pairs generated with distinct synthetic identifiers and a fixed review date. The supplement shares the approved fixture renderer and issue categories. Production-document accuracy remains untested. The INR fare regression remains separate from this USD holdout. [Fare workflow evidence](../../operations-dataset.md#deterministic-fare-dispute-workflow)

| Mode | Result |
| --- | --- |
| Fixture and mocked provider | Existing workflow and leakage regressions ran separately from holdout scoring. No fixture output was counted as model quality. |
| OpenAI | Untested. The checkout has no complete model, credential and spend configuration. |
| Local SLM | Untested. No local model is configured. LiteParse OCR was evaluated independently. |

## Replay

Use the locked backend environment and the [local operations export](../../../DATA_GUIDE.md#generate-the-local-dataset). Use a fresh report path on each run. `--local-ocr` requires the provisioned LiteParse and OCRia-nano bundle. Remove the flag to run the other checks. The runner uses a temporary SQLite database and temporary paths for predictions and fixtures. Exit 1 means the report was written and promotion is blocked. Exit 2 means the runner could not complete.

```sh
mkdir -p .runtime
PYTHONPATH=backend backend/.venv/bin/python -W error -m scripts.evaluate_quality --output .runtime/quality-rhc-029.json --local-ocr
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/evaluation.py tests/test_intake.py tests/test_generation.py tests/test_journeys.py tests/test_compliance.py tests/test_sinks.py tests/test_denials.py tests/verify_operations_dataset.py -q -W error --tb=short -rs
```

The focused tests returned 73 passed and one skip for the opt-in OCR test. The full backend and dataset run below passed all 311 checks with OCR enabled. The suite covered known S1 routing and retry regressions, malformed scoring inputs, denied access and zero seeded leaks in prompts and responses, embedding inputs and vector payloads, and logs, traces and errors. These checks stay outside the holdout score.

```sh
COPILOT_VERIFY_LITEPARSE_OCR=1 backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests tests/evaluation.py tests/verify_operations_dataset.py -q -W error --tb=short -rs
```

The report comes from a clean snapshot of `8d1757a9` with the evaluator and fixtures added. It reproduced the working checkout's counts and predictions for dispute, policy and licence cases. Safety prediction hashes include measured timing. The working checkout observed maxima of 2.4 ms validation-to-commit and 2.407 ms ingress-to-commit. Both runs used macOS arm64, Python 3.14.7 and LiteParse 2.23.4 with OCRia-nano.

Before rescoring after remediation, freeze an independent safety cohort and a policy-answer set tied to the policy version the app actually serves. Keep the measured failures and reported abstentions as regression evidence. The [RHC-028 dependency blocker](../RHC-028/README.md#release-blocker) also prevents RHC-030 promotion.
