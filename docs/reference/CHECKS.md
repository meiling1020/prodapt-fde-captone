# Testing and release checks

[Developer index](../DEVELOPER_GUIDE.md)

Run commands from the capstone directory unless specified.

## Run checks

Run `backend/.venv/bin/python ci/release.py` for the [local promotion gates and prerequisites](../evidence/tasks/RHC-030-release-gates-and-staging/README.md). The command returns a nonzero status while any gate remains blocked.

The local load drill completed 1,000 ticket submissions, 50 concurrent copilot users, and 3,624 GPS samples in 11.9 seconds. [Load test results and replay command](../evidence/tasks/RHC-034-load-and-scalability-testing/README.md)

Use the [RHC-029 evaluation command](../evidence/tasks/RHC-029-ai-quality-evaluation/README.md#replay) to score the frozen operations holdout and write a sanitised quality report locally.

### Frontend checks

From `frontend/`:

```sh
npm run build
npm test
```

The build runs TypeScript checks. The browser test starts its own HTTPS servers with temporary demo data. It needs the backend virtual environment, OpenSSL and Chrome. Set `CHROME_PATH` if Chrome is installed in a custom location.

<a name="test-offline"></a>

### Backend tests

From the capstone directory:

```sh
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error
```

### CI smoke check

```sh
backend/.venv/bin/python ci/smoke.py
backend/.venv/bin/python ci/verify_smoke.py
```

The second command reproduces a blocked run and a corrected run in a temporary copy. See the [workflow](../../../.github/workflows/capstone-smoke.yml) and [evidence index](../evidence/index.md).

### Local security checks

```sh
backend/.venv/bin/python ci/security.py --output .runtime/security-reports
```

The runner writes six build-scoped reports and exits with an error if any check fails or is blocked. See the [security evidence and scanner setup](../evidence/tasks/RHC-028-security-and-privacy-checks/README.md).
