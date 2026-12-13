# RHC-023 · Support workbench model status

13 December 2026 · Model status increment passed locally · FR-09 and NFR-04

The [Support workbench](../../../../frontend/src/Workbench.tsx) shows the generation mode for the current analysis and displays the reviewed note when the primary or backup model succeeds. Rules-only mode has an explicit message. An unknown mode shows Unavailable without displaying a note. The case result and its status clear together when the operator edits the case reference.

| Check | Outcome |
| --- | --- |
| Rules-only result | Passed in Chrome against the isolated FastAPI backend. The workbench showed Rules only, the ₹100 recommendation, citations and the independent approval step. |
| OpenAI and local backup | Passed with only the generation fields replaced in the authenticated case response. Both labels and reviewed notes rendered. The recommendation and approval step stayed visible. |
| Unrecognised mode | Passed. The workbench showed Unavailable and suppressed the unexpected note. |
| Access and layout | Passed. The browser test checked role navigation, a denied case, session expiry, state clearing and the 375 px layout. |
| Live OpenAI and local SLM | Untested under Q-06. The browser fixtures exercised the display. |
| Remaining RHC-023 scope | Pending. The incident board, coarse trip map and scoped chat have their own acceptance checks. |

## Reproduction

Run from the capstone directory with the [local setup](../../../DEVELOPER_GUIDE.md#run-the-react-console) and Chrome available.

```sh
(cd frontend && npm run build)
(cd frontend && npm test)
git diff --check
```

**Passed** · TypeScript checking, the Vite build, one browser workflow and the documentation checks. The browser workflow used a temporary SQLite database and local HTTPS. The test disables model selection on the test backend.
