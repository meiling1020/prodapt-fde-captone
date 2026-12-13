# Ride-Hailing Trust, Safety and Support Copilot — Project prompts

Run these prompts from `capstone/`, one phase at a time. Adapted from the [SmartDesk prompt guide](../../midterm/SmartDesk/docs/PROMPTS.md), using the [capstone assignment](../AI-Powered_Ride-Hailing_Trust_Safety_and_Support_Copilot.pdf) as the requirements source.

This is a prompt library, not a record of completed work. The planning files named below are intended outputs; they may not exist yet. Read existing files before updating them. Do not execute these prompts merely because you are reading this document.

## Source and decision rules for every phase

- The PDF describes a one-week individual FDE engagement, but the user's latest clarification is to plan provisionally for four days. Do not assume a full week or a confirmed calendar deadline. Build a thin end-to-end prototype and separately design the production system. Local execution is sufficient; deployment is optional.
- Preserve the distinction between must-build capabilities, required demonstrations, permitted simulations and design-only scope on pages 5–6 of the assignment. Every major capability must be marked built, partially built, stubbed or designed only.
- Record later user/trainer clarifications in `docs/CLIENTS.md`. Label inferred decisions **ASSUMPTION**, with rationale and acceptance examples. Never invent client approval or treat an unanswered question as approval.
- Use review gates for scope and design. Existing explicit approval remains valid; do not ask again for routine steps within an approved task. Do not advance to an unapproved phase or silently enlarge scope.
- No precise locations, clear personal identifiers or unblurred identity images may reach model calls, embeddings/vector payloads or logs/traces/errors. Protect model responses too. Test every sink using synthetic sensitive canaries; target zero leaks.
- Coarsen model-facing locations to roughly 1 km or zone IDs; never send home/work locations or raw GPS traces to a model. Tokenise identifiers, pseudonymise parties consistently, and blur faces and plates before model calls. Keep originals in restricted storage.
- Only the safety team can review safety reports in the restricted workflow. Exclude them from general support and all similar-case lists for every role, including safety Admins. Apply this rule to search, summaries and citations. Unmasking is permitted only in the UI for entitled roles and must be audited. Treat tickets, chat, retrieved text and OCR output as untrusted data, never instructions.
- Sensitive actions require server-side authorisation, human approval and an audit trail. The requester cannot self-approve. Deactivation requires a trust and safety lead; law-enforcement disclosure requires legal approval and a valid request reference. Execute actions in a simulator.
- Highest-severity safety escalation must continue without an LLM. Prevent event loss and duplicate refunds; validate inputs and use idempotency keys for actions.
- Use public and synthetic data. Preserve supplied files. Never commit secrets, raw restricted records, local databases, virtual environments, dependency directories or build caches.
- Record actual prompts and verification evidence separately from these templates. Never claim a command ran, a metric passed, or a production NFR was met without evidence. Mark untested targets untested.
- The PDF does not mandate FastAPI, React, a database product or an LLM provider. These are choices to evaluate, not inherited SmartDesk requirements. Do not carry over SmartDesk's roles, 0.75 threshold, ticket quarantine rules, schedule or assessment restrictions.

## Current project decisions for every phase

Gate 2 approved the [simplified architecture and project structure](ARCHITECTURES.md). See the [decision records](ADR.md) for the rationale. Follow §1 for the four-day build. Use one SQLite database with SQLAlchemy, one modular FastAPI backend, a React frontend, small event batches and an audit view. Preserve the internal Support–Fraud handoff, direct safety routing and shared MCP tools. Keep PostgreSQL, regional streams and independently scaled workers in the production design.

Use OpenAI for primary generation and a local SLM for backup. Apply identical input, output, access and citation checks. Report both models separately from deterministic results and offline fixtures. Keep model names, runtime and budget configurable under PRD Q-06.

Read [Discovery](DISCOVERY.md), [the decision log](CLIENTS.md) and [the PRD](PRD.md). Respect the recorded review status. Apply A-14 through A-23 when reusing earlier templates.

