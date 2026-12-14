# Documentation review

| Document | Change | Verification |
| --- | --- | --- |
| [README](../../README.md) | Reduced from 177 to 80 lines. Kept setup, both demo roles, expandable diagrams and a compact project map. Used the developer guide for detailed walkthroughs. | Local paths and anchors resolved. Setup script names matched the frontend manifest. |
| [Developer guide](../DEVELOPER_GUIDE.md) | Reduced from 127 to 106 lines. Linked to the README for first setup and kept HTTPS recovery, account seeding, Support and Safety walkthroughs, and test commands here. | Local paths and anchors resolved. Script names and referenced command files checked. |
| [Developer reference](../DEVELOPER_REFERENCE.md) | Streamlined authentication, intake, Safety, fare, OCR and model guidance. Kept endpoints, examples and expected outcomes. | All 43 local links resolved. Headings and fenced examples match the baseline. |
| [Data guide](../DATA_GUIDE.md) | Added a version and workflow table. Shortened dataset assumptions, import, replay and streaming guidance. | All 30 local links resolved. Headings and fenced commands match the baseline. Checked the generator version choices and the event batch limit in source. |
| [User journeys and data](../USER_JOURNEYS_AND_DATA.md) | Reduced from 718 to 641 lines. Replaced five overlapping flowcharts with steps and shortened the introduction. Kept the combined role image and the three diagrams for fare decisions, Safety routing and approvals. | All 38 local links resolved. Confirmed all 23 use cases, headings, images and fenced JSON examples against the baseline. |
| [UI design reference](../UI_DESIGN_REFERENCE.md) | Corrected live Workbench navigation and seeded Admin access. Shortened the notes around planned screens. | All 68 local links and image paths resolved. Confirmed all 23 indexed use cases and existing images. Cross-checked current navigation and default demo grants in source. |
| [Entity relationships](../ENTITY_RELATIONSHIPS.md) | Shortened the descriptions of case fields, reporting, accounts and production extensions. | All 7 local links resolved. Checked the three diagrams for a single case entity, five categories and embedded follow-up messages. |
| [Architecture](../ARCHITECTURES.md) | Reduced from 434 to 398 lines. Removed repeated project tree, demo walkthrough and schedule details. Kept the prototype and production comparison, access rules, sizing and verification targets. | All 35 local links resolved. Section headings and six Mermaid diagrams match the baseline. |
| [Architecture decisions](../ADR.md) | Broke dense decisions into bullets and condensed the storage and verification rationale. | All 25 local links resolved. Confirmed all seven decision headings and the fare rule table. |
| [Discovery](../DISCOVERY.md) | Reduced from 4,015 to 3,061 words. Condensed the agent, triage and privacy explanations. Linked the delivery schedule to the approved 4–7 day plan. | All 12 local links resolved. Confirmed headings, functional requirement IDs, S1–S4 table, acceptance scenarios and dataset section against the baseline. |
| [Client decisions](../CLIENTS.md) | Turned the gate summary into bullets and updated open questions to point to existing prototype rules and local evidence. | All 14 local links resolved. Confirmed approved decision IDs, open question IDs and the approval history against the baseline. Checked the updated defaults against PRD §14. |
| [PRD](../PRD.md) | Put scope and the current planning window up front. Turned dense role, Safety, approval and recovery explanations into shorter steps. Reduced prose while keeping the approved requirement tables. | All 10 local links resolved. Compared all 245 table lines, headings and fenced examples against the baseline and verified an exact match. Reviewed edited prose for immediate S1 routing, separate acknowledgement, independent approval and rollback evidence. |
| [Delivery plan](../PLANS.md) | Shortened the schedule, reassessment and time-shortfall instructions. Kept estimates and release checklists. | All 12 local links resolved. Headings, tables and fenced examples match the baseline. |
| [Task list](../TASKS.md) | Put current progress and the next task up front. Moved 28 historical forecasts and checks into [delivery checkpoint history](delivery-checkpoints.md) and linked it from the evidence index. | All 64 task-list links, 29 history links and 35 index links resolved. All 59 task rows and existing section headings match the baseline. History text matches the baseline after adjusting relative paths. |
| [Prompt guide](../PROMPTS.md) | Condensed common instructions and linked the approved plan, PRD and architecture for current scope and targets. | Confirmed all 16 copyable prompt blocks match the baseline verbatim. |
| [Engineering guide](../../AGENTS.md) | Tightened the task handoff and S1 wording. Updated setup and test references to the current guides. | Checked local paths and anchors. Reviewed the edit against existing commit, authorisation and escalation requirements. |

- Review date is 14 December 2026.
- Across the README and Developer Guide, 68 local links and anchors resolved. `git diff --check` passed.
- Verification covered documentation. Application tests and demo commands were not run for these editorial changes.

## Completion check

- The review log covers README, AGENTS and all 14 top-level documents under `docs/`.
- Verified 526 local links and anchors across the 16 primary documents and three evidence documents. `git diff --check` passed.
- Per-document checks above record the requirements, examples, diagrams, task rows and history retained during the review.
