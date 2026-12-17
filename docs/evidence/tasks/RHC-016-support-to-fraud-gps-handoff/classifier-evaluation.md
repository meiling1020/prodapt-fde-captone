# RHC-016 · Classifier evaluations and Fraud replay

This record preserves historical classifier evaluations and Fraud integration checks. See the [current deterministic fare workflow](../../operations-dataset.md#deterministic-fare-dispute-workflow) for the active application path.

## TLC disputed-payment proxy evaluation

15 December 2026 · `tlc-payment-dispute-proxy-v1` · Historical evaluation

### Why the earlier result was retired

The earlier `nyc-development-knn-v5` used synthetic route, payment and fare scenarios derived from FHV trips. The fixed 50-case and 10,000-trip evaluations reused that generator, producing perfect agreement and a 96% neighbour-vote score. Those were generator checks, **not measured performance on real disputes**. The synthetic classifier artifact and the synthetic classifier-specific export have been removed. The v4 scenario data used for the separate application workflows remains unchanged.

### Real-data method

- **Target:** TLC `payment_type = 4` in Yellow/Green Taxi records; this means a disputed payment code, not a confirmed overcharge or refund entitlement.
- **Sources:** official TLC Yellow/Green Parquet files from October 2025 and January, April, July and October 2026. The model artifact stores each file hash and row count.
- **Features:** fleet, pickup hour/weekday, pickup/dropoff zone, distance, trip duration and metered fare. Payment code appears only in the answer column. No generated labels or GPS traces are used.
- **Split:** train on October 2025, January and April 2026; calibrate on July 2026; evaluate once on October 2026. All eligible rows are processed. The month split avoids testing on duplicate rows from training.
- **Algorithm:** streamed logistic-loss SGD followed by logistic calibration. A score is the estimated probability of the proxy payment code in this taxi data. Positive predictions require at least 75%.

| Stage | Eligible trips | Disputed-payment codes | Excluded rows |
| --- | ---: | ---: | ---: |
| Training, combined fleets | 11,168,904 | 83,869 | 949,850 |
| July calibration, combined fleets | 3,353,041 | 10,622 | 218,320 |
| October evaluation, Yellow | 4,117,446 | 11,804 | 248,648 |
| October evaluation, Green | 36,156 | 53 | 13,388 |

Exclusions enforce the source month, finite positive distance/fare, plausible positive duration and valid taxi zone/payment codes. The script records counts for repeatability; excluded rows receive no prediction.

### October evaluation

| Fleet | Base dispute rate | Mean predicted rate | Average precision | ROC AUC | Brier score | 75% true positives | 75% false positives | 75% false negatives |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Yellow | 0.287% | 0.302% | 0.00550 | 0.57372 | 0.002858 | 0 | 0 | 11,804 |
| Green | 0.147% | 0.371% | 0.00607 | 0.56901 | 0.001468 | 0 | 0 | 53 |

At 75%, the model flagged **zero** trips. Precision is undefined because it made no positive predictions; recall is 0%. Average precision exceeds the prevalence baseline but is low in absolute terms. The proxy label rate also shifts by month, especially for Yellow, so the aggregate calibration should not be treated as reliable for individual cases. The model is **not deployed for FHV case decisions**. The scoped MCP tool reports `out_of_domain` and 0% for FHV route/fare review; GPS and rule-based fare analysis remain separate.

### Replay status

- **Passed:** `PYTHONPATH=backend backend/.venv/bin/python -m scripts.ingest_data --classifier-only` inventoried 10 original Yellow/Green Taxi Parquet files and 20,105,753 source rows with zero synthetic classifier rows. It did not invoke the v4 scenario builder.
- **Passed:** `PYTHONPATH=backend backend/.venv/bin/python -m scripts.fit_dispute_classifier fit` processed the real Yellow/Green training and calibration rows listed above.
- **Passed:** `PYTHONPATH=backend backend/.venv/bin/python -m scripts.fit_dispute_classifier evaluate` measured the October files held out from fitting and produced the metrics above.
- **Passed:** `PYTHONPATH=backend backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q --tb=short` returned 309 passed and one optional OCR skip. `tests/verify_dataset.py` returned 11 passed. `UV_CACHE_DIR=.uv-cache uv lock --check --offline` and `git diff --check` passed.
- **Untested:** Frontend build and browser replay were not rerun for this backend, data and documentation change. The existing UI is designed to omit out-of-domain Fraud advice; no frontend files were changed for this increment.
- **Limit:** The 10,000 FHV October trips have no real dispute outcomes. Their old synthetic labels are not used to score this model. Verified ride-hailing outcomes and GPS evidence are still needed for a fare/route classifier.

[TLC Yellow dictionary](https://www.nyc.gov/assets/tlc/downloads/pdf/data_dictionary_trip_records_yellow.pdf) · [TLC Green dictionary](https://www.nyc.gov/assets/tlc/downloads/pdf/data_dictionary_trip_records_green.pdf) · [TLC Trip Record Data](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page)

## Rider evidence links, route analysis and Fraud shadow replay

> Historical record: the synthetic route/fare classifier and its scores below were retired on 15 December 2026. They are preserved only as development evidence. The [TLC proxy evaluation](#tlc-disputed-payment-proxy-evaluation) records the later real-data results and the observed runtime abstention.

15 December 2026 · FR-03, FR-04, FR-07, FR-15, FR-16, SEC-04

- **Passed** · Backend regression suite via `backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error`. 304 passed. The opt-in LiteParse OCR model check was skipped.
- **Passed** · A new Fare dispute for an owned trip publishes a single scoped association on retry and receives the same ₹100 rules-based recommendation as the seeded control. An owned Route complaint returns 10 km expected and 13 km measured. The refund draft denies that Route ticket. Foreign or unknown trip references publish no association. An S1 report still reaches the restricted queue.
- **Passed** · The Fraud tool denies the Support specialist, a mismatched trip and a stale evidence version. A deliberately different shadow label and a failed tool call both leave the original refund response intact. Shadow outcomes appear in the protected audit.
- **Passed** · `npm run build` and `npm test` from `frontend/`. Chrome submitted and retried a linked Rider fare report, submitted a Route complaint, and analysed both as Support. The test checked the published links in SQLite, the ₹100 fare recommendation and the route-only result.
- **Passed** · `PYTHONPATH=backend backend/.venv/bin/python -m scripts.fit_dispute_classifier fit` reproduced the centroid artifact from development inputs. The frozen holdout file inventory matches its pre-change SHA-256 checksums. The dataset manifest checksum remains `6f25ad8891f43936565edcaf4408028d4c77e26956fff3edcb23d082480ca9f5`.

### NYC development replay

Imported three selected development tickets and their related inputs into an isolated SQLite database, then signed in as Support, posted the analysis requests and inspected the shadow audit rows.

| Development scenario | Rules-based result | Shadow route label | Shadow fare label |
| --- | --- | --- | --- |
| Detour | Refund recommendation of USD 2.20 | Possible detour | Possible overcharge |
| Clean route | No refund | Consistent | Consistent |
| GPS jump | Manual review | Insufficient GPS | Insufficient fare evidence |

The development replay uses cases from the fitting dataset and checks MCP integration. The artifact uses seven route examples and six fare examples from TLC-backed trips with synthetic evidence. Shadow observations are best-effort work after the response.

### Held-out classifier evaluation

`PYTHONPATH=backend backend/.venv/bin/python -m scripts.fit_dispute_classifier evaluate` scored 50 labelled disputes from the frozen October 2026 inputs after fixing the predictions with the development-fitted artifact. The scorer only reads the held-out inputs and labels.

| Axis | Agreement with expected labels | Abstentions | Errors |
| --- | --- | --- | --- |
| Route | 50/50 (100%) | 15/50, including 10 GPS quality cases and 5 delay reviews | 0 |
| Fare | 47/50 (94%) | 20/50, all expected | 3 possible overcharges were classified as consistent |

The fare classifier flagged 12 of 15 expected possible overcharges. Agreement includes expected abstentions. These scenarios use synthetic GPS and payments, and the figures measure classifier label agreement only. OpenAI, the local SLM and the broader RHC-029 copilot evaluation were **untested** in this increment.

### Expanded development model · 15 December 2026

The later classifier increment kept the frozen v4 inputs and generated a separate, checksummed `classifier/development.jsonl` from 1,000 distinct development trips. Each of the ten synthetic scenario types has 100 examples. The fitted neighbour model uses 700 route feature vectors and 600 fare feature vectors. The protected audit shows each predicted label with its 0–100% neighbour-vote confidence. Evidence gaps receive 0% because the numeric classifier did not run.

- **Passed** · `PYTHONPATH=backend backend/.venv/bin/python -m scripts.ingest_data --classifier-only` produced 1,000 examples. `--build-only` reproduced the same counts and verified the export checksum.
- **Passed** · `PYTHONPATH=backend backend/.venv/bin/python -m scripts.fit_dispute_classifier fit` fitted `nyc-development-knn-v2`. The 50-ticket October holdout evaluation produced 50/50 route label agreement and 50/50 fare label agreement. Mean reported class confidence was 96% for 35 classified routes and 30 classified fares. Fifteen route and 20 fare cases had expected review or missing-evidence labels.
- **Limit** · The validation cases use the same synthetic scenario generator as the training cases. The confidence score measures local vote strength and has not been calibrated against real complaints. The result is an advisory signal only. [Historical classifier results](../../operations-dataset.md#operations-dispute-classifier)
- **Passed** · A clean rebuild of the classifier export in a temporary copy matched the current export byte for byte. The backend suite passed with 304 tests and one opt-in OCR skip. The dataset verifier passed 11 checks. The frontend build and Chrome integration check passed. The browser check includes the protected Audit confidence display.
- **Passed** · SHA-256 checksums for the frozen October holdout files matched the pre-change inventory. The pinned v4 manifest remains `6f25ad8891f43936565edcaf4408028d4c77e26956fff3edcb23d082480ca9f5`.
- **Passed** · A development NYC detour imported into isolated SQLite through the normal pipeline returned a rules-based refund recommendation and a protected Fraud audit result of `route=possible_detour:96 fare=possible_overcharge:96`.

### Expanded training count · 15 December 2026

The requested 5,000-example classifier export replaces the earlier 1,000-example export. The generator uses 500 distinct development trips per scenario, yielding 3,500 usable route vectors and 3,000 usable fare vectors. The refitted artifact is `nyc-development-knn-v3`. On the same frozen 50-ticket October holdout, route and fare label agreement remained 50/50 each. Mean class confidence remained 96% for the 35 numeric route and 30 numeric fare predictions. The confidence remains an uncalibrated neighbour-vote score on synthetic scenarios.

The later overlap check found 1,997 identical values at the most common route feature in training. Twenty-seven of 35 classified holdout routes exactly match a route feature value seen in training. Three of 30 classified holdout fares match both feature values. The same scenario generator supplies both splits, so the perfect label agreement has limited value for assessing new incident patterns.

- **Passed** · `--classifier-only` and `--build-only` reported 5,000 examples. A clean rebuild in a temporary copy produced the same SHA-256 hash, `a5f92b5150a7dae803404c543955154faf73591f9ff215b75bc30be600caba44`.
- **Passed** · The dataset verifier passed 11 checks. The Fraud and Rider intake regression tests passed 35 checks. The frozen holdout file checksums and v4 manifest checksum stayed unchanged.

### All eligible development trips · 15 December 2026

The classifier generator processed all 40,000 NYC USD development trips. It produced 39,052 distinct labelled examples and recorded 948 validation exclusions in its separate checksum manifest: 298 `DatasetError`, 280 `ValueError` and 370 `ZeroDivisionError`. The three Bengaluru INR development records remain outside the model's NYC USD scope. The fitted `nyc-development-knn-v4` artifact has 27,536 usable route vectors and 23,610 usable fare vectors.

- **Passed** · `PYTHONPATH=backend backend/.venv/bin/python -m scripts.ingest_data --classifier-only` reported 39,052 examples. The classifier export checksum is `bd84e2ea291e2d6e1197aa4dd045bfa9f87803214e262bc8ac8a923d227a8e5f`.
- **Passed** · `PYTHONPATH=backend backend/.venv/bin/python -m scripts.fit_dispute_classifier fit` produced the v4 artifact. `evaluate` reported 50/50 route and 50/50 fare label agreement on the unchanged October holdout, with 96% mean neighbour-vote confidence among the 35 and 30 numerically classified cases respectively.
- **Passed** · `backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/verify_dataset.py tests/evidence/test_fraud.py -q -W error` passed 24 checks, including split isolation, artifact reproducibility and Fraud MCP permissions.
- **Limit** · All 35 classified holdout route signals now exactly match a route signal in training; 5 of 30 fare feature pairs match exactly. The shared synthetic scenario generator makes this holdout result optimistic for novel real complaints. The confidence is uncalibrated and remains advisory. Refunds remain rules-based.

### Combined Fraud review handoff · 15 December 2026

Support's `fare_dispute` task keeps its trip, fare, payment and policy tools. Fraud's former GPS and classifier tasks now share one `fraud_review` scope with only route summary, GPS consistency and advisory classification. When Support has enough evidence for a fare or route analysis, it receives a typed Fraud finding before responding. The protected audit records the same finding. A GPS jump still uses the separate Support-to-Fraud investigation path and remains manual review. The classifier does not calculate, authorise or issue a refund.

- **Passed** · The focused backend run passed 117 checks covering Fraud tool permissions, cross-ticket and stale-version denials, GPS handoff, unchanged refund amounts, failed classifier calls and Rider intake.
- **Passed** · The final full backend suite passed 306 checks with one opt-in OCR check skipped. Two new checks revoke the Support account or change the trip evidence during Fraud review and verify the completed analysis is withheld.
- **Passed** · The React typecheck and build passed. The browser integration run passed after the Audit test was updated for the `fraud_review` event, and passed again after the final permission recheck.
- **Corrected** · The first focused backend run found that the INR sample's out-of-domain advisory field differed from the existing chat response. The API now omits that non-actionable finding while preserving its Audit record. The first browser run also found the old `fraud_shadow` event expectation; the updated check passed.
- **Limit** · The advisory classifier remains trained and evaluated on synthetic scenarios. A model failure leaves the deterministic Support result available. Refund proposals still require separate authorised human approval.
