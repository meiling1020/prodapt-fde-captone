# Delivery plan · 4–7 days

**Gate 3 · Approved** · 12 December 2026 · Individual prototype

[Task list](TASKS.md) · [PRD](PRD.md) · [Decision log](CLIENTS.md) · [Architecture](ARCHITECTURES.md) · [ADRs](ADR.md) · [Engineering guide](../AGENTS.md) · [User journeys](USER_JOURNEYS_AND_DATA.md)

## Approved approach

**Start with one working case and keep it runnable.** Submit C-101, show a cited ₹100 recommendation, deny the home-address request and prove that a miscategorised S1 report reaches the restricted queue without model assistance. Use this short demonstration after each increment to catch regressions.

**Plan conservatively for four days, with up to seven available.** This is the current scheduling decision for Gate 3. Treat earlier four-day references as the short scenario. Reassess after every working increment, even within a day. Confirm the actual deadline and available hours under Q-11 before counting on additional days.

The estimate is **43 focused hours** for the baseline, plus a provisional **2 hours** if the panel pack arrives. The revised estimate adds one hour each to security evidence (028), staging promotion (030) and release documentation (036). Waiting time, unexpected setup and rework remain outside the estimate. Optional extensions are unbudgeted.

## Delivery order

The [task list](TASKS.md) uses blocks A–G so work can move across days without renumbering tickets. Follow the ticket sequence within each block. Demonstrate each runnable change before continuing. For example, show the basic fare result before connecting real retrieval, then rerun the same case with the GPS handoff.

| Block | RHC tickets in working order | Hours | What to demonstrate |
| --- | --- | ---: | --- |
| A · First case | 001 → 006 → 002–005 → 022 | 7 | CI smoke check, sign-in, simulated receipt, cited refund and denied home address. Route C-202 once without models or MCP. |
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

1. Run the changed path, its denial or failure case and any affected earlier journeys. Record actual hours, evidence, outstanding failures and blockers in the ticket notes.
2. Re-estimate unfinished mandatory tasks using actual pace. Include panel work if available, fixes, retests and the remaining F/G work. Compare this once with confirmed hours left through the current target day.
3. If it fits, take the next dependency-ready ticket. Otherwise move unfinished work into confirmed Days 5–7 as needed. If time is still short, identify the affected requirements and bring a reduction to review. Keep the last confirmed day protected.
4. Record the next ticket and revised completion forecast. Reassess again after the next runnable change. Additional days go to missing evidence and fixes first.

**RHC-031 runs on receipt of the panel pack.** Check availability with RHC-001 and at each daily review. EV-02 is blocked while the real pack is missing. Re-estimate the issue on inspection and move lower-priority work aside. Preserve the regression test and independent verification evidence. No substitute exercise can complete EV-02.

### If time runs short

1. **After the first case**, compare actual time with remaining hours. If the dataset download or model setup stalls, continue with labelled synthetic fixtures and offline adapters. Keep the public-source and model checks open. Preserve provenance and report the resulting gap.
2. **At each checkpoint**, keep all extensions parked unless mandatory checks and release time fit. Reuse one plain React layout with role-specific views and a coarse map. Use the audit view for required metrics. Avoid separate dashboards, deployment infrastructure and custom visual polish.
3. **If capacity still falls short**, bring a specific reduction to review. First consider limiting the additional Driver self-service UI to one owner-only screen and deferring UI conveniences. If more savings are needed, propose fixture-only demonstrations for unfinished integrations and mark the affected requirements partial or untested. This would reduce coverage. Preserve direct S1 routing, all role checks, privacy, human approvals and honest reporting. Do not change approved Must scope silently.
4. **Before the final confirmed day**, freeze new features. A missing gate result prevents a release-ready claim. Produce a reviewable demo and gap report even when promotion remains blocked.

## Architecture and data constraints

