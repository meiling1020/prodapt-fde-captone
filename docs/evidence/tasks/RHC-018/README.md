# RHC-018 · Safety triage and advisory detection

13 December 2026 · Passed locally with offline provider fixtures · FR-05, FR-15, FR-20, BR-08, BR-14, SEC-01 and SEC-09

## Results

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
