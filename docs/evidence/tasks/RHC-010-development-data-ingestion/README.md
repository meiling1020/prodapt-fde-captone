# RHC-010 · Development ingestion and replay

[Current implementation](EXPLANATION.md)

## Historical verification

12 December 2026 · Passed locally · FR-01, FR-05, FR-18, BR-08, NFR-02, NFR-03 and SEC-09

Two isolated runs used the pinned v4 development split. The first test imported twice across a connection restart. A separate CLI check repeated the same two passes with a temporary seeded database. The normal demo database was untouched. The loader reads only the named development sources and verified NYC zone inputs. Test trips, answer files, licence images and privacy probes stay outside this import.

| Source | Accepted first pass | Duplicate first pass | Rejected first pass | Duplicate on replay |
| --- | ---: | ---: | ---: | ---: |
| Safety forms | 200 | 0 | 0 | 200 |
| Zones | 265 | 0 | 0 | 265 |
| Trips | 40,003 | 0 | 0 | 40,003 |
| Policy PDFs | 20 | 0 | 0 | 20 |
| GPS schedules | 2,000 | 0 | 0 | 2,000 |
| GPS points | 35,838 | 0 | 0 | 35,838 |
| Alerts | 600 | 0 | 0 | 600 |
| Tickets and chats | 20,000 | 0 | 0 | 20,000 |
| Payment events | 16 | 1 | 0 | 17 |
| Fare records | 10 | 0 | 0 | 10 |
| Disputes | 10 | 0 | 0 | 10 |
| **Total** | **98,962** | **1** | **0** | **98,963** |

The first pass published 98,752 ordinary records in batches. The 200 safety forms and 10 dispute reports committed directly. Replay accepted and rejected zero new inputs, left zero pending records and preserved 411 audit entries including the seeded case. The duplicate payment was counted once. No refund or suspension execution was attempted.

## Checks

- **Passed** · The 50 S1 queue receipt timestamps fell within their 60-second windows. The other 150 safety records await severity review. All remained restricted with no human acknowledgement. This measures local queue timestamps on development data. Held-out severity accuracy and load performance remain untested.
- **Passed** · Fare reports containing a present refusal to allow exit reached S1. Repeated requests to stop and a resolved past incident remained restricted for review. A separate current danger signal retained S1. A missing trip or absent, inactive or revoked reviewer did not block the queue. Support was denied. Restoring coverage and replaying preserved the deadline.
- **Passed** · Synthetic failures rolled back the queue transaction or left durable pending evidence ready for retry. A legacy database retained its case, audit and foreign key enforcement. New GPS samples sorted by event time and changed the evidence version. Reused IDs with altered content, unknown links, invalid schedules, unexpected labels and unauthorised stream requests were rejected.
- **Passed** · The original loader staged the existing sample as private temporary CSV, read GPS JSON lines, text and versioned PDF clauses, and verified zone CSV and shape inputs. The [RHC-008 generator](../RHC-008-public-and-synthetic-data-generation/README.md) handles Parquet sampling upstream. The loader did not reprocess raw Parquet. [RHC-011A](../RHC-011A-intake-and-pipeline-test-consolidation/README.md) now streams the frozen JSONL directly and checks CSV separately.
- **Untested** · Hosted CI, distributed recovery, scaled traffic and end-to-end action effects. Retrieval and citation ranking, S2–S4 classification, assignment claims and live fare reconstruction remain downstream. No LLM or MCP call was needed.

## Replay

Use the [project setup](../../../DATA_GUIDE.md#import-v4-development-data). The first command uses the configured database and is safe to repeat on the same inputs. The verification suites create temporary stores.

```sh
# Historical v4 command, recorded for evidence
PYTHONPATH=backend backend/.venv/bin/python -m scripts.ingest_data
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/operations/test_ingest.py tests/tickets/test_intake.py tests/verify_pipeline.py::test_v4_import_and_replay -q -W error --tb=short
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/verify_dataset.py -k frozen_files -q -W error --tb=short
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short
backend/.venv/bin/python ci/smoke.py
backend/.venv/bin/python ci/verify_smoke.py
git diff --check
```

26 focused tests, four frozen file checks and 130 regression tests passed. Suites overlap. Smoke passed. The temporary failure exited 1 and the corrected copy exited 0. Corrected build digest was `3eac7096744f1601cc0ac176653ffe7496fd49ebc1ec0e3b6aef15c8704f1f8f`.

## Implementation references

- [Development adapter](../../../../scripts/datasets/operations_data.py), [event validation and replay](../../../../backend/app/services/operations/ingest.py), [stream endpoint](../../../../backend/app/routers/operations/incidents.py), [startup](../../../../backend/app/main.py), [database migration](../../../../backend/app/database.py) and [ledger](../../../../backend/app/models.py)
- [Intake](../../../../backend/app/services/tickets/intake.py), [triage](../../../../backend/app/services/tickets/triage.py) and [queue visibility](../../../../backend/app/routers/tickets/safety.py)
- [Ingestion tests](../../../../tests/operations/test_ingest.py), [full replay](../../../../tests/verify_pipeline.py), [intake and safety checks](../../../../tests/tickets/test_intake.py)
- [Dependency manifest](../../../../backend/pyproject.toml) and [lockfile](../../../../backend/uv.lock) add pypdf for offline text extraction. [Smoke](../../../../ci/smoke.py) and [failure drill](../../../../ci/verify_smoke.py) include the adapter.