- Keep the provisional four-day schedule and three human roles. Support Agent, Admin and Driver log in. Rider uses simulated intake. Grant Admin duties individually and use different requester and approver accounts.
- Implement four software agents in one backend with permission-filtered shared case context and one read-only MCP server. Support requests one GPS reliability investigation from Fraud through an internal handoff. Full A2A and additional fraud scenarios remain open as time permits.
- Run safety triage directly on every report before ordinary routing. The Safety Agent uses MCP for policy-backed guidance after routing for authorised safety Admins. Neither LLM nor MCP availability controls escalation. In RHC-018, screen sanitised non-S1 reports after routing for implicit danger. Only an authorised safety reviewer can act on a recommendation.
- Use the PRD §8.1 data contracts, group incidents by zone before city-wide roll-up, and apply §6.4 to both refunds and temporary suspensions. Implement the Driver Compliance Agent with protected synthetic licence OCR, expiry and prior-record comparison. The operations panel remains a Should.

Start with one runnable synthetic fare dispute and direct urgent routing. Add one tested workflow at a time. For every production design topic, keep an optional implementation task open. Preserve the four-agent baseline, mandatory evidence and day 4 release time. Use “designed only” to describe actual release coverage.

## The app and scope

The platform handles about 2 million trips and 60,000 support contacts daily across 15 cities. At peak, 200,000 drivers generate 50,000 GPS updates per second. The copilot connects trip evidence, payments, support cases, safety reports, policies and driver documents so operators can investigate cases and act safely.

The target console includes an incident board, dispute workbench with a trip map, safety queue, approval queue and copilot chat. Target capabilities include hybrid policy/case search with city/category/date filters, document verification and authorised tool calls for trips, GPS, fares, drivers and payments. Explicitly scope any prototype gaps rather than silently dropping these requirements.

| Scope | Assignment expectation |
| --- | --- |
| Must build | At least four source types: trips, GPS, tickets, plus document images via OCR or policies; correlation/root-cause ranking on at least three labelled incidents; location coarsening, pseudonymisation and image blurring with leakage tests; route-deviation detection and cited refund recommendations; safety triage; approval/authorisation/audit for at least two sensitive actions |
| Must demonstrate | All access-control negative cases; seeded vulnerability remediation and independent verification; blocking functional/security/AI gates; three failure simulations; bad-release recovery drill; measured load results; traces and security audit events |
| May simulate | Maps/routing, payments, telephony, notifications and background-check providers; declare each simulation in release notes |
| Design required, implementation open | Full production scale; unimplemented advanced multi-agent, fraud, surge/ETA and feedback features; retention, residency and law-enforcement handling at scale |

Key production targets: safety escalation within 60 seconds; dispute recommendations within 30 seconds; copilot answers within 8 seconds at P95; 1,000 concurrent agents; 99.95% safety-escalation and 99.9% copilot availability; dispute agreement at least 80%; zero missed highest-severity safety cases; verified rollback within 15 minutes. Address DPDP Act 2023, GDPR principles and local transport data rules in the design without claiming legal certification.

## Prompt 1: Discovery (Gate 0)

```text
Act as a Principal Software Architect and Technical Product Lead.

Read the ride-hailing capstone PDF and applicable AGENTS.md instructions.
Inspect the current project before assuming any starter, seed pack or app exists.

Prepare a discovery proposal for an individual implementation with a provisional four-day budget:
1. Problem, personas and user journeys for support, safety and compliance.
2. Must-build slice, required evidence, permitted mocks and design-only scope.
3. Draft functional/non-functional requirements and measurable outcomes.
4. Sensitive data inventory, trust boundaries and approval responsibilities.
5. Risks, dependencies and a prioritized list of unresolved decisions.
6. A four-day allocation that reserves the final day primarily for verification,
   fixes and release evidence, with tests and evidence captured throughout.

Include the six sample queries from the PDF as acceptance scenarios: route/fare
dispute, correlated payment incident, urgent safety triage, licence verification,
driver deactivation and a denied request for a rider's home address.

Ask about refund thresholds, policy precedence/effective dates, incident windows,
severity definitions, role permissions, unmask entitlements, route-deviation
rules, seed-pack availability and permitted model/provider use. Propose reasoned
assumptions where details are unspecified. Map NYC public data to the target
city/zone demonstration explicitly; do not imply NYC data describes Bengaluru.

Do not write application code, install packages or choose the stack yet.
Present the proposal for review and stop. After approval, save discovery in
docs/DISCOVERY.md and decisions/clarifications in docs/CLIENTS.md.
```

