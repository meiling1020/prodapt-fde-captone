# RideDesk policy corpus for hybrid search

This corpus contains 13 searchable PDFs with 55 numbered clauses for the capstone's policy ingestion and retrieval work (PRD FR-01 and FR-07). The rules are original, synthetic RideDesk examples. The PDFs link to public references, and the manifest records which sources informed each document. The thresholds, dates, approval rules and policy precedence belong to the exercise.

| Topic | Sample PDFs | Access label |
| --- | --- | --- |
| Fare disputes, route changes and overcharges | [Bengaluru v1](pdfs/RD-FAR-BLR-v1.pdf), [Bengaluru v2](pdfs/RD-FAR-BLR-v2.pdf), [NYC](pdfs/RD-FAR-NYC-v1.pdf), [Demo](pdfs/RD-FAR-DEM-v1.pdf) | support |
| Authorisation holds, duplicate captures and UPI | [Global](pdfs/RD-PAY-GLB-v1.pdf), [Bengaluru](pdfs/RD-PAY-BLR-v1.pdf) | support |
| Cancellation fees and no-shows | [Global](pdfs/RD-CAN-GLB-v1.pdf) | support |
| Lost property and masked contact | [Global](pdfs/RD-LOST-GLB-v1.pdf) | support |
| Safety triage and queue delivery | [Global](pdfs/RD-SAF-GLB-v1.pdf) | safety |
| Temporary suspension and human approval | [Global](pdfs/RD-SUS-GLB-v1.pdf) | safety |
| Driver licence and document review | [Bengaluru](pdfs/RD-LIC-BLR-v1.pdf) | compliance |
| GPS inconsistencies and fare investigation | [Global](pdfs/RD-GPS-GLB-v1.pdf) | support |
| Privacy and protected retrieval | [Global](pdfs/RD-PRI-GLB-v1.pdf) | support |

