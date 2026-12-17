# RHC-039 · How RideDesk checks GPS reliability

[Verification results](README.md) · [FR-16 acceptance criteria](../../../PRD.md#51-one-gps-anomaly-investigation-fr-16) · [Operator guide](../../../reference/FARE_AND_GPS.md#investigate-a-gps-jump)

**Can the recorded distance support a fare decision?** RideDesk answers this question before recommending a refund. A longer route can be physically plausible. A single misplaced GPS point can also inflate the distance enough to distort a fare. The system distinguishes these cases without deciding whether anyone manipulated the trace.

## From a dispute to a decision

```mermaid
flowchart TD
    A[Support requests the authorised route summary] --> B[Restricted processor checks the schedule and measures each leg]
    B --> C{Jump detected?}
    C -->|Yes| D[Fraud checks the jump count and pattern]
    D --> E[Support rechecks permissions and evidence version]
    E -->|Current and authorised| F[Record the finding and request manual review]
    E -->|Stale or access lost| G[Withhold the pattern and refund amount]
    C -->|No| H{Other route quality or delay issue?}
    H -->|Yes| I[Request manual review without a Fraud handoff]
    H -->|No| J[Continue fare and policy checks]
```

The [route processor](../../../../backend/app/services/evidence/routes.py) uses deterministic rules so a reviewer can reproduce the decision from the same evidence version. Neither an LLM nor a local SLM is needed. The agents coordinate access to the measurements and decide how to handle incomplete or conflicting evidence.

## Measuring a GPS jump

The processor orders samples by event time and checks their trip, sequence, scheduled timestamps and endpoints. It measures the WGS84 geodesic distance between each pair of consecutive observations. Each pair forms one **leg**. The sum of those distances estimates the travelled route. It cannot recover every turn between observations.

**Leg speed = distance in metres ÷ elapsed seconds.** For a four-second interval, a 400 m leg is exactly 100 m/s and does not trigger the strict threshold. A 480 m leg is 120 m/s and triggers review. The processor uses the actual elapsed time for each leg, including a shorter final interval.

| Check | Prototype rule | Effect |
| --- | --- | --- |
| Implausible movement | Any leg exceeds 100 m/s (360 km/h) | Ask Fraud to check GPS consistency once. |
| Coverage | Observed samples divided by scheduled samples, rounded down to a whole percentage, falls below 80% | Withhold the distance-based decision. |
| Gap | More than 60 seconds between observations | Withhold the distance-based decision. |
| Excessive delay | Actual duration exceeds the plan by both 30% and 300 seconds, strictly | Review traffic and stops. |
| Distance deviation | Measured distance exceeds the applicable plan by both 20% and 1 km, strictly | Apply the fare policy to reliable evidence. Deviation alone does not trigger Fraud. |

A missing endpoint or inconsistent schedule also prevents a reliable reconstruction. The threshold is a prototype assumption. A speed below it cannot establish that a location is genuine.

## Reading the patterns

These sketches illustrate sample order. Distances are illustrative. The processor assigns a pattern only when every scheduled observation from the start of the first flagged leg to the end of the last is present.

### Isolated spike · `isolated_spike`

```text
           C
          / \
         /   \
A ───── B ··· D ───── E
```

Exactly two adjacent legs exceed the speed threshold. Suppose B → C and C → D each cover 480 m in four seconds. Both imply 120 m/s. If B and D are 80 m apart over eight seconds, their direct speed is only 10 m/s. This supports the interpretation that C is an outlier. **The dotted comparison never replaces the recorded legs or recalculates a refund.**

### Separate jumps · `separate_jumps`

```text
A ── B ══ C ── D ══ E ── F
       fast   ↑   fast
          plausible
```

B → C and D → E exceed the threshold. C → D is within it. One or more plausible legs between flagged runs distinguish this pattern from a single spike. The trace alone cannot explain why those changes occurred.

### Legitimate detour

```text
          C ───── D
         /         \
A ───── B           E ───── F
```

A verified rider or dispatch change can supply a revised distance baseline. If all speeds are plausible, the detour alone does not trigger a Fraud investigation. In the separate **TKT-101** control, a 13 km journey exceeds its 10 km plan by 30%. The ordinary [fare calculation](../../../reference/FARE_AND_GPS.md#analyse-the-sample-fare-dispute) still recommends ₹100 after deducting the prior ₹40 credit from the ₹140 excess.

### When neither pattern fits

A lone jump at the last sample has no following observation. Two adjacent fast legs may also have endpoints too far apart for a plausible direct journey. In both cases the jump remains unexplained. A missing pattern never clears an unreliable trace.

## What crosses the agent boundary

1. [Support](../../../../backend/app/agents/support.py) reads `route_summary`. A jump prompts a request bound to the ticket, trip and evidence version with reason `gps_jump`. Support closes its tool session before handing off.
2. [Fraud](../../../../backend/app/agents/fraud.py) opens a separate [permission-scoped session](../../../../backend/app/security/scopes.py). Its two [MCP tools](../../../../backend/app/tools/mcp_server.py) expose the summary and a consistency check with the leg count and optional pattern. Both derive from the same trace. Exact coordinates stay inside restricted processing.
3. Support validates the returned binding and rechecks assignment and evidence freshness. For a verified jump, the Workbench explains why the distance is unreliable. The protected `gps_reviews` record links the request, finding and disposition. A mismatch, timeout or contradictory result cannot authorise a refund. Revoked access prevents disclosure of the finding.

For example, the [synthetic spike test](../../../../tests/evidence/test_fraud.py) expects this part of the analysis response.

```json
{
  "recommendation": "needs_review",
  "gps_review": {
    "reliability": "uncertain",
    "uncertainty": "unexplained_jump",
    "pattern": "isolated_spike",
    "evidence": ["route_summary", "gps_consistency"]
  }
}
```

The response omits the refund amount. The reviewer can investigate the evidence further. A GPS finding alone cannot justify payment, suspension or an accusation of fraud.

## Limits and next checks

The [route tests](../../../../tests/tickets/test_fares.py) cover synthetic controls and missing observations. They do not measure real-world false positives. Sparse sampling can hide brief excursions, and faulty devices can produce the same pattern as manipulation. Field calibration and independent device-location evidence remain open. The [task tracker](../../../TASKS.md#open-extensions) lists movement and payment comparison under RHC-040 and repeated rider–driver pairs under RHC-041.