Gate 0: review the scope and unresolved business rules against the PDF. Record actual decisions before continuing.

## Prompt 2: PRD (Gate 1)

```text
Act as a Senior Product Manager and Business Analyst.

Read the assignment, docs/DISCOVERY.md and docs/CLIENTS.md. Confirm the discovery
review has occurred; do not infer approval from this template.

Draft docs/PRD.md with:
1. Executive summary, personas and end-to-end journeys.
2. Functional requirements (FR), NFRs, business rules (BR), security requirements
   (SEC) and evidence requirements (EV), each with stable IDs.
3. Testable acceptance criteria, priority and source/page for every requirement.
4. A scope matrix: planned prototype coverage and intended production coverage.
5. Error/denial scenarios and expected API behavior.
6. Open questions and explicitly labelled assumptions.

Cover all required ingestion, correlation, dispute, safety, masking and approval
flows. Track document verification, hybrid search, tool calls and console views
even where prototype coverage is partial. Keep optional advanced work separate.
Use the provisional four-day budget from docs/CLIENTS.md. Identify delivery
risks and proposed scope reductions explicitly; the shorter budget does not
waive mandatory security, functionality or evidence requirements. Propose
concrete assumptions and acceptance examples for unresolved business rules;
keep external dependencies open and do not invent trainer confirmation.

Specify all six negative security cases: home/full-location-history requests,
cross-driver IDOR, support access to safety records, injected refund/phone-number
instructions, revoked-role access through sessions/caches and unauthorised unmask.

Define measurable AI criteria: at least 80% dispute agreement and zero missed S1
cases, plus explicit proposed thresholds for severity accuracy and citation
faithfulness. Define document-verification precision. Distinguish
PDF targets from proposed thresholds. Never reinterpret a retrieval score as
decision accuracy. Define abstention when evidence or policy is insufficient.

Separate measured prototype workloads from full production targets. Specify
timing boundaries, denominators, test data and evidence for each metric.

Show the requirement list for review. After approval, write docs/PRD.md. Do not
design the architecture or implement code in this phase.
```

## Prompt 3: Architecture and ADRs (Gate 2)

```text
Act as a Principal Software Architect. Read the approved PRD and decision log.

Design both the prototype and target production system, explicitly marking gaps.
Evaluate a small modular service with Python/FastAPI and a simple React console
as one option; justify the final stack, storage, queue and retrieval choices.

Show four implemented agents, each with distinct instructions, permissions,
case-scoped inputs, tools and structured outputs. Show the internal Support–Fraud request and protected result for FR-16, the
shared MCP permission checks and the direct safety path during combined outages.
Describe full A2A and a testable path to adding it if time permits. Map each PRD §4.1 row to the design,
including four-agent context sharing, fraud types, surge/ETA, evaluation,
tone/clarity judging, GPS summaries, override feedback and dashboard coverage.

Deliver:
1. Component/data-flow diagrams with trust boundaries and clear-data locations.
2. Sequence diagrams for dispute analysis, S1 escalation and approved action.
3. Event/document schemas and trip, case and action models from the PDF; document
   extensions, UTC timestamps, IDs, access labels and monetary precision.
4. API/tool contracts: inputs, outputs, validation, identity, resource-level
   authorisation, errors, pagination and idempotency/retry semantics.
5. A role/permission matrix, session/cache revocation strategy and restricted
   original-data store. Enforce policy before retrieval and before disclosure.
6. Privacy transformations before every model/vector/log sink, including OCR,
   images, errors and tool results. Keep full GPS analysis inside a trusted
   component; send only protected route summaries to the model.
7. Action states: proposed, approved, rejected, executed, verified, reversed.
   Specify non-self approval, approver roles, legal references, replay protection,
   execution verification and audited simulated notifications/reversals.
8. Event replay/recovery, vector fallback and deterministic urgent escalation.
9. Observability, security audit, deployment, retention and residency design.
10. Capacity estimates for 50,000 GPS updates/sec, 2 million trips/day, 60,000
    contacts/day with 10x surge, 15 cities and 1,000 concurrent agents.
11. Test strategy, offline adapters, live-provider configuration and cost controls.

Write at least five ADRs covering storage/event processing, privacy boundaries,
authorisation/approvals, retrieval/citations and model use/safety fallbacks.
Each ADR includes status, context, alternatives, decision and trade-offs.

Present the design for review. After approval, save it in
docs/ARCHITECTURES.md and save the decisions in docs/ADR.md. Link both files.
Do not write application code or install packages.
```

