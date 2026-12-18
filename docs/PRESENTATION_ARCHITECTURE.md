# RideDesk architecture for the demo

![Current RideDesk architecture showing the React console, FastAPI workflows, SQLite stores, model providers, and operations monitoring](images/ridedesk-current-architecture.svg)

[Open the slide-sized diagram](images/ridedesk-current-architecture.svg)

## Speaking points

- **Entry** · React → one FastAPI app → access checks.
- **Safety** · Rules commit the restricted S1 receipt. Human acknowledgement comes later.
- **Incidents** · Correlate alerts and tickets. Verify duplicate charges from settlements.
- **Agents** · Four LangGraph specialists share read-only MCP. Support can ask Fraud to check GPS.
- **Evidence and AI** · SQLite holds the records. MiniLM and BM25 rank evidence. OpenAI → local Qwen → rules or human review.
- **Actions** · A separate reviewer approves. The simulator executes, verifies and records the result in Audit.

## How shared chat routes a question

![RideDesk Support coordinates Safety, licence reviews, GPS investigations and incident questions after access checks.](../mermaid-diagram.png)

Support starts with the selected ticket, licence review or incident. The server checks access to that record. If a question belongs to another workspace, Support asks the user to open the relevant record.

- **Safety and Driver Compliance** answer questions about the selected restricted report or licence review. Urgent reports go straight to the restricted queue at intake, before chat.
- **Fraud** receives a typed GPS request from Support within the same application. Support checks the returned evidence version before using the finding.
- **Incident Analysis** is a service for grouped incidents. The diagram’s arrows represent internal calls and replies.

See the [routing walkthrough](evidence/tasks/RHC-023-support-workbench-and-incident-board/orchestrator.md) for permission checks and fallback behaviour.

## Code references

[Safety intake](../backend/app/routers/tickets/intake_reports.py) · [Incident correlation](../backend/app/services/operations/incidents.py) · [Payment checks](../backend/app/services/operations/payments.py) · [MCP tools](../backend/app/tools/mcp_server.py) · [Model fallback](../backend/app/services/generation.py) · [Action simulator](../backend/app/services/actions/simulator.py)

[Architecture details](ARCHITECTURES.md) · [AI workflow diagrams](PRESENTATION_AI_WORKFLOWS.md) · [Demo script](demo.md)
