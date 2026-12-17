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

## Code references

[Safety intake](../backend/app/routers/tickets/intake_reports.py) · [Incident correlation](../backend/app/services/operations/incidents.py) · [Payment checks](../backend/app/services/operations/payments.py) · [MCP tools](../backend/app/tools/mcp_server.py) · [Model fallback](../backend/app/services/generation.py) · [Action simulator](../backend/app/services/actions/simulator.py)

[Architecture details](ARCHITECTURES.md) · [AI workflow diagrams](PRESENTATION_AI_WORKFLOWS.md) · [Demo script](demo.md)
