# RHC-009 · Local privacy checks

12 December 2026 · EV-01 · Passed locally. Backend 0.1.0 on Python 3.14.7, Pillow 13.0.0, synthetic fixtures, temporary SQLite and frozen v1 development documents. Prerequisite RHC-007 supplied the validated trip and the read permissions. The five-month v2 download is independent of these checks.

## Replay

Run from the capstone directory after [backend setup](../../../reference/API_AND_REGIONS.md#run-locally). The offline sync checked an existing environment. The first pytest command requires the [frozen local dataset](../../../DATA_GUIDE.md#generate-the-local-dataset). The regression suite and smoke drill run without downloaded records.

```sh
UV_CACHE_DIR=.runtime/uv-cache uv sync --project backend --locked --offline
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/security/test_privacy.py tests/verify_dataset.py -k "v1 or test_privacy" -q -W error --tb=short
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short
backend/.venv/bin/python ci/smoke.py
backend/.venv/bin/python ci/verify_smoke.py
```

All 19 privacy checks and four local dataset checks passed. All 109 regression tests passed, including the 19 privacy checks. Smoke passed. The disposable broken build failed as expected with exit 1 and the corrected copy passed with exit 0. Passing input SHA-256 was `6943e8ebd83da059a6f0c487a4da91c950c38e86cbd81e65cc081cdf1d4d0e52`. The intentional failure had digest `c6f9f6a07a3250e4e90b3fb8017a2a47185f811f62b8691dae146f67d0e31143`.

## Observations

| Requirement | Check | Result |
| --- | --- | --- |
| SEC-01 | Trip projection, alias reuse, separation of five token kinds, missing key and invalid zones | Passed. Only aliases and approved zones returned. |
| SEC-02 | Compare pixel diversity before and after masking in the synthetic face, plate and document regions | Passed. Each protected region became uniform. The control pixel stayed unchanged and PNG metadata was absent. |
| SEC-02 | Check all 100 development licences using the frozen digest list | Passed. All identifier rows were black with no copied metadata. Unknown, stale and malformed images failed closed. Original files remained unchanged. |
| SEC-03 | Model input and output projections | Passed. Zero seeded matches in both local projections. |
| SEC-03 | Embedding input and vector metadata projections | Passed. Zero seeded matches in both. Restricted labels denied. |
| SEC-03 | Telemetry projection, captured logs and safe errors | Passed. Zero seeded matches. No live trace exporter was used. |
| SEC-06 | Embedded approval instruction, altered policy and ambiguous text | Passed. Returned a fixed topic or withheld the input. No action executed. |

## Boundaries and files

[Text and metadata](../../../../backend/app/security/privacy.py) and [image handling](../../../../backend/app/security/images.py) are local helpers. [Support](../../../../backend/app/agents/support.py) uses the approved clause check. [Manifest](../../../../backend/pyproject.toml) and [lockfile](../../../../backend/uv.lock) move the existing Pillow version into runtime dependencies. [Privacy checks](../../../../tests/security/test_privacy.py) and [v1 checks](../../../../tests/verify_operations_dataset.py) use synthetic records. See the [README](../../../reference/ACCESS_AND_AUDIT.md#local-privacy-boundaries), [task checkpoint](../../../TASKS.md) and [evidence index](../../index.md).

The caller must supply current authorisation, trusted layout hashes and a protected token key. Fixed masks support reviewed synthetic layouts only. Arbitrary image detection and open-ended prose sanitisation are untested. No raw evidence is attached. Hosted CI, OpenAI, local SLM, deployed MCP, vector storage and live telemetry were untested. RHC-013, RHC-015 and RHC-017 own downstream integration. RHC-028 must repeat the leakage checks on actual connected paths. EV-02 remains blocked on panel delivery.
