# RHC-010 · From incoming records to published incident evidence

The [development importer](../../../../scripts/datasets/import_operations_dataset.py) reads an explicit list of shared and development files from the [RHC-008 export](../RHC-008-public-and-synthetic-data-generation/EXPLANATION.md). It verifies the manifest version, consumed file hashes and geography. Evaluation answers and holdout tickets stay outside SQLite.

The [platform feed client](../../../../backend/app/services/operations/incident_feeds.py) provides another entry point for alerts. The [ingestion service](../../../../backend/app/services/operations/ingest.py) validates source records and records their identities in the event ledger. Replaying an identical record counts as a duplicate. A conflicting payload for an existing identity requires rejection. This distinction prevents a retry from inflating the incident board.

## Why a stored alert may be absent from the board

An ordinary event can be durable while still pending publication. The worker drains pending events in batches. [Incident correlation](../RHC-011-incident-correlation-and-cause-ranking/EXPLANATION.md) reads published evidence and places it in the window of the original event. For example, an alert from 10:29 published at 10:31 can revise the 10:00–10:30 group.

Safety reports follow a separate path. The importer resolves available trip links first and submits safety forms before ordinary batches. Immediate routing does not wait for an incident group or a model.

[Ingestion tests](../../../../tests/operations/test_ingest.py) and [feed tests](../../../../tests/operations/test_incident_feeds.py) cover the input paths. The [replay walkthrough](../RHC-011A-intake-and-pipeline-test-consolidation/EXPLANATION.md) explains how to check restart behaviour.

[Task evidence](README.md)
