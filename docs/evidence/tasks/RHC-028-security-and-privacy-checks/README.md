# RHC-028 security checks

## Current local result

**16 December 2026 · All six checks passed on `c3cb996f`** for SEC-01–SEC-10 and NEG-01–NEG-09 within the local test scope. All 206 scanner inputs matched the Git blobs at each tested revision. The corrected build fingerprint was `sha256:fd62b70cba20c0b8ccd5387deb82afd9b862c5e5254d85fb74683b5d055ddbca`.

The first run on `9367d7c1` exited 1. Four test lines required review. They contain fixture model names, a mock monitoring canary, a mock chat key and an unusable password hash. The [review record](../../../../ci/security-reviewed.json) matches each exact line by digest, file and detector. No detector or threshold changed. The second run exited 0.

| Check | Initial run | Reviewed run | Result |
| --- | --- | --- | --- |
| Static analysis | [Passed](9367d7c1/static-analysis.json) | [Passed](c3cb996f/static-analysis.json) | Five low findings, zero medium or high. Two marked unreviewed by the scanner were checked manually. B311 breaks ties among equally loaded eligible demo reviewers. B106 is a tokenizer padding symbol. |
| Dependencies | [Passed](9367d7c1/dependencies.json) | [Passed](c3cb996f/dependencies.json) | No reported advisories in 83 Python and 74 npm packages. No Python skips. |
| Secrets | [Failed](9367d7c1/secrets.json) | [Passed](c3cb996f/secrets.json) | All 47 matches reviewed across 187 scanned files. |
| Leakage | [Passed](9367d7c1/leakage.json) | [Passed](c3cb996f/leakage.json) | 14 checks. Zero seeded matches in model traffic, embedding inputs and vector payloads, or logs, traces and errors. |
| Access | [Passed](9367d7c1/access.json) | [Passed](c3cb996f/access.json) | NEG-01 through NEG-09 with audit assertions and two supplemental checks. |
| Image masking | [Passed](9367d7c1/image-masking.json) | [Passed](c3cb996f/image-masking.json) | Eight synthetic fixture checks. |

**Passed** 531 backend and dataset tests including [severity decisions](../../../../tests/tickets/test_safety_review.py) and [regional scope](../../../../tests/operations/test_regions.py). The frontend production build and Chrome workflow passed. Application and test sources were identical between the two revisions.

