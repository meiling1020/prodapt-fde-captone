# Ride-hailing copilot

The first increment provides a local FastAPI liveness check. It requires no model credentials, database, dataset or external API calls. A healthy response means the API process is running. Business workflows are still planned.

## Run locally

From the capstone directory, use Python 3.11 or later and uv. The initial installation may need package registry access. The locked environment lives in `backend/.venv/`.

```sh
uv sync --project backend --locked
backend/.venv/bin/python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8765 --no-access-log
```

From another terminal, check the running service.

```sh
curl --fail --silent --show-error --max-time 5 http://127.0.0.1:8765/health
```

Expect `{"status":"ok"}`. Press Ctrl+C in the server terminal to stop it.

## Test offline

After setup, run the in-process tests from the capstone directory. No server needs to be running.

```sh
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error
```

FastAPI defines the endpoint and Uvicorn serves it. HTTPX exercises the application directly under pytest without opening a socket. Supply future credentials through environment variables. Keep local data and secrets out of source control.

See the [delivery plan](docs/PLANS.md), [tasks](docs/TASKS.md) and [first smoke-test record](docs/evidence/tasks/RHC-001/README.md).

## CI smoke check

The [Capstone smoke workflow](../.github/workflows/capstone-smoke.yml) runs on pushes and pull requests touching this project or its workflow. It also supports manual dispatch. After locked setup, run the same check locally from `capstone/` with the project environment.

```sh
backend/.venv/bin/python ci/smoke.py
```

The command runs pytest discovery under `tests/`, prints a build version, input digest and result, and returns a nonzero exit on failure. Keep tests offline by default. For local diagnostics use the direct pytest command above and keep sensitive output out of evidence.

To demonstrate a failure and correction without changing the working application, run the following local verification.

```sh
backend/.venv/bin/python ci/verify_smoke.py
```

The verifier expects a failed run followed by a passing run in a temporary copy. The CI job itself runs the smoke check directly. See the [evidence index](docs/evidence/index.md) for local results and hosted-run limitations.