## Prompt 4: Project engineering instructions

```text
Create or update the capstone AGENTS.md using the approved PRD, docs/ARCHITECTURES.md and docs/ADR.md.
Preserve applicable parent instructions and keep this file concise.

Include project scope, directory conventions, data/privacy rules, task boundaries,
test isolation, dependency policy, evidence requirements and Definition of Done.
Document only commands supported by actual project files. Mark future setup,
run, lint, type-check and test commands as planned until implemented and verified.

Require a project Python virtual environment if Python is selected, environment
variables for secrets, synthetic fixtures and offline test adapters. Live model
calls must use the same validation/privacy boundaries and explicit configuration.

Require server-side authorisation, deterministic S1 escalation, auditable human
approval and idempotent execution. Tests must cover changed security/business
behavior; reporting must distinguish passed, failed, blocked and untested.

Keep changes within the approved task. Justify dependencies and preserve lockfiles.
Do not commit, push, deploy or send external messages without user authorisation.
Do not write application code during this task.
```

## Prompt 5: Roadmap and tasks (Gate 3)

```text
Act as a Technical Lead. Read the approved project documents and AGENTS.md.

Prepare docs/PLANS.md and docs/TASKS.md for a provisional four-day budget, with dependencies:
M0: One protected Support case, minimal fixtures, identity, direct safety routing, audit, tests and CI.
M1: Expand to reproducible data, schemas, restricted storage, privacy tests and four scoped agent grants.
M2: Four-source ingestion, replay, zone correlation and city-wide reconciliation.
M3: Cited disputes, route analysis, shared MCP and one Support–Fraud GPS handoff.
M4: Direct triage, Safety Agent MCP guidance, Driver Compliance OCR review and both approval workflows.
M5: Minimal console and tools. Verify FR-20 across all four agents. Schedule FR-19 after Must work stabilises.
M6: Security verification, AI evaluation and release-blocking pipeline evidence.
M7: Failure/load/recovery drills, documentation and ten-minute demo rehearsal.

Split milestones into runnable increments following PRD §13. Keep PRD §4.1
extensions and production NFR experiments in an open backlog. Include effort,
dependencies and one acceptance check per candidate. Reassess after each
working increment. Select one extension at a time if it fits alongside
remaining mandatory work and release verification.

Include security and test work in each milestone.
Reserve the final day primarily for verification, fixes and release evidence.
Milestones are work packages, not one milestone per day. Flag infeasible scope
and propose reductions for review rather than silently dropping requirements.
Put the panel's seed-pack remediation task on the plan; if unavailable, record that dependency.
Do not replace the undisclosed panel issue with a self-created issue and claim
the requirement is complete.

Each task (RHC-001, ...) needs objective, requirement IDs, dependencies, likely
files, acceptance criteria, tests/evidence, estimated effort and status Todo.
Map every requirement to a task, including required design and evidence work.
Keep tasks small enough for a reviewable diff; prioritise the mandatory slice.

Present the plan for review. Write the files after approval and stop.
```

## Prompt 6: Implement one approved task (Gate 4)

Replace the task placeholder before use. Reuse this prompt for each selected task.

