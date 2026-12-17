"""Incident ticket privacy, clustering, Pinecone scope and graceful degradation."""

import json
from unittest.mock import patch

import httpx
import pytest
from sqlalchemy.orm import Session

from app.models import SourceEvent
from app.services.evidence import pinecone, search
from app.services.operations import incident_analysis as analysis, ticket_clusters as tc
from scripts.demo.seed_incidents import seed_incidents


@pytest.mark.anyio
async def test_restricted_ticket_excluded(access, sign_in, request_headers, monkeypatch):
    client, engine, _ = access
    seed_incidents(engine)
    await sign_in()
    items = (await client.get("/incidents?service=payments")).json()["items"]
    item, = items
    with Session(engine) as db, db.begin():
        row = db.get(SourceEvent, ("tickets", "demo-payments-A-ticket-0"))
        row.payload = {**row.payload, "access_label": "safety", "text": "restricted-marker"}
    monkeypatch.setattr(search, "model_ready", lambda: False)
    response = await client.post("/incidents/" + item["incident_id"] + "/analysis", headers=request_headers)
    assert response.status_code == 200 and "restricted-marker" not in response.text
    result = response.json()
    assert sum(g["alerts"] for g in result["alert_groups"]) == 120
    assert sum(g["tickets"] for g in result["ticket_groups"] if g["matched"]) == 2399
    assert {g["zone"] for g in result["ticket_groups"]} == {"A", "B"}
    with Session(engine) as db:
        data = analysis.snapshot(db, {"Bengaluru"}, item["incident_id"])
        assert len(data.tickets) == 2399
        assert analysis.snapshot(db, {"NYC"}, item["incident_id"]) is None
    facts = analysis.model_facts(data, result)
    assert sum(facts.zone_alert_counts) == 120 and facts.clusters
    assert "Bengaluru" not in facts.model_dump_json() and "demo-" not in facts.model_dump_json()


def test_clustering_keeps_zones_and_suggestions_separate():
    tickets = [
        tc.project(str(i), zone, text, (), exact)
        for i, (zone, text, exact) in enumerate([
            ("A", "payment declined", True), ("A", "payment failed", True),
            ("A", "duplicate charge", True), ("B", "payment failed", True),
            ("A", "payment failed", False),
        ])
    ]
    vectors = {"payment declined": [1, 0], "payment failed": [.99, .01], "duplicate charge": [0, 1]}
    groups = tc.cluster(tickets, vectors)
    assert groups == tc.cluster(reversed(tickets), vectors)
    assert [g["tickets"] for g in groups] == [2, 1, 1, 1]
    assert len(tc.cluster(tickets, {})) == 5


@pytest.mark.parametrize("outcome", ["warm", "cold", "timeout", "incomplete", "foreign", "duplicate", "invalid"])
def test_ticket_index_scoped_scores(tmp_path, monkeypatch, outcome, caplog):
    from types import SimpleNamespace
    from scripts.datasets.operations_data import START

    rows = [tc.project(f"TKT-private-{n}", "A", "Alice payment failed abc@site.org 123456",
                       ("payment failed",), True) for n in range(2)]
    assert rows[0].key != rows[1].key and rows[0].text == rows[1].text
    assert all(marker not in rows[0].text for marker in ("alice", "abc", "123456"))
    item = SimpleNamespace(service="payments", city="Bengaluru", start=START, incident_id="local")
    data = SimpleNamespace(item=item, tickets=rows)
    calls = []
    monkeypatch.setattr(pinecone, "configured", lambda: True)
    monkeypatch.setattr(pinecone, "index_host", lambda name: f"https://{name}.invalid")
    monkeypatch.setattr(search, "model", lambda: lambda texts: [[1., 0.] for _ in texts])

    def request(method, url, **kwargs):
        body = kwargs["json"]
        calls.append((url, body))
        origin = httpx.Request(method, url)
        if outcome == "timeout":
            raise httpx.ReadTimeout("private-error", request=origin)
        if url.endswith("/upsert"):
            return httpx.Response(200, request=origin, json={"upsertedCount": len(body["vectors"])})
        matches = [{"id": row.key, "score": .75} for row in rows]
        if (outcome == "cold" and len(calls) == 1) or outcome == "incomplete":
            matches = []
        elif outcome == "foreign":
            matches[0]["id"] = "unknown"
        elif outcome == "duplicate":
            matches.append(matches[0])
        elif outcome == "invalid":
            matches[0]["score"] = 3
        return httpx.Response(200, request=origin, json={"matches": matches})

    monkeypatch.setattr(pinecone, "request", request)
    scores, _, backend = tc.vectors(tmp_path, data, {rows[0].text}, "payment")
    hosted = outcome in ("warm", "cold")
    assert backend == ("pinecone" if hosted else "sqlite")
    assert scores[rows[0].text] == (.75 if hosted else 1)
    assert all(url.startswith("https://ridedesk-tickets.invalid/") for url, _ in calls)
    assert all(body["namespace"] == "tickets-v1-bengaluru" for _, body in calls)
    assert calls[0][1]["filter"]["zone"] == {"$in": ["A"]}
    assert set(calls[0][1]["filter"]["chunk_id"]["$in"]) == {t.key for t in rows}
    if outcome == "cold":
        assert len(calls[1][1]["vectors"]) == 2
        for record in calls[1][1]["vectors"]:
            assert record["metadata"] == dict(chunk_id=record["id"], service="payments",
                                               zone="A", window=int(START.timestamp()))
    for marker in ["Alice", "abc@site", "payment failed", "TKT-private", "private-error"]:
        assert marker not in json.dumps(calls) + caplog.text


def test_invalid_scope_makes_no_request():
    with patch.object(pinecone, "request") as send, pytest.raises(ValueError):
        pinecone.rank_tickets("NYC", "payments", 0, {"raw": "A"}, {"raw": [1.]}, [1.])
    send.assert_not_called()


def test_jump_context_distinguishes_pricing_from_location():
    assert analysis.symptoms("The price jumped after booking") == ("surge multiplier spike",)
    assert analysis.symptoms("The car marker jumped across the map") == ("location jump",)


def test_cluster_uses_shared_threshold(monkeypatch):
    tickets = [tc.project(str(i), "A", text, (), True)
               for i, text in enumerate(("payment declined", "payment failed"))]
    vectors = {"payment declined": [1, 0], "payment failed": [3, 4]}
    monkeypatch.setattr(search.settings, "threshold", 0.7)
    assert len(tc.cluster(tickets, vectors)) == 2
    monkeypatch.setattr(search.settings, "threshold", 0.6)
    assert len(tc.cluster(tickets, vectors)) == 1
