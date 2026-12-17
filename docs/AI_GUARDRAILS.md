# AI guardrails

RideDesk checks model inputs, retrieved evidence and generated replies against [PRD §7](PRD.md#7-privacy-and-security-requirements), particularly SEC-01, SEC-03, SEC-04 and SEC-06. A report can contain suspicious instructions and still describe an emergency. Deterministic triage runs independently of generation.

## What reaches a model

The [generation service](../backend/app/services/generation.py) rebuilds and validates each record before using either OpenAI or the local SLM. Even an unchecked copy with an extra field is rejected.

| Workflow | Permitted context | Accepted model contribution |
| --- | --- | --- |
| Chat intent | Fixed topic candidates, prior topic and explanation flag | One permitted intent or a request for clarification |
| Fare investigation | Refund recommendation and route deviation flag | A code selecting a server-written note |
| Safety screening | Category and five risk indicators | A review or clear signal that cannot cancel direct S1 routing |
| Local Safety severity suggestion | Fixed safety vocabulary from the statement, structured rider answers, verified trip completion and verified ownership of a prior Safety receipt | An optional S1–S4 suggestion visible only to the assigned Safety reviewer |
| Rider reply | [Allowlisted ticket fields](reference/POLICY_SEARCH.md#relevance-for-generated-replies), reviewed Bitext phrase counts, eligible policy summary and numbered wording options | Two integer IDs for an opening and a topic-specific next step |

Raw complaints, chat, OCR, coordinates, names, identifiers and retrieved passages stay out of these prompts. The permitted signals still convey limited information about a case. Treat provider access as sensitive.

The [local Safety classifier](../backend/app/services/tickets/severity_suggestion.py) projects the narrative to approved vocabulary before local MiniLM encoding. Only the restricted API handles the original. The suggestion and its features stay out of provider requests, search indexes and logs. The API rechecks the reviewer, queue state and evidence before returning the result.

## How injections are contained

- **Chat and actions.** Only supported questions reach the existing agent workflows. MCP tools recheck access. Model requests expose no tools. A model cannot approve a refund or suspension.
- **Retrieved evidence.** The [reply endpoint](../backend/app/routers/tickets/ticket_replies.py) resolves the applicable policy again and checks the pinned PDF, version, file, clause, page and passage. A mismatch stops drafting before generation.
- **Output.** Duplicate JSON keys, tool requests, refusals and unapproved wording stop model assistance. An unavailable primary can trigger fallback. A rejected answer cannot. Implausible token counts are omitted from usage metrics.
- **Human review.** The [reply validator](../backend/app/services/tickets/reply_drafts.py) renders approved wording and adds refund confirmation only after a verified credit. The server adds the selected next step and includes a verified explanation only when relevance meets the configured minimum. For a verified refund it substitutes the confirmed outcome and credit check without exposing refund status to the model. Reviewers can edit or write a manual reply. Those edits are outside the model filter and require human review.

## Verification

Run from the capstone directory with the backend environment installed.

```sh
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/security/test_guardrails.py tests/security/test_sinks.py -q -W error
COPILOT_VERIFY_LITEPARSE_OCR=1 backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error --tb=short
```

The [CI leakage check](../ci/security.py) runs the [prompt injection and privacy regression cases](../tests/security/test_guardrails.py) alongside the [seeded privacy test](../tests/security/test_sinks.py).

| Check on 16 December 2026 | Outcome |
| --- | --- |
| Backend regression | **Passed** 399 tests with OCR enabled. The first run **failed** one refund test because its fixture used free-form wording. The corrected fixture still checks verified credit and reversal. |
| Offline leakage gate | **Passed** 14 tests. Zero seeded matches in model requests and responses, embedding inputs and vector payloads, or logs, traces and errors. |
| Mixed chat and draft checks | **Passed** Six mixed requests triggered no tools or proposals. All six approved payment combinations passed. Six unsafe replies and six modified combinations were rejected. |
| Static and secret checks | **Passed** with cached Python 3.14 scanners. Bandit flagged the MiniLM padding token as a low-severity password finding. It is a tokenizer setting. |
| Live OpenAI and local SLM | **Untested**. HTTP adapters simulated both providers. These tests do not measure live draft acceptance or guarantee detection of every injection. |

## Chat intent routing

The [RideDesk Support Agent](ARCHITECTURES.md#ridedesk-support-agent) coordinates chat after the API verifies the selected record. Specialist results stay out of the routing prompt and ordinary fare workflow. Its provider receives the workspace, task choices, a validated topic and up to 64 filtered terms. The output is a task label. The server checks it against the current scope before dispatch. Invalid output prompts clarification. Requests for another specialist require the user to select a record in that workspace.

For [incident conversations](reference/INCIDENTS.md#ask-about-an-incident), a second model call can generate a suggestion. After the denial checks, the server selects up to 64 words from an approved vocabulary in question order. Those words can preserve parts of the original wording. The provider also receives a previous topic and limited incident facts. Ticket narratives, identities, raw chat history and arbitrary tool calls are excluded. Output checks limit words and reject numeric claims. These checks cannot guarantee that every suggestion is relevant. The server rechecks access and incident state before returning a model response. A separate user confirmation authorises any transfer.

For the existing ticket-specific fallback, the [intent router](../backend/app/services/chat_intent.py) checks for
unsafe instructions, private data requests and unauthorized actions.
It recognizes topic cues in conversational language. Unfamiliar wording
alone does not cause a denial. Known commands and overview reads use
deterministic routing. The model receives only fixed candidate topics,
a prior topic when applicable and an explanation flag. No question text,
transcript, identifier or tool argument goes to the provider.
Unknown topics, ambiguous rules-only matches and rejected model output
produce clarification. Only unambiguous candidates may use rules during
a provider outage. These safeguards cannot detect every harmful phrase.

The menu uses current server bindings and the task allowlist. Choosing an
option drafts a question. Each call checks access again. LangGraph selects
the evidence reads for the requested task. Fare proposals still require the
complete investigation. Payment and lost-item workflows also use existing
workbench reads outside MCP. Chat has no action tools.

Safety explains a reason only when current classification agrees with the
recorded severity and the reason has an approved description. Otherwise
it requests human review. The restricted S1 intake path is unchanged.

### Verification on 16 December 2026

PRD FR-05, SEC-01 and SEC-03 · **Passed** 103 targeted backend tests,
including simulated OpenAI, local backup, rejected output and rules-only
cases. **Passed** TypeScript and one isolated browser workbench test including
the S1 explanation. The sandbox blocked the first temporary server startup.
The browser rerun passed outside it. **Untested** live provider quality
and full release gates. Run from capstone in zsh.

```sh
LANGSMITH_MONITORING=false backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/evidence/test_generation.py tests/tickets/test_dispute.py tests/tickets/test_safety_review.py tests/security/test_guardrails.py tests/security/test_denials.py tests/operations/test_agent_monitoring.py -q -W error
cd frontend
npm run typecheck
npm test
```

### General Support chat checks

16 December 2026 · PRD FR-09, SEC-06 and NEG-04. **Passed** 97 backend
tests, TypeScript, one isolated browser test and both HTTPS health checks
after startup. The browser checked payment activity, a lost-item citation,
assignment paraphrasing and a simulated 404. **Untested** live model quality.
General questions use deterministic routing. Overview reads use the scoped
ticket summary tool. Payment activity and policy answers reuse the assigned
ticket checks in the workbench. No payment or policy access is added to
Admin oversight. Run from capstone in zsh.

```sh
LANGSMITH_MONITORING=false backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/security/test_access.py tests/tickets/test_dispute.py tests/security/test_guardrails.py tests/security/test_denials.py tests/evidence/test_policy_pdfs.py tests/operations/test_payments.py -q -W error
cd frontend
npm run typecheck
npm test
```

### Next-step questions

PRD FR-09, SEC-06 and NEG-04 · 16 December 2026. Read-only requests
such as “What should I do?” select advice from the current investigation.
Unsupported wording gets examples. Assignment denials and restricted
location requests have separate messages. Chat cannot execute a proposal.

**Passed** 96 targeted tests, TypeScript, the isolated browser workbench
test and live API checks through the frontend proxy. With ADM-01, the exact
question returned manual review for TKT-122 and a ₹100 proposal requiring
independent approval for TKT-501. **Untested** live provider quality.
Run from capstone in zsh.

```sh
LANGSMITH_MONITORING=false backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/tickets/test_dispute.py tests/tickets/test_chat_tickets.py tests/security/test_guardrails.py tests/tickets/test_safety_review.py tests/security/test_access.py tests/security/test_denials.py -q -W error
cd frontend
npm run typecheck
npm test
```


### Conversational routing verification

16 December 2026 · FR-09, SEC-01, SEC-03, SEC-06 and NEG-04.
**Passed** 162 targeted backend checks, TypeScript and one isolated browser
workflow. The browser covered tool selection and clarification. An earlier
run matched both a tool label and its citation. The assertion now checks
the conversation. The first backend run also caught an audit classification
change and a mixed request for an original. Both were corrected.

**Passed** synthetic OpenAI intent test and a live TKT-501 follow-up via
the local proxy. The latter recorded an accepted 126-token OpenAI request.
ADM-01 received six tool options for TKT-501, three for TKT-506 and only
the overview tool for TKT-511. **Passed** offline fallback and simulated
local provider tests. **Untested** live local SLM and unrestricted language
coverage. These are functional checks, not a model accuracy benchmark.

The [OpenAI GPT-6 Luna model page](https://developers.openai.com/api/docs/models/gpt-6-luna)
lists standard prices per million tokens of US$0.10 input, US$0.01 cached
input and US$0.50 output. The application reserves the maximum configured
rate on the input allowance and output limit before each request. It keeps
the reservation on failure. The per-process limit does not cap the provider
account across restarts or concurrent backend processes.

Run from capstone in zsh.

```sh
LANGSMITH_MONITORING=false OPENAI_MODEL='' LOCAL_SLM_MODEL='' backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/tickets/test_chat_routing.py tests/tickets/test_dispute.py tests/tickets/test_chat_tickets.py tests/security/test_guardrails.py tests/tickets/test_safety_review.py tests/security/test_access.py tests/security/test_denials.py tests/evidence/test_generation.py tests/security/test_sinks.py tests/evidence/test_fraud.py tests/test_journeys.py tests/operations/test_agent_monitoring.py tests/evidence/test_handoff_evaluation.py -q -W error --tb=short
cd frontend
npm run typecheck
npm test
```

### Refund advice and chat resizing

16 December 2026 · FR-09, SEC-06 and NEG-04. Complete questions asking
whether the reviewer should approve a refund use the verified refund read.
Chat cannot approve, propose or execute an action. Direct approval commands
and mixed requests remain denied. Live ADM-01 checks returned HTTP 200
for “should I approve refund” with a ₹100 recommendation on TKT-501 and
manual review on TKT-122.

**Passed** 59 backend tests, TypeScript and one Chrome workflow covering
advice, button placement, draft retention, restore and mobile fit. A first
browser run timed out on an unrelated page launcher after the resize checks.
The rerun passed on the current workbench. **Untested** execution of real
refunds. The prototype simulates financial actions.

Run from capstone in zsh.

```sh
LANGSMITH_MONITORING=false OPENAI_MODEL='' LOCAL_SLM_MODEL='' backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/tickets/test_dispute.py tests/tickets/test_chat_routing.py tests/security/test_denials.py tests/security/test_guardrails.py tests/tickets/test_chat_tickets.py -q -W error --tb=short
cd frontend
npm run typecheck
npm test
```
