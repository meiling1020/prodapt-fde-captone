# RHC-007 · Data contracts and agent tool permissions

12 December 2026 · EV-01 · Passed locally on backend 0.1.0 with Python 3.14.7. Offline synthetic fixtures, temporary SQLite and rules only. RHC-002 supplied the accounts and grant checks.

## Replay

From the capstone directory after [backend setup](../../../reference/API_AND_REGIONS.md#run-locally), run the following commands.

```sh
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/test_contracts.py -q -W error --tb=short
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short
backend/.venv/bin/python ci/smoke.py
backend/.venv/bin/python ci/verify_smoke.py
```

| Check | Local outcome |
| --- | --- |
| Contract suite | Passed 46 tests |
| Full backend suite including authentication, intake, urgent routing and fare analysis | Passed 86 tests |
| Smoke | Passed, exit 0 |
| Disposable copy with intentionally broken health response | Failed as expected, exit 1. The verifier confirmed suppression of fixture output. |
| Restored copy | Passed, exit 0. Input SHA-256 matched the direct smoke run. |

Passing input SHA-256 was `09dfcd2d120ce6c08f890f9656ad3ea920f9bc326946bb1f7351b70a4d117a99`. The intentionally broken copy produced `7bc92793aa19f9968ffdc22b1357290fa17b8ae434cb014bd76571b24bc31ec7`.

## Acceptance evidence

| Requirement | Observed result |
| --- | --- |
| FR-18 | Validated trip, routed case and action records. Rejected invalid coordinates, chronology, labels, duplicate IDs, missing references, self-approval and evaluation fields. An unlinked S1 record remained valid without a reviewer. |
| BR-10 | Converted 15:30 at UTC+05:30 to 10:00 UTC. Preserved INR 640.10 and synthetic provenance. Rejected naive times, float money and sub-cent amounts. |
| SEC-04 | Exercised all four task allowlists. Rejected another case, stale version, mismatched resources, wrong agent, revoked grants, inactive user and pending assignment. No tool permitted evaluation answers, unmasking or execution. |
| Denial and privacy checks | Accepted a queue denial without case or actor. Rejected extra sensitive fields. Checked formatted validation errors and exclusion of coordinates and complaint text from normal exports. |

## Scope and limitations

[Contracts](../../../../backend/app/contracts.py) share the case type with [intake](../../../../backend/app/services/tickets/intake.py). [Agent permissions](../../../../backend/app/security/scopes.py) are pure checks exercised by [the tests](../../../../tests/test_contracts.py). Documentation changes cover the [project README](../../../reference/ACCESS_AND_AUDIT.md#data-contracts-and-agent-permissions), [task checkpoint](../../../TASKS.md) and [EV-01 index](../../index.md).

RHC-010 owns storage of pending assignments and ingestion reconciliation. RHC-013 owns MCP dispatch and fresh server bindings. RHC-026 owns denial logging. Approval checks here validate record shape only. No release gate or end-to-end privacy claim follows from these tests. Hosted CI, browser, OpenAI, local SLM, embeddings and external systems were untested in this backend increment. EV-02 remains blocked on the panel pack.
