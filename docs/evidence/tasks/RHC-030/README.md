# RHC-030 release gate verification

The [release workflow](../../../../.github/workflows/capstone-smoke.yml) implements [PRD EV-03](../../../PRD.md#12-resilience-and-release-evidence). All three jobs must succeed before GitHub Actions can promote the tested bundle from `main` to simulated staging. The [Developer Guide](../../../DEVELOPER_GUIDE.md#github-actions-release-gates) describes holdout setup and the blocked and corrected run drills.

## Release-branch commit and run history

This trace starts at the [standalone demo baseline](https://github.com/meiling1020/prodapt-fde-captone/commit/b4b2dd2). The [evidence index](../../index.md) links the earlier capstone task evidence. The table separates work landed by each commit from the checks observed on that revision.

| Revision | Work and verification evidence | Hosted outcome |
| --- | --- | --- |
| [`d76bc4a`](https://github.com/meiling1020/prodapt-fde-captone/commit/d76bc4a) | Added separate Functional, Security and AI-quality jobs, tested candidate packaging and the simulated staging barrier. The [initial local baseline](#initial-local-baseline) records the bundle check and the original gate failures. | Functional passed. Python advisories for ChromaDB and orjson failed Security. The missing frozen holdout and pinned digest blocked AI quality. Staging was skipped. [Push run](https://github.com/meiling1020/prodapt-fde-captone/actions/runs/49626894108) |
| [`dbcbbf8`](https://github.com/meiling1020/prodapt-fde-captone/commit/dbcbbf8) | Moved the workflow actions to Node 24 and added run-attempt suffixes to the evidence artifact names. The suffix identifies the artifacts by run attempt. | Functional passed. The dependency and frozen-holdout blockers persisted. Staging was skipped. [Push run](https://github.com/meiling1020/prodapt-fde-captone/actions/runs/49627868331) |
| [`1f84174`](https://github.com/meiling1020/prodapt-fde-captone/commit/1f84174) | Replaced ChromaDB with Pinecone and an exact-cosine SQLite fallback. Verified live publication of 55 synthetic vectors, a protected lookup, and recovery of the same citation with a simulated Pinecone outage. [Retrieval and security evidence](vector-backend.md) | Functional and Security passed. The missing frozen holdout and pinned digest still blocked AI quality. Staging was skipped. [Push run](https://github.com/meiling1020/prodapt-fde-captone/actions/runs/49716923199) |
| [`579a073`](https://github.com/meiling1020/prodapt-fde-captone/commit/579a073) | Added signed aggregate verification bound to the checked-out commit, source fingerprint and dataset manifest. The private replay passed disputes, archived S1, OCR and extractive citations. [AI quality baseline](ai-quality.md#baseline-results-on-579a073f) | Functional and Security passed. AI quality reported `missing_signed_quality_evidence`. Staging was skipped. [Push run](https://github.com/meiling1020/prodapt-fde-captone/actions/runs/49718762497) |
| [`f382555`](https://github.com/meiling1020/prodapt-fde-captone/commit/f382555) | Improved rule-based Safety intake, added the optional Random Forest reviewer suggestion, and consolidated the retrieval command. The local branch checks passed 132 focused tests, backend smoke, the frontend build and the HTTPS workbench test. The retrieval commands produced identical JSON, and the archive replay reached 100/100 exact severity with 25/25 S1 on time. Both providers returned 70 answers for review. [Safety and evaluator evidence](../RHC-029/README.md#recent-safety-development-evidence) · [Provider handoff](ai-quality.md#provider-review-handoff) | Functional and Security passed. AI quality reported `missing_signed_quality_evidence`. Staging was skipped. [Push run](https://github.com/meiling1020/prodapt-fde-captone/actions/runs/49739081808) |
| [`8991d4b`](https://github.com/meiling1020/prodapt-fde-captone/commit/8991d4b) | Changed the severity gate to the frozen 60-case human-labelled golden set. Local tests checked the 54/60 threshold, a late S1 receipt, missing snapshots and altered snapshots. The private replay passed 60/60 and all 14 golden S1 receipts. [Golden-set criteria](ai-quality.md#safety-evidence) | Functional passed. Security failed on the two new Safety manifest checksum findings. AI quality failed at signed-evidence verification. Staging was skipped. [Push run](https://github.com/meiling1020/prodapt-fde-captone/actions/runs/49741212378) |
| [`82a8b3b`](https://github.com/meiling1020/prodapt-fde-captone/commit/82a8b3b) | Documented provider-output reuse and the review handoff. The candidate reproduced all 70 requests for each model and verified all 140 saved response hashes. [Provider handoff](ai-quality.md#provider-review-handoff) | Functional passed. The Security checksum findings and missing quality signature still blocked the run. Staging was skipped. [Push run](https://github.com/meiling1020/prodapt-fde-captone/actions/runs/49742339807) |
| [`16ca688`](https://github.com/meiling1020/prodapt-fde-captone/commit/16ca688) | Recorded exact-line reviews for the two verified Safety manifest checksums. The local scanner passed with the reviews and still rejected the same value in an unapproved file. All six local security checks passed. Both revised provider evaluations and all seven private quality checks passed before the reviewer approved the evidence and the candidate was signed. [Signed release evidence](ai-quality.md#signed-release-evidence--16-december-2026) | Functional, Security and AI quality passed on the signed branch candidate. Staging skipped the branch run. The PR rerun checked out a different merge commit and reported `stale_or_mismatched_quality_evidence`. [Branch rerun](https://github.com/meiling1020/prodapt-fde-captone/actions/runs/49747003487/attempts/2) · [PR rerun](https://github.com/meiling1020/prodapt-fde-captone/actions/runs/49747009480/attempts/2) |
| `a2e2dbf` | Added the dated signed result and linked it from the evidence index. | Local documentation commit. The recorded run and signature apply to `16ca688`. |

The protected holdout, human labels, raw provider outputs, detailed reviews and signing receipt remain in the private evidence workspace. The hosted runs retain the sanitized gate reports. The branch pass establishes a tested candidate. A signed PR merge checkout, a simulated staging promotion and the deliberate failure-and-recovery drill for each gate remain outstanding.

## Initial local baseline

These are results from the first release-gate implementation. Use the commit history above for subsequent results.

| Check | Status | Result |
| --- | --- | --- |
| Functional | Passed | `backend/.venv/bin/python ci/smoke.py`, frontend production build and the Chrome workbench test passed. |
| Bundle verification | Passed | The workflow YAML declares all three dependencies and restricts staging to `main`. A locally assembled candidate contained the FastAPI entry point and built React index and produced a SHA-256 checksum. |
| Security | Failed | Static analysis, secrets, leakage, access and image masking passed. The Python advisory scan found unresolved ChromaDB and orjson advisories. The npm dependency scan passed. The previous replay also failed the secret scan. The corrected replay passed it after exact-line review of policy checksums and the disabled synthetic account placeholder. |
| Missing holdout and changed digest | Blocked as expected | The quality command exits nonzero for missing or mismatched pinned inputs. All three release quality regression tests passed. |
| Dispute agreement | Passed | 50/50 met the 80% target. |
| Exact safety severity | Failed | 67/100 against a target of 90/100. |
| S1 routing | Passed | 25/25 recognised and committed to the queue within 60 seconds. |
| Extractive citation faithfulness | Failed | 36/56 claims supported, or 64.3%, against a target of 95%. Coverage was 22/50 against 45/50. Unsupported refusals were 6/20 against 20/20. |
| Hosted promotion drills | Untested | Need a signed quality attestation, a passing baseline and a GitHub Actions run to capture the three deliberate failures and corrected promotions. |
| Live providers and OCR | Untested | This replay scored rule-based and extractive outputs. |

## Replay

Set `APPROVED_MANIFEST_SHA256` to the approved frozen digest from the [quality handoff](ai-quality.md#run-on-the-approved-local-machine). Use the private evidence directory with both golden Safety snapshots and the provider reviews for the candidate.

```sh
backend/.venv/bin/python ci/smoke.py
(cd frontend && npm run build && npm test)
CAPSTONE_SECURITY_ONLINE_TOOLS=1 backend/.venv/bin/python ci/security.py --output .runtime/ci/security
PYTHONPATH=backend backend/.venv/bin/python -W error -m ci.quality replay \
  --dataset data/generated/ride-hailing-operations \
  --manifest-sha256 "$APPROVED_MANIFEST_SHA256" \
  --evidence-dir .runtime/quality-evidence \
  --output .runtime/ci/quality.json
```

The local quality report records counts, input and prediction digests, and provider modes. Frozen labels and per-case outputs stay in the evaluation workspace.

See the [Pinecone and SQLite follow-up](vector-backend.md) for the corrected local security replay and live retrieval evidence.

The [AI quality follow-up](ai-quality.md) describes the protected local replay and signed GitHub Actions handoff.
