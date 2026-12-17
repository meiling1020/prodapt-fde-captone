# Delivery plan · 4–7 days

**Gate 3 · Approved** · 12 December 2026 · Individual prototype

[Task list](TASKS.md) · [PRD](PRD.md) · [Decision log](CLIENTS.md) · [Architecture](ARCHITECTURES.md) · [ADRs](ADR.md) · [Engineering guide](../AGENTS.md) · [User journeys](USER_JOURNEYS_AND_DATA.md)

## Approved approach

- **Smoke demo.** Submit TKT-101, reproduce the cited ₹100 recommendation and deny the home-address request. Verify that miscategorised TKT-202 reaches the restricted S1 queue without models or MCP.
- **Schedule.** Start with four days and reassess after each working increment. Use up to seven confirmed days. Q-11 tracks the deadline and working hours.
- **Estimate.** Allow 43 focused hours plus two provisional hours if the panel pack arrives. The baseline includes added evidence time for RHC-028, RHC-030 and RHC-036. Setup delays, rework and optional extensions are outside the estimate.

## Delivery order

Follow the ticket order within each block. Verify a runnable result before starting the next increment. [Task list](TASKS.md)

| Block | RHC tickets in working order | Hours | What to demonstrate |
| --- | --- | ---: | --- |
| A · First ticket | 001 → 006 → 002–005 → 022 | 7 | CI smoke check, sign-in, simulated receipt, cited refund and denied home address. Route TKT-202 once without models or MCP. |
| B · Protected data and incidents | 007–012 | 6.5 | Reproducible fixtures, image masking, four input sources, replay, three ranked incidents and reconciled duplicate charges. |
| C · Dispute evidence and Support workbench | 013–017 → 023 | 7.5 | Shared tools, protected route, hybrid citations, Fraud handoff and model fallback. Immediately after 017, demonstrate the incident board, coarse map and scoped chat in React. |
| D · Specialist and approval flows | 018–021 → 024–025 | 6.5 | LLM-assisted detection of implicit danger after routing, Safety Agent guidance, licence review, two independently approved actions and separate Driver access. |
| E · Release gates | 026–030 | 7 | Trace all four specialists and six scenarios. Show the security reports, evaluation and three blocked and corrected promotion pairs. |
| F · Recovery and scale | 032–035 | 5 | Restore failed dependencies, verify rollback and corrections, measure load and reconcile the design with actual coverage. |
| G · Release and presentation | 036–037 | 3.5 | Reproduce the staged build, check the evidence pack and rehearse the ten-minute demo. |

### Capacity checkpoints

These are alternative ways to schedule the same work. The daily figures show effort needed, not promised working hours. Protect the final day for outstanding verification, fixes, evidence and rehearsal.

| Available days | Suggested allocation in ticket order | Baseline hours per day |
| --- | --- | --- |
| 4 · Conservative window | A + 007–009 / 010–017 → 023 → 018–019 / 020–021 + 024–030 / F + G | 10.5 / 13 / 11 / 8.5 |
| 5 | A + 007 / 008–013 / 014–017 → 023 → 018–019 / 020–021 + 024–029 / 030 + F + G | 8 / 6.5 / 9 / 9 / 10.5 |
| 6 | A / B / C / D / E / F + G | 7 / 6.5 / 7.5 / 6.5 / 7 / 8.5 |
| 7 | A / B / C / D / E / F / G | 7 / 6.5 / 7.5 / 6.5 / 7 / 5 / 3.5 |

At eight hours a day, four days provide 32 hours, leaving an 11-hour gap before panel work. Six days provide 48 hours, leaving three hours after the provisional panel allowance. If capacity is tight, report the shortfall early and preserve mandatory checks. Do not assume overtime.

### Reassess after each working increment

1. Test the changed path, its denial or failure ticket and affected workflows. Record actual effort, evidence, outstanding failures and blockers.
2. Compare unfinished Must work, fixes, retests, panel work and remaining release tasks with confirmed hours.
3. Take the next dependency-ready ticket if it fits. Otherwise move work into confirmed Days 5–7 or bring a specific scope reduction to review.
4. Record the next ticket and revised forecast. Protect the last confirmed day for fixes, verification and rehearsal.

**RHC-031.** Check for the panel pack during setup and daily reviews. EV-02 stays blocked until it arrives. Estimate on inspection, then preserve regression and independent verification evidence.

### If time runs short

