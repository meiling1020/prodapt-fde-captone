"""Policy PDF import, scoped lookup and failure checks using temporary stores."""

import json
from math import hypot
import shutil

import pytest
from sqlalchemy.orm import Session

from app.models import Account
from app.services import generation
from app.services.evidence import policy_pdfs, search
from app.services.tickets.reply_drafts import REVIEWED_POLICY_HASHES, RIDER_GUIDANCE

PAYMENT = {
    "city": "Bengaluru",
    "category": "payment",
    "event_at": "2026-07-01T00:00:00Z",
    "query": "UPI duplicate capture evidence private-marker d-301 13.25 hidden@example.com",
}


def test_import_and_replay_keep_only_opaque_vectors(tmp_path, monkeypatch):
    embedded = []

    def encode(passages):
        embedded.extend(passages)
        return [[1.0, float(len(passage))] for passage in passages]

    monkeypatch.setattr(search, "model", lambda: encode)
    monkeypatch.setattr(search, "model_ready", lambda: True)
    database = tmp_path / "test.sqlite3"
    path = policy_pdfs.index_path(database)
    assert path == search.index_path(database) == tmp_path / "test.vectors"
    legacy = policy_pdfs.load_catalogue(policy_pdfs.CORPUS)[0]
    passages = policy_pdfs.texts(policy_pdfs.extract_clauses(policy_pdfs.CORPUS, legacy))
    # Overlapping vector IDs and partitions must still be isolated by collection.
    evidence_id = next(iter(passages))
    evidence_store = search.sync_vectors(path, policy_pdfs.partition(legacy), {evidence_id: "fare case evidence"})
    search.sync_vectors(path, policy_pdfs.partition(legacy), passages, collection_name=search.POLICY_PDF_COLLECTION)
    pdf_store = search.collection(path, search.POLICY_PDF_COLLECTION)
    pdf_store.upsert(ids=["retired-pdf"], embeddings=[[1.0, 0.0]], metadatas=[{"partition": "retired"}])
    assert policy_pdfs.index_catalogue(path, policy_pdfs.CORPUS) == (13, 55)
    # Existing vectors gain citation metadata without being re-embedded.
    assert len(embedded) == 56
    assert evidence_store.get(include=[])["ids"] == [evidence_id]
    store = search.collection(path, search.POLICY_PDF_COLLECTION)
    records = store.get()
    assert records["documents"] == [None] * 55
    assert all(len(key) == 64 for key in records["ids"])
    metadata = {row["clause_id"]: row for row in records["metadatas"]}
    assert len(metadata) == 55
    assert metadata["RD-FAR-BLR-v1-01"]["file"] == "pdfs/RD-FAR-BLR-v1.pdf"
    payment = metadata["RD-PAY-BLR-v1-02"]
    assert payment["page"] == 1 and payment["city"] == "Bengaluru" and payment["version"] == 1
    assert payment["overrides_global"] is True and payment["source_type"] == "policy_pdf"
    assert payment["effective_from_epoch"] < payment["effective_to_epoch"]
    assert len(store.get(where={"access_label": "safety"}, include=[])["ids"]) == 8
    assert all("passage" not in row and "query" not in row for row in metadata.values())

    search.collection.cache_clear()
    assert policy_pdfs.index_catalogue(path, policy_pdfs.CORPUS) == (13, 55)
    assert len(embedded) == 56
    assert search.collection(path).get(include=[])["ids"] == [evidence_id]


def test_hash_mismatch_leaves_index_unwritten(tmp_path):
    root = tmp_path / "corpus"
    shutil.copytree(policy_pdfs.CORPUS, root)
    manifest = json.loads((root / "manifest.json").read_text())
    (root / manifest["documents"][-1]["file"]).write_bytes(b"changed PDF")
    with pytest.raises(policy_pdfs.CatalogueError, match="Policy PDF unavailable"):
        policy_pdfs.index_catalogue(tmp_path / "index", root)
    assert not (tmp_path / "index").exists()