- One FastAPI backend, React, SQLAlchemy and one SQLite database. Use short commits and durable batches. S1 bypasses batch work. Make an unavailable queue visible and never acknowledge an uncommitted report.
- Give Support, Fraud, Safety and Driver Compliance distinct scopes on the same read-only MCP server. Support delegates one GPS investigation internally. Keep automatic escalation independent of MCP, retrieval, OpenAI and the local SLM. RHC-018 reuses RHC-017 for advisory screening after commit. Demonstrate a missed cue reaching restricted human review and replay C-202 with all assistance offline.
- Combine ChromaDB and BM25 with RRF. Use the same privacy and citation checks for both models. Keep protected search available via BM25 during vector outages. No safety reports in general support or similar-case lists.
- Target PRD §8 volumes and reconcile counts against the approximately 100,000-record budget. Keep NYC and synthetic Bengaluru provenance distinct. Downsample routine GPS, preserve endpoints and declared intervals, retain four-second investigation traces and measure high-frequency replay separately.
- Human requesters and approvers must be distinct. Simulator effects, corrective refunds, verification, notices, reversals and denied attempts must be auditable. No external payments or deployments.

## Evidence and release decisions

Collect protected evidence from Day 1. For each run record ticket, PRD ID, command or replay steps, data seed, versions, environment, result and evidence location. Distinguish passed, failed, blocked and untested. Label OpenAI, local SLM, fixture and rules-only results separately.

| Check | Minimum evidence for review | Tickets |
| --- | --- | --- |
| Functional | Four core sources, three ranked incidents, six PDF examples, four scoped agents and both independently approved simulated actions. | 005, 010–027 |
| Security | Require six separately traceable [security checks](TASKS.md#security-evidence-for-rhc-028), including nine audited denials and zero seeded leaks across all three destinations. Include panel evidence or explicit dependency status. | 009, 028, 031 |
| AI quality | Freeze PRD §10 labels. At least 40/50 correct disputes within ₹0.01 where applicable, 90/100 exact severities, 25/25 S1 recognised and routed on time, ≥95% supported policy claims, ≥45/50 substantive answers, 20/20 unsupported cases handled safely and ≥90% issue precision on 50 documents. Report recall, abstentions and undefined scores. | 008, 029 |
| Promotion | Build once per run. Promote that exact versioned artefact to simulated local staging only after all three gates pass. Prove the staged version stays unchanged on failure. Save [three blocked and corrected pairs](TASKS.md#local-staging-for-rhc-030). | 006, 030 |
| Resilience | Recover primary and backup model paths, MCP, vector lookup and event replay. Roll back and verify within 15 minutes. Reconcile every affected trip and corrective payment. | 032–033 |
| Load and traces | Scaled GPS, ≥1,000 tickets in ten minutes and ≥50 concurrent users. Publish throughput, P50/P95, errors, first bottleneck and trace evidence. Check S1 ≤60s from validated intake, disputes ≤30s and chat P95 ≤8s. | 026, 034 |
| Release | Check the [release deliverables](TASKS.md#release-checklist-for-rhc-035-and-rhc-036) against the staged version. Rehearse the timed demo and disclose gaps. | 035–037 |

## Dependencies and optional work

Q-01 covers the panel pack. Q-06 covers model access, spending limits, local runtime and hardware. Q-10 covers public data terms, local capacity, CI and staging. Check these first. Keep production business rules and additional thresholds under Q-02–05 and Q-07–09 open. Apply approved prototype defaults in the meantime.

[Open extensions](TASKS.md#open-extensions) remain eligible individually. First consider FR-19 after Must work stabilises. Select at most one at a time when its dependencies are complete and its estimate plus retesting fits after remaining mandatory work and the final-day reserve. Keep canary rollout low priority. Production design coverage under RHC-035 remains mandatory even if no experiment runs.

**Review boundary.** Gate 3 approved the roadmap and task order. Run Prompt 6 for one approved ticket at a time.
