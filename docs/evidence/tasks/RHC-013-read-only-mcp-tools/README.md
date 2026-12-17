# RHC-013 · Read-only MCP tools

13 December 2026 · FR-15, FR-20, SEC-04 and SEC-09 · Local Python MCP SDK 1.30.0, temporary SQLite, no model calls

The [server](../../../../backend/app/tools/mcp_server.py) uses the SDK's in-memory transport so a specialist can use MCP without another process. The [manifest](../../../../backend/pyproject.toml) and [lockfile](../../../../backend/uv.lock) include the SDK. Each connection has its own handlers and task binding. The backend [resolves the live session](../../../../backend/app/security/access.py) before checking the assignment, evidence digest and [tool permissions](../../../../backend/app/security/scopes.py). The [models](../../../../backend/app/models.py) add a restricted compliance assignment and metadata-only tool audit.

## Local evidence

- The [tool tests](../../../../tests/evidence/test_tools.py) exercise the client and server over MCP. Four Support reads succeeded on C-101. Wrong resource, stale version, role overrides, unknown fields and action requests failed with a fixed error. The audit recorded four permitted and twelve denied calls in that test.
- Concurrent Support and Fraud connections retained separate tool sets. Fraud received the route summary only. Expired sessions, revoked accounts, reassignment, safety relabelling and a changed review version blocked existing bindings. A pending payment stayed invisible. Publication invalidated the old session's evidence version.
- The [pipeline suite](../../../../tests/verify_pipeline.py) exercised 40 reads across ten development disputes. The checks excluded raw rider, driver and payment IDs, complaint text, provenance and precise coordinate fields from the results.
- The first focused run passed seven tests and failed the compliance grant setup. The fixture now holds the account while editing its grants and verifies the committed grant before signing in again. The rerun passed. No permission rule was relaxed.

## Replay

Follow the [setup and tool guide](../../../reference/ACCESS_AND_AUDIT.md#shared-read-only-mcp-tools). The pipeline requires the frozen v4 development sample and local zone sources.

```sh
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/evidence/test_tools.py tests/verify_pipeline.py -q -W error --tb=short
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short
backend/.venv/bin/python ci/smoke.py
backend/.venv/bin/python ci/verify_smoke.py
git diff --check
```

**Passed locally.** The final focused run passed 13 checks. The regression suite passed 159 tests with overlapping coverage. Smoke passed, the intentional failure exited 1 and the corrected run exited 0. Corrected build digest was `9ffcfa9b0625ad178010a2c7afe679f7863acedc8801676785605a738195e9f6`.

## Limits

The driver profile uses a synthetic assigned review. No live licence processing was attempted. General orchestration and the specialist handoff remain downstream. Safety tools belong to RHC-018 and automatic safety routing stays independent. Hosted CI and production capacity remain untested. See [the task list](../../../TASKS.md) and [EV-01](../../index.md).

After the module rename to `mcp_server.py`, all 13 focused checks and the local smoke run passed again. Both documentation links resolved. The new smoke input digest was `9499aeaaeed39b0dd3effa02b9b2d4b1fe68e63ddf391e827065c0b68e83ea54`.
