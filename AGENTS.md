# Ride-hailing copilot engineering guide

**Prompt 4 · Approved 12 December 2026** · Applies to `capstone/` alongside the [parent guidance](../AGENTS.md).

## Scope and decisions

- Read the [approved PRD](docs/PRD.md), [architecture](docs/ARCHITECTURES.md), [ADRs](docs/ADR.md) and [decision log](docs/CLIENTS.md). Use the [user journeys](docs/USER_JOURNEYS_AND_DATA.md) for synthetic acceptance examples and the [assignment](AI-Powered_Ride-Hailing_Trust_Safety_and_Support_Copilot.pdf) for assessment requirements.
- Work on the requested task and follow the [prompt sequence](docs/PROMPTS.md). Before starting the next task, review and commit the completed task and evidence locally. Preserve unrelated changes and training materials. Push, deploy or send external messages only with user authorisation.
- Within the approved 4–7 day plan, start with one cited fare dispute and direct safety routing. Add one tested workflow at a time. Reserve time for mandatory evidence and recovery. Keep PostgreSQL and distributed scaling in the production design. Canary rollout is low priority. The bad-release drill remains mandatory.

## Planned layout and tooling

- `backend/app/` holds one modular FastAPI application. Use `main.py` for assembly, `models.py` for records, `database.py` for SQLite and SQLAlchemy, and `routers/`, `services/`, `agents/`, `tools/` and `security/` for their respective responsibilities.
- `frontend/` holds React, `scripts/` offline utilities, `data/` local inputs and generated datasets, `tests/` isolated checks and `docs/` decisions and evidence. Create directories when needed. Keep secrets, restricted originals, databases, journals, indexes and generated build files out of version control.
- Use a capstone Python virtual environment and project-local manifests. Read relevant README files, manifests and nested instructions before editing. Justify new dependencies, preserve lockfiles and avoid unrelated upgrades. Use environment variables for credentials.
- Use the [README](README.md) for setup and the [developer guide](docs/DEVELOPER_GUIDE.md#run-checks) for backend, frontend and smoke checks. Verify new commands before documenting them.

## Implementation boundaries

- Use one SQLite database, short transactions and a durable event table. Acknowledge after commit. Process small batches and replay without lost events or duplicate effects. Downsample routine GPS traces, declare each interval and preserve four-second traces for selected investigations. Test high-frequency replay separately.
- Keep Support, Safety, Driver Compliance and Fraud in one backend. Scope shared context by ticket, evidence version and current permissions. Support requests one GPS investigation from Fraud and rejects stale or mismatched results. Enforce user and agent permissions on every read-only MCP call.
- Filter authorised records before ChromaDB and BM25 retrieval. Fuse ranks with RRF and verify citations before display. Fall back to BM25 during vector outages. Flag insufficient evidence for human review.
- Use OpenAI as primary and a local SLM as backup with explicit configuration, time and spend limits, and identical privacy and output checks. If both fail, show degraded status and deterministic findings. Never use fallback to bypass a denial.

## Safety, privacy and approvals

- Apply deterministic triage to every report before ordinary routing. Route S1 directly to the restricted human queue within 60 seconds of validated intake, including reports without a trip link. Keep routing independent of models, MCP, retrieval and batch processing. Record queue receipt separately from human acknowledgement.
- Enforce identity, grants, ownership and access labels server-side, including after revocation. Rider reporting requires a Rider login. Use the signed-in identity for reports and check trip ownership before linking evidence. Verify reporting changes through the browser, API and SQLite. Drivers see only their own records. Only safety-authorised Admins can open safety reports. Exclude those reports from general support and all similar-case lists.
- Use public and synthetic data. Treat chat, complaints, retrieved content and OCR as untrusted. Restrict originals, coarsen precise locations, omit saved places, pseudonymise people, tokenise identifiers and blur faces and plates. Allow unmasking only through an entitled UI with a recorded reason and audit event.
- Agents recommend actions. Require evidence, impact, policy and a different authorised human approver for every refund and temporary suspension. Require refund authority or trust and safety lead authority respectively. Recheck permissions and proposal versions before simulated execution. Use idempotency keys, verify effects, simulate notifications and audit decisions, denials and reversals.

## Definition of done

1. Map the change to PRD acceptance criteria. Test changed business rules, access denials and failure paths with synthetic fixtures, isolated temporary databases and indexes, and offline adapters. Keep evaluation labels out of runtime. Report fixture, OpenAI, local SLM and rules-only results separately.
2. Check for zero seeded leaks in model inputs and outputs, embeddings and vector payloads, and logs, traces and errors. Keep evidence sanitised. For documentation changes, check paths, links and any stated commands.
3. Update affected documentation and the project README for setup or behaviour changes. Record commands, results, limitations and evidence references as **passed**, **failed**, **blocked** or **untested**. Explain skipped checks. Never claim unmeasured targets.
4. For release, follow PRD §§9–12 and EV-01–08. Require functional, security and AI-quality gates before staging. Preserve blocked and corrected runs, outage and rollback drills, measured load results and protected audit traces. Mark EV-02 blocked until the actual panel pack is available.
