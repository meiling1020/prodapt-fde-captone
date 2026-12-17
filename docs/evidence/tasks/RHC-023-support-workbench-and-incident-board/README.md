# RHC-023 · Support workbench model status

[Current implementation](EXPLANATION.md)

13 December 2026 · Passed locally · FR-09, FR-10, BR-10, NEG-01 and NFR-04

## Model status increment

The [Support workbench](../../../../frontend/src/workbench/Workbench.tsx) shows the generation mode for the current analysis and displays the reviewed note when the primary or backup model succeeds. Rules-only mode has an explicit message. An unknown mode shows Unavailable without displaying a note. The case result and its status clear together when the operator edits the case reference.

| Check | Outcome |
| --- | --- |
| Rules-only result | Passed in Chrome against the isolated FastAPI backend. The workbench showed Rules only, the ₹100 recommendation, citations and the independent approval step. |
| OpenAI and local backup | Passed with only the generation fields replaced in the authenticated case response. Both labels and reviewed notes rendered. The recommendation and approval step stayed visible. |
| Unrecognised mode | Passed. The workbench showed Unavailable and suppressed the unexpected note. |
| Access and layout | Passed. The browser test checked role navigation, a denied case, session expiry, state clearing and the 375 px layout. |
| Live OpenAI and local SLM | Untested under Q-06. The browser fixtures exercised the display. |

## Reproduction

