# RHC-028 security checks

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

## Release blocker

The lockfiles stay on the approved stack. The audit found unresolved entries for ChromaDB and orjson, and the package indexes showed the locked releases. The reports record each advisory and available fixes. RHC-030 must require all six reports for the same build and block on a missing, failed or blocked result. [ChromaDB advisory](https://github.com/advisories/GHSA-f4j7-r4q5-qw2c) · [orjson advisory](https://github.com/advisories/GHSA-gxwc-9pfr-x84p) · [ChromaDB releases](https://pypi.org/project/chromadb/#history) · [orjson releases](https://pypi.org/project/orjson/#history)

## Regression verification

- **Backend passed.** `COPILOT_VERIFY_LITEPARSE_OCR=1 backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short` ran 302 tests, including LiteParse. The first run found that licence approval used a separate binding for the issuing date. The review and approval now read the same date source, and the full rerun passed.
- **Frontend passed.** `npm run build` and `npm test` from `frontend/`. The initial browser run was blocked while opening its temporary loopback HTTPS backend. The rerun with loopback access passed the Chrome workflow.
