# RHC-018 · Safety triage and advisory detection

13 December 2026 · Passed locally with offline provider fixtures · FR-05, FR-15, FR-20, BR-08, BR-14, SEC-01 and SEC-09

[How the rules, Random Forest and Admin review work together](EXPLANATION.md)

[RHC-004 · Immediate S1 routing](../RHC-004-immediate-s1-routing/README.md) verifies how a critical report reaches the restricted queue. RHC-018 covers how the rules select the severity and how an assigned Admin reviews it after delivery.

## Original results · 13 December 2026

| Check | Local result |
| --- | --- |
| Deterministic S1 | A miscategorised report without a trip produced one restricted S1 queue receipt inside its 60-second validation window. Replaying it did not change the receipt, deadline or human acknowledgement. The intake and queue read worked with the optional provider and MCP paths disabled. |
| S2–S4 and uncertainty | Synthetic serious past harm and completed-trip driving concern produced S2 and S3. S4 required a same-rider link to an existing restricted case. An unowned or absent link stayed in manual review, with no prior case reference disclosed. Routing and review times were separate. |
| Advisory detection | One indirect synthetic complaint entered Support first and was then flagged by a scripted provider. The worker restricted it and created one prompt human-review entry with no severity. One ordinary fare control stayed in Support. Unavailable or rejected provider output left the initial route in place. These are scripted examples. |
| Stale and duplicate flags | A late result after evidence changed or after an S1 escalation had no effect. Repeated evaluation wrote one flag. An S2 flag kept its receipt, original validation time, deadline and acknowledgement state. |
| Provider egress and fallback | Mock HTTP checks exercised OpenAI success, local SLM fallback after service failure, denial and malformed replies. Provider input contained only approved category and boolean indicators. Zero seeded raw-text markers appeared in model inputs, displayed output or checked logs. |
| MCP and UI | The assigned Admin received deterministic classification, policy steps and status. The results matched the queue for unchanged inputs. Extra trip arguments, unassigned review and a revoked binding were denied. Chrome verified optional guidance and that viewing the case left acknowledgement pending. |
| Frozen v4 development replay | Of 200 safety records, 50 were S1, 50 S2, 50 S3 and 50 unclassified restricted follow-ups. The frozen follow-ups have no verified prior case links, so the loader withheld S4. S4 was demonstrated in isolated intake with a valid link. The S1 timing and duplicate checks remained in force, and no frozen files changed. |

The original regression expectation treated all 150 non-S1 development entries as unclassified. The first replay run caught that difference. The final check asserts the new classifications and preserves all prior receipt and replay checks. The focused suite also caught an ambiguous worker join, which was corrected and verified through end-to-end after-commit screening.

## Remaining limits

Q-03 synthetic rules need client validation. Q-06 live OpenAI and live local SLM were untested. Held-out severity accuracy, load and advisory false-positive rates were unmeasured. The ordinary ticket event stream that does not create report cases uses deterministic checks only. Human acknowledgement writes and subsequent reviewer-confirmed changes belong to the review workflow. These changes leave historical queue timestamps in place.

## Reproduce

