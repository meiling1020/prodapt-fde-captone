# RHC-001 · Local backend baseline

12 December 2026 · EV-01 and SEC-08 · Local smoke test only

**Scope.** FastAPI liveness, isolated environment, offline tests, secret exclusions and availability checks. This run used no model, dataset or random seed. The full release security and leakage suite belongs to RHC-028.

Changed files include the [backend manifest](../../../../backend/pyproject.toml), [lockfile](../../../../backend/uv.lock), [entry point](../../../../backend/app/main.py), [tests](../../../../tests/test_smoke.py), [exclusions](../../../../.gitignore), [setup guide](../../../../README.md), engineering guidance, approval records, plan and task status.

## Reproduction and results

Run from the capstone directory. The [setup guide](../../../../README.md) contains the exact server, curl and test commands.

| Check | Result | Observation |
| --- | --- | --- |
| Fresh environment | Passed | The first offline sync could not open the local cache. Authorised `uv sync --project backend` created a new project environment and lockfile. `uv sync --project backend --locked --offline --no-cache` verified the installed environment. |
| Clean boot | Passed | The first loopback bind was restricted. On authorised retry Uvicorn started on 127.0.0.1 port 8765. The curl probe returned `{"status":"ok"}` and shutdown completed cleanly. |
| Offline smoke | Passed | Two tests passed with warnings treated as errors. GET returned 200 with the exact static body without model credentials. POST returned 405. |
| Exclusions | Passed | All seven representative paths below were ignored. No secrets, datasets or runtime files were needed for this task. |

```sh
git check-ignore backend/.venv/example .env .env.local data/raw/example data/restricted/example data/indexes/example backend/app/dev.sqlite-wal
```

**Versions observed.** Python 3.14.7, uv 0.12.5, SQLite 3.54.1, FastAPI 0.168.0, Uvicorn 0.56.0, HTTPX 0.29.0, pytest 9.2.0, Git 2.50.1, Node 26.7.0 and npm 11.19.0. Only the current Python version was exercised.

## External inputs

- **Q-01 · Blocked.** No panel pack in the capstone directory. EV-02 remains blocked until delivery.
- **Q-06 · Untested.** No OpenAI key or local SLM endpoint was configured in this process. Ollama was absent from PATH. Model choice, budget, runtime and real inference remain unverified. Tesseract was also absent from PATH. Recheck OCR prerequisites before RHC-019.
- **Q-10 · Untested hosted CI.** Git has an origin. The GitHub CLI session check did not establish access. No hosted runner or staging permissions were verified. Keep local and hosted results separate.
- **Q-10 · Source review.** The [NYC TLC catalogue](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page) lists high-volume for-hire trips. The [NYC Open Data manual](https://opendata.cityofnewyork.us/wp-content/uploads/NYC_OpenData_TechnicalStandardsManual.pdf#page=6) describes the city’s open-data policy. Verify the selected monthly file and zone asset terms and record provenance in RHC-008. The [Bitext card](https://huggingface.co/datasets/bitext/Bitext-customer-support-llm-chatbot-training-dataset) identifies [CDLA-Sharing 1.0](https://cdla.dev/sharing-1-0/). Preserve attribution and licence notices, mark adaptations and review sharing conditions before distributing data. No data was downloaded or republished.
