# RHC-011A · What the shared pipeline tests establish

This task consolidated verification around shared fixtures. The runtime grouping and ranking logic lives in [RHC-011](../RHC-011-incident-correlation-and-cause-ranking/EXPLANATION.md).

| Question | Where to check |
| --- | --- |
| Can the export be imported twice safely? | The [pipeline suite](../../../../tests/verify_pipeline.py) loads development records into a temporary SQLite database, disposes the connection pool and imports again. It checks that replay publishes zero new events and counts prior records as duplicates. |
| Can ordinary support see restricted safety data? | The pipeline checks queue membership and access labels. The [incident tests](../../../../tests/operations/test_incidents.py) exercise visibility and city assignments. |
| Does incident membership survive retries and late arrivals? | The incident tests check boundary events, repeated correlation, changed membership and revision records. |
| Can a model change a group or invent references? | The [analysis tests](../../../../tests/operations/test_incident_analysis.py) check suggested groups, invalid references and snapshot changes. |
| Does a payment signal prove a duplicate? | The [payment tests](../../../../tests/operations/test_payments.py) exercise the separate [settlement rules](../RHC-012-duplicate-payment-detection/EXPLANATION.md). |

The original task notes describe a v4 dataset run. The current [development importer](../RHC-010-development-data-ingestion/EXPLANATION.md) uses the January operations export. A successful replay demonstrates repeatable ingestion. It cannot establish cause-ranking accuracy on unseen incidents or validate a live model provider.

[Task evidence](README.md)
