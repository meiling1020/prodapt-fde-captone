# RideDesk AI workflows by screen

## Workbench

![Bilingual flow showing ticket titles, direct S1 routing, local severity suggestions, and policy search and reply](images/ridedesk-workflow-workbench.svg)

- **Ticket title** · The saved category maps to a fixed title. For example, payment becomes Payment issue.
- **Safety example** · The default gates require a top score of at least 0.60 and a lead of at least 0.15. A 0.75 top score with a 0.10 runner-up qualifies. The Admin saves the label after review.
- **Policy example** · A verified clause below 0.70 stays visible. The draft uses ticket context alone.
- [Safety classification explanation](evidence/tasks/RHC-018-safety-triage-and-deadlines/EXPLANATION.md#3-when-the-suggestion-appears) · [Ticket titles](../backend/app/models.py#L58) · [Policy ranking and relevance](reference/POLICY_SEARCH.md#relevance-for-generated-replies)

## Incidents

![Bilingual flow showing parallel cause analysis and settlement verification](images/ridedesk-workflow-incidents.svg)

- **Cause example** · On a Maps route-offset alert with matching tickets and news, map error scores 4 and GPS spoofing scores 1. Semantic evidence leaves those rule scores intact.
- **Payment example** · A separate ₹500 settlement in the incident window, less a ₹120 correction, leaves ₹380 outstanding.
- [Correlation and rule-score explanation](evidence/tasks/RHC-011-incident-correlation-and-cause-ranking/EXPLANATION.md) · [Ticket clustering](evidence/tasks/RHC-011-incident-correlation-and-cause-ranking/ticket-clustering.md) · [Analyst brief and chat](evidence/tasks/RHC-023-support-workbench-and-incident-board/EXPLANATION.md) · [Settlement reconciliation explanation](evidence/tasks/RHC-012-duplicate-payment-detection/EXPLANATION.md)

## Licence reviews

![Bilingual flow showing document cropping, local OCR, token and expiry checks, and review outcomes](images/ridedesk-workflow-licence-reviews.svg)

- **Review example** · LC-55120 flags a changed identifier. LC-55121 has matching tokens and a valid renewal, so the assigned reviewer can approve it.
- [OCR input and review behavior](reference/DRIVER_AND_LICENCES.md#try-driver-licence-review) · [Compliance comparison](../backend/app/agents/compliance.py) · [Approval checks](../backend/app/routers/reviews/compliance.py)
