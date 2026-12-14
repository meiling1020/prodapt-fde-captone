# RHC-011 · Incident correlation and root-cause ranking

12 December 2026 · Passed locally · FR-02 and BR-05 · Deterministic rules on v4 development data

The [service](../../../../backend/app/services/operations/incidents.py) used published records in a temporary seeded SQLite database. The [offline verifier](../../../../tests/verify_pipeline.py) compared exact alert membership and leading hypotheses to the evaluation file after correlation. All five matched. These are synthetic development examples. They do not establish predictive accuracy on unseen incidents.

| Service | Leading hypothesis | Alerts | Tickets |
| --- | --- | ---: | ---: |
| Payments | Payment outage with gateway timeouts and retries | 120 | 2,400 |
| Maps | Map error | 120 | 100 |
| Fares | Fare-rule error | 120 | 100 |
| Pricing | Surge bug | 120 | 100 |
| Location | Possible GPS spoofing ring | 120 | 100 |
| **Total** | | **600** | **2,800** |

Bengaluru on 12 December 2026 from 18:00 inclusive to 18:30 exclusive IST reconciled to 70 alerts and 1,400 tickets in A and 50 alerts and 1,000 tickets in B. Five unique payment events supplied activity evidence. Settlement analysis and affected parties belong to RHC-012. The remaining 17,200 development tickets stayed outside the groups.

## Checks and decisions

- **Passed** · [Synthetic tests](../../../../tests/test_incidents.py) covered the exact half-hour boundary, configurable 15-minute windows, five-minute links and a 301-second gap. Different cities, local map errors, uncorroborated payment zones, separated bursts, unrelated tickets, restricted narratives and pending records remained separate or excluded.
- **Passed** · Unknowns and ties were explicit. Evidence weights were capped by type. No hypothesis was confirmed. The [README](../../../DEVELOPER_GUIDE.md#rank-incident-causes-locally) documents scoring and provisional Q-08 choices. Window starts use UTC epoch alignment.
- **Passed** · A late event revised the counts and a late zone could change the anchor of a merged incident. The protected [revision table](../../../../backend/app/models.py) stores an opaque incident ID, membership digest, time, reason and counts. Changes are observed on refresh. Running correlation twice on v4 left five revisions. Two CLI runs returned identical aggregate output.
- **Untested** · Hosted CI, load and production incident feeds. The protected workbench integration is scheduled for RHC-023. There were no model calls, customer notifications or financial actions.

## Replay

From the capstone directory, use [the local setup](../../../DEVELOPER_GUIDE.md#run-locally). The focused suite seeds and imports into temporary storage. The final command uses the configured database and requires the [v4 import](../../../DATA_GUIDE.md#import-v4-development-data).

```sh
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/test_incidents.py tests/verify_pipeline.py::test_development_incidents -qs -W error --tb=short
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short
backend/.venv/bin/python ci/smoke.py
backend/.venv/bin/python ci/verify_smoke.py
git diff --check
PYTHONPATH=backend backend/.venv/bin/python -m app.services.operations.incidents
```

Eight focused checks and 137 regression tests passed, with overlapping coverage. Smoke passed. The temporary drill blocked the intentional failure with exit 1 and passed the corrected build with exit 0. Corrected digest was `9de7d67f8b0f481ada3d5d31eaed63bbcd35f7fffe48f065e7fe7b1fbb5b5a76`. See [the task checkpoint](../../../TASKS.md) and [EV-01](../../index.md).
