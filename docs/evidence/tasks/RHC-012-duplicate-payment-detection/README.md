# RHC-012 · Payment reconciliation

[Current implementation](EXPLANATION.md)

## Historical verification

13 December 2026 · FR-02, BR-03 and SEC-01 · Offline, deterministic checks in temporary SQLite databases

The [three-obligation test](../../../../tests/operations/test_payments.py) and the [full v4 check](../../../../tests/verify_pipeline.py) ran separately. The latter compared the entire published ledger with the Bengaluru payment window and opened the offline labels after both predictions. No evaluation answers enter the service.

| Synthetic trip | Observed evidence | Result |
| --- | --- | --- |
| T-301 | Two distinct ₹380 settlements for one obligation | One affected rider with ₹380 outstanding |
| T-302 | One settlement and one pending authorisation | Excluded |
| T-303 | A repeated event for one payment | Excluded |

All 17 input events reconciled to 16 distinct published events and one replay. The full ledger and incident each yielded exactly the labelled trip and one rider alias. This verifies the synthetic cases only. The 2,400 tickets do not measure the number of riders charged twice.

## Implementation and limits

- [Reconciliation](../../../../backend/app/services/operations/payments.py) uses trip provenance, pickup zone and the extra transaction's first settlement time. It includes earlier original settlements and later corrections. [Intake](../../../../backend/app/services/operations/ingest.py) recognises failed attempts. Equal positive amounts are a prototype assumption. Ambiguous evidence is withheld for review.
- [The endpoint](../../../../backend/app/routers/operations/incidents.py) uses [HTTPS enforcement](../../../../backend/app/main.py), a current Support session and server-resolved incident scope. Tests cover missing configuration, anonymous requests, Admin and Driver denial, unrelated zones, the end boundary, stable aliases, masked payment references and late credits. See [setup](../../../reference/INCIDENTS.md#check-affected-riders).
- This is identification only. No refund, notification or live payment call ran. Future proposals must check remaining funds and avoid overlapping compensation with fare corrections. Admin assignment, the browser workflow, hosted CI and external providers remain untested.

## Replay

```sh
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/operations/test_payments.py tests/verify_pipeline.py -q -W error --tb=short
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short
backend/.venv/bin/python ci/smoke.py
backend/.venv/bin/python ci/verify_smoke.py
git diff --check
```

**Passed locally.** 15 focused checks and 150 regression tests passed with overlapping coverage. The smoke run passed. The intentional failure exited 1 and the corrected run exited 0. Corrected input digest was `91cadd2d1894a6c4e7c2d57152e5250aa65dcce955e9e2476219220f6e26fd64`. See [the task checkpoint](../../../TASKS.md) and [EV-01](../../index.md).
