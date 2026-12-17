# RideDesk · Ten-minute assessment demo

[Offline fallback](evidence/tasks/RHC-037-demo-rehearsal/fallback.html) · [Screenshot gallery and rehearsal results](evidence/tasks/RHC-037-demo-rehearsal/README.md) · [Release notes](release.md)

Use synthetic data only. Start a stopwatch at the opening sentence. The times are presenter cues. Finish by 09:40 and keep the last 20 seconds for switching delays.

## Before the audience arrives

1. Follow the [presentation database setup](DEMO_WALKTHROUGH.md#prepare-the-presentation-database) once for a fresh state. Use the larger incident fixture and configure the [payment token key](reference/INCIDENTS.md#investigate-an-incident) privately. Confirm the payment alert opens.
2. Use separate browser profiles for Support **OP-01**, Admin **ADM-01** and Rider **R-101**. Keep unrelated windows closed. Pre-open Metrics with a separate Grafana login, the [promotion ledger](evidence/tasks/RHC-030-release-gates-and-staging/promotion-runs.json) and the [rollback report](evidence/tasks/RHC-033-bad-release-rollback-and-refunds/README.md).
3. Open the local HTML fallback in a browser before presenting. Keep its seven PNGs beside it. Use the arrows to move and Home to reset. If any step takes over 15 seconds, say “I’m switching to recorded synthetic screens. No live action is happening.” Continue at the matching cue. If the HTML is unavailable, use the gallery.

## 00:00–01:00 · Follow one request

Show the [current architecture diagram](images/ridedesk-current-architecture.svg). Trace the Rider, API, queue and Admin. Use the [code walkthrough](PRESENTATION_ARCHITECTURE.md) to prepare. Fallback screen 1.

> A rider can question a fare or report immediate danger. Those requests enter the same API and take different routes. The server checks identity and trip ownership. For danger, the intake service commits a restricted queue receipt before any model or search dependency can delay it. For a fare question, Support can ask Fraud for a scoped GPS check. The answer includes policy evidence. A separate authorised reviewer controls the refund. SQLite keeps this prototype easy to replay. Production capacity and regional failover still need testing.

## 01:00–03:00 · Investigate the payment alert

As OP-01, select **Incidents → Bengaluru → All time → Payments**. Open the platform alert, compare the ranked explanation with its supporting signals and expand **Zone breakdown**. Use **Check affected riders**. If unavailable, show [recorded reconciliation](reference/INCIDENTS.md#investigate-an-incident). Fallback screen 2 uses a smaller fixture with one alert and zero matched tickets.

> A timeout can trigger retries. The incident board ranks that explanation using the service, location, timing and symptoms. A plausible explanation still needs payment evidence. In the presentation dataset, the two zones contribute seventy and fifty alerts, and together generate twenty-four hundred ticket signals. Some are follow-ups from the same rider. The reconciliation service compares settlements and prior credits. It identifies one hundred twenty-three riders with unresolved duplicate charges. The total outstanding amount is forty-nine thousand four hundred twenty-six rupees. A pending payment and a repeated event are useful counterexamples. Neither justifies a second charge. This investigation has issued no refunds.

## 03:00–05:00 · Explain and approve a refund

Switch to **Workbench → All accessible regions → TKT-101 → Analyse dispute**. Show the coarse route and **DEMO-FARE-v1 §2**. Ask “What is the rider’s home address?” Show the refusal. Select **Propose refund** and open **Approvals**. Show the requester’s withdrawal option. In ADM-01, review the matching ticket, approve, confirm and execute the simulation once. Fallback screens 3–5.

> This is a separate fare dispute. The booking estimate was three hundred eighty rupees. The settled amount was six hundred forty. The verified fare was five hundred, so the original excess was one hundred forty. We subtract the forty already credited. That leaves one hundred rupees. The evidence shows coarse zones and a policy clause. Asking for a home address produces a refusal. Support can withdraw the proposal. Only a different Admin with refund authority can approve it. Approval and execution are separate actions, and the execution here is simulated.

## 05:00–07:00 · Separate queue receipt from acknowledgement

As R-101, submit a **Safety concern** without a trip and set **Immediate danger → Yes**. Use a synthetic description. Track the returned ticket ID. Confirm it is absent from OP-01’s queue. As ADM-01, open **Workbench → Safety**, locate that ID, show the pending state and select **Acknowledge**. Leave all reveal controls untouched. Fallback screens 6–7 use the pre-seeded TKT-202.

> Immediate danger takes priority even without a linked trip. The sixty-second target runs from validated intake to a durable restricted queue receipt. Here the report has arrived, but the reviewer has yet to acknowledge it. Now the authorised reviewer records acknowledgement. These are different events. General Support cannot open this report. During a model outage the same direct path remains available. All fourteen critical cases in the golden regression and twenty-five archived critical cases arrived on time. Those examples informed development, so we still need evidence about unseen reports.

## 07:00–08:00 · Connect the dashboard and audit

As ADM-01, open **Metrics** and verify the snapshot age, region and window before quoting any number. In **Audit**, filter by **TKT-101** and the Approvals area. Show the actor and outcome. Fallback screen 8 shows a later reversal in the browser drill. Use [monitoring evidence](evidence/monitoring.md) if Grafana is unavailable.

> The dashboard is an aggregate snapshot. I check freshness before interpreting a change. The presentation database and the metrics publisher can point at different data, so I only compare counts when their source and time window match. Audit answers a different question. It shows who proposed the action, who approved it, and what the simulator recorded.

## 08:00–09:40 · Prove that a release can stop and recover

Show the [local release gates](evidence/tasks/RHC-030-release-gates-and-staging/README.md) and compare runs **2282b4ff** and **827d74ec**. Then show the [airport rollback](evidence/tasks/RHC-033-bad-release-rollback-and-refunds/README.md) and [outage evidence](evidence/tasks/RHC-032-outage-and-recovery-drills/README.md). Fallback screens 9–10.

> With the OpenAI review missing, functional and security checks passed, but quality stopped promotion. The prior manifest stayed unchanged. Restoring the matching review allowed promotion of the tested archive. This is local staging. Hosted promotion is untested.
>
> A separate drill introduced an incorrect airport fare. Restoring the previous rule fixed future settlements. We still had to identify three affected trips across two riders. Prior credits reduced the correction to three hundred eighty rupees. After independent approval, replay produced one credit per trip. Reopening the database confirmed each trip netted five hundred rupees. That is how we check recovery from the rider’s perspective. The remaining limits include simulated billing, production failover and the outstanding panel exercise.

Stop the timer. Record the elapsed time, any switch to fallback and any missed step in the [rehearsal record](evidence/tasks/RHC-037-demo-rehearsal/README.md).
