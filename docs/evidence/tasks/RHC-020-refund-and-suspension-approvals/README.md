# RHC-020 · Refund and temporary driver suspension proposals

13 December 2026 · Passed locally on synthetic fixtures · FR-08, BR-01, BR-09, BR-15 and SEC-10

The [local walkthrough](../../../reference/APPROVALS.md#try-sensitive-action-approval) uses the FastAPI routes and a temporary or local SQLite demo. All test accounts use generated passwords. The approval scope ends at an authorised decision.

| Walkthrough | Requester and evidence | Observed result |
| --- | --- | --- |
| Refund | OP-01 requested INR 100.00 for C-101, backed by trip T-101, its reconciled settlement PAY-101 and DEMO-FARE-v1 §2. | ADM-03 approved with refund authority. The published INR 640.00 settlement stayed intact. |
| Suspension | ADM-01 requested a temporary hold on D-55120, backed by restricted Safety review E-302 and DEMO-SUSPENSION-v1 §3. | ADM-03 approved with trust and safety lead authority. The proposal records the intended block on new trips and retention of trip history. |
| Rejection | ADM-03 rejected a separate pending suspension fixture. | The decision and reason were audited. A later attempt to switch the same request to approved received 409. |

Each draft binds the action type, target, evidence version, impact, policy and any refund amount and currency. The server regenerates the draft on submission and decision. The proposal and its audit commit together. Separate Admin duties are checked on every decision. The approver sees the controlled proposal summary. The Safety narrative remains restricted to the Safety team.

**Passed** · The ten focused cases covered omitted and tampered fields, caller-injected requester identity, self-approval with the correct grant, the wrong approval grant, a missing origin guard header, revoked approver access, changed policy or Safety evidence versions, a case promoted to Safety, and a case without a documented Safety review. Repeated submissions and same-reviewer retries returned the original record. Concurrent conflicting decisions committed one outcome. Denial audits contained controlled codes and server-known references. The fresh CLI seed and its retry both passed against a disposable database.

**Passed** · The backend regression suite passed 247 tests with one opt-in macOS OCR test skipped. All eight v4 development pipeline checks passed. Frozen datasets were preserved.

**Passed** · The disposable smoke drill blocked the intentional health failure with exit 1 and accepted the restored build with exit 0. The corrected input digest was `f0fe2a8cedd00a501ff9bb8cd97bd5ae7a457a65565ae165331774a1cbcd1355`. Hosted CI was untested.

**Scope** · RHC-021 covers the executor's final authority check, simulated effects, verification, notifications and reversal. RHC-024 covers the React views. Human Safety reviews are seeded for this demo. No human review creation screen, real payment service or trip-dispatch system was exercised.

## Replay checks

Run from the capstone root with the locked Python environment.

```sh
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/reviews/test_actions.py -q -W error --tb=short
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/verify_pipeline.py -q -W error --tb=short
backend/.venv/bin/python ci/smoke.py
backend/.venv/bin/python ci/verify_smoke.py
git diff --check
```

### Approval chat · 17 December 2026

The selected proposal’s read-only details provide status and evidence for decision questions. Assignment checks still apply to other ticket questions. From frontend, `npm run build` **passed**. The initial `npm test` **failed** because the starter count was checked after the first reply. After moving the check before submission, `npm test` **passed** for requester separation, denied details, independent refund review and verified simulation. The synthetic browser test used rules only for approval guidance. Live providers and suspension-specific chat were **untested**.
