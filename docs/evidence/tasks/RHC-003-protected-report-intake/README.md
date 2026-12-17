# RHC-003 · Simulated Rider intake

12 December 2026 · Passed locally · Offline fixtures and deterministic rules, temporary SQLite databases and in-process HTTPS requests. No external models, MCP or hosted runner used.

## Replay from the capstone directory

Follow the [local setup](../../../reference/API_AND_REGIONS.md#run-locally) first. The tests provision isolated accounts automatically.

```sh
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short
backend/.venv/bin/python ci/smoke.py
backend/.venv/bin/python ci/verify_smoke.py
```

All 15 tests passed, including six [report tests](../../../../tests/tickets/test_intake.py). Smoke passed. The temporary broken build exited 1 as expected and the corrected copy exited 0. Build 0.1.0 input SHA-256 was `21e00132000ba73598ff7e083a0f3437e577d4a600cda769b3667ffeb697de65`.

| Requirement | Observed result |
| --- | --- |
| FR-12, BR-12 | C-101 fixture and equivalent form returned the same receipt without a session and recorded one intake event after restoring a legacy case. Custom forms required Support permission. Invalid inputs were rejected. |
| BR-14, SEC-09 | C-202, explicit safety selection, an injury indicator and danger text triggered restricted assignment. Missing trips were flagged. The Support read returned 404. Removing the safety grant blocked intake without fallback. |
| SEC-01 | A repeated synthetic reference reused an opaque alias across two cases. Zero marker matches in captured logs, receipts, validation errors, case projections or audit fields. |
| Atomicity | A forced audit failure returned 503. No new case, original or Rider mapping survived. |

## Changed files and limits

Under `backend/app/`, changes cover `main.py`, `models.py`, `routers/tickets/intake_reports.py`, `security/privacy.py`, `services/tickets/intake.py` and `seed.py`. Comments in `routers/auth.py` and `security/access.py` explain request protection and Argon2id. Shared test setup moved from `tests/security/test_access.py` to `tests/conftest.py`. Updated the project README, task checkpoint and evidence index.

The phrase list covers demo examples and can miss other wording. Local originals are readable with database file access. This checks intake only. Timed S1 queue delivery, safety review screens, retrieval exclusions and downstream privacy transformations remain unverified.
