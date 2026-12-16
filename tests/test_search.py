"""Offline retrieval checks. Use an isolated persistent SQLite vector storage store for every run."""

from datetime import datetime, timezone

import pytest
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.models import Account, Ticket, SourceEvent
from app.security.access import COOKIE
from app.security.privacy import FARE_SUMMARY
from app.services.evidence import search


def test_cosine_relevance_stays_between_zero_and_one():
    assert search.cosine_relevance([2, 0], [8, 0]) == 1.0
    assert search.cosine_relevance([1, 0], [1, 1]) == pytest.approx(2 ** -0.5)
    assert search.cosine_relevance([1, 0], [-1, 0]) == 0.0
    assert search.cosine_relevance([0, 0], [1, 0]) == 0.0
from app.settings import Settings
from app.tools.mcp_server import connect

START = datetime(2025, 1, 1, tzinfo=timezone.utc)
END = datetime(2026, 1, 1, tzinfo=timezone.utc)


def test_dotenv_controls_search_and_model_names(tmp_path, monkeypatch):
    config = tmp_path / ".env"
    config.write_text("RHC_SEARCH_TOP_K=3\nRHC_POLICY_TOP_K=1\n"
                      "RHC_OPENAI_MODEL=test-primary\nRHC_LOCAL_SLM_MODEL=test-backup\n")
    # Process settings win over the file. No network or model download is needed.
    monkeypatch.setenv("RHC_SEARCH_TOP_K", "2")
    monkeypatch.delenv("RHC_OPENAI_MODEL", raising=False)
    monkeypatch.delenv("RHC_LOCAL_SLM_MODEL", raising=False)
    options = Settings(_env_file=config)
    assert (options.openai_model, options.local_slm_model) == ("test-primary", "test-backup")
    monkeypatch.setattr(search, "settings", options)
    monkeypatch.setattr(search, "MODEL", tmp_path / "offline")
    chunks = {key: "fare" for key in "abcdefghij"}
    assert len(search.keywords(chunks, "fare")) == 8
    assert len(search.fuse(list(chunks))) == 2
    assert len(search.rank(tmp_path, "test", chunks, "fare")["ids"]) == 2
    assert options.policy_top_k == 1


@pytest.mark.parametrize("name", ["SEARCH_TOP_K", "POLICY_TOP_K",
                                  "RRF_K", "VECTOR_TIMEOUT_SECONDS"])
def test_invalid_tuning_fails_at_startup(monkeypatch, name):
    monkeypatch.setenv("RHC_" + name, "0")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_branch_limits_follow_top_k(tmp_path, monkeypatch):
    assert search.settings.search_candidates == 20
    monkeypatch.setattr(search, "settings", Settings(_env_file=None, search_top_k=1))
    monkeypatch.setattr(search, "model", lambda: lambda texts: [[1., float(len(t))] for t in texts])
    chunks = {key: "fare " + key for key in "abcdef"}
    assert len(search.keywords(chunks, "fare")) == 4
    assert len(search.vectors(tmp_path / "index", "test", chunks, "fare")) == 4


def test_fusion_is_stable_and_counts_each_branch_once():
    assert search.fuse(["b", "a", "b"], ["c", "a"]) == ["a", "b", "c"]
    assert search.fuse(["b", "a"], ["a", "b"]) == ["a", "b"]
    assert len(search.fuse(list("abcdef"))) == 5


def test_event_time_category_city_and_policy_conflicts():
    local = dict(city="NYC", category="fare", effective_from=START.isoformat(), effective_to=END.isoformat())
    other = dict(local, city="Bengaluru")
    fallback = dict(local, city="global")
    def resolve(rows, at=START):
        return search.resolve(rows, "NYC", "fare", at)

    assert resolve([other, dict(local, category="safety"), local]) == local
    assert resolve([local], END) is None
    assert resolve([fallback]) == fallback
    assert resolve([local, fallback]) is None
    assert resolve([local, local]) is None
    override = dict(local, overrides_global=True)
    assert resolve([override, fallback]) == override
    assert resolve([override, local, fallback]) is None