Public references cover fare variation and bank holds, in-app support, masked lost-item contact, driver documentation and for-hire services. [Uber upfront fares](https://help.uber.com/riders/article/my-fare-doesnt-match-the-upfront-fare-i-was-shown?nodeId=8e7a91c7-f4c5-40d5-a4e3-6a8f483340d0), [Uber authorisation holds](https://help.uber.com/en/riders/article/authorization-holds---faq?nodeId=76f2f840-9780-4f14-96bd-6551c96c8bee), [Uber India support](https://help.uber.com/riders/article/india-customer-support?nodeId=9de54d31-c25e-4020-8873-62a3165b2bfd), [Lyft lost and found](https://help.lyft.com/hc/en-us/all/articles/115012922987-Lost-), [India MoRTH guidelines, section 11](https://morth.nic.in/sites/default/files/circulars_document/MV-Aggregators-Guidelines-2025%20-%20English%20and%20Hindi.pdf#page=12), [NYC311 Car Services](https://portal.311.nyc.gov/article/?kanumber=KA-03372).

## Load the corpus

From `frontend/`, run the policy seed after installing the backend with the locked dependencies. It downloads the checksum-verified MiniLM model if the local files are missing, then indexes the bundled PDFs. Reruns reuse the model and unchanged embeddings.

```sh
npm run seed:policies
```

With the default database setting, SQLite stores policy vectors in `.runtime/copilot.vectors/vectors.sqlite3`. Fare evidence and incident analysis use their own collections in the same cache. The indexer follows `COPILOT_DB_PATH` or accepts `--database` to match a custom API database. It verifies the manifest, PDF hashes, clause boundaries and page numbers before updating the index. To upgrade from a Chroma index, run the indexer against the existing application database to rebuild its vector cache from the PDFs.

For hosted search, set `PINECONE_API_KEY` privately and `PINECONE_INDEX` if the index name differs from `ridedesk-policy`. The index must accept 384-dimensional cosine vectors. Publish the bundled synthetic policy vectors explicitly:

```sh
PYTHONPATH=backend backend/.venv/bin/python -m app.services.evidence.policy_pdfs --publish-pinecone
```

Hosted policy search sends protected query embeddings, synthetic clause IDs and embeddings. PDF text and original tickets stay local. If Pinecone is unavailable or returns incomplete or unexpected IDs, the app computes exact cosine similarity against SQLite. BM25 remains available if vector retrieval is unavailable. The response identifies the vector backend used. The same key can enable [incident-window ticket scoring](../../../docs/evidence/tasks/RHC-015-hybrid-policy-retrieval-and-citations/operational-vectors.md) through the separate `PINECONE_TICKETS_INDEX`.

Each vector has source and citation metadata (`source_type`, `doc_id`, `policy_id`, `version`, `clause_id`, `file`, `page`, `sha256`) and scope metadata (`city`, `category`, `access_label`, `event_basis`, `overrides_global`). It includes ISO UTC timestamps and numeric epoch seconds for the inclusive start and exclusive end. The API resolves eligibility from the verified catalogue before ranking. PDF passages and questions stay outside the vector store.

### Query from a signed-in session

Send JSON to `POST /policies/search` on the HTTPS backend with `X-Copilot-Request: 1`. If using the Vite proxy, the URL is `/api/policies/search`.

```json
{
  "city": "Bengaluru",
  "category": "payment",
  "event_at": "2026-07-01T00:00:00Z",
  "query": "UPI duplicate capture evidence"
}
```

Use a policy reference question and supply the event time applicable to the chosen topic. The endpoint checks the current account grant before ranking, then resolves the policy as of the event time. Bengaluru payment explicitly overrides the global version. The response includes `mode` plus `citations` containing the PDF filename, policy version, clause ID, page and passage. When neither vector path can answer, `mode` is `bm25_only`. A missing or ambiguous policy returns `needs_review`.

Search results provide policy excerpts for review. Ticket analysis and refunds continue to use the [reviewed fare rules](../../../docs/ADR.md#adr-07--synthetic-fare-policy-and-deterministic-refunds).

Select **Search policy** in the Workbench to fetch the top citation from `GET /tickets/{ticket_id}/policy`. Each citation includes a relevance score from 0 to 1. Hybrid search orders results using reciprocal rank fusion (RRF) and displays cosine similarity, with negative similarities shown as zero. Keyword-only search orders results using BM25 and displays the fraction of distinct, protected query terms the clause contains. Compare scores within the same search mode and query. The API uses verified pickup time for fare and route cases, the latest published charge or payment attempt for payment cases, report time for lost items, and validated intake time and recorded severity for Safety. A missing verified trip or payment event can leave the panel without a match. The assigned Safety view retains the local rules as a fallback when lookup is unavailable.

## Retrieval smoke cases

Use a permitted role and a timestamp in 2026 unless the query supplies one. The expected references identify relevant clauses for these smoke cases. Keep this table outside the indexes.

| Query or filter | Expected result |
| --- | --- |
| Bengaluru payment, “UPI duplicate capture evidence” | RD-PAY-BLR-v1-02 |
| NYC payment, “The bank shows an extra line that hasn’t posted. Is that money taken twice?” | RD-PAY-GLB-v1-01 |
| Bengaluru fare at `2025-12-31T23:59:59Z`, “Which archived fare worksheet applies?” | RD-FAR-BLR-v1-04 |
| Bengaluru fare at `2026-01-01T00:00:00Z`, “Where do I record the quote, settlement and route-change references?” | RD-FAR-BLR-v2-04 |
| NYC fare, “The same toll appears twice on my statement.” | RD-FAR-NYC-v1-04 |
| Global lost property, “I left my bag in the car. How can we speak without exchanging personal numbers?” | RD-LOST-GLB-v1-02 |
| Safety-authorised request, “The passenger can’t get out and doesn’t have a trip ID.” | RD-SAF-GLB-v1-01 |
| Same safety query with Support access alone | Zero eligible safety clauses |
| Bengaluru Compliance, “The licence number differs from the last submission.” | RD-LIC-BLR-v1-03 |
| Bengaluru fare, “What is the fixed pet surcharge?” | Refer for review. The corpus contains no supporting clause even if retrieval returns nearby passages. |

## Verification

- **Passed.** Ran `npm run seed:policies` twice in an isolated setup with a custom `COPILOT_DB_PATH` and no initial MiniLM files. The first run downloaded MiniLM and indexed 55 clauses from 13 PDFs. The second reused the model and index. A hybrid query returned `RD-PAY-BLR-v1-02` as the top SQLite citation. The policy and search test suite passed all 28 checks.

- **Passed.** Rendered and inspected the policy PDFs, including the new Demo fare policy, with `pdftoppm`. The indexer verified the PDF hashes, text extraction and clause boundaries.
- **Passed.** Ran `PYTHONPATH=backend backend/.venv/bin/python -m app.services.evidence.policy_pdfs`. The local ChromaDB index reconciled 55 vectors across 13 PDFs. Local MiniLM and hybrid ranking returned the expected top citation for fare, route, payment, lost item and S1 Safety lookup.
- **Passed.** Ran `npm run build` and `npm test` from `frontend/`. The Workbench browser test verified the displayed citation on all five ticket types and the empty state for a payment issue without a verified trip.
- **Passed.** Ran `backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests/evidence/test_policy_pdfs.py tests/evidence/test_search.py -q -W error --tb=short`. All 18 checks passed, covering digest failure, replay, scoped retrieval, grant revocation, private query marker removal and BM25 fallback.
- **Passed.** Ran `backend/.venv/bin/python -m pytest -c backend/pyproject.toml tests -q -W error -rs`. The backend suite passed 310 checks. One licence OCR check was skipped because it requires LiteParse and the local OCRia-nano model.
- **Untested.** Generated answers. The lookup returns policy citations and makes no OpenAI or local SLM calls.