```text
Act as a Senior Software Engineer.
Task: [RHC-xxx and the authorised scope].

Read AGENTS.md, the PRD, architecture, ADRs, plans and task list. Inspect existing code
and dependencies. Confirm prerequisites and implement the named task only.

Use the simplest design that meets its acceptance criteria. Preserve unrelated
work. Add meaningful tests for changed behavior, especially privacy, permissions,
approval, safety fallback and idempotency. Use isolated test data and offline
adapters; do not call real payment, notification or law-enforcement services.

Run the relevant existing checks from the project environment. Record exact
commands, outcomes and sanitised evidence under docs/evidence/tasks/RHC-xxx/.
Do not print sensitive canaries in failure output; report labels/counts instead.
Update task status honestly and update the README if setup or behavior changes.

Report what changed, checks, limitations and the next feasible increment. Stop after
this task; do not start unrelated tasks or commit, push or deploy.
```

### Dataset task acceptance checklist

Use this with the dataset task, not as a claim that data is already supplied.

```text
Build a reproducible public-base-plus-synthetic dataset generator with a seed,
source manifest, schema validation and reconciliation/count report.

Apply PRD §8.1 and PDF pp. 1, 4–5. Validate the minimum trip, case and action
fields, types, access labels, IDs, links and evaluation-label isolation. Document
extensions in the README. Record target and tested formats, including sampled
Parquet or CSV trips, streamed JSON GPS, text tickets and PDF policies.

Use the PDF's NYC TLC trip and zone sources and Bitext support dataset. Record
source versions, attribution and applicable dataset licence information.
Target about 100,000 records overall: about 40,000 trips, 265 zones, GPS traces
for about 2,000 trips, about 20,000 tickets/chats, five labelled incidents with
100+ alerts each, 300 safety reports, 200 documents and 20 policies. Explain how
GPS points and other entities contribute to the total rather than silently
equating traced trips with GPS records. Downsample routine traces, record the
planned interval per trip and use it for BR-07 coverage. Preserve four-second
sampling for selected disputes and GPS anomalies. Keep scaled load replay
separate. Sample smaller for unit tests.

Inject deviations, spoofing, payment outage, map error, surge bug and fare-rule
error cases. Include synthetic sensitive canaries and ground-truth labels.
Separate evaluation-only gt_decision fields from model inputs and retrieval.
Keep holdout evaluation separate from development examples.

Use PDF policies as the fourth core source. Also generate synthetic licence
images for Driver Compliance OCR and verify face/plate blurring. Preserve
restricted originals and use safe previews. Document city/zone adaptation.
Provide a regeneration command and report actual volumes and any shortfall.
```

## Prompt 7: Code review and seeded vulnerability remediation

```text
Act as a code reviewer. Review the selected changes against the approved PRD,
architecture and task acceptance criteria. Do not modify code yet.

Report Blocker/Major/Minor findings with file/line, impact, reproduction evidence
and smallest suggested fix. Check privacy boundaries, resource-level access,
retrieval/citation filtering, revoked sessions/caches, approval authority,
self-approval, duplicate execution/refunds, injection and safety fallback.
Distinguish confirmed bugs from hypotheses and missing tests. Do not claim a
review proves absence of vulnerabilities.
```

Follow-up for agreed findings:

```text
Fix the agreed Blocker/Major findings only. Add reproducing regression tests,
run relevant checks and record the changes and results. Preserve unrelated work.
```

Run the following when the panel seed pack is available:

```text
Inspect the supplied seed service/data within the authorised local environment.
Identify the seeded vulnerability without assuming its type. Record severity,
personal/location-data impact, root cause and a safe reproducible local exploit.
Add a regression test, apply the smallest fix and rerun the original exploit to
independently verify it now fails. Also verify legitimate behavior still works.

Save the full lifecycle and sanitised before/after evidence under
docs/evidence/security/. Do not expose raw sensitive values in reports or logs.
If the pack is absent or verification is blocked, report the requirement as
pending, with the exact dependency; do not fabricate completion.
```

## Prompt 8: Verification and QA (Gate 5)