def test_sqlite_vector_update_and_recovery(tmp_path, monkeypatch):
    # This tiny stand-in lets CI exercise actual SQLite vector storage without downloading MiniLM.
    monkeypatch.setattr(search, "model", lambda: lambda texts: [[1., float(len(t))] for t in texts])
    path = tmp_path / "index"
    old = {"a": "fare corrections", "b": "refundable fare"}
    assert set(search.vectors(path, "test", old, "fare")) == set(old)
    search.collection.cache_clear()
    assert search.vectors(path, "test", {"c": "fare"}, "fare") == ["c"]
    stored = search.collection(path).get()
    assert stored["ids"] == ["c"] and stored["documents"] == [None]
    assert stored["metadatas"] == [{"partition": "test"}]


def test_keyword_only_restart_and_timeout(tmp_path, monkeypatch, caplog):
    monkeypatch.setattr(search, "MODEL", tmp_path)
    chunks = {"a": "fare corrections", "b": "refund"}
    result = search.rank(tmp_path, "test", chunks, "refund")
    assert result["mode"] == "bm25_only" and result["ids"] == ["b"]

    def outage(*args):
        raise TimeoutError("private-marker")

    monkeypatch.setattr(search, "vectors", outage)
    folder = tmp_path / "onnx"
    folder.mkdir()
    for filename in search.MODEL_FILES:
        (folder / filename).touch()
    assert search.rank(tmp_path, "test", chunks, "refund") == result
    assert "private-marker" not in caplog.text


@pytest.mark.anyio
async def test_revocation_during_ranking_blocks_citations(access, sign_in, monkeypatch):
    client, engine, _ = access
    await sign_in()
    original = search.rank

    def revoke(*args):
        with Session(engine) as db, db.begin():
            db.get(Ticket, "TKT-101").access_label = "safety"
        return original(*args)

    monkeypatch.setattr(search, "rank", revoke)
    async with connect(engine, client.cookies[COOKIE], agent="support", task="fare_dispute",
                       ticket_id="TKT-101") as (mcp, args):
        args.pop("trip_id")
        result = await mcp.call_tool("policy_search", args)
        assert result.isError and not result.structuredContent


@pytest.mark.anyio
async def test_safety_admin_cannot_retrieve_restricted_similar_cases(access, monkeypatch):
    _, engine, _ = access
    with Session(engine) as db, db.begin():
        admin = db.get(Account, "ADM-01")
        admin.grants = ["safety_team", "support"]
        # Exercise both a restricted source and a later restriction on the live case.
        for n, (label, original) in enumerate([("support", "support"), ("safety", "support"),
                                               ("support", "safety")]):
            ref = f"TKT-{n}"
            db.add(Ticket(id=ref, assigned_to=admin.id, access_label=label, category="fare_dispute"))
            for source, key in (("disputes", ref), ("fares", f"T-{n}")):
                db.add(SourceEvent(source=source, reference=key, trip_id=f"T-{n}",
                                   event_time=START.isoformat(), received_at=START.isoformat(),
                                   processed_at=START.isoformat(), fingerprint=str(n),
                                   payload=dict(city="NYC", access_label=original, description="private-marker")))

    def check_inputs(path, partition, chunks, query):
        assert list(chunks.values()) == ["fare dispute trip route review"]
        return {"ids": list(chunks)}

    monkeypatch.setattr(search, "rank", check_inputs)
    assert search.similar(engine, "ADM-01", "NYC", "fare", START, END) == ["TKT-0"]
    assert search.similar(engine, "ADM-01", "NYC", "safety", START, END) == []

    def restrict_during_search(*args):
        with Session(engine) as db, db.begin():
            db.get(Ticket, "TKT-0").access_label = "safety"
        return check_inputs(*args)

    monkeypatch.setattr(search, "rank", restrict_during_search)
    assert search.similar(engine, "ADM-01", "NYC", "fare", START, END) == []


@pytest.mark.anyio
async def test_missing_model_still_returns_verified_citation(access, sign_in, tmp_path, monkeypatch, request_headers):
    client, _, _ = access
    monkeypatch.setattr(search, "MODEL", tmp_path / "offline")
    await sign_in()
    result = (await client.post("/tickets/TKT-101/analysis", headers=request_headers)).json()
    assert result["retrieval_mode"] == "bm25_only"
    assert result["policy_clauses"] == [FARE_SUMMARY]
    assert result["amount"] == "100.00"