Run from the capstone directory after [scanner provisioning](#run-locally). Use a fresh output directory for each revision.

```sh
UV_PYTHON=3.14 LANGSMITH_MONITORING=false OPENAI_MODEL='' LOCAL_SLM_MODEL='' backend/.venv/bin/python ci/security.py --output .runtime/security-reviewed-9367d7c1
LANGSMITH_MONITORING=false OPENAI_MODEL='' LOCAL_SLM_MODEL='' COPILOT_VERIFY_LITEPARSE_OCR=1 backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests tests/verify_operations_dataset.py -q -W error --tb=short
(cd frontend && npm run build && npm test)
```

**Untested in this run** live provider quality and hosted promotion. RHC-030 still requires a combined candidate run. EV-02 remains blocked pending the panel seed pack.

## Earlier guardrail run

**16 December 2026 · Passed all six checks** for SEC-01–SEC-10 and NEG-01–NEG-09 within the tested scope. The independently recomputed source fingerprint was `sha256:a841a210beb04a4bae931f0ee41de5102c6f423b7be53535cdd20a7dfbaf6718`. The working tree included pending frontend changes. RHC-030 must repeat the checks against its own candidate before promotion.

| Check | Result |
| --- | --- |
| [Static analysis](guardrails-16/static-analysis.json) | No medium or high findings. Four low findings. The newly flagged B106 value in MiniLM is the tokenizer padding symbol. The other three cover scoped retrieval fallback and the fixed OCR worker described below. |
| [Dependencies](guardrails-16/dependencies.json) | Zero advisories in 83 Python packages and 74 npm packages. No Python packages skipped. The [vector backend change](../RHC-030-release-gates-and-staging/vector-backend.md) removed the two affected packages. |
| [Secrets](guardrails-16/secrets.json) | All 44 matches had reviewed dispositions. |
| [Leakage](guardrails-16/leakage.json) | 14 tests passed. Zero seeded matches across model traffic, embedding inputs and vector storage, and telemetry. |
| [Access](guardrails-16/access.json) | NEG-01 through NEG-09 passed with matching protected audit events. |
| [Image masking](guardrails-16/image-masking.json) | Eight tests passed on synthetic fixtures. |

After [scanner provisioning](#run-locally), run from the capstone directory with Python 3.14 available.

```sh
UV_PYTHON=3.14 backend/.venv/bin/python ci/security.py --output .runtime/028-guardrails-16
```

Hosted CI and promotion remain unverified. The [AI quality gate](../RHC-029-ai-quality-evaluation/README.md#release-decision) remains blocked.

## Earlier results

**15 December 2026** · Five checks passed. The dependency check failed and blocks promotion. The runner exited with status 1 and wrote all six reports for build `sha256:8a88c231bec4faed57e67c239f64f4ed03275c7099bc1107f9168bdd74d3e8d7`.

| Check | Result | Evidence |
| --- | --- | --- |
| Static analysis | Passed. Bandit reported three low findings. Retrieval handles vector errors with a scoped lexical fallback. OCR launches a fixed local worker and supplies a crop on stdin. The frontend source scan found no flagged raw HTML or dynamic evaluation sinks. | [Static analysis](static-analysis.json) |
| Dependencies | Failed. Python reported eight distinct advisories across ChromaDB 1.5.9 and orjson 3.13.0 among 125 audited packages. The advisory service listed no fixed versions for those findings. npm reported zero advisories among 74 dependencies. | [Dependency audit](dependencies.json) |
| Secrets | Passed. Reviewed 27 candidates across 118 files. The candidates were public checksums, environment variable names or synthetic test values. Only locations, rule names and dispositions are in the report. | [Secrets scan](secrets.json) |
| Leakage | Passed. Zero seeded values reached the model prompt and response path, embedding inputs and Chroma payloads, or logs, traces and errors. The test uses real retrieval and a local mock for the provider transport. | [Leakage counts](leakage.json) |
| Access | Passed. NEG-01 through NEG-09 returned the expected denial and matching protected audit record. Also verified the protected audit view and the exclusion of safety reports from similar-ticket results for a safety Admin. | [Access denials](access.json) |
| Image masking | Passed. Eight tests checked independent face and plate regions, failure on unsupported export, masked previews, document binding and explicit audited reveal with a fresh evidence version. | [Image tests](image-masking.json) |

## Run locally

Run from the capstone directory with the locked backend environment installed. The first three commands provision the pinned scanners in the local cache. The audit needs the public Python and npm advisory services. The runtime tests use isolated databases, synthetic fixtures and offline adapters.

```sh
uv --cache-dir .runtime/uv-cache tool run --isolated --from bandit==1.9.4 bandit --version
uv --cache-dir .runtime/uv-cache tool run --isolated --from pip-audit==2.10.1 pip-audit --version
uv --cache-dir .runtime/uv-cache tool run --isolated --from detect-secrets==1.5.0 detect-secrets --version
backend/.venv/bin/python ci/security.py --output .runtime/security-reports
```

The scan applied the Python lockfile's environment markers on macOS arm64. The frontend scan checked the npm lockfile. The source scan covers the app and specific frontend sinks. The secrets scan covers project source, configuration and bundled text fixtures. Private environment files, runtime data and downloaded datasets are outside its scope. Provider production behaviour and hosted CI are untested.

## Historical release blocker

The original audit used the earlier lockfiles. The audit found unresolved entries for ChromaDB and orjson, and the package indexes showed the locked releases. The reports record each advisory and available fixes. RHC-030 must require all six reports for the same build and block on a missing, failed or blocked result. [ChromaDB advisory](https://github.com/advisories/GHSA-f4j7-r4q5-qw2c) · [orjson advisory](https://github.com/advisories/GHSA-gxwc-9pfr-x84p) · [ChromaDB releases](https://pypi.org/project/chromadb/#history) · [orjson releases](https://pypi.org/project/orjson/#history)

## Regression verification

- **Backend passed.** `COPILOT_VERIFY_LITEPARSE_OCR=1 backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short` ran 302 tests, including LiteParse. The first run found that licence approval used a separate binding for the issuing date. The review and approval now read the same date source, and the full rerun passed.
- **Frontend passed.** `npm run build` and `npm test` from `frontend/`. The initial browser run was blocked while opening its temporary loopback HTTPS backend. The rerun with loopback access passed the Chrome workflow.

### 16 December recheck

**Failed** with exit 1. The first online rerun flagged 21 synthetic policy checksum lines and the non-login account marker in the quality evaluator. The exact lines and scanner rules are now recorded in the review file. The repeat run passed five checks. Eight advisories remain across the two locked packages, with no fixed versions listed by the scanner. No findings were waived or runtime packages changed. Run the command above with output directory `.runtime/028-reviewed-16`.

[Static](recheck-16/static-analysis.json) · [Dependencies](recheck-16/dependencies.json) · [Secrets](recheck-16/secrets.json) · [Leakage](recheck-16/leakage.json) · [Access](recheck-16/access.json) · [Images](recheck-16/image-masking.json)