@pytest.mark.anyio
async def test_search_does_not_embed_raw_query_or_rank_wrong_scope(
    access, sign_in, request_headers, monkeypatch, caplog,
):
    client, engine, _ = access
    await sign_in()
    seen = []

    def encode(passages):
        seen.extend(passages)
        return [[1.0, float(len(passage))] for passage in passages]

    monkeypatch.setattr(search, "model", lambda: encode)
    monkeypatch.setattr(search, "model_ready", lambda: True)
    path = policy_pdfs.index_path(engine.url.database)
    policy_pdfs.index_catalogue(path, policy_pdfs.CORPUS)
    seen.clear()
    endpoint = "/policies/search"
    result = await client.post(endpoint, headers=request_headers, json=PAYMENT)
    assert result.status_code == 200 and result.json()["mode"] == "hybrid"
    citations = result.json()["citations"]
    assert [citation["rank"] for citation in citations] == list(range(1, len(citations) + 1))
    ids = [citation["clause_id"] for citation in citations]
    assert "RD-PAY-BLR-v1-02" in ids[:2]
    assert all(ref.startswith("RD-PAY-BLR-v1-") for ref in ids)
    assert seen == ["upi duplicate capture evidence"]
    length = len(seen[0])
    for citation in citations:
        passage_length = len(citation["passage"])
        expected = (1 + length * passage_length) / (hypot(1, length) * hypot(1, passage_length))
        assert 0 <= citation["retrieval_score"] <= 1
        assert citation["retrieval_score"] == pytest.approx(expected)
    for marker in ("private-marker", "d-301", "13.25", "hidden@example.com"):
        assert marker not in result.text and marker not in caplog.text

    denied = await client.post(endpoint, headers=request_headers, json={**PAYMENT, "category": "safety"})
    assert denied.status_code == 403
    assert seen == ["upi duplicate capture evidence"]
    await sign_in("ADM-01")
    safety = await client.post(endpoint, headers=request_headers, json={
        **PAYMENT, "category": "safety", "query": "immediate danger restricted human queue",
    })
    assert safety.status_code == 200 and safety.json()["mode"] == "hybrid"
    assert all(citation["policy_id"] == "RD-SAF-GLB-v1" for citation in safety.json()["citations"])
    assert safety.json()["citations"]


@pytest.mark.anyio
async def test_keyword_fallback_event_time_and_grant_revocation(access, sign_in, request_headers, monkeypatch):
    client, engine, _ = access
    await sign_in()
    endpoint = "/policies/search"
    result = await client.post(endpoint, headers=request_headers, json={
        **PAYMENT, "category": "fare", "event_at": "2025-12-31T23:59:59Z",
        "query": "archived fare worksheet",
    })
    assert result.status_code == 200 and result.json()["mode"] == "bm25_only"
    assert result.json()["citations"][0]["clause_id"] == "RD-FAR-BLR-v1-04"
    assert 0 < result.json()["citations"][0]["retrieval_score"] <= 1
    assert not policy_pdfs.index_path(engine.url.database).exists()
    expired = await client.post(endpoint, headers=request_headers, json={
        **PAYMENT, "event_at": "2027-01-01T00:00:00Z",
    })
    assert expired.json()["reason"] == "no_applicable_policy"

    await sign_in("ADM-01")
    original = policy_pdfs.lookup

    def revoke(*args):
        with Session(engine) as session, session.begin():
            session.get(Account, "ADM-01").grants = []
        return original(*args)

    monkeypatch.setattr(policy_pdfs, "lookup", revoke)
    denied = await client.post(endpoint, headers=request_headers, json={
        **PAYMENT, "category": "safety", "query": "immediate danger",
    })
    assert denied.status_code == 401 and "citations" not in denied.json()