Run from the capstone directory with the [local setup](../../../reference/API_AND_REGIONS.md#run-the-react-console) and Chrome available.

```sh
(cd frontend && npm run build)
(cd frontend && npm test)
git diff --check
```

**Passed** · TypeScript checking, the Vite build, one browser workflow and the documentation checks. The browser workflow used a temporary SQLite database and local HTTPS. The test disables model selection on the test backend.

## Incident board, coarse map and scoped chat

| Check | Outcome |
| --- | --- |
| Incident board | Chrome showed the Bengaluru payment window at 18:00 local time, with a ranked hypothesis. The NYC filter returned an empty result. The API returned aggregate counts and known zones only. |
| Payment details | The isolated ledger showed one masked rider and ₹380.00 unresolved. The browser withheld source identities, obligation IDs and payment IDs. |
| Coarse trip map | C-101 showed DEMO-A and DEMO-B. A GPS jump showed zones A and B, indicated manual review and withheld the refund amount. API tests confirmed that revoked or stale bindings withhold the map. |
| Scoped chat | The announced fare task returned the same ₹100 recommendation. A home-address question was blocked and cleared from the form. The existing audit test checked the denial category and absence of the submitted text, including its synthetic marker. |
| Scope and privacy | Anonymous incident reads returned 401. Driver and Admin requests returned 403. HTTP was rejected, and the board response used no-store. The board excludes event and ticket identifiers, narratives and invalid zone labels. |

The browser fixture imports synthetic records into its temporary database through the application importer. It exercises real API routes and reuses the existing session and model-status tests. The board is bounded to the latest 50 incidents per city selection. Geographic map tiles, production pagination and live model timings are untested in this task.

```sh
(cd frontend && npm run build)
(cd frontend && npm test)
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/verify_pipeline.py -q -W error --tb=short
backend/.venv/bin/python ci/smoke.py
backend/.venv/bin/python ci/verify_smoke.py
git diff --check
```

**Passed** · TypeScript and Vite build, Chrome workflow, 215 regression tests and eight v4 pipeline checks. The first regression run caught uninitialised map state when evidence changed during a Fraud handoff. After the fix, the regression explicitly verifies map omission for stale evidence and revoked access.

**Passed** · Smoke blocked the intentional failure with exit 1 and accepted the corrected build with exit 0. Corrected input digest `85e2895020a0b625f2d0bd23b8c4c22a245dffb918ab6c6db2ccbd061b305014`. Local documentation links and whitespace checks passed.

## Fare follow-ups

Scoped chat recognises questions about a higher fare, the recommended refund and the applicable policy. It matches complete phrases in the request handler, using no question text in search or provider prompts. Answers come from the same scoped, verified analysis after the evidence and access checks.

- The API returned case-specific fare amounts, an approval-bound refund recommendation and a verified policy citation. An Operator 02 request for the same case returned 404, and removing the trip link produced a review response without an amount or citation.
- A mixed fare and home-address request was denied. The denial category was audited without storing the submitted question. The Chrome workflow verified the ₹260 difference from the estimate, the existing policy citation and the private-question restriction.

```sh
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/verify_pipeline.py -q -W error --tb=short
(cd frontend && npm run build && npm test)
backend/.venv/bin/python ci/smoke.py
git diff --check
```

**Passed** · 219 backend tests, eight v4 pipeline checks, the frontend build and the Chrome workflow. The live model providers were untested in this follow-up.
The smoke check passed with input digest `a39d38b3250139ebcf768736e063d8d79e185797bb37ce48e081dae1024c67b2`. Documentation links and whitespace checks passed.

## Sidebar layout follow-up

The existing React routes now share left navigation, with an active page indicator and account actions. Narrow browsers show the same controls above the work area. The TypeScript and Vite build and the Chrome workflow passed. Browser assertions checked the sidebar beside the workbench at 1280 px, navigation above the content at 375 px, and the existing role restrictions. A screenshot was captured from the isolated browser run using the seeded fare case.

## Shared navigation for all roles

The sidebar uses the same 15 destinations across Support, Admin and Driver. A working, authorised destination opens normally. Planned and Restricted destinations are both disabled, with the server's permissions taking precedence over availability. The Copilot chat destination focuses the existing case question field without clearing the selected case.

**Passed** · `(cd frontend && npm run build && npm test)`. Chrome checked the common tab list, the Safety team's planned queue, the Driver's planned trips and earnings, disabled restricted tabs after sign-out, and keyboard focus for scoped chat. The existing checks still covered the narrow layout and protected workflows.

## Hide unavailable navigation

The follow-up supersedes the disabled-tab display. The left sidebar now renders only implemented destinations allowed for the current session. Admin and Driver keep their account menu while their operational screens are pending.

**Passed** · `(cd frontend && npm run build && npm test)`. Chrome checked the exact Support destination list, absence of pending and restricted views for Admin and Driver, and removal of protected navigation on sign-out or session expiry.

## Desktop design alignment

The Workbench shows verified estimate, settlement, fare and correction amounts from a typed API comparison. Older responses keep the existing explanation. Copilot chat puts the question field in its own page state for the same selected case. Incident cards separate ranked causes from masked settlement evidence. Rider intake uses the same page header treatment.

An Admin with the Safety team grant opens the read-only queue backed by the existing `GET /safety` API. The frontend displays case references, severity, UTC receipt and routing deadline, acknowledgement status and the server-provided checklist. Refresh and filtering do not change a case. The browser test verifies a pending acknowledgement after refresh and confirms the restricted case narrative is absent. Existing backend access tests verify denials, and the browser hides the queue from Support and Driver accounts.

**Passed** · `(cd frontend && npm run build && npm test)`, 219 backend tests via `backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short`, and eight v4 checks via the same command with `tests/verify_pipeline.py`. Chrome covered the simulated Rider receipt, fare comparison, scoped chat, incident board, Safety filters, account navigation and protected view cleanup.

**Pending** · Acknowledgement writes, licence review, approvals and Driver records. The fully authorised Admin in the mockups is a design assumption. The demo account retains its existing grant.

## Ticket details by category

15 December 2026 · FR-03, FR-04, FR-05, FR-09, FR-12 and FR-13

| Check | Outcome |
| --- | --- |
| Fare and route | **Passed** · Chrome exercised a cited ₹100 fare recommendation and the independent approval step. Route analysis showed measured distance without a refund control. |
| Payment | **Passed** · A new rider report for T-101 showed the ₹640.00 settlement and ₹40.00 correction. An older report without a verified link showed the manual review state. The API returned only status, amount, currency and time, denied unassigned and unauthorised accounts, and withheld payment activity after trip ownership changed. |
| Lost item and Safety | **Passed** · Chrome checked the assigned lost-item narrative and manual follow-up view, verified that payment results cleared when switching tickets, and exercised the Safety timeline and existing acknowledgement flow. |
| Model modes | **Passed** · Rules-only analysis in the isolated browser run. OpenAI and local SLM display states used response fixtures. **Untested** · Live providers for this increment. |

The first browser run was blocked by local HTTPS startup under sandbox restrictions. A run with local server access reached the payment view and exposed an alias lookup error. Switching the ownership lookup to the stored alias field corrected the problem. The focused API regression and isolated Chrome run then passed.

**Passed** · TypeScript, Vite, one Chrome workflow, and 306 backend checks, including the seeded leakage regression. **Blocked** · One optional licence OCR test skipped because it requires LiteParse with a provisioned OCRia-nano model.

```sh
(cd frontend && npm run build && npm test)
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/tickets/test_intake.py::test_payment_activity_requires_verified_rider_trip_and_support_assignment -q -W error --tb=short
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short -rs
```

## Rider follow-up and suspension eligibility

15 December 2026 · FR-05, FR-08, FR-09 and FR-13

- **Passed** · Chrome showed **Urgent rider follow-up** above the timeline for TKT-202, with rider contact as the first checklist step. It showed the suspension action only on the assigned TKT-302 fixture with a documented driver review, and submitted that proposal for approval.
- **Passed** · API tests covered an assigned ticket with review evidence, one without review evidence and an unassigned ticket with review evidence. The Workbench exposed an eligibility flag without driver review fields. The existing action tests checked independent approval and simulated execution.
- **Passed** · TypeScript and Vite build, isolated Chrome workflow, 306 backend checks and localhost frontend and API health checks. **Blocked** · One optional OCR check requires LiteParse and its provisioned model.

## Safety report and applicable policy

15 December 2026 · FR-05, FR-09, FR-13, BR-08 and SEC-09

- **Passed** · Chrome showed the original submitted category and the S1 policy reference and rule on TKT-202. The assigned reviewer opened and hid the rider statement from the ticket pane.
- **Passed** · API tests verified the structured report and the audited, same-origin statement reveal. The API denied unauthenticated and unauthorised reads and withheld the report after reassignment. Queue responses continued to exclude the statement. The reveal audit stored the actor, reference, field and purpose.
- **Passed** · Frontend build, isolated Chrome workflow, 306 backend checks and delivery of the updated Safety detail over localhost HTTPS. **Blocked** · One optional OCR check requires LiteParse and its provisioned model.

**Passed** · Inline statement follow-up. The frontend build and Chrome workflow verified that the statement appears on opening the assigned ticket, clears when switching tickets and stays out of Safety chat. Localhost served the updated frontend with the existing audited statement API.

## Rider safety answers and sample categories

**Passed** · FR-05, FR-09 and FR-12. The Chrome workflow checked all three safety inputs on a fare dispute, submitted a Safety concern and read back the three selected values from its temporary SQLite database. After the TKT-202 correction, Chrome displayed **Safety report** as its ticket category and **Safety concern** as its submitted category. Separate API tests exercise routing a real fare submission to Safety. The original TKT-202 category correction was audited in the local database, and the severity, receipt time, deadline and acknowledgement were verified across the update. The frontend build and isolated Chrome workflow passed.

**Passed** · 304 backend checks. **Blocked** · The optional OCR check needs the locally provisioned OCRia-nano model.

## Rider reports on ordinary tickets

**Passed** · FR-09, FR-12 and FR-13. Chrome checked the statement and submitted details on fare, route, payment and lost-item tickets, including a missing trip reference. An Admin viewing another reviewer's ordinary ticket saw the overview without the rider report. The API tests verified the assigned report projection and access denials. The frontend build, Chrome workflow, 304 backend checks and localhost update passed. The optional OCR check was skipped because the local model was unavailable.

**Passed** · The Chrome workflow opened the four new ADM-01 sample reports TKT-111 through TKT-114. The seed ran twice in the local database and all four tickets retained their IDs, intended assignments and report rows. The backend suite passed 304 checks with the optional OCR case skipped.

## Linked trips on Admin samples

**Passed** · FR-03, FR-04, FR-09 and FR-13. Chrome opened trip details on all four examples, ran the TKT-111 fare and TKT-114 route analyses, and found the pending TKT-112 payment. TKT-113 showed the verified trip for manual lost-item follow-up. The report API withheld trip details after trip ownership changed. The frontend build and 304 backend checks passed, with optional OCR skipped.

**Passed** · The local SQLite seed linked TKT-111 through TKT-114 to T-111 through T-114. Repeating the seed preserved assignment, status and receipt time and produced one link audit event per ticket. The updated API and frontend responded over localhost HTTPS.

**Passed** · Rider form follow-up. Chrome verified that **Safety details** appears for **Safety concern**, disappears for ordinary categories and clears previous answers when switching away. The frontend build and live frontend check passed.

## Admin ticket assignment

**Passed** · The inline **Assignment** dropdown covers FR-09 and FR-13. From `frontend/`, `npm run build` passed and `npm test` passed in Chrome with temporary SQLite data. The browser check covered immediate Support reassignment, the prior value after a simulated 409, the updated list and loss of the previous reviewer's report view. It also verified that the Safety dropdown excludes Support-only reviewers. An initial sandboxed run failed to start the local HTTPS API. The rerun with localhost and Chrome access passed.

**Passed** · From `capstone/`, `backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/security/test_access.py -k 'admin_assigns_only_eligible_reviewers_and_hands_off_access or admin_workbench' -q -W error` passed both tests. The backend checks used synthetic fixtures for Support and Safety transfers and verified scope, reviewer eligibility, stale writes and the persisted audit.

**Passed** · FR-09 and FR-13. Chrome transferred an ordinary ticket from an Admin to a Support Agent and verified that the former reviewer lost the report view. API tests checked Support and Safety reviewer eligibility, stale assignments, replay, audit history, recipient access and preserved Safety receipt and deadline. Transfers with a pending sensitive action were blocked.

**Passed** · Frontend build, Chrome workflow and 305 backend checks. The live API listed the new Support Agent accounts as eligible reviewers and concealed assignment options for a Safety ticket owned by another Admin. The optional OCR case was skipped because the local model was unavailable.

## Rider outcome replies

### Drafts grounded in the ticket policy

**Passed** · From `capstone/`, `backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/evidence/test_policy_pdfs.py tests/evidence/test_generation.py tests/tickets/test_intake.py tests/reviews/test_actions.py -q -W error` passed 65 tests. Offline checks covered exact citation reuse, reviewed policy wording, customer-facing text without internal references, the missing-policy path, and revocation during generation. The TypeScript build and Chrome workflow passed.

**Passed live locally** · The [demo indexing command](../../../reference/WORKBENCH.md#build-the-25-ticket-demo) indexed 13 PDFs and reconciled 55 clause vectors. Drafts for TKT-206, TKT-112, TKT-101 and TKT-126 matched the clause ID, file and page returned by hybrid policy search. Each remained unsent. TKT-105 returned a manual reply prompt when the trip could not support policy retrieval. An earlier payment attempt returned model draft unavailable. The final live checks succeeded on the first attempt for all four drafts.

### Model-written drafts with the local SLM

**Passed** · OpenAI and local SLM fixtures returned model-written text using reviewed phrase counts from the matching Bitext intent. The tests verified rejection of sensitive contact details and unsupported outcomes, the draft-only model setting, verified and reversed refund handling, and the unavailable-model response. Run from `capstone/` with `backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/evidence/test_generation.py tests/tickets/test_intake.py tests/reviews/test_actions.py tests/tickets/test_safety_review.py -q -W error`. All 73 tests passed. From `frontend/`, `npm run build` and the Chrome workflow in `npm test` passed.

**Passed live locally** · The local Qwen2.5 1.5B checkpoint served drafts through a dedicated Python environment. The initial repository-root Python environment failed to import Transformers because of its installed Hugging Face Hub version. The compatible environment loaded the local weights. Through the running Workbench proxy, the assigned demo reviewers generated two distinct Safety drafts and one Support draft in 1.19–1.70 seconds. Both tickets still showed an unsent reply afterward.

**Untested live** · OpenAI was unconfigured. The OpenAI path passed the offline HTTP fixture.

### Earlier reply checks

**Passed** · From `frontend/`, `npm run build` and `npm test` passed after enabling draft generation with existing text. Chrome verified that a failed generation preserved the message, a successful generation replaced it, and **Undo generation** restored the previous text before sending.

**Passed** · Editable reply drafts for PRD §3, FR-09 and FR-13. From `frontend/`, `npm run build` and `npm test` passed. Chrome generated a template draft, edited it and sent the edited message only after the reviewer selected **Send reply**. After restarting the API, the signed-in local demo returned a template draft and the ticket's sent reply remained empty.

**Passed with offline provider fixtures** · From `capstone/`, `backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/evidence/test_generation.py tests/tickets/test_intake.py tests/tickets/test_safety_review.py tests/reviews/test_actions.py -q -W error` passed 69 tests. OpenAI and local SLM fixtures verified provider order, Bitext-only tone counts in the local request, denied-provider handling and protected prompt and response data. API tests verified that unassigned reviewers and already-replied tickets cannot draft. A refund appeared in the draft after verification and was omitted after reversal. The first backend run counted a background Safety request as a fare request. The corrected fixture distinguishes the two request types.

**Untested** · Live OpenAI and the local SLM were unconfigured. The local Bitext CSV was read successfully for all six draft categories.

## Five tickets per demo category

**Passed** · The demo assignment API transferred TKT-122 from OP-01 to ADM-01. The Admin session opened its rider report and trip details and confirmed the fare analysis requires manual review. A fresh seed preserved the Admin assignment and the 25-ticket count. The frontend build and Chrome workflow passed, including the assignment notice and visible assignee on overview-only tickets.

**Passed** · From `capstone/`, `PYTHONPATH=backend backend/.venv/bin/python scripts/demo/seed_ticket_demo.py --source .runtime/copilot.sqlite3 --output .runtime/demo-tickets-25.sqlite3` built an isolated database. SQLite reported five active tickets per category and no foreign-key violations. The live Admin Workbench returned 25 tickets. The original database retained its pending suspension proposal.

**Passed** · The demo API checks verified refund, no-refund and sparse-GPS fare cases, three route outcomes, settled and corrected payments, failed attempts, duplicate settlements, a linked lost-item report and all four Safety levels plus a case awaiting review. A live local-model draft on TKT-206 stayed unsent. `backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/security/test_access.py tests/tickets/test_intake.py tests/reviews/test_actions.py -q -W error` passed 59 tests.

**Passed** · Recovery from an older running API. The original localhost process advertised no reply routes. A graceful restart exposed both routes and created the reply table in the existing SQLite database. A signed-in demo reviewer loaded the reply state through the Workbench proxy with HTTP 200. From `frontend/`, `npm run build` and `npm test` passed, including the older-API message and successful Retry.

**Passed** · PRD §3, FR-09, FR-12 and FR-13. From `frontend/`, `npm run build` and `npm test` passed. In Chrome, the assigned Support Agent and Safety Admin each sent an outcome. After a lost Support response, retrying the same text displayed the committed reply. The Rider saw one message per ticket after signing back in.

**Passed** · From `capstone/`, `backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/tickets/test_intake.py tests/security/test_access.py -q -W error` passed 44 tests. The reply test checked reviewer and Rider scope, invalid input, SQLite persistence, idempotent retry, conflicting replies and the audit event. The same command with `tests/tickets/test_safety_review.py tests/reviews/test_actions.py` passed 30 tests. The reply workflow used synthetic data and simulated in-app delivery.

## On-demand policy search

**Passed** · TKT-122 returned cosine similarity `0.8095` and final hybrid rank `1` in the live demo. From `capstone/`, `backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/evidence/test_policy_pdfs.py -q -W error` passed seven tests. From `frontend/`, the build and Chrome workflow passed. The first Chrome run inherited the demo's reply-only model setting. The rerun disabled that setting in the test environment.

**Passed** · FR-07 and FR-09. Chrome confirmed that opening a ticket does not request its policy. **Search policy** retrieves the cited PDF clause for fare, route, payment, lost-item and assigned Safety reports. Chrome also verified a retry after a simulated failure and the empty result for an unverified payment ticket. The React build and all five policy API and retrieval tests passed.

**Passed** · A disposable Chroma index reconciled all 55 clauses from 13 PDFs. Local MiniLM hybrid retrieval returned `RD-PAY-BLR-v1-02` for the duplicate UPI capture query.

**Passed** · The policy button displays the returned clause's retrieval score after a search. The same duplicate-capture query scored `0.0328` with hybrid RRF and `7.8759` with BM25. Chrome checked that the score is absent before the click and displays with the citation afterward. The frontend build and 19 focused backend checks passed. The restarted local HTTPS app returned a hybrid score of `0.0328` for an assigned Support ticket.

**Passed** · The displayed relevance now uses a 0–1 scale. Hybrid search displays cosine similarity and keyword-only search displays the fraction of protected query terms found in the clause. RRF and BM25 still order the results. The duplicate-capture query retained the same citation and returned `0.7019` for hybrid relevance and `1.0000` for keyword coverage. The build, Chrome integration test and 20 focused backend checks passed. The restarted local API returned `0.6920` for TKT-007.

### Ticket detail fields · 16 December 2026

**Passed** FR-05, FR-09 and FR-12 display checks. From `frontend/`, `npm run build` and `npm test` passed. Chrome verified the report time, submitted category and trip reference on fare, payment, route and lost-item tickets. Safety answers remained visible on TKT-202. Rider intake and routing were unchanged.

## Support self-assignment

FR-09 and FR-13 passed in isolated fixtures. Chrome checked that the unassigned view hides the synthetic report until the agent claims it, opens the claimed ticket and removes it from the available queue. Concurrent API calls from two agents produced one owner and one assignment audit record. Tests covered region, role, Safety, resolved and deleted ticket exclusions.

- **Passed** from `frontend/` with `npm run build` and `npm test`.
- **Passed** from the capstone directory with `LANGSMITH_MONITORING=false RHC_LANGSMITH_MONITORING=false backend/.venv/bin/python -m pytest -c backend/pyproject.toml -q --tb=short tests/security/test_access.py tests/operations/test_regions.py tests/reviews/test_actions.py` for 52 tests. An earlier run passed with optional LangSmith export warnings. The repeat run disabled monitoring.
- **Untested** with live ticket mutations. The demo database had no unassigned Support tickets, and existing assignments were preserved.

## Shared Support and Admin layout

FR-09 and FR-13 passed on 17 December 2026 with synthetic fixtures. From `frontend/`, `npm run build` and `npm test` passed. Chrome compared horizontal panel positions, widths and padding at 1280px, tested ID and title filters, and checked stacked details and self-assignment at 375px. The unassigned preview withheld the report, agent chat, deletion and random assignment. Backend tests were not rerun for this frontend-only change.

### Safety contact availability

**Passed** · PRD phone unmasking and assignment controls. From capstone, `backend/.venv/bin/python -m pytest -c backend/pyproject.toml -q --tb=short tests/reviews/test_review_screens.py tests/tickets/test_intake.py tests/security/test_access.py` passed 57 tests including absent grants, missing contacts and audited reveal. From frontend, `npm run build` and `npm test` passed with synthetic reports. Earlier browser runs failed on the old button location and a duplicate button after acknowledgement. The corrected run checked missing contact text, reveal and hide. Live models were untested because contact availability uses stored data only.

## Rider reply prompt and next steps

17 December 2026 · PRD §3, FR-09, FR-13 and §7 · [System prompt and reviewed wording](../../../../backend/app/services/tickets/reply_drafts.py) · [Reply form](../../../../frontend/src/workbench/TicketReply.tsx)

The [Day 13 prompt engineering exercise](../../../../../Week%203/Day13%20-%20Prompt%20Engineering%20and%20Structured%20Output/Notebook/Day13_Prompt_Engineering_and_Structured_Outputs_Demo.py) teaches role, task, context, format, examples and constraints. Both providers act as a RideDesk rider support specialist. They receive a topic, verified policy summary, Bitext style counts and numbered options. Three few-shot examples cover duplicate charges, repeated tolls and immediate danger. The last case has only one permissible next step. The prompt asks for a single JSON object such as `{"opening":1,"step":1}`. The server rejects unknown fields, invalid IDs and free text.

For a duplicate payment, an example editable draft reads as follows.

> Thank you for contacting us about your trip payment. We check whether two payments went through for the same trip. A pending entry alone does not confirm a second charge.
>
> Check your bank activity for this trip and see which entries are pending or completed.

The server substitutes a confirmed credit and payment-method check only after verifying the refund. Refund status stays out of the prompt. The privacy reminder and provider attribution appear in two separate paragraphs outside the editable reply. Sending requires a separate reviewer action.

### Checks

- **Passed · Fixtures and rules-only paths.** From capstone, `backend/.venv/bin/python -m pytest -c backend/pyproject.toml -q --tb=short tests/evidence/test_generation.py tests/evidence/test_policy_pdfs.py tests/security/test_guardrails.py tests/reviews/test_actions.py tests/tickets/test_intake.py` passed 104 tests with monitoring disabled. Coverage includes invalid selections, refund reversal, denied access, missing evidence and manual drafting during model outages.
- **Passed · Browser.** From frontend, `npm run build` and `npm test` passed. Chrome checked both provider labels separately from the privacy reminder, draft editing, undo and simulated sending using fixtures.
- **Failed · Initial Qwen format.** Synthetic payment and safety responses failed validation when choices were unnumbered arrays in the system prompt. OpenAI passed both. Moving numbered choices into the input and explicitly requiring one object corrected Qwen output without weakening validation.
- **Passed · Live synthetic inputs.** After `npm run api`, the UI health proxy returned 200. The generation adapter ran with each provider isolated and no rider messages sent. Each sample passed the output validator. These are individual observations, not latency guarantees.

| Synthetic topic | OpenAI gpt-6-luna (ms) | Local Qwen2.5 1.5B (ms) |
| --- | ---: | ---: |
| Payment | 1913 | 1028 |
| Fare dispute | 1872 | 501 |
| Route | 1226 | 514 |
| Lost item | 1026 | 535 |
| Safety | 1214 | 548 |

**Untested** · Rider satisfaction and live delivery. Browser tests use synthetic fixtures and the application simulates sending.

### Single applicable policy panel

**Passed** · PRD §3 Workbench. From frontend, `npm run build` and `npm test` passed. Chrome checked exactly one Applicable policy heading and one Search policy button for fare, route, payment and lost-item tickets in Support and Admin views. Ticket changes still clear the previous policy result.

## Policy relevance and safe ticket context

17 December 2026 · PRD §3 and §7 · [Relevance for generated replies](../../../reference/POLICY_SEARCH.md#relevance-for-generated-replies)

- **Passed · Fixtures and rules-only behaviour.** From capstone, `backend/.venv/bin/python -m pytest -c backend/pyproject.toml -q --tb=short tests/evidence/test_generation.py tests/evidence/test_policy_pdfs.py tests/security/test_guardrails.py tests/reviews/test_actions.py tests/tickets/test_intake.py` ran 114 tests with monitoring and hosted vector access disabled. With the cutoff overridden to 0.70, both provider requests included reviewed ticket fields. A score of 0.69999 omitted the policy and citation and 0.70 included them. No raw narrative marker, ticket ID, trip ID, clause ID or passage reached either simulated provider. Tampered evidence still blocked generation.
- **Passed · UI.** From frontend, `npm run build` and `npm test` passed. Chrome checked that a 0.30 result remained available for review below the 0.50 cutoff and that a ticket-only draft cleared the previous citation.
- **Passed · Live adapters with synthetic payment details.** After `npm run api`, the active cutoff was 0.50 and the UI health proxy returned 200. OpenAI accepted both excluded and included guidance cases (1603 and 1395 ms). Local Qwen accepted both (1087 and 513 ms). Each rendered draft contained the reviewed summary only when enabled. No rider messages were sent.
- **Untested** · Calibration of the default cutoff against human relevance judgements across both retrieval modes.

### Ticket detail alignment

From frontend, `npm run build` **passed**. The first `npm test` **failed** the row alignment check. After aligning the label with the controls independently of helper text, `npm test` **passed**. The synthetic Safety ticket check compares vertical centers within 2 px for assignment and policy search at 1280 × 840. Narrow-screen alignment was **untested** by this assertion.

### Named Support agent in incident chat · 17 December 2026

FR-09 and FR-13. **Passed** with synthetic data. From capstone, `PYTHONPATH=backend LANGSMITH_MONITORING=false backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/operations/test_incident_review.py tests/tickets/test_orchestrator.py -q -W error --tb=short` passed 14 tests. Checks include denied callers, appended restricted requests, changed recipients, inactive agents, pending approvals and recorded transfers. From frontend, `npm run build` and `npm test` **passed**. Chrome used an isolated database to confirm 21 matched tickets to OP-02 and back to OP-01. The named command uses rules only. Live model calls and transfers in the running demo were outside this check.
