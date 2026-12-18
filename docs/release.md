# RideDesk 0.1.0 release notes

**16 December 2026 · Simulated local staging · Source `cf11d482` · Run `1495a8b3`**

The [staged verification](evidence/tasks/RHC-036-release-packaging-and-verification/README.md#staged-verification) covers the exact source ZIP, local test configuration and external assets. The repository supplies the documentation separately.

Use this build for a synthetic demonstration. Hosted promotion, panel remediation and a timed rehearsal remain outstanding. The later evidence-folder rename in `bb261551` changed one offline evaluator path. Repeat the gates before promoting that revision.

The [workflow in this checkout](../../.github/workflows/capstone-smoke.yml) runs smoke checks on matching pushes and pull requests and supports manual runs. It has no signed AI evidence verification or staging job. A green smoke run alone cannot qualify a release. Require functional, security and AI quality checks for the candidate before staging. See the [local gate runs](evidence/tasks/RHC-030-release-gates-and-staging/README.md).

## What to verify

Start with the [quick start](../README.md#quick-start). Use separate sessions for reviewers. Billing, refunds, suspensions and notifications are simulated.

| Workflow | Reviewer check |
| --- | --- |
| Rider intake and fare analysis | Follow the [role walkthrough](DEMO_WALKTHROUGH.md#try-each-role). Submit a fare dispute for T-101, open it as assigned Support and check the ₹100 recommendation, route evidence and applicable policy. A recommendation moves no money. |
| Urgent safety | Submit an immediate danger report without a trip. Check the restricted queue as an authorised Safety Admin, then verify Support cannot open it. Queue receipt and human acknowledgement are separate. See [Safety](reference/RIDER_REPORTS_AND_SAFETY.md#try-the-admin-safety-view). |
| Policy and replies | [Generate a draft](reference/RIDER_REPORTS_AND_SAFETY.md#send-an-outcome-reply) with a configured provider. Check the citation on a strong match and its absence on a weaker verified match. Write manually if guidance cannot be verified or generation fails. [Guardrails](AI_GUARDRAILS.md) constrain wording. |
| Driver compliance and actions | [Review a synthetic licence](reference/DRIVER_AND_LICENCES.md#try-driver-licence-review). Check that a proposer cannot approve their own action. Use a second entitled account and inspect the [audit trail](reference/ACCESS_AND_AUDIT.md#review-the-audit-trail). |
| Incidents and operations | [Import development records](DATA_GUIDE.md#import-development-data), inspect grouped alerts and compare protected traces with [local monitoring](MONITORING.md). Dashboard and audit windows still need reconciliation. |

## Evidence and exceptions

The staged candidate passed the Chrome workflow, six security checks, seven quality checks and ten dataset checks. The [99,541-row export](evidence/tasks/RHC-036-release-packaging-and-verification/README.md#data-reproduction) reproduced the January 2026 manifest and chronological split of 32,000 development and 8,000 holdout trips.

The [architecture](ARCHITECTURES.md), [eight decisions](ADR.md) and [scope matrix](scope.md) distinguish local capabilities from production targets. The results below retain their original build and provider limits.

| Requirements | Result and closure |
| --- | --- |
| FR-18, EV-01, EV-07 | **Passed locally** for the [staged ZIP](evidence/tasks/RHC-036-release-packaging-and-verification/README.md#staged-verification) with provisioned assets. The ZIP omits private inputs and the documentation pack. |
| SEC-01 through SEC-10 | All six [promotion checks](evidence/tasks/RHC-030-release-gates-and-staging/README.md) passed in the security gate. One earlier image-test process exit remains unexplained. Repeat isolation and privacy checks before deployment. |
| NFR-01 | [Quality regression](evidence/tasks/RHC-029-ai-quality-evaluation/README.md#release-decision) passed locally. The 60 inspected reports matched all labels. All 14 golden and 25 archived S1 cases met the deadline. Both providers declined 20/20 unsupported prompts. The five fare overviews demonstrate that faithful claims can omit important steps. Test unseen cases separately. |
| NFR-02, NFR-06, EV-06 | [Earlier rules-only load run](evidence/tasks/RHC-034-load-and-scalability-testing/README.md) **passed** with 1,000 tickets in 11.892 seconds and 50 concurrent users. Chat and dispute P95 were 1.55 and 1.86 seconds. The [17 December Locust runs](evidence/tasks/RHC-034-load-and-scalability-testing/locust-production-scale.md) **failed** the 8-second comparison. Chat P95 reached 8.590 seconds in mixed traffic and 33.961 seconds in the synchronised burst. Both measure local client latency. Server acceptance time was unmeasured. Live provider timings remain **untested**. Repeat the workload per provider. |
| NFR-03, NFR-04, EV-04 | [Fault injection](evidence/tasks/RHC-032-outage-and-recovery-drills/README.md) **passed** with 151 unique events replayed, durable S1 receipt and model recovery. The original vector drill used ChromaDB. Repeat with [Pinecone and SQLite](evidence/tasks/RHC-030-release-gates-and-staging/vector-backend.md) on the staged build. |
| NFR-05, EV-05 | [Simulated rollback](evidence/tasks/RHC-033-bad-release-rollback-and-refunds/README.md) **passed**. Verified recovery took 0.005 seconds. Three trips across two riders required ₹380 in new credits. Recheck the staged version. |
| NFR-07, NFR-08, NFR-10 | [Production design](ARCHITECTURES.md#6-production-sizing-and-operations) reviewed. Capacity, 99.95% safety availability, 99.9% copilot availability and regulatory compliance are **untested**. Require regional load and failover evidence plus retention, residency and legal sign-off before production. |
| NFR-09 | [Protected traces](evidence/tasks/RHC-026-audit-and-end-to-end-tracing/README.md) **passed locally**. Reconcile [Grafana](evidence/monitoring.md) city windows and validate live token costs before operational use. |
| EV-02, EV-03, EV-08 | [Three promotion pairs](evidence/tasks/RHC-030-release-gates-and-staging/README.md) passed locally. EV-02 remains blocked pending the actual panel pack. EV-08 has a [tested offline fallback](evidence/tasks/RHC-037-demo-rehearsal/README.md). Human timing remains unverified. |

## Residual risk register

Likelihood and impact are qualitative estimates for moving beyond the local demo. Owners are proposed roles.

| Risk | Likelihood | Impact | Current control | Next mitigation | Owner |
| --- | --- | --- | --- | --- | --- |
| Severity error delays review | High | Critical | Direct S1 routing and restricted queue | Independently score labels, investigate misses and verify reviewer coverage | Safety lead |
| Unsupported or private model output | Medium | High | Typed inputs, approved wording, citation checks and rejection without retry | Review both live provider runs and repeat seeded leakage checks | AI lead |
| Stale policy after index failure | Medium | High | Scoped search, SQLite fallback and verified PDF | Exercise reindex and revocation on the staged stack | Search lead |
| Duplicate credit during recovery | Low | High | Separate approval, idempotency and reconciliation | Test interrupted settlement with the target payment integration | Payments lead |
| SQLite contention delays intake | Medium | Critical | Small batches, durable receipts and replay | Stress the regional PostgreSQL design and rehearse failover | Platform lead |
| Restricted data retained too long | Medium | High | Local access checks and synthetic fixtures | Approve regional schedules and verify deletion and legal holds | Privacy lead |
| Evidence drifts from the delivered build | High | High | Commit and report fingerprints | Rerun all gates on one archive and verify its staged digest | Release lead |
