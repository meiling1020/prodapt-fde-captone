# RHC-030 release gate verification

The [release workflow](../../../../.github/workflows/capstone-smoke.yml) implements [PRD EV-03](../../../PRD.md#12-resilience-and-release-evidence). All three jobs must succeed before GitHub Actions can promote the tested bundle from `main` to simulated staging. The [Developer Guide](../../../DEVELOPER_GUIDE.md#github-actions-release-gates) describes holdout setup and the blocked and corrected run drills.

## Local results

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

```sh
backend/.venv/bin/python ci/smoke.py
(cd frontend && npm run build && npm test)
CAPSTONE_SECURITY_ONLINE_TOOLS=1 backend/.venv/bin/python ci/security.py --output .runtime/ci/security
dataset=data/generated/ride-hailing-operations
digest=$(shasum -a 256 "$dataset/manifest.json")
PYTHONPATH=backend backend/.venv/bin/python -W error -m ci.quality \
  --dataset "$dataset" --manifest-sha256 "${digest%% *}" --output .runtime/ci/quality.json
```

The local quality report records counts, input and prediction digests, and provider modes. Frozen labels and per-case outputs stay in the evaluation workspace.

See the [Pinecone and SQLite follow-up](vector-backend.md) for the corrected local security replay and live retrieval evidence.

The [AI quality follow-up](ai-quality.md) describes the protected local replay and signed GitHub Actions handoff.
