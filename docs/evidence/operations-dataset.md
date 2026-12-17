# Ride-Hailing Operations Dataset verification

**15 December 2026.** Built from 20,940,373 January 2026 High Volume FHV source rows, the TLC zone files and Bitext v11. The first export contained 99,541 input rows and had manifest SHA-256 `961c00da3d141170f49b7d53b4a6880b25d5141d060c823bddca2cf03802d3b8`. The [data guide](../DATA_GUIDE.md#generate-the-local-dataset) records source attribution, volumes and setup.

| Scope | Status | Result |
| --- | --- | --- |
| PRD §8, FR-11 and FR-18 | Passed | A second build reproduced the manifest byte for byte. Verification compared the manifest against raw source hashes and every exported file. Development and holdout have distinct trip populations and Bitext source rows. All 20 policy PDFs extract the matching structured clauses. |
| FR-02, FR-03 and BR-07 | Passed | Checked trace schedules, links and endpoints for 2,000 trips. Independently reconstructed all 60 labelled dispute decisions and amounts. SQLite incident correlation recovered each labelled alert set under its expected highest-ranked cause. |
| FR-01 and NFR-03 | Passed | Imported 32,000 development trips, 16,000 contacts and 240 safety reports with zero rejected records across the supported sources. A second import into temporary SQLite published zero new events. The first attempt rejected 23 trace plans with sub-metre baselines and 276 linked points. The corrected generator uses an out-and-back baseline for nearly coincident zone anchors. |
| SEC-03 | Passed offline | The generated phone, saved-home coordinates and licence markers produced zero matches through the tested privacy projections. Separate fixture tests exercised model prompts and responses, embedding input and vector payloads, and logs, traces and errors through the local application. |
| Live model and OCR | Untested for this rebuild | No live OpenAI or local SLM run. The optional LiteParse OCR integration test was skipped. The generated licence images were checked as offline originals and masked previews. |
| NFR-06 through NFR-08 | Untested for this rebuild | Dataset validation and SQLite replay measure fixture behaviour. See [production sizing](../ARCHITECTURES.md#6-production-sizing-and-operations) for design assumptions and separate load targets. |

The backend run returned **309 passed, 1 skipped**.

```sh
PYTHONPATH=backend backend/.venv/bin/python -m scripts.datasets.build_operations_dataset
PYTHONPATH=backend backend/.venv/bin/python -m scripts.datasets.build_operations_dataset --output /tmp/ride-hailing-operations-repeat
cmp data/generated/ride-hailing-operations/manifest.json /tmp/ride-hailing-operations-repeat/manifest.json
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests tests/verify_operations_dataset.py -q -W error --tb=short
```

Removed 30 files belonging to the local v4 generated exports after checking their historical manifest. Preserved the original source files, taxi payment-proxy artifacts, bundled fixtures and historical evidence.

## Licence rendering refresh

**Passed.** Regenerated 200 licence originals as sample-style JPEGs and 200 protected previews as PNGs. The active export still contains 99,541 rows. A repeat build reproduced manifest SHA-256 `97cf41db6bb4af6f6e397b308a7ad41a75f61be8ff3cc6f5ff016daebcbcb70c`. The differences from the first export were limited to licence images, preview images, document references and the licence canary values in the two private probes.

Local LiteParse with OCRia-nano matched the expected identifier and expiry for the historical, valid, expired and changed-ID examples. It returned unreadable for the intentionally obscured example. The dataset verifier confirmed that all 200 previews use the same masked image.

```sh
COPILOT_VERIFY_LITEPARSE_OCR=1 backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/verify_operations_dataset.py tests/reviews/test_compliance.py tests/security/test_privacy.py -q -W error --tb=short
```

The focused run returned **36 passed**.

## Legacy ingestion command removal

**Passed.** Removed the v4 build and import entry point. The operations builder now uses its shared sampling and import helpers directly. A fresh build reproduced the active manifest byte for byte. The classifier's `inventory` subcommand generated the original-input inventory independently.

The backend and operations pipeline run returned **305 passed, 1 skipped**. The separate opt-in OCR run passed all 8 compliance checks. Both original-source classifier checks passed. The browser test passed after allowing the temporary local HTTPS server to bind its port.

## Operations dispute classifier

**Passed offline.** Fitted `operations-dispute-v1` on 10 development cases and evaluated all 50 chronological holdout cases. Repeating both commands reproduced the model and metrics byte for byte. The verification captured which files fit opened, confirmed predictions preceded holdout labels and found zero seeded sensitive markers in the exported model and report.

**Initial run at the 75% score cutoff.** The offline fare classifier returned 25 correct dispositions and abstained on 25 of 50 cases. The route classifier returned 10 correct labels and abstained on 40. Before the cutoff the highest-scoring classes matched 48 fare and 50 route answers. The fare errors were two synthetic refunds predicted as no refund.

**Failed at the requested 80% score cutoff.** The fare classifier returned 20 correct dispositions and abstained on 30 of 50 cases. The route classifier returned nine correct labels and abstained on 41. The PRD target requires 40 of 50 correct dispute dispositions, with refund amounts checked separately where applicable. The independent rule reconstruction matched all 50 synthetic dispositions and their applicable refund amounts.

**Untested.** Verified real FHV labels, refund amount accuracy, OpenAI and local SLM runs are outside this offline fitted-model check. The dataset generator supplied scenarios for both development and holdout. Application decisions continue through the existing policy and scoped evidence paths.

```sh
PYTHONPATH=backend backend/.venv/bin/python -W error -m scripts.fit_operations_classifier fit
PYTHONPATH=backend backend/.venv/bin/python -W error -m scripts.fit_operations_classifier evaluate
backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/verify_operations_classifier.py tests/verify_operations_dataset.py tests/evidence/test_fraud.py tests/evidence/test_tools.py tests/operations/test_data.py tests/security/test_sinks.py -q -W error --tb=short
```

The initial focused suite returned **48 passed**. After raising the cutoff, the classifier and dataset verification suites returned **11 passed**. The model SHA-256 for the 80% run is `d3a2e1a085e91d97941d32f7f75412c9697e9f49d75c0e62f7993054926de9ff`. The holdout report SHA-256 is `4549af6fdf9e1acdfd5c1b89a272321969afb966400918d19e03f7d974f99c1f`.

### Evidence-gated tree comparison

**Passed on synthetic dispositions.** A depth-three tree alone scored 9/50 fare dispositions on the original sample and 8/50 on the fresh sample at the 80% cutoff. Screening unreliable GPS, delays and unreconciled payments first raised fare agreement to 50/50 in both samples. The evidence checks resolved 20 fare reviews per sample and the tree classified the other 30 at its cutoff. Route agreement was also 50/50 in both samples. The independent rules-only verification matched all 50 fresh dispute dispositions and amounts where applicable.

The fresh export used seed `20261215` and manifest SHA-256 `b5ebba3d5a8e6aeae80af10bf271f45713efe1fdc339aae392e44b17d1bbcd17`. None of its 50 evaluation cases repeated a labelled case from the original export.

The focused classifier, dataset, Fraud and privacy suite returned **32 passed**. It checked that all three approaches fit only on development records, evaluated the original holdout before reading its answers, and rejected a repeated holdout supplied as an independent export.

**Untested.** The two exports share a scenario generator. Agreement with independently verified real disputes and calibration of model scores remain untested. The evidence-gated model stays offline and produces no refund amount or action. Its model SHA-256 is `ae30bffd9f5506740db495c2365fcc0a6380b154d09c2456d0a346395fedeb87`. The fresh evaluation report SHA-256 is `8437290e0750151d07c7f82cb3f53362c972dc681645b869b64e03d41f746453`.

## Deterministic fare-dispute workflow

**15 December 2026.** Retired the runtime fare and route classification tool, both offline training commands and their generated model artifacts. Historical experiment results above are retained for comparison. The active operations dataset still has 99,541 input rows and matches its existing manifest.

| Requirement | Status | Verification |
| --- | --- | --- |
| FR-03, FR-04, BR-02, BR-04, BR-06, BR-07 | Passed on synthetic cases | The application route reconstruction, tariff validation and fare rules matched all 50 holdout dispositions and every applicable refund amount. The INR workbench shows the ₹640 settlement, ₹500 verified fare, ₹40 prior correction, balance, cited policy and ₹100 recommendation. |
| BR-03, SEC-03 | Passed locally | A second distinct settlement entered payment review with no recommendation amount and no approval draft. Tests also verified pending, conflicting and missing settlement data, scoped reads, and omission of raw payment identifiers. |
| FR-08, NFR-03 | Passed locally | The refund action requires a separate authorised approval. Concurrent retries of the same action ID and version returned the same verified simulated refund and created one effect. |
| Verified real-world disputes | Untested | The holdout uses synthetic decisions and approved exercise tariffs. |

The backend, dataset and pipeline suite passed **304 checks**, including local OCR. The frontend build and browser test passed. The lockfile check passed offline. The first test run exposed stale expected MCP payment payloads. After updating the assertions for the explicit review reasons, the suite passed.

```sh
COPILOT_VERIFY_LITEPARSE_OCR=1 backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests tests/verify_operations_dataset.py tests/verify_pipeline.py -q -W error --tb=short -rs
(cd frontend && npm run build && npm test)
(cd backend && uv lock --check --offline)
```

## Combined regional demo · 16 December 2026

FR-01, FR-02, FR-03, FR-09 and FR-19 regional checks cover ingestion, grouping, dispute evidence, UI selection and dashboard counts. This is a local fixture run.

- **Passed** development import and replay on a private copy, then on the backed-up demo database. Preserved 36 tickets, four accounts and two existing proposals. Replay accepted zero new events. SQLite integrity check passed. The holdout stayed offline. Advisory checks ran locally without paid model calls.
- **Passed** [combined API test](../../tests/verify_operations_dataset.py) and [scope checks](../../tests/operations/test_regions.py). The two sets of five incidents were disjoint. An NYC dispute returned USD and NYC policy evidence. Selecting Bengaluru blocked that analysis. The first regression run exposed a local trip incorrectly labelled as Bengaluru in a trace fixture and outdated route chat expectations. The fixture now registers its city. The chat test checks clarification without evidence and denial of a private address request.
- **Passed** frontend `npm run build` and `npm test` in Chrome. The sandbox blocked the temporary HTTPS server on one run. The rerun with local server access passed. The browser fixture checks that switching clears previous details. The combined import was exercised through the API.
- **Passed** six regional dashboard expressions per selection against local Prometheus, all time. NYC had 16,228 contacts (16,000 ordinary and 228 linked safety reports), Bengaluru had 2,880 and Unknown had 48 (36 local and 12 unlinked). Each city had five published incidents. **Untested** visual rendering of the Grafana selector and live model quality in this run.
- **Passed** 506 tests with `LANGSMITH_MONITORING=false COPILOT_VERIFY_LITEPARSE_OCR=1 backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests tests/verify_operations_dataset.py -q -W error --tb=short`.