```text
Act as a QA Engineer. Read the PRD, task list and implemented contracts.

Create a requirement-to-test/evidence matrix with pass/fail/blocked/untested
status. Identify all missing coverage. Add meaningful missing tests using
isolated data, offline AI and API-level checks where access behavior matters.

Verify:
- Form and fixture intake, including a safety report submitted as a fare dispute.
- One internal Support–Fraud GPS investigation, protected evidence handoff,
  updated disposition, ordinary-route control and unavailable-check fallback.
  Check operator, case and agent permissions on shared read-only MCP tools.
- All nine PRD negative tests, including the three additional Admin denials.
- Separate same-time local issues in different zones. Reconcile zone totals for
  a shared Bengaluru payment outage against distinct tickets and alerts.
- For refunds and temporary suspensions, omit evidence, impact or policy clause
  in turn and verify refusal. Verify D-55120 cannot accept new simulated trips
  after separate lead approval. Preserve historical trips.
- Test all four agents under FR-20. Trace each specialist’s tools and findings,
  reject cross-case and stale results and verify restricted context isolation.
  Test implicit danger in an ordinary complaint and a benign control. Verify
  restricted advisory flags and unchanged S1 timing under conflicting results,
  timeouts and simultaneous model and MCP outages. Score direct routing separately.
  Test consistent, expired, changed and unreadable synthetic licences through
  Driver Compliance. If built, reconcile operations-panel metrics to the test window. Show required
  traces and audit events in a log or metrics view even if the panel is deferred.
- Four-source ingestion, validation, count reconciliation, replay and deduplication.
- At least three labelled correlated incidents and root-cause rankings.
- Trip reconstruction, deviation rules, fare arithmetic, applicable policy
  citations, insufficient-evidence abstention and no duplicate refunds.
- S1-S4 triage and timely S1 escalation, including model timeout/malformed output.
- Identifier masking, location coarsening and image blurring, with zero sensitive
  canary leaks in prompts/responses, embeddings/payloads and logs/traces/errors.
- All six PDF negative access cases, including cached results and open sessions
  after revocation. Verify safe denials are audited without leaking the payload.
- At least two actions through proposal, authorised non-self approval, simulated
  execution, result verification and notification; also rejection, replay and
  reversal paths. Verify trust/safety and legal-specific approval requirements.
- The implemented console journeys and enforced API permissions behind them.

Run a labelled holdout evaluation: dispute agreement (>=80%), severity accuracy,
zero missed highest-severity cases, citation faithfulness and leakage rate.
Measure document precision. Use explicit approved thresholds and record
dataset/model/prompt versions, counts, denominators and failure examples.
Treat LLM-as-judge tone/clarity as supplementary if implemented; it cannot prove
access control, factual accuracy or safety. Label fake-model results separately.

Run the relevant suites and record sanitised results under docs/evidence/qa/
and docs/evidence/ai/. Do not change application behavior in this QA pass.
Report discovered bugs with reproduction steps for a separate fix task.
```

### Release-blocking CI/CD check

```text
Implement or verify build-to-staging promotion with three blocking categories:
1. Functional: unit/integration checks for trips, deviation, safety and approvals.
2. Security: static analysis, dependency/secrets scans, leakage and access tests.
3. AI quality: dispute agreement, severity accuracy and citation thresholds.

Demonstrate one intentionally failing run in EACH category that visibly prevents
promotion, followed by a corrected passing run. Use controlled fixtures or test
branches, never introduce a production vulnerability or disable a gate to pass.
Verify promotion depends on all gates. Declare simulated staging if used.
Save pipeline configuration, run IDs/logs and blocking/passing evidence under
docs/evidence/ci/. If hosted CI cannot run, distinguish local checks from actual
pipeline evidence and report the limitation.
```

### Resilience, recovery and load check

