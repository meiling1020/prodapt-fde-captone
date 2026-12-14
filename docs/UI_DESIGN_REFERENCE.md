# RideDesk desktop UI design reference

**Current navigation** — Copilot chat appears below the Support cases table. Safety-authorised Admins open Safety queue inside Workbench. Earlier mockups show separate sidebar entries.

These mockups use RideDesk’s current desktop layout, including its teal left sidebar, active-page highlight, content cards and account controls. The order follows the three login roles: Driver, Support Agent and Admin. Sign-in and simulated Rider intake are shown separately. The live app now uses the fare comparison, separated chat entry, incident evidence cards and read-only Admin Safety queue. Future controls in the mockups are shown as design targets.

Each mockup shows the destinations the example account can open in that workflow. A grant is needed before a restricted screen appears. Planned destinations shown in a concept become visible in the app when the screen and its access checks are implemented. Sample amounts and timestamps are illustrative unless they come from the project’s demo cases. See the [assignment](../AI-Powered_Ride-Hailing_Trust_Safety_and_Support_Copilot.pdf), [approved PRD](PRD.md), [implementation status](TASKS.md) and [use cases](USER_JOURNEYS_AND_DATA.md).

## 1. Driver

### My trips

![Desktop Driver view with My trips active, one owned trip and the generic unavailable-record state](images/ui-reference/desktop/01-driver-trips.png)

