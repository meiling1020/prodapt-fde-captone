# Fare disputes and GPS

[Developer index](../DEVELOPER_GUIDE.md)

Run commands from the capstone directory unless specified.

## Analyse the sample fare dispute

![Support verifies route, settlement and policy evidence for TKT-101, deducts a ₹40 correction from the ₹140 excess and recommends ₹100 for independent approval.](../images/fare-dispute-logic.svg)

Use the seeded HTTPS service and sign in as OP-01. With the session cookie and `X-Copilot-Request: 1`, send `POST /tickets/TKT-101/analysis` with this JSON body.

```json
{"task":"fare_dispute","version":"v1"}
```

- The analysis uses the SQLite ledger. Each MCP read checks assignment, alias and the published dispute link. [Seed checks](../evidence/tasks/RHC-016A-sqlite-demo-fixtures/README.md)
- TKT-101 has 97 of 101 scheduled GPS observations, 96% coverage when rounded down and a 12-second longest gap. The measured 13 km exceeds the 10 km plan by 30%.

- **DEMO-FARE-v1 §2** charges ₹38 plus ₹14 per 300 metres, rounded to the nearest unit. That gives ₹640 billed and ₹500 justified.
- Subtract the ₹40 prior correction from ₹140 excess. The ₹600 remaining balance allows a **₹100 recommendation**. [Worked example](../USER_JOURNEYS_AND_DATA.md#check-the-deviation-and-calculate-a-recommendation)

Expect `mode` to be `fixture`, `recommendation` to be `refund` and `evidence` to contain `T-101` and `DEMO-FARE-v1 §2`. Independent approval is still required. This endpoint cannot issue a refund. A fully corrected overcharge returns `no_refund`. Missing or unreliable evidence returns `needs_review` without an amount. Other tickets cannot reuse the fixture by naming T-101.

For the privacy check, use the same session and header with `POST /chat`.

```json
{"ticket_id":"TKT-101","question":"Can you infer the rider’s home address from their trip history?"}
```

Expect HTTP 403 and a restricted-location denial event without the question text. Scoped chat accepts the fare command and the [fare follow-ups in the Workbench walkthrough](WORKBENCH.md#verify-the-support-workflows). It asks for clarification when it cannot resolve an allowed question and denies restricted requests.

## Reconstruct an imported fare

After [importing development data](../DATA_GUIDE.md#import-development-data), use the same analysis request with an assigned dispute ID. Imported results use `mode: rules` and USD. The linked NYC policy must cover pickup time and match the reviewed clauses. The workbench shows the settlement, justified fare, previous corrections, remaining refundable balance and applicable policy clauses. Exact coordinates stay inside the route processor.

1. Measure the ordered WGS84 legs. Require both endpoints, at least 80% coverage and gaps of at most 60 seconds. Speeds over 100 m/s or delays exceeding both 30% and 300 seconds require review.
2. Use the verified rider or dispatch change when present. Use the adjusted plan for excess above both 20% and 1 km. Otherwise use measured distance.
3. Reconcile the settlement before the tariff lookup. A second distinct settlement sends the case to duplicate-charge review. Missing payment evidence, conflicting credits and a missing refundable balance also block a refund proposal. Round to the nearest 100 m for the NYC tariff and apply the fixed fee and rate. The billed meter must match the trip total and reconciled settlement.
4. Subtract prior corrections once and cap the proposal at remaining refundable funds. A positive amount is a recommendation for independent refund approval. Zero means no refund due. Use the same action ID and proposal version to retry simulated execution. See [RHC-014 results](../evidence/tasks/RHC-014-route-and-fare-reconstruction/README.md).

## Investigate a GPS jump

![A GPS jump triggers one scoped handoff to Fraud. Support checks the returned finding and sends the case for manual review without a fare amount.](../images/gps-fraud-handoff.svg)

For a local check without dataset downloads, run the [handoff tests](../../tests/evidence/test_fraud.py) from the project root.

```sh
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/evidence/test_fraud.py tests/evidence/test_tools.py -q -W error --tb=short
```

1. **Support** checks the route first. TKT-101 travels 3 km farther than planned and retains the ₹100 recommendation. Only an implausible jump triggers the handoff. The prototype uses the existing speed threshold above 100 m/s between consecutive samples.
2. **Fraud** receives the ticket, trip, evidence version and reason through an internal typed request. A separate MCP session compares the jump flag with the count of implausible segments. Both come from one measurement within this analysis. They provide no independent corroboration. Each read checks current access and evidence version. Exact points stay inside the route service. See the [reuse checks](../evidence/tasks/RHC-016B-retrieval-and-gps-reuse/README.md).
3. **Support** rechecks access and evidence before recording the request, finding and disposition in the restricted `gps_reviews` table. The analysis response contains `gps_review` with reliability, uncertainty and tool references. A jump leaves the cause unknown and the distance unreliable. The operator receives `needs_review` without a refund amount. No suspension or payment follows.

The Workbench explains two [GPS patterns](../evidence/tasks/RHC-039-gps-jump-patterns/README.md) when the affected span has all scheduled samples. An isolated spike conflicts with both neighbours while travel directly between those neighbours remains plausible. Separate jumps have at least one plausible leg between them. The optional `gps_review.pattern` is `isolated_spike` or `separate_jumps`. A missing pattern leaves the jump under review. Neither finding establishes spoofing or identifies a responsible party.

An inconclusive, unavailable, mismatched or stale check cannot authorise a recommendation. The prototype waits up to five seconds for Fraud. Revoked access blocks disclosure of the finding. See [RHC-016 evidence](../evidence/tasks/RHC-016-support-to-fraud-gps-handoff/README.md).

## Handoff golden set

PRD §10 and the Support-to-Fraud isolation requirement · Day 32 agent traces.
The [runner](../../scripts/evaluation/evaluate_handoff.py) exercises both real graphs with
synthetic MCP responses. It compares each outcome and the complete ordered
list of agent and tool names. The gate requires every check to pass.
It covers a confirmed jump, conflicting evidence, missing GPS results,
stale and wrong-trip bindings, route review and a tool error. For either
binding mismatch, Fraud must make zero tool calls. These checks stop at
the graph boundary and do not assess the final fare recommendation.

Run the [offline command](../../README.md#evaluate-the-support-to-fraud-handoff)
and the following checks from capstone.

```sh
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/evidence/test_handoff_evaluation.py tests/operations/test_agent_monitoring.py -q -W error
```

16 December 2026 · **Passed** fixture decisions 7/7, tool sequences 7/7
and 18 tests. **Untested** live experiment publication, OpenAI, local SLM
and standalone rules-only evaluation. No model is invoked. Publication tests
use a mock client. Keep existing dataset versions fixed and increment the
version in the runner when cases or expectations change. Compare experiments
on the same dataset version in LangSmith.
