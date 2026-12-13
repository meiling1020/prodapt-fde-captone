# RHC-022 · First React workbench

12 December 2026 · Passed locally in headless Google Chrome on macOS with Node.js 26.7.0 and npm 11.19.0. FastAPI used a temporary SQLite database, synthetic reports and the RHC-005 fare fixture. No external models, payment calls or production records.

## Replay

Use the [project setup](../../../DEVELOPER_GUIDE.md#run-locally) and [frontend prerequisites](../../../DEVELOPER_GUIDE.md#frontend-checks). From `capstone/` run the following commands. The first install may need registry access. The verified repeat used the cached packages with `--offline`.

```sh
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short
backend/.venv/bin/python ci/smoke.py
cd frontend
npm ci --no-audit --no-fund --offline
npm run build
npm test
```

All 39 backend tests and the smoke check passed. The locked frontend install, TypeScript check, Vite build and one integrated Chrome test passed. A separate `npm run dev` startup check returned the HTML over local HTTPS on port 5173. Stopping that short-lived check interrupted a background Vite transform. The browser suite ran the full application through Vite with FastAPI.

| Requirement | Browser observation |
| --- | --- |
| FR-12 | Signed-out C-101 and C-202 submissions showed receipts without the workbench, decision or safety routing. Support submitted a custom report and received manual review for missing evidence. |
| FR-13, SEC-04 | Invalid login failed. OP-01 remained signed in after reload. C-202 was concealed and OP-02 could not analyse C-101. Logout and a subsequent request without a session removed protected navigation. Admin and Driver landed on their own account views. |
| FR-09 | OP-01 saw ₹100.00, T-101, DEMO-FARE-v1 §2 and an independent approval step. Editing the case cleared the result. The workbench fit a 375-pixel viewport without horizontal overflow. |

The first browser attempt could not bind a local server with restricted permissions. The next run reached the result but failed an exact-text check because the next step and its heading shared an element. Giving the instruction a separate text element fixed the check. The final rerun also tested invalid login.

## Implementation and boundaries

The [frontend](../../../../frontend/) adds React and React DOM for the interface, Vite for local HTTPS proxying and bundling, TypeScript and type packages for checks, and Playwright Core to drive installed Chrome. The [browser test](../../../../frontend/tests/workbench.test.mjs) uses the actual API. The [smoke workflow](../../../../../.github/workflows/capstone-smoke.yml) now runs the frontend build and test. README, task status and evidence index were updated.

Hosted CI and other browsers remain untested. The map illustration is decorative. Incident views, real route maps, chat, operational Admin and Driver views, and approval controls are later tasks.

[Simulated Rider form](report-preview.png) · [Protected Support result](work-preview.png)
