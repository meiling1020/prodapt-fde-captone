# RHC-016A · SQLite demo evidence

13 December 2026 · FR-03, FR-04, FR-07, SEC-04 and EV-01 · Passed locally

The [seed command](../../../../backend/app/seeds/demo.py) creates the accounts and publishes 104 validated records in SQLite. These include one trip, one trace plan, 97 GPS observations, one policy, one tariff, two payment events and one dispute link. [MCP](../../../../backend/app/tools/mcp_server.py) checks the same published evidence and permissions for every case. [Search](../../../../backend/app/services/evidence/search.py) resolves the reviewed policy at pickup. The [meter](../../../../backend/app/services/evidence/fares.py) reads rate and distance units from verified evidence.

## Observations

- Fresh setup and an isolated copy of the previous demo database both produced the ₹100 recommendation. The upgrade preserved accounts, password hashes, report originals, assignments and audit events. Repeating setup on a populated ledger refused to overwrite it.
- [Dispute tests](../../../../tests/tickets/test_dispute.py) changed the case, trip and rider references. The recommendation followed the supplied ledger, including a ₹25 cap. Withholding GPS, payment, fare, policy, trip or dispute evidence left no proposed amount.
- The [pipeline](../../../../tests/verify_pipeline.py) counted the seed separately from the v4 import and scored only the ten development disputes in both retrieval configurations. The [browser test](../../../../frontend/tests/workbench.test.mjs) exercised the existing React workflow on a temporary database.
- The existing local API had the older database open. A separate transaction added only the evidence table and seed rows. The first attempt rolled back when a verification helper expected an engine instead of a connection. The retry checked the source inside the transaction and verified hybrid retrieval through an engine after commit. All pre-existing tables retained their rows. SQLite integrity and foreign-key checks passed.

## Reproduction

Follow the [demo setup](../../../reference/API_AND_REGIONS.md#try-the-protected-case). The pipeline check additionally requires [local v4 development data](../../../DATA_GUIDE.md). Run from the capstone directory.

```sh
(cd frontend && npm run seed)
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/tickets/test_dispute.py tests/security/test_access.py tests/tickets/test_fares.py tests/evidence/test_tools.py tests/evidence/test_search.py tests/evidence/test_fraud.py tests/verify_pipeline.py -q -W error --tb=short
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short
(cd frontend && npm test)
backend/.venv/bin/python ci/smoke.py
backend/.venv/bin/python ci/verify_smoke.py
git diff --check
```

**Passed** · 79 focused checks, 195 regression tests and one browser test. Python suites overlap. The smoke drill blocked the deliberately broken build with exit 1. The corrected build exited 0 with digest `047d69968aef840cc045aac69c71a3e50412180f3e5d2a58b1ff6f4cfcf68fc0`.

**Limits** · The one-command seed creates synthetic inputs. Policy versions and reviewed clause digests remain allowlisted. The named intake samples are still selectable. No holdout evaluation, external payments or generative models were used.

## Bundled sample follow-up

Moved synthetic inputs to [reports.json](../../../../data/samples/reports.json) and [fare.json](../../../../data/samples/fare.json). Both files are included in the [smoke build](../../../../ci/smoke.py). A fresh `npm run seed` with a temporary SQLite path reproduced all 104 existing evidence records, including their fingerprints. The comparison opened the original database read-only.

**Passed** · 47 focused checks with `backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/tickets/test_dispute.py tests/security/test_access.py tests/tickets/test_intake.py tests/verify_pipeline.py -q -W error --tb=short`, 195 regression tests and one browser test. The smoke drill blocked the intentional failure and passed the corrected build with digest `6f2610eaf486dd59b0fdd57d04204400c898835ef15848d9afec2b210459b277`.