@pytest.mark.anyio
async def test_ticket_policy_shows_only_top_authorized_clause(access, sign_in, request_headers, monkeypatch):
    client, engine, _ = access
    monkeypatch.setattr(search, "model_ready", lambda: False)
    fare_path = "/tickets/TKT-101/policy"
    safety_path = "/tickets/TKT-202/policy"

    await sign_in()
    response = await client.post("/reports", headers=request_headers, json={"fixture": "TKT-202"})
    assert response.status_code == 200
    fare = (await client.get(fare_path)).json()
    assert fare["mode"] == "bm25_only"
    assert [citation["clause_id"] for citation in fare["citations"]] == ["RD-FAR-DEM-v1-01"]
    assert fare["citations"][0]["rank"] == 1
    assert 0 < fare["citations"][0]["retrieval_score"] <= 1
    assert (await client.get(safety_path)).status_code == 404

    await sign_in("OP-02")
    assert (await client.get(fare_path)).status_code == 404

    await sign_in("ADM-01")
    safety = (await client.get(safety_path)).json()
    assert [citation["clause_id"] for citation in safety["citations"]] == ["RD-SAF-GLB-v1-01"]

    original = policy_pdfs.lookup

    def revoke(*args):
        with Session(engine) as session, session.begin():
            session.get(Account, "ADM-01").grants = []
        return original(*args)

    monkeypatch.setattr(policy_pdfs, "lookup", revoke)
    denied = await client.get(safety_path)
    assert denied.status_code == 401 and "citations" not in denied.json()


def test_reviewed_rider_guidance_matches_the_catalogue():
    documents = [doc for doc in policy_pdfs.load_catalogue(policy_pdfs.CORPUS)
                 if doc.category in {"fare", "payment", "lost_item", "safety"}]
    assert REVIEWED_POLICY_HASHES == {doc.policy_id: doc.sha256 for doc in documents}
    assert RIDER_GUIDANCE.keys() == {section.clause_id for doc in documents for section in doc.sections}


@pytest.mark.anyio
async def test_generated_reply_uses_the_ticket_policy_and_rechecks_access(access, sign_in, request_headers, monkeypatch):
    client, engine, _ = access
    monkeypatch.setattr(search, "model_ready", lambda: False)
    calls = []
    revoke = False

    async def reply(self, facts, deadline):
        calls.append(facts.policy_clause_id)
        if revoke:
            with Session(engine) as db, db.begin():
                db.get(Account, "ADM-01").grants = []
        return generation.Guidance("local_slm", generation.validate_reply(facts, {"opening": 1, "step": 1}))

    monkeypatch.setattr(generation.Generator, "reply", reply)
    await sign_in()
    fare = (await client.get("/tickets/TKT-101/policy")).json()["citations"][0]
    draft = await client.post("/tickets/TKT-101/reply/draft", headers=request_headers)
    assert draft.status_code == 200
    for key in ("clause_id", "file", "page"):
        assert draft.json()["policy_citation"][key] == fare[key]
    assert RIDER_GUIDANCE[fare["clause_id"]] in draft.json()["message"]
    assert fare["clause_id"] not in draft.json()["message"]
    assert (await client.get("/tickets/TKT-101/reply")).json()["reply"] is None

    await sign_in("R-101")
    report = await client.post("/reports", headers=request_headers, json={
        "type": "route", "description": "The trip took a different route.", "reported_at": "2026-12-12T10:05:00Z",
    })
    assert report.status_code == 200
    unlinked = report.json()["ticket_id"]
    await sign_in()
    missing = await client.post(f"/tickets/{unlinked}/reply/draft", headers=request_headers)
    assert missing.status_code == 409 and "No verified policy guidance" in missing.json()["detail"]
    assert calls == [fare["clause_id"]]

    assert (await client.post("/reports", headers=request_headers, json={"fixture": "TKT-202"})).status_code == 200
    await sign_in("ADM-01")
    revoke = True
    denied = await client.post("/tickets/TKT-202/reply/draft", headers=request_headers)
    assert denied.status_code == 401 and "policy_citation" not in denied.json()
    assert calls == [fare["clause_id"], "RD-SAF-GLB-v1-01"]


def test_overviews_are_scoped_and_specific_questions_need_evidence(tmp_path, monkeypatch):
    monkeypatch.setattr(search, "model_ready", lambda: False)
    doc = next(d for d in policy_pdfs.load_catalogue(policy_pdfs.CORPUS) if d.policy_id == "RD-FAR-NYC-v1")
    for query in ("What is the pet surcharge?", "Which rule applies for parking?",
                  "What is the policy?", "Can I get a hotel discount?"):
        result = policy_pdfs.lookup(tmp_path, policy_pdfs.CORPUS, doc, query)
        assert result["status"] == "needs_review" and result["citations"] == []
    overview = policy_pdfs.lookup(tmp_path, policy_pdfs.CORPUS, doc, "Explain the policy for fare")
    assert overview["mode"] == "scoped_overview"
    assert all(c["retrieval_score"] is None for c in overview["citations"])
    assert [c["clause_id"] for c in overview["citations"]] == [s.clause_id for s in doc.sections]
    monkeypatch.setattr(search, "rank", lambda *a, **kw: {"ids": ["stale"]})
    assert not policy_pdfs.lookup(tmp_path, policy_pdfs.CORPUS, doc, "tolls")["citations"]