T-401 shows the signed-in Driver’s trip and coarse pickup and drop-off zones. A missing or unowned trip shows the same **Record unavailable** message. The denial stays in the protected audit log. [UC-10 and driver ownership checks](USER_JOURNEYS_AND_DATA.md#8-driver-views-personal-records)

### Earnings

![Desktop Driver earnings view using the same left sidebar and an example payout entry](images/ui-reference/desktop/02-driver-earnings.png)

The same sidebar switches to Earnings. The period and currency remain visible. Only the signed-in Driver’s earnings are in scope. The amount shown is a sample UI value. [UC-10](USER_JOURNEYS_AND_DATA.md#8-driver-views-personal-records)

## 2. Support Agent

### Fare dispute and refund proposal

![Support workbench for C-101 showing a ₹100 recommendation, a coarse trip map and cited evidence](images/ui-reference/desktop/03-support-fare.png)

The workbench places the fare, evidence and next step together. A ₹640 settlement, ₹500 verified fare and ₹40 prior correction leave a ₹100 recommendation if funds permit. **Submit for independent approval** is the planned proposal action. [UC-01, UC-11 and UC-16](USER_JOURNEYS_AND_DATA.md#3-support-investigates-a-fare-dispute)

### Scoped chat and privacy refusal

![Support chat showing an evidence-based answer and a refusal for a request for a home address](images/ui-reference/desktop/04-support-chat.png)

Copilot chat uses the selected case and exposes the same permitted citations as the workbench. The denied response omits private location details. The audit entry records the denial category. [UC-06 and UC-11](USER_JOURNEYS_AND_DATA.md#3-support-investigates-a-fare-dispute)

### GPS jump and Fraud handoff

![Support workbench for C-301 showing GPS evidence requiring manual review and a withheld refund amount](images/ui-reference/desktop/05-support-gps.png)

A GPS jump changes the case to manual review. The same trip and evidence version go to Fraud for assessment. The operator sees the reliability finding, coarse zones and a withheld refund amount. [UC-12](USER_JOURNEYS_AND_DATA.md#3-support-investigates-a-fare-dispute)

### Payment outage and incident board

![Desktop incident board showing Bengaluru payment outage counts, ranked hypotheses and the masked affected set](images/ui-reference/desktop/06-support-incidents.png)

Display the local incident window, correlation counts and ranked causes. Determine affected riders from distinct settlements and show pseudonyms. Map errors and fare-rule errors use the same board. [UC-02, UC-13 and UC-16](USER_JOURNEYS_AND_DATA.md#6-support-investigates-a-payment-outage)

### Broader Fraud review · extension

![Future Fraud review showing separate fake-trip, collusion and promo-abuse signals for human review](images/ui-reference/desktop/07-support-fraud.png)

This extension requires a separate authorisation design. Signal rows identify evidence and uncertainty for the assigned reviewer. The current prototype’s GPS handoff stays in the Workbench. [UC-20 and production design](USER_JOURNEYS_AND_DATA.md#additional-production-and-advanced-cases)

## 3. Admin

For these mockups, **ADM-01** has every Admin grant needed for the illustrated workflows. The same sidebar appears on each Admin screen in this order: **Safety queue**, **Licence review**, **Approvals**, **Legal disclosures**, **Operations & recovery**, **Audit**, and **Response quality**. Refunds, suspensions and proposed rider blocks share the Approvals tab. Zone anomalies sit under Operations & recovery. The active tab changes with the screen.

This is a design assumption. The running demo still seeds ADM-01 with the Safety team grant. The legal, quality and other future screens show the intended layout once implemented. The fully authorised Admin can review another account’s proposals. Proposals submitted by that Admin still require a different authorised approver.

### Safety queue · safety-team grant

![Admin Safety queue with S1–S4, routing receipt, acknowledgement and the next 15 minutes](images/ui-reference/desktop/08-admin-safety.png)

Automatic S1 routing must meet the 60-second target even when model assistance and the trip link are unavailable. The UI separates the routing deadline, human acknowledgement and next-15-minute checklist. The S2–S4 review targets illustrate the proposed synthetic policy. [UC-03 and UC-14](USER_JOURNEYS_AND_DATA.md#4-safety-admin-handles-a-report)

### Licence review · compliance grant

![Admin licence review with masked current and prior documents, a changed field and other review states](images/ui-reference/desktop/09-admin-compliance.png)

Show expiry, OCR quality and field differences. A changed identifier prompts human verification. Expired, unreadable or apparently altered documents get distinct review messages. A reveal requires the additional entitlement, a reason and an audit event. [UC-04 and UC-15](USER_JOURNEYS_AND_DATA.md#7-compliance-admin-reviews-a-licence)

### Refund approval · refund approval grant

![Admin approval queue showing one ₹100 refund proposal, its assigned review and decision history](images/ui-reference/desktop/10-admin-refund.png)

Show the requester, evidence, impact, policy and proposal version. A different authorised person can approve or reject. Action history then shows the simulation, effect verification, notification and any authorised reversal. [UC-16 and UC-17](USER_JOURNEYS_AND_DATA.md#5-a-different-admin-reviews-a-sensitive-action)

### Temporary suspension approval · trust and safety lead grant

![Admin approval queue showing the D-55120 temporary suspension as its own proposal](images/ui-reference/desktop/11-admin-suspension.png)

The evidence and approval are separate from licence verification and refunds. The simulated effect blocks D-55120 from accepting new trips temporarily and preserves trip history. [UC-05 and UC-17](USER_JOURNEYS_AND_DATA.md#temporarily-suspend-d-55120-pending-investigation)

### Rider blocking · production design

![Separate rider-block proposal with masked target, evidence, decision and approval requirements](images/ui-reference/desktop/16-admin-rider-block.png)

A designated independent approver reviews the impact and evidence. Fraud findings alone cannot execute a block. [UC-18](USER_JOURNEYS_AND_DATA.md#additional-production-and-advanced-cases)

### Legal disclosure · production design

![Desktop legal review showing request reference, permitted scope and independent legal approval](images/ui-reference/desktop/12-admin-sensitive-design.png)

The reviewer needs the designated legal authority and a valid request reference. Keep the disclosure within the approved data scope and audit the outcome. [UC-19](USER_JOURNEYS_AND_DATA.md#additional-production-and-advanced-cases)

### Operations, audit and recovery · audit access

![Desktop operations and audit view showing service metrics and the bad-release recovery steps](images/ui-reference/desktop/13-admin-operations.png)

Audit covers denied access, entitled reveals and approval decisions. The recovery view follows rollback, affected-trip reconciliation, approval of corrective refunds and verification. The combined dashboard is an extension. [UC-23 and recovery exercises](USER_JOURNEYS_AND_DATA.md#11-operational-and-release-exercises)

### Zone anomalies · extension

![Desktop operations drill-down for comparing surge and ETA against zone and time baselines](images/ui-reference/desktop/14-admin-zone-anomalies.png)

Compare observations against the relevant zone and time baseline. Link the flagged window to the incident board for review. [UC-21](USER_JOURNEYS_AND_DATA.md#additional-production-and-advanced-cases)

### Response quality and refund overrides · extension

![Desktop quality review with tone, clarity and citation criteria and an override reason](images/ui-reference/desktop/15-admin-quality.png)

A designated reviewer records rubric results and override reasons. The decision history stays read-only. [UC-22](USER_JOURNEYS_AND_DATA.md#additional-production-and-advanced-cases)

## 4. Shared sign-in and simulated Rider intake

### Sign-in

![Desktop sign-in page inside the RideDesk shell with the public Rider report link](images/ui-reference/desktop/17-shared-sign-in.png)

The server resolves the role and grants. Sign-in opens the correct workspace. Sign-out or revocation removes protected content. [UC-09](USER_JOURNEYS_AND_DATA.md#1-where-each-person-starts)

### Rider report and receipt

![Desktop examples of public demo report selection and the signed-in Support custom report form](images/ui-reference/desktop/18-shared-rider-report.png)

![Desktop Rider report receipt showing a generic acknowledgement and the case reference](images/ui-reference/desktop/19-shared-rider-receipt.png)

The public demo offers sample reports. Custom report entry, including lost item and an optional trip reference, is a Support workflow. The backend checks every report category for danger before routing. The receipt acknowledges the case without revealing staff decisions or restricted status. [UC-07 and UC-08](USER_JOURNEYS_AND_DATA.md#2-rider-reports-an-issue)

## Use case index

| Use case | Desktop reference |
| --- | --- |
| UC-01 · Longer route and higher fare | [Fare dispute](#fare-dispute-and-refund-proposal) |
| UC-02 · Payment outage and double charges | [Incident board](#payment-outage-and-incident-board) |
| UC-03 · Urgent safety report and immediate actions | [Safety queue](#safety-queue--safety-team-grant) |
| UC-04 · Changed driver licence | [Licence review](#licence-review--compliance-grant) |
| UC-05 · Suspend D-55120 pending investigation | [Temporary suspension approval](#temporary-suspension-approval--trust-and-safety-lead-grant) |
| UC-06 · Refuse an address lookup | [Scoped chat](#scoped-chat-and-privacy-refusal) |
| UC-07 · Submit a simulated Rider report | [Report and receipt](#rider-report-and-receipt) |
| UC-08 · Report a lost item | [Custom report and receipt](#rider-report-and-receipt) |
| UC-09 · Sign in, change workspace or sign out | [Sign-in](#sign-in) and the role sidebars |
| UC-10 · Own trips and earnings | [My trips](#my-trips) and [Earnings](#earnings) |
| UC-11 · Scoped copilot, map and citations | [Fare dispute](#fare-dispute-and-refund-proposal) and [Scoped chat](#scoped-chat-and-privacy-refusal) |
| UC-12 · GPS jump handoff | [GPS evidence](#gps-jump-and-fraud-handoff) |
| UC-13 · Other service incidents | [Incident board](#payment-outage-and-incident-board) |
| UC-14 · S2–S4 safety reviews | [Safety queue](#safety-queue--safety-team-grant) |
| UC-15 · Expired, unreadable or altered licence | [Licence review states](#licence-review--compliance-grant) |
| UC-16 · Propose a refund | [Fare dispute](#fare-dispute-and-refund-proposal) and [Payment outage](#payment-outage-and-incident-board) |
| UC-17 · Approve, reject or reverse an action | [Refund approval](#refund-approval--refund-approval-grant) and [Suspension approval](#temporary-suspension-approval--trust-and-safety-lead-grant) |
| UC-18 · Propose a rider block | [Rider blocking](#rider-blocking--production-design) |
| UC-19 · Review a lawful data request | [Legal disclosure](#legal-disclosure--production-design) |
| UC-20 · Broader fraud patterns | [Fraud review](#broader-fraud-review--extension) |
| UC-21 · Surge and ETA anomalies | [Zone anomalies](#zone-anomalies--extension) |
| UC-22 · Response quality and refund overrides | [Quality review](#response-quality-and-refund-overrides--extension) |
| UC-23 · Monitor service and customer impact | [Operations and recovery](#operations-audit-and-recovery--audit-access) |

Ingestion, masking, authorisation, idempotency, retries and release gates need service evidence. These screens illustrate the operator experience. See the [evidence index](evidence/index.md).
