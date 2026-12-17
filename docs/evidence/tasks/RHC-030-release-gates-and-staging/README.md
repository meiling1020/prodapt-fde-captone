# RHC-030 · Simulated local staging

**EV-03 passed locally on 16 December 2026.** The [run records](promotion-runs.json) include full run IDs, source ZIP checksums, per-gate results, security build IDs, quality fingerprints and staging manifests. Hosted promotion remains untested.

| Gate | Blocked run | Corrected run | Change |
| --- | --- | --- | --- |
| Security | `c785f230` | `8c8b8146` | Verified four flagged SHA-256 values against the two Safety input files and their reviewed labels. Recorded exact line hashes in [scanner reviews](../../../../ci/security-reviewed.json). |
| Quality | `2282b4ff` | `827d74ec` | Withheld the OpenAI review in the isolated copy, then restored the matching private review. |
| Functional | `c5a03fe4` | `1495a8b3` | Set `PYTEST_ADDOPTS=--deselect=tests/tickets/test_fares.py` for one run. Removing it restored the required suite. |

Each blocked run passed the other two gates. The first left staging empty. The next two preserved the prior manifest byte for byte. Each corrected run passed 188 functional tests, six security checks, seven quality checks and the extracted health smoke tests. The staged ZIPs matched the tested archives byte for byte.

The security failure used `c4bae143`. An independent build from `cf11d482` reproduced the corrected ZIP checksum. The remaining drills used that corrected source. The runs used a private export with the reviewed Safety batches, provider files and local OCR assets. Later changes to fingerprinted files require a fresh check.

**Other blocked attempts.** The scanner cache initially lacked wheels for the selected interpreter. Selecting the capstone Python 3.14 interpreter exposed the four unreviewed digests while the OpenAI review was still withheld. After restoring the review, run `2dbbd64d` passed quality but the image-masking test process exited 1 despite eight passing test records. Staging stayed unchanged. Three separate repetitions passed 8/8 each. The full retry passed without changing the ZIP. The cause of that process exit remains unresolved.

Run from the capstone directory after [backend setup](../../../../README.md#quick-start), [licence OCR setup](../../../reference/DRIVER_AND_LICENCES.md#try-driver-licence-review), [operations dataset generation](../../../DATA_GUIDE.md#generate-the-local-dataset) and [scanner provisioning](../RHC-028-security-and-privacy-checks/README.md#run-locally). The two advisory services require network access. No external deployment or live model calls occur.

```sh
UV_PYTHON="$PWD/backend/.venv/bin/python" backend/.venv/bin/python ci/release.py
```

The [runner](../../../../ci/release.py) writes a versioned source ZIP, gate reports and a result under `.runtime/release/runs/<run_id>/`. It tests a fresh extraction with the local Python environment, scanner cache, OCR models and external evaluation dataset. The archive is a source bundle, not a container or compiled frontend. The [existing hosted workflow](../../../../../.github/workflows/capstone-smoke.yml) runs separate smoke checks.

| Gate | Required evidence |
| --- | --- |
| Functional | Named pytest suites for fares and route reconstruction, disputes, triage, intake and actions. Missing suites, test failures and skips block promotion. |
| Security | All six [security checks](../RHC-028-security-and-privacy-checks/README.md) must pass for the same source fingerprint. |
| Quality | The [holdout evaluator](../RHC-029-ai-quality-evaluation/README.md) checks disputes, severity, timely S1 and local OCR. The [quality gate](../RHC-029-ai-quality-evaluation/README.md#release-decision) reads private evidence from `.runtime/quality-evidence/`. It requires fresh safety acceptance and separate reviewed OpenAI and local SLM results. Draft scores cannot satisfy the gate. |

A successful candidate must pass a SHA-256 check, the extracted health tests and a second checksum check before atomic replacement of `.runtime/release/staging/manifest.json`. The manifest points to the ZIP by run ID. Exit 1 indicates a failed or incomplete gate or unsuccessful promotion. Inspect the run report before retrying.

## Earlier evidence and limits

The [first run](first.json) blocked all three gates. A replay against its extracted bundle returned pytest exit 0 for 125 tests but empty JUnit class names. Setting the project root explicitly allowed the gate to verify the five required suites.

[Controller tests](../../../../tests/test_release.py) exercise each gate independently with synthetic statuses. They check unchanged prior manifest bytes on failure, promotion of the same archive after correction, and refusal of missing results, checksum mismatch and smoke failure. The initial test archive lacked sample files and failed three smoke checks. Bundling those files corrected the test fixture.

The [second run](result.json) passed 125 functional tests and returned exit 1. [Security](security/dependencies.json) failed on dependencies. [Quality](quality.json) failed on archived severity and lacked free-text policy evidence. Both ZIP checksums were independently recomputed and matched the run records. No staging manifest existed before or after either run. The records identify working-tree archives by checksum, including concurrent frontend edits, rather than a clean Git revision.

**Passed** 371 backend tests with OCR enabled, including four controller tests, and seven separate scoring tests.

```sh
COPILOT_VERIFY_LITEPARSE_OCR=1 backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/evaluation.py -q -W error
```
