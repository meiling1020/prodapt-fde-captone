# RideDesk documentation

[Quick start](../README.md#quick-start) · [Demo walkthrough](DEMO_WALKTHROUGH.md) · [Assessment script and fallback](demo.md) · [Developer guide](DEVELOPER_GUIDE.md) · [Scope](scope.md) · [Release notes and risks](release.md)

| I want to… | Go to |
| --- | --- |
| Set up accounts or troubleshoot HTTPS | [Accounts](reference/API_AND_REGIONS.md#try-the-protected-ticket) · [Local HTTPS](reference/API_AND_REGIONS.md#run-the-react-console) |
| Explore the workflows | [User journeys and examples](USER_JOURNEYS_AND_DATA.md) · [API walkthrough](reference/RIDER_REPORTS_AND_SAFETY.md#simulate-a-rider-report) · [GPS handoff](reference/FARE_AND_GPS.md#investigate-a-gps-jump) |
| Generate, import or verify data | [Demo samples](DATA_GUIDE.md#bundled-demo-samples) · [Data guide](DATA_GUIDE.md) · [Incident analysis](reference/INCIDENTS.md#rank-incident-causes-locally) |
| Run tests or check results | [Backend](reference/CHECKS.md#test-offline) · [Frontend](reference/CHECKS.md#frontend-checks) · [CI](reference/CHECKS.md#ci-smoke-check) · [Evidence](evidence/index.md) |
| Understand the design | [Architecture](ARCHITECTURES.md) · [ADRs](ADR.md) · [Developer guide](DEVELOPER_GUIDE.md) · [MCP tools](reference/ACCESS_AND_AUDIT.md#shared-read-only-mcp-tools) |
| Review scope and progress | [Discovery](DISCOVERY.md) · [Requirements](PRD.md) · [Decisions](CLIENTS.md) · [Plan](PLANS.md) · [17 December assessment plan](PLAN_2026-12-17.md) · [Tasks](TASKS.md) |

## Design diagrams

[Roles and tools](images/role-actions.svg) · [Prototype and production architecture](images/architecture-overview.svg) · [Target entity relationships](ENTITY_RELATIONSHIPS.md)

## Project structure

| Folder | Where to start |
| --- | --- |
| [Backend](../backend/app) | `main.py` starts FastAPI. [Routers and services](ARCHITECTURES.md#backend-workflow-packages) are grouped by workflow. The four LangGraph specialists live in `agents/support.py`, `fraud.py`, `safety.py` and `compliance.py`. |
| [Frontend](../frontend/src) | `App.tsx` handles sign-in and navigation. `Workbench.tsx` and `Safety.tsx` contain the two ticket queues. |
| [Data](../data) and [scripts](../scripts) | `data/samples/` supplies the ready-to-use demo fixtures. `scripts/datasets/build_operations_dataset.py` builds and imports the operations dataset. |
| [Tests](../tests) and [CI](../ci) | Backend tests are grouped into [tickets](../tests/tickets), [reviews](../tests/reviews), [operations](../tests/operations), [evidence](../tests/evidence) and [security](../tests/security). Browser checks live in [frontend/tests](../frontend/tests). |
| [Documentation](../docs) | Product, design and delivery references. Verification records live in `docs/evidence/`. |