Run from the capstone root with the [local v4 development files](../../../DATA_GUIDE.md#import-v4-development-data).

```sh
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/verify_pipeline.py -q -W error --tb=short
(cd frontend && npm run build && npm test)
backend/.venv/bin/python ci/smoke.py
backend/.venv/bin/python ci/verify_smoke.py
git diff --check
```

**Passed** · 233 backend tests, eight v4 pipeline checks, frontend build and the Chrome workflow.

**Passed** · Smoke blocked the intentionally broken build with exit 1 and accepted the corrected build with exit 0. Corrected input digest `77f92e5c656166e81026e49a752a433efbd4cc43e778259cd9631fb324f5019f`. An isolated legacy SQLite schema gained the optional follow-up field while preserving its S1 receipt and deadline. The foreign-key check and local documentation links passed.

### Shared Safety confidence cutoff · 17 December 2026

**Passed** · From capstone, `backend/.venv/bin/python -m pytest -c backend/pyproject.toml -q --tb=short tests/tickets/test_safety_review.py tests/tickets/test_triage.py tests/tickets/test_intake.py` passed 134 tests with hosted vectors and monitoring disabled. The advisory accepts 0.70 and abstains at 0.65 under the default. With a lower cutoff, a 0.12 lead still fails the fixed 0.15 margin. Emergency routing is independent.

**Passed after setup correction** · The first evaluator checks encountered missing SciPy and an incompatible shared MCP dependency. With backend packages first and the training environment supplying scientific libraries, a synthetic `hybrid_metrics` check reported minimum score 0.70, margin 0.15 and zero suggestions for a 0.65 leader. **Untested** · Full forest cohort replay at the new threshold. Historical results retain their original settings.

### Safety threshold comparison

17 December 2026 · PRD Safety triage and human review · [Scoring rules](EXPLANATION.md#how-the-two-score-checks-work) · [SV2 evaluation inputs and model preparation](../RHC-029-ai-quality-evaluation/README.md#local-reviewer-rollout--16-december-2026)

**Decision** · The local advisory and offline evaluator use `SAFETY_THRESHOLD=0.6` and `SAFETY_MARGIN=0.15`. Retrieval keeps `THRESHOLD=0.7`. This supersedes the earlier shared confidence cutoff. The classifier suggests a label only for unresolved cases marked for review. It cannot change the stored severity, route or deadline.

**Passed · Rules-first replay** · Replayed all 100 SV2 development cases through intake in a temporary SQLite database. Rules matched 98 draft labels. Both remaining cases had draft label S3. At 0.70 the model abstained on both. At 0.60 it suggested S3 for one and abstained on the other. Both still require human review.

| Leading prediction | Score | Lead | Result at 0.60 and 0.15 |
| --- | ---: | ---: | --- |
| S3 | 0.6300 | 0.435 | Suggest S3 |
| S3 | 0.4525 | 0.145 | Abstain |

**Passed · Standalone comparison** · Used the installed MiniLM and Random Forest with the protected input projection on the same 100 cases. Compared unrounded class scores with each cutoff, then checked suggestions against the draft labels. These counts include reports already classified by the rules.

| Minimum score | Minimum lead | Correct | Incorrect | Abstained |
| ---: | ---: | ---: | ---: | ---: |
| 0.70 | 0 | 12 | 0 | 88 |
| 0.70 | 0.15 | 12 | 0 | 88 |
| 0.65 | 0.15 | 13 | 0 | 87 |
| **0.60** | **0.15** | **23** | **0** | **77** |
| 0.55 | 0.15 | 28 | 1 | 71 |
| 0.50 | 0.15 | 44 | 1 | 55 |
| 0.45 | 0 | 55 | 1 | 44 |
| 0.45 | 0.15 | 53 | 1 | 46 |
| 0.40 | 0.15 | 56 | 2 | 42 |

At 0.60 the margin made no difference. At 0.45 it filtered two correct suggestions. The first error among the tested descending cutoffs appeared at 0.55. The 0.40 run included one S1 case assigned a lower severity by the standalone model.

**Passed · Verification** · The [evaluator](../../../../scripts/evaluation/evaluate_safety_random_forest.py) returned minimum score 0.60, margin 0.15, two eligible cases and one correct suggestion. Installed forest SHA-256 was `d2be6ce68667690e8d4d760308509221eb3c7fa4281cdb03fe6079eecb1bc8e3`. From capstone, the following check passed 187 tests.

```sh
LANGSMITH_MONITORING=false PINECONE_API_KEY='' backend/.venv/bin/python -m pytest -c backend/pyproject.toml -q --tb=short tests/tickets/test_safety_review.py tests/tickets/test_triage.py tests/tickets/test_intake.py tests/evidence/test_search.py tests/security/test_guardrails.py
```

**Untested** · Independent production accuracy. The SV2 labels are drafts and only two cases qualified for the live advisory workflow. OpenAI and Qwen are outside this classifier.
