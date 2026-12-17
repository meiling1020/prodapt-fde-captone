# Policy vector backend and security gate

[17 December update · Policy and incident-window retrieval](../RHC-015-hybrid-policy-retrieval-and-citations/operational-vectors.md)

## Original policy rollout

The prototype uses Pinecone for reviewed, bundled synthetic policy vectors and exact cosine search over SQLite during Pinecone failures. SQLite also supplies semantic search for other evidence. BM25 remains available when vector retrieval cannot answer. The [index setup](../../../../data/samples/policy-rag/README.md#load-the-corpus) explains publication and rebuilds.

| Check | Result |
| --- | --- |
| Live policy publication | Passed. Published 55 vectors from 13 bundled synthetic PDFs to the 384-dimension cosine index. |
| Live protected retrieval | Passed. The restarted HTTPS API returned 200 for an authenticated Bengaluru payment policy search and reported Pinecone as the backend. |
| Provider outage and recovery coverage | Passed. A live query and a replay with simulated connection failure both returned clause `RD-PAY-BLR-v1-02`. The replay reported SQLite and retained hybrid mode. Mocked checks also covered incomplete results, unexpected IDs, timeouts and HTTP errors. |
| Regression | Passed. The focused backend run passed 34 tests. Backend smoke, the frontend production build and the Chrome workbench check passed. |
| Security | Passed locally on the standalone release-gates checkout. The Python and npm audits found zero advisories after removing ChromaDB and orjson. The first replay flagged the public MiniLM digest in the secrets scan. The corrected replay passed all six checks after exact-line review of the checksum against the pinned archive. |
| Hosted promotion | Untested for this change. The security job uses offline retrieval fixtures and does not require a Pinecone key. |

```sh
backend/.venv/bin/python ci/smoke.py
(cd frontend && npm run build && npm test)
CAPSTONE_SECURITY_ONLINE_TOOLS=1 backend/.venv/bin/python ci/security.py --output .runtime/ci/pinecone-security-corrected
```
