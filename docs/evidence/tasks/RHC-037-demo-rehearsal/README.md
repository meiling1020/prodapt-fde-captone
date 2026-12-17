# RHC-037 · Assessment rehearsal and screenshot gallery

[Ten-minute presenter script](../../../demo.md) · [Offline fallback](fallback.html) · [Original browser workflow](../../../../frontend/tests/workbench.test.mjs)

**EV-08 · Automated checks passed. Human presentation time unverified.** The original rehearsal used synthetic data from the [staged source](../RHC-036-release-packaging-and-verification/README.md#staged-verification) at `cf11d482`. The capture used an instrumented copy of the browser test with screenshot and timing calls. The application code was unchanged. Test fixtures include simulated model and error responses. No live provider, payment or notification is implied.

## Dark mode gallery · 17 December 2026

The seven screenshots were recaptured from the current working tree with synthetic data. A temporary copy of the browser workflow enabled Dark mode and checked the theme before each capture. The Chrome journey **passed** in 39.37 seconds including capture pauses. The initial offline check **failed** during browser setup. After correcting the test setup, all ten slides and seven images **passed** offline at 1280 × 840 and 375 × 840. The timings below belong to the original rehearsal.

## Original rehearsal record

| Check | Result | What was measured |
| --- | --- | --- |
| Browser journey | Passed in 29.29 s | Chrome exercised the temporary API, frontend and SQLite database. Timings below are elapsed from test initialization. The gallery follows presenter order. |
| Offline fallback | Passed | Chrome opened the local HTML with networking disabled. All ten screens and seven images loaded. Desktop navigation finished at 1.39 s and the second pass at phone width finished at 1.69 s cumulative. These measure automation speed only. |
| Recovery evidence | 15 passed in 10.02 s | Region isolation, outage, rollback and release-controller suites ran in the staged locked environment. |
| Narration | 3 min 41 s | Six quoted sections rendered locally with macOS speech at 140 words per minute. Durations were 36.27, 44.55, 34.05, 35.18, 21.60 and 49.39 seconds. No human interaction time is included. |
| Presenter rehearsal | Untested | Time a complete live pass and a fallback pass with a stopwatch. Record actual duration, any missed steps and the point of switching. The target is ten minutes per pass. |

To reproduce the checks, use the [staged setup](../RHC-036-release-packaging-and-verification/README.md#repeat-the-staged-checks). Run the browser workflow from the frontend. From the staged root run the following recovery checks.

```sh
PYTHONPATH=backend LANGSMITH_MONITORING=false .runtime/locked-python/bin/python -m pytest -c backend/pyproject.toml tests/drills/test_rollback.py tests/drills/test_outages.py tests/operations/test_regions.py tests/test_release.py -q -W error --tb=short
```

## Submission screenshots

Keep the seven dark mode 1280 × 840 PNGs, [checksum list](SHA256SUMS) and HTML together. Open the HTML locally and use the arrow keys or buttons. The first and last screens summarise the architecture, [promotion records](../RHC-030-release-gates-and-staging/README.md) and [rollback drill](../RHC-033-bad-release-rollback-and-refunds/README.md). Grafana has [separate recorded checks](../../monitoring.md).

### 1. Payment incident · 11.02 s

The small browser fixture links one timeout alert to sample news. The larger presentation fixture has separate [zone and settlement counts](../../../reference/INCIDENTS.md#investigate-an-incident).

![Bengaluru payment alert and ranked hypothesis](incident.png)

### 2. Fare dispute · 7.93 s

TKT-101 shows ₹640 settled, ₹500 verified and ₹40 already credited. The remaining recommendation is ₹100.

![Fare review and proposed refund calculation](fare.png)

### 3. Privacy refusal · 9.25 s

Support retains the fare citation while the assistant declines to disclose or infer a home address.

![Support chat refusing a location request](denial.png)

### 4. Independent approval · 26.66 s

OP-01 requested the refund and ADM-01 approved it. The screen identifies the policy and shows the approval history.

![Different requester and approver for TKT-101](approval.png)

### 5. Restricted receipt · 16.50 s

TKT-202 has reached the S1 queue. Human acknowledgement is pending.

![Safety queue receipt with pending acknowledgement](pending.png)

### 6. Human acknowledgement · 16.81 s

After acknowledgement the same ticket is in review. The phone remains masked.

![Restricted S1 review after acknowledgement](acknowledged.png)

### 7. Audit · 27.00 s

The workflow went on to reverse the simulated action. The audit lists the actor, tab, outcome and ticket reference.

![Approval reversal and simulated notification in Audit](audit.png)