def test_scoped_paraphrases_in_keyword_fallback(tmp_path, monkeypatch):
    from scripts.evaluation.evaluate_retrieval import measure
    from app.settings import CAPSTONE_DIR

    monkeypatch.setattr(search, "model_ready", lambda: False)
    path = CAPSTONE_DIR / "tests/fixtures/quality/policy-paraphrases.jsonl"
    docs = {d.policy_id: d for d in policy_pdfs.load_catalogue(policy_pdfs.CORPUS)}
    score = measure(tmp_path, docs, [json.loads(line) for line in path.read_text().splitlines()])
    assert score["top1"] >= 14 and score["top3"] == 16
    assert score["refused"] == score["unsupported"] == 4


@pytest.mark.parametrize("remote_result", ["valid", "timeout", "unknown_clause", "incomplete", "unavailable"])
def test_bundled_policy_prefers_pinecone_then_uses_sqlite(tmp_path, monkeypatch, remote_result):
    import httpx
    from app.services.evidence import pinecone

    monkeypatch.setattr(search, "model_ready", lambda: True)
    encoded = []

    def embed(texts):
        encoded.extend(texts)
        return [[1.0, float(len(text))] for text in texts]

    monkeypatch.setattr(search, "model", lambda: embed)
    monkeypatch.setattr(pinecone, "configured", lambda: True)
    document = next(doc for doc in policy_pdfs.load_catalogue(policy_pdfs.CORPUS)
                    if doc.policy_id == "RD-PAY-BLR-v1")
    chunks = policy_pdfs.extract_clauses(policy_pdfs.CORPUS, document)
    policy_pdfs.index_catalogue(tmp_path, policy_pdfs.CORPUS)
    expected_namespace = pinecone.namespace(policy_pdfs.partition(document), chunks)
    encoded.clear()

    def request(method, url, **kwargs):
        origin = httpx.Request(method, url)
        if method == "GET":
            return httpx.Response(200, request=origin, json={
                "host": "test.svc.us-east-1.pinecone.io", "dimension": 384, "metric": "cosine",
                "status": {"ready": True},
            })
        body = kwargs["json"]
        assert url == "https://test.svc.us-east-1.pinecone.io/query"
        assert body["namespace"] == expected_namespace
        assert body["filter"] == {"chunk_id": {"$in": sorted(chunks)}}
        assert set(body) == {"namespace", "vector", "topK", "includeValues", "includeMetadata", "filter"}
        if remote_result == "timeout":
            raise httpx.ReadTimeout("provider timeout", request=origin)
        if remote_result == "unavailable":
            return httpx.Response(503, request=origin)
        matches = [{"id": key, "score": 0.75} for key in chunks]
        if remote_result == "unknown_clause":
            matches[0]["id"] = "other-policy"
        elif remote_result == "incomplete":
            matches.pop()
        return httpx.Response(200, request=origin, json={"matches": matches})

    pinecone.index_host.cache_clear()
    monkeypatch.setattr(pinecone, "request", request)
    try:
        result = policy_pdfs.lookup(tmp_path, policy_pdfs.CORPUS, document,
                                   "duplicate capture evidence RIDE-PRIVATE-123")
    finally:
        pinecone.index_host.cache_clear()
    assert result["mode"] == "hybrid"
    assert result["vector_backend"] == ("pinecone" if remote_result == "valid" else "sqlite")
    assert encoded and all("PRIVATE" not in text for text in encoded)
    assert result["citations"] and all(row["policy_id"] == document.policy_id for row in result["citations"])
    if remote_result == "valid":
        assert all(row["retrieval_score"] == 0.75 for row in result["citations"])