1. Use labelled fixtures and offline adapters if dataset or model setup stalls. Keep source and live-model checks open.
2. Defer extensions and UI polish first. Use the shared React layout and protected audit view for required workflows and metrics.
3. Bring further reductions to review. Candidates are narrower Driver self-service and fixture-only demonstrations for unfinished integrations. Label the resulting coverage. Preserve direct S1 routing, role checks, privacy and independent approval.
4. Freeze features before the last confirmed day. Missing gates block release readiness. Prepare a reviewable demo and gap report.

## Architecture and data constraints

- One FastAPI backend, React, SQLAlchemy and one SQLite database. Use short commits and durable batches. S1 bypasses batch work. Make an unavailable queue visible and never acknowledge an uncommitted report.
- Give Support, Fraud, Safety and Driver Compliance distinct scopes on the same read-only MCP server. Support delegates one GPS investigation internally. Keep automatic escalation independent of MCP, retrieval, OpenAI and the local SLM. RHC-018 reuses RHC-017 for advisory screening after commit. Demonstrate a missed cue reaching restricted human review and replay TKT-202 with all assistance offline.
- Combine ChromaDB and BM25 with RRF. Use the same privacy and citation checks for both models. Keep protected search available via BM25 during vector outages. No safety reports in general support or similar-case lists.
- Target PRD §8 volumes and reconcile counts against the approximately 100,000-record budget. Keep NYC and synthetic Bengaluru provenance distinct. Downsample routine GPS, preserve endpoints and declared intervals, retain four-second investigation traces and measure high-frequency replay separately.
- Human requesters and approvers must be distinct. Simulator effects, corrective refunds, verification, notices, reversals and denied attempts must be auditable. No external payments or deployments.

## Evidence and release decisions

Collect protected evidence from Day 1. For each run record ticket, PRD ID, command or replay steps, data seed, versions, environment, result and evidence location. Distinguish passed, failed, blocked and untested. Label OpenAI, local SLM, fixture and rules-only results separately.

| Check | Minimum evidence for review | Tickets |
| --- | --- | --- |
| Functional | Four core sources, three ranked incidents, six PDF examples, four scoped agents and both independently approved simulated actions. | 005, 010–027 |
| Security | Require six separately traceable [security checks](TASKS.md#security-evidence-for-rhc-028), including nine audited denials and zero seeded leaks across all three destinations. Include panel evidence or explicit dependency status. | 009, 028, 031 |
| AI quality | Freeze PRD §10 labels. At least 40/50 correct disputes within ₹0.01 where applicable, 54/60 exact golden severities, 14/14 golden and 25/25 archived S1 recognised and routed on time, ≥95% supported policy claims, ≥45/50 substantive answers, 20/20 unsupported tickets handled safely and ≥90% issue precision on 50 documents. Report recall, abstentions and undefined scores. | 008, 029 |
| Promotion | Build once per run. Promote that exact versioned artefact to simulated local staging only after all three gates pass. Prove the staged version stays unchanged on failure. Save [three blocked and corrected pairs](TASKS.md#local-staging-for-rhc-030). | 006, 030 |
| Resilience | Recover primary and backup model paths, MCP, vector lookup and event replay. Roll back and verify within 15 minutes. Reconcile every affected trip and corrective payment. | 032–033 |
| Load and traces | Scaled GPS, ≥1,000 tickets in ten minutes and ≥50 concurrent users. Publish throughput, P50/P95, errors, first bottleneck and trace evidence. Check S1 ≤60s from validated intake, disputes ≤30s and chat P95 ≤8s. | 026, 034 |
| Release | Check the [release deliverables](TASKS.md#release-checklist-for-rhc-035-and-rhc-036) against the staged version. Rehearse the timed demo and disclose gaps. | 035–037 |

## Dependencies and optional work

Q-01 covers the panel pack. Q-06 covers model access, spending limits, local runtime and hardware. Q-10 covers public data terms, local capacity, CI and staging. Check these first. Keep production business rules and additional thresholds under Q-02–05 and Q-07–09 open. Apply approved prototype defaults in the meantime.

[Open extensions](TASKS.md#open-extensions) remain eligible individually. First consider FR-19 after Must work stabilises. Select at most one at a time when its dependencies are complete and its estimate plus retesting fits after remaining mandatory work and the final-day reserve. Keep canary rollout low priority. Production design coverage under RHC-035 remains mandatory even if no experiment runs.

**Review boundary.** Gate 3 approved the roadmap and task order. Run Prompt 6 for one approved ticket at a time.
