# Incidents and payment impact

[Developer index](../DEVELOPER_GUIDE.md)

Run commands from the capstone directory unless specified.

## Investigate an incident

For the five small Bengaluru examples, start with a seeded **demo** database. Run the following from the capstone directory. To test both cities, also [import the NYC development partition](../DATA_GUIDE.md#import-development-data) into the same database. The demo command publishes synthetic evidence in one transaction. Running it again reuses the existing events. The first run on an older demo updates matching original synthetic payment tickets in place and adds the new trips and payment events. Conflicting source fingerprints abort the transaction.

```sh
PYTHONPATH=backend backend/.venv/bin/python -m scripts.demo.seed_incidents
```

Choose **Region** and **All time** to browse published alerts and news in either city. Each signal opens its correlated incident when available. Sign in as **OP-01** and select **NYC** in Workbench to inspect the ten assigned USD disputes. Choose **Unassigned / local** for TKT-101. Switching regions clears open records and chat in that tab. **All accessible regions** restores the combined view within your existing permissions.

To add the five [bundled sample news reports](../../data/samples/incident_news.json) to an existing demo database, run the news-only seed from the capstone directory. It uses the same database setting as the API, and repeat runs reuse the same records.

```sh
PYTHONPATH=backend backend/.venv/bin/python -m scripts.demo.seed_incidents --news-only
```

Set **Source** to **News** and choose **Refresh signals**. The feed labels these synthetic headlines **Sample news**. The Bengaluru payment and map examples match existing incident windows. The earlier Bengaluru map report illustrates a news signal without a linked incident. The two NYC examples match the [NYC development alerts](../DATA_GUIDE.md#import-development-data) after import.

For payment checks, set `COPILOT_PAYMENT_TOKEN_KEY` to a stable random secret of at least 32 bytes in the private `.env` or API environment and restart the API. Keep the key out of version control. The board and timeline work without it.

Support Agents can investigate all supported cities. An Admin needs an explicit city grant, `incidents_bengaluru` or `incidents_nyc`. The demo assigns both to ADM-01. After a grant change, sign in again. The city filter lists only assigned cities. General Support, Compliance, Audit and refund approval grants alone do not give Admins access.

1. Sign in as **OP-01** or **ADM-01**. Open **Incidents**, select **Bengaluru** and **All time**, then choose **Payments** and click **Group incidents**. Select a linked platform alert if needed. The 12 December 2026 incident window runs from 18:00 to 18:30 local time.
2. Compare 70 alerts and 1,400 tickets in A with 50 alerts and 1,000 tickets in B. Filtering by one zone retains the complete shared incident. Review the signals supporting the payment outage hypothesis.
3. Open **Platform alerts** for the timeline or **Matched tickets** for clusters by zone. Each alert row repeats the feed title because correlation groups alerts by signal type. Expand a ticket group to see Workbench IDs, titles, statuses and assignments. Select a ticket number to open the same record in Workbench. Clear the Ticket ID filter to browse the queue. Each page shows up to 20 events with the selected region’s time (Bengaluru by default) and an approved zone. The board withholds other private references and all original narratives.
4. Choose **Check affected riders**. The two zones have 1,200 distinct riders across 2,400 tickets including follow-ups. Potential impact counts riders with linked tickets plus confirmed riders without tickets. The demo has 123 riders with unresolved duplicate settlements and ₹49,426 outstanding after credits. Exposure stays separate by currency. T-301 contributes ₹380. The pending payment on T-302 and the repeated event on T-303 do not qualify. The check creates no proposal or refund.
5. Clear the zone and select **All services** to compare the map, pricing, location and fare incidents. See [how causes are ranked](#rank-incident-causes-locally).

### Ask about an incident

After selecting an incident, ask RideDesk about impact, causes, timing, news, zones or next steps. Try “How many people might be affected?” and “What should we check next?” A ticket count cannot establish a unique rider count. The chat carries the most recent recognised topic into follow-ups and resets when you switch incidents. Before selection, chat provides local page guidance.

OpenAI can suggest an answer and topic. Local Qwen can suggest a check if OpenAI is unavailable. The server appends verified evidence and provides rules-only answers when generation fails. Review the provider label and verify suggestions against the alert timeline.

### Take ownership from RideDesk

Select **Group incidents**, choose an alert and inspect **Matched tickets**. An Admin with Support and city access can ask RideDesk to **assign all these tickets to me** or **assign all these tickets to OP-01**. Substitute an active Support agent’s ID for OP-01. Check the city, service, local time window, recipient and count. **Cancel** leaves ownership unchanged. **Confirm assignment** transfers every matched Support ticket across all clusters in this incident to the indicated recipient, including tickets held by other reviewers. Tickets already assigned to that recipient stay unchanged.

The server recognises a complete named assignment command locally, without sending the agent ID to a model. The API derives the selection from Workbench records and binds the preview to the recipient. It checks Admin access and recipient eligibility again on confirmation. A changed selection or owner requires a fresh preview. A pending approval or simulation on any proposed transfer blocks the entire batch. Each transfer and its assignment audit record commit together. Reopen **Matched tickets** to verify ownership.

#### ADM-01 assigns all matched tickets to OP-01

**Preview.** In the Bengaluru pricing incident, ADM-01 asks RideDesk to “assign all matched tickets to OP-01”. The preview names OP-01 and shows that all 21 tickets would change owners. ADM-01 can still cancel.

![ADM-01 previews the transfer of 21 Bengaluru pricing tickets to OP-01 in RideDesk, with Confirm assignment and Cancel available](../images/incident-op01-preview.png)

**Confirmation.** After ADM-01 selects **Confirm assignment**, RideDesk reports that all 21 tickets were assigned to OP-01 in Workbench.

![RideDesk confirms that ADM-01 assigned all 21 matched tickets to OP-01](../images/incident-op01-confirmed.png)

Both screenshots come from a Chrome test using synthetic tickets and an isolated database.

#### Bengaluru maps example

RideDesk asks for clarification, then routes “What should I do here?” to Incident Analysis. The specialist suggests comparing alerts and tickets by zone and time. After the Admin confirms the transfer, RideDesk reports five assigned tickets.

![Dark-mode RideDesk conversation showing Support → Incident Analysis and confirmation of five matched tickets assigned in Workbench](../images/incident-chat-assignment.png)

*Transcript replay in the RideDesk UI. The OpenAI routing label and assignment result come from the example. Capturing this screenshot made no live model call and changed no ticket assignments.*

### Workbench ticket migration

Fresh incident imports create Workbench records automatically. For a demo database populated before this change, stop the API and run the [migration](../../scripts/demo/migrate_incident_tickets.py) from the capstone directory. Restart the API when it finishes.

```sh
PYTHONPATH=backend backend/.venv/bin/python -m scripts.demo.migrate_incident_tickets
```

The command uses the configured database unless given `--database PATH`. It saves a private SQLite backup alongside the database with suffix `.before-incident-workbench.sqlite3` on the first run. It migrates published incident contacts, including potential matches. It skips previously linked rows and unrelated support corpus entries. The restricted event ledger keeps routing information, the source replay key and the Workbench link. The text lives in the restricted Workbench report. Preserve the backup outside version control.

New synthetic incident reports follow ordinary intake and default to **OP-01**. Use this account to inspect the reports. Other Support users see withheld rows for tickets outside their assignment. Admins with both regional incident access and Support permission can open the Workbench overview. Reading report contents still requires assignment. Switching region clears the selected record.

### Three Bengaluru review cases

Run the [optional seed](../../scripts/demo/seed_incident_review.py) from the capstone directory to add three synthetic investigations. Running it again skips the same records. It adds no NYC data.

```sh
PYTHONPATH=backend backend/.venv/bin/python -m scripts.demo.seed_incident_review
```

Sign in as **OP-01** or **ADM-01**, select **Bengaluru** and open **Incidents**. Choose **Platform alerts** and **All time**. After setting the service and zone, click **Group incidents**. If the displayed incident differs, select an alert from 16 December 2026 in the indicated window. Times are local to Bengaluru.

| Service | Zone filter | Start (IST) | Alert title | Alerts | Tickets | News |
| --- | --- | --- | --- | ---: | ---: | ---: |
| Maps | B | 10:00 | route offset | 6 | 5 | 1 |
| Payments | Leave blank | 11:00 | timeout retry | 8 | 6 | 1 |
| Pricing | A | 12:00 | multiplier spike | 4 | 4 | 0 |

Each window lasts 30 minutes. Open **Matched tickets** and expand a cluster to inspect the linked Workbench tickets. Choose **Analyse incident** to see evidence and any accepted model interpretation. Generated wording and cluster boundaries can vary.

- **Maps** covers pickup detours, wrong streets and a frozen map.
- **Payments** combines overlapping retries in zones A and B. With payment reconciliation configured, **Check affected riders** shows six potential riders, one confirmed duplicate and ₹380 outstanding. Failed retries and a pending payment do not count as duplicate settlements.
- **Pricing** covers post-booking price changes, surge discounts and a stalled estimate. With no matching news, the grouping service has no compatible batch for this filter. The verified alert still opens the incident for analysis.

### Pull incident feeds

The incident board reads the latest published evidence from SQLite. Run the platform alert sync as a local operator or from an existing scheduler. Keep platform credentials in the private environment or `.env`. News fixtures are loaded directly from the repository.

For an offline rehearsal, start the [sample platform feed server](../../scripts/demo/incident_feed_api.py) from the capstone directory.

```sh
PYTHONPATH=backend backend/.venv/bin/python -m uvicorn scripts.demo.incident_feed_api:app --host 127.0.0.1 --port 8780 --no-access-log
```

In a second terminal, use a new database path and load the ticket, trip, payment and news fixtures. Then pull the platform alerts over HTTP.

```sh
export COPILOT_DB_PATH=.runtime/incident-feed-demo.sqlite3
PYTHONPATH=backend backend/.venv/bin/python -m app.seeds.demo
PYTHONPATH=backend backend/.venv/bin/python -m scripts.demo.seed_incidents --without-alerts
COPILOT_PLATFORM_ALERTS_URL=http://127.0.0.1:8780/platform/alerts \
COPILOT_PLATFORM_ALERTS_TOKEN= \
PYTHONPATH=backend backend/.venv/bin/python -m app.services.operations.incident_feeds
```

Start the API from this terminal with `npm run api` in `frontend/` so it uses the exported database path. Sign in as **OP-01**, open **Incidents**, and select **Bengaluru** and **All time**. Set **Source** to **News** to see each sample’s headline, city and publication time. Selecting a report opens its linked incident, if available. The payment group shows 120 alerts, 2,400 tickets and one news match. Maps shows 120 alerts, 120 tickets and one news match. A zone filter shows only platform alerts in that zone. After a subsequent sync, choose **Refresh signals** to reload the feed.

For a real platform feed, set `COPILOT_PLATFORM_ALERTS_URL` to a trusted HTTPS endpoint. It must return a JSON object with an `alerts` array of up to 1,000 records. Each record uses the v4 fields `event_id`, `city`, `zone`, `service`, `error_family` and an offset-aware `occurred_at`. Use stable IDs and an unchanged payload for retries. Use registered city and zone codes and known service and symptom pairs. Set `COPILOT_PLATFORM_ALERTS_TOKEN` if the API requires Bearer authentication. Larger feeds can publish batches through the existing ingestion endpoint.

The sync reports the platform feed status and accepted, duplicate and rejected counts. An unavailable or partial feed returns a nonzero exit status for schedulers. Previously published evidence stays available during a platform feed outage.

### Group incidents with a model

![Incident grouping example. From the same published evidence, the backend builds filtered candidate summaries for model selection and independently matches alerts, tickets and news using rules. The board looks up verified incidents for a suggestion, and the feed links directly to verified incidents.](../images/incident-grouping.svg)

[Follow the example through cause analysis](#hybrid-incident-analysis).

Choose **Group incidents** on the Incident board. The request considers both platform alerts and news, independently of the selected source and current page. It uses the selected region, service, signal time and zone. City-wide news can still support an alert when a zone is selected. The server prepares up to 12 recent batches with matching city, service, symptom and 30-minute window. The model receives service and symptom labels, relative timing, and aggregate alert, news and matched-ticket counts. It selects which compatible candidates to suggest. The board selects the first suggestion. Choose **Review group** to change the selection. The **Grouped incident** section finds verified incidents matching the alert city, service, window, signal and zone, including records beyond the current feed page. If several match, choose a **Related incident**. Select **Analyse incident** to run a separate cause assessment. Unverified suggestions cannot be analysed as confirmed incidents. After the first grouping attempt, the **Alerts and news** list on the left also opens linked incidents directly, including when model grouping is unavailable. The right pane contains grouping and analysis. At widths of 900px or less, the list stacks above the analysis.

Incident grouping allows up to 8 seconds for OpenAI within a 20-second model deadline. The local model can use the remaining time if OpenAI is unavailable. Incident analysis shares these limits. Other workflows retain their configured timeouts. **Retry AI grouping** appears in rules-only mode and submits a new request using the current filters and the same spend and safety checks. To use the [local training model](BACKEND_AND_MODELS.md#run-the-local-qwen-model), set `LOCAL_SLM_MODEL=qwen2.5:1.5b` in the private `.env` and restart the API. All assisted workflows use the same local model when the hosted provider is disabled or unavailable. When no model returns a valid suggestion, the board reports the model status and still displays the verified links.

## Rank incident causes locally

After [importing development data](../DATA_GUIDE.md#import-development-data), run this from the capstone directory with the same database setting.

```sh
PYTHONPATH=backend backend/.venv/bin/python -m app.services.operations.incidents
```

The [incident service](../../backend/app/services/operations/incidents.py) prints one JSON summary per incident, including the UTC interval, zone counts, linked windows, ranked causes and evidence. Its internal result retains alert and ticket references for each zone. The terminal summary omits those lists, ticket text and party IDs. Each refresh records changed membership in the protected SQLite revision table. Replaying unchanged inputs adds no revision.

The prototype groups published alerts by city, zone, service and error family. Tickets join a matching group in the same window. Imported tickets carry validated routing fields. Workbench payment and route reports can join on fixed outage symptoms, the linked trip’s registered city and pickup zone, and the report time. Safety, deleted and unlinked Workbench reports are excluded. A 30-minute window includes its start and excludes its end. Pass a positive whole number of minutes up to 1,440 as `window_minutes` to `correlate()` to change it. Adjacent matching groups link within five minutes and keep separate totals. Cross-zone roll-up applies to the payment error family `timeout_retry` when each zone has both alerts and tickets and the alert intervals overlap or are within five minutes. Alerts labelled `timeout` form separate local groups. These are provisional Q-08 choices.

A matching symptom gives a candidate one point. A matching service adds one, matching ticket support adds one more, and a linked payment event in the same window adds one for payments. A news signal with matching labels and publication time adds one point to the service-matched hypothesis in an existing alert-backed incident. News provides city context. Zone membership and alert totals come from platform alerts and tickets. The [local sample news](../../data/samples/incident_news.json) includes synthetic headlines for the feed. The model receives only the fixed news-match evidence label. Repeated signals do not add points. Ties and unknown symptoms remain explicit. Results are hypotheses. Payment activity alone cannot establish a double charge. See [RHC-011 evidence](../evidence/tasks/RHC-011-incident-correlation-and-cause-ranking/README.md) for the five development incidents.

## Hybrid incident analysis

![Incident cause analysis example. After an access check, backend rules rank causes and keyword and vector search retrieve related evidence. The optional model highlights a supported hypothesis or abstains. The board retains the rule ranking and shows evidence and uncertainty.](../images/incident-cause-analysis.svg)

The board calls `POST /incidents/{incident_id}/analysis` on demand. The [analysis service](../../backend/app/services/operations/incident_analysis.py) checks published, unrestricted tickets against trip provenance, city, service, affected zones and the incident interval. It excludes tickets already assigned to an incident in that window from suggestions. History covers up to 100 earlier completed windows for the same city and service.

The service projects eligible tickets into recognised symptom labels and up to 32 allowlisted operational words. Local MiniLM embeds those projections, earlier incident symptoms and cause profiles. BM25 ranks keyword matches. Reciprocal Rank Fusion combines those ranks with vector matches at or above `THRESHOLD` (default 0.7). Ticket clusters are built by frequency within each zone, separately for confirmed and suggested matches, using the same cutoff. The panel shows up to `TOP_K` prior incident matches by alert symptoms (default 3). The cutoff is provisional and the vocabulary limits recognition of new wording.

With Pinecone configured, the service can use hosted similarity scores for eligible incident-window tickets. Earlier incident symptoms and cause profiles use local scores. Cluster comparisons use local vectors, and relevance breaks ties between equally frequent ticket projections. The service uses SQLite scores if hosted results are unavailable or incomplete, and falls back to BM25 if the vector step fails. General historical support-case search remains open under [FR-07](../PRD.md#fr-07-implementation-status). [Ticket index setup and boundaries](../evidence/tasks/RHC-015-hybrid-policy-retrieval-and-citations/operational-vectors.md)

**Analyse incident** requests an interpretation and one investigation recommendation. OpenAI compares up to 12 matched clusters from the 12 busiest alert zones, selects an evidence row and proposes a supported cause or abstains. Each row pairs a cluster with the alert count for its zone. Multiple clusters can share those alerts. If no matching cluster is available, the model can cite an alert group alone. Tentative groups stay separate.

If OpenAI is disabled or unavailable, local Qwen writes the two sentences for the largest eligible cluster or the busiest alert group. It uses the rule-ranked cause when one leads. A tied or unknown cause remains uncertain. Neither provider receives raw tickets, identifiers or actual zone names. The server supplies display counts and zone labels after rechecking permissions and evidence.

Both paths use the same vocabulary, length, evidence and read-only recommendation checks. A rejected answer stops generation. The panel keeps the deterministic findings and omits the AI recommendation. Analysts should verify each suggestion against operational records. The model does not perform the suggested check. The model deadline is 20 seconds including up to 8 seconds for OpenAI. `INCIDENT_ANALYSIS_MAX_OUTPUT_TOKENS` defaults to 160 and is included in the cost reservation. See [verification results](../evidence/incident-analysis.md).

### Ticket vector freshness limitation

Ticket vectors are refreshed on demand during incident analysis or prewarmed by the indexer after a synthetic import. The prototype has no scheduled refresh or measured freshness target. When new, edited or late-arriving tickets lack current vectors, the hosted results can be incomplete. The service uses local SQLite cosine scores in that case. If the vector step also times out or fails, BM25 supplies keyword matches and clustering groups only identical ticket projections. This can change which tentative tickets are suggested, how symptom clusters are split, and which evidence supports a possible cause. Confirmed membership, alert and ticket totals, and payment reconciliation come from published SQLite records.

For live intake, 30–60 second background batches for active incidents are a starting point to test. The 30-minute correlation window determines which events can belong to an incident. Measure the lag from durable ticket publication to searchable vectors and compare suggested groups and cause rankings across refresh intervals and fallback modes. The effect on accuracy is **untested**. [Clustering evidence and limitations](../evidence/tasks/RHC-011-incident-correlation-and-cause-ranking/ticket-clustering.md#verification)

## Check affected riders

![The incident check finds distinct additional settlements within the window, applies linked credits once, flags ambiguous evidence and reports affected riders and balances.](../images/incident-payment-reconciliation.svg)

After [ranking incidents](#rank-incident-causes-locally), use the payment incident's `incident_id` with `GET /incidents/{incident_id}/payments` over HTTPS. Sign in as a Support Agent or an Admin assigned to the incident city. Configure a separate stable random secret of at least 32 bytes in `COPILOT_PAYMENT_TOKEN_KEY` in the backend environment before startup. Missing or short keys return 503. The board, timeline and payment APIs check city grants on each request. An Admin who has access to some cities sees no results when selecting an unassigned city. With a configured payment key, direct reads outside scope return 404. Accounts without incident access receive 403 and the denial is audited. Changing grants invalidates existing sessions.

The [reconciliation service](../../backend/app/services/operations/payments.py) checks published payments for all trips in the incident city and pickup zones, including riders who did not submit tickets. It groups by trip, obligation and currency. The first settlement establishes the original charge. A distinct additional settlement must fall within the incident window. Replayed transaction IDs, pending authorisations and failed attempts do not qualify. Later corrections reduce outstanding charges once. Conflicting amounts or unlinked credits on a possible duplicate raise the review count.

The response includes `affected` rows with a trip reference, rider alias, payment tokens, currency and `unresolved_cents` in hundredths of the currency unit. For INR, 38,000 paise means ₹380. `rider_count` counts each rider once across obligations. `needs_review` counts ambiguous groups. These findings do not authorise a refund. Independent approval, balance checks and overlap prevention still apply before execution.

See [RHC-012 verification](../evidence/tasks/RHC-012-duplicate-payment-detection/README.md) for the separate full-ledger and incident checks.
