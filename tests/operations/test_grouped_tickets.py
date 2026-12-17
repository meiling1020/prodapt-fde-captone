"""Cluster drill-down returns only the protected timeline of exact members."""

from unittest.mock import AsyncMock

import pytest

from app.services import generation
from app.services.evidence import search
from scripts.demo.seed_alert_tickets import seed_alert_tickets
from scripts.demo.seed_incidents import seed_incidents


@pytest.mark.anyio
async def test_matched_cluster_members(access, sign_in, request_headers, monkeypatch):
    client, engine, _ = access
    seed_incidents(engine)
    seed_alert_tickets(engine)
    monkeypatch.setattr(search, "model_ready", lambda: False)
    generate = AsyncMock()
    monkeypatch.setattr(generation.generator, "incident", generate)
    await sign_in()
    item, = (await client.get("/incidents?service=maps")).json()["items"]
    path = f"/incidents/{item['incident_id']}"
    url = path + "/ticket-groups"
    assert (await client.post(url)).status_code == 403
    assert (await client.post(url, headers=request_headers | {"X-RideDesk-Region": "NYC"})).status_code == 404
    response = await client.post(url, headers=request_headers)
    assert response.status_code == 200
    groups = response.json()["groups"]
    assert len(groups) > 1
    assert all(g["matched"] and g["tickets"] == len(g["members"]) for g in groups)
    assert "pickup street" not in response.text and "demo-" not in response.text
    members = sorted((row for g in groups for row in g["members"]), key=lambda row: row["sequence"])
    assert [row["sequence"] for row in members] == list(range(1, 127))
    queue = {t["ticket_id"]: t for t in (await client.get("/tickets")).json()["items"]}
    assert len({row["ticket_id"] for row in members}) == len(members)
    for row in members:
        ticket = queue[row["ticket_id"]]
        assert row["name"] == ticket["title"] == "Route complaint"
        assert row["status"] == ticket["status"]
        assert row["assigned_to"] == "OP-01"
    timeline = (await client.get(path + "/members?source=tickets")).json()
    assert [row["at"] for row in members[:20]] == [row["at"] for row in timeline["items"]]
    generate.assert_not_awaited()
