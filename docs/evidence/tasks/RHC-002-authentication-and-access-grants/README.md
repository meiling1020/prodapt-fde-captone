# RHC-002 · Authentication and case permissions

12 December 2026 · Local verification · Python 3.14.7, SQLite 3.54.1, SQLAlchemy 2.1.10, argon2-cffi 25.1.0. The tests use temporary SQLite files and random credentials without model or external service access.

## Reproduce

From the capstone directory after [locked setup](../../../../README.md), run the following checks.

```sh
uv sync --project backend --locked --offline --no-cache
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error
backend/.venv/bin/python ci/smoke.py
backend/.venv/bin/python ci/verify_smoke.py
```

| Requirement | Local result |
| --- | --- |
| FR-13 | Passed. Both Support accounts, Admin and Driver authenticated. Invalid credentials returned 401. Client-supplied roles failed validation. |
| BR-13 | Passed. Safety authority alone granted no support access. Separate support assignment allowed the Admin read. Unmask permissions require the corresponding duty grant. |
| SEC-04 | Passed. OP-01 read the assigned summary. OP-02 received the same 404 as for a missing record. A Driver and a safety-only Admin received 403. An assigned operator could not read a reclassified safety case. |
| SEC-07 | Passed. Role change and account disablement invalidated both open sessions. Grant removal invalidated the next read. Expired and signed-out sessions failed. Protected responses use no-store. |

The first grant-removal test failed because the fixture released the mapped account before persisting the list change. The corrected fixture holds the account through commit. The final suite passed all nine tests with warnings treated as errors. The smoke runner passed. The disposable regression drill returned exit 1 for the broken response and exit 0 after restoration.

A separate loopback check followed the [HTTPS walkthrough](../../../reference/API_AND_REGIONS.md#try-the-protected-case) using a temporary database, generated credentials, a one-day certificate and a free port. The client verified the certificate, signed in as OP-01, checked identity, read C-101, signed out and received 401 on the subsequent read. The server stopped and temporary files were discarded.

Changes include the backend manifest and lock for SQLite access through SQLAlchemy and Argon2id password hashing, the application factory, models, database, access policy, auth routes, explicit seed command, [access tests](../../../../tests/security/test_access.py), README, task status and evidence index. Hosted CI was not run. This checks the first protected case only. Tool access, cached retrieval, audit reporting and the full denial suite are later increments.