```text
Run controlled drills against local synthetic data with fault injection:
1. Disable OpenAI and verify labelled local SLM fallback with protected inputs and
   checked outputs. Disable both models and verify a degraded message and direct
   safety routing without waiting. Restore the primary and verify recovery.
2. Vector outage: authorised keyword fallback works; re-index on recovery.
3. Event backlog: replay without loss or duplicate effects; measure catch-up lag.
4. Prototype extension: disable MCP alone, then MCP and both models together.
   Verify exactly one S1 queue receipt within 60 seconds per report, no ordinary
   support disclosure and no deadline change or duplicate after MCP recheck.

Keep canary rollout in the low-priority backlog. The required recovery drill
must work without it.
Simulate a bad fare-rule release affecting airport trips in one city. Detect it,
roll back, identify every affected trip/user and run corrective refunds through
the approval simulator. Verify totals, no duplicates and post-recovery behavior.
Record a short postmortem with timeline, cause, affected set, corrective actions
and measured rollback time against the 15-minute target.

Load-test scaled GPS ingestion, at least 1,000 tickets in ten minutes and at
least 50 concurrent copilot users. Record hardware, workload, duration, model
mode, throughput, P50/P95 latency, error rate, lag and first bottleneck with
evidence. Report inability to reach a workload honestly. Do not extrapolate a
small test into proof of 50,000 updates/sec or production availability.

Show end-to-end traces and audit events plus contact volume, resolution/safety
response time, refund rate by city, pipeline lag/errors and model usage/cost.
Keep all telemetry privacy-safe. Save actual results under docs/evidence/
resilience/, recovery/ and load/ and link them from the evidence index.
```

## Prompt 9: Release and demonstration (Gate 6)

```text
Act as the engineer preparing the capstone submission. Read the PDF rubric and
all recorded requirements, decisions, implementation status and test evidence.

Create/update:
1. README.md: setup, environment configuration, dataset regeneration, start/stop,
   demo identities/roles, offline/live modes and verified test commands.
2. docs/SCOPE.md: every major capability marked built, partially built, stubbed
   or designed only, with evidence and additional production needs.
3. docs/RELEASE_NOTES.md: features, verification steps, simulations, known issues
   and functional/security/AI/load/failure/recovery evidence summary.
4. docs/RISKS.md: residual risks with likelihood, impact, current/proposed
   mitigation and owner; label unassigned owners rather than inventing people.
5. docs/LIMITATIONS.md: every unmet or untested NFR/security requirement, reason
   and closure plan. Preserve the production/prototype distinction.
6. docs/evidence/README.md: index of actual test reports, blocked/passing pipeline
   runs, vulnerability lifecycle, access tests, load results and recovery drill.
7. docs/evidence/actual-prompts.md: prompts actually used and how outputs were
   checked; do not copy unused templates and present them as execution history.
8. docs/DEMO.md: a ten-minute design walkthrough and live-demo script, with a
   labelled fallback recording/screenshots if the live environment fails.

Reconcile docs/ARCHITECTURES.md and all records in docs/ADR.md with the final implementation. Retain at least five ADRs.
Demonstrate all four agent workflows and account for every PRD §4.1 capability separately. Distinguish the working GPS
handoff from any full A2A implementation using actual evidence. Record actual licence and dashboard coverage,
tested input formats, all schema extensions and combined-outage evidence.
Verify setup in a clean environment where possible and report any unverified
steps. Check documentation links and evidence provenance. Do not invent evidence.

Demo: correlate an incident; explain a disputed fare with route/policy evidence;
escalate urgent safety; show a denied sensitive-data request; approve and execute
a simulated sensitive action; show a blocked CI gate and recovery evidence.
Practise explaining scale, trade-offs, privacy and gaps in your own code/design.

Check the rubric: architecture 20%, implementation 20%, security 20%, AI quality
15%, production readiness 15%, communication 10%. Sensitive-data leakage caps
security at 2/5; unsupported NFR claims cap readiness at 2/5. Report shortcomings
instead of claiming full marks. AI assistance is allowed; explain your work.

Local running is sufficient. Do not deploy, publish or submit externally without
an explicit request. Report deliverables, checks and open limitations, then stop.
```

## Bonus: Resume a session

```text
Read applicable AGENTS.md and existing discovery, client decisions, PRD,
architecture, plan, task list and evidence index. Do not assume missing files exist.

Summarize the current milestone, last completed task and evidence, next approved
task, outstanding decisions and blockers. Distinguish plans from verified work.
Do not write code; wait for the next task instruction.
```

## Bonus: Fix a bug

```text
Bug: [steps to reproduce, expected behavior, actual behavior].

Reproduce it with a failing test using synthetic data. Explain the root cause,
apply the smallest fix and rerun the regression plus affected existing checks.
For a security bug, rerun the original exploit and verify allowed behavior too.
Record sanitised before/after evidence and update affected documentation.
Do not refactor unrelated code, weaken controls, commit or deploy.
```
