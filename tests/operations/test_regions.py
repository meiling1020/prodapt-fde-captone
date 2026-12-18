"""Region filters narrow authorised queries, including direct ID operations."""

import secrets
import pytest
from sqlalchemy.orm import Session
from app.models import Account, StoredTrip
from app.services.operations.ingest import Importer, drain
from app.services.tickets.intake import SAMPLES, record_report
from scripts.datasets.operations_data import START

pytestmark = pytest.mark.anyio
NY = {"X-RideDesk-Region": "NYC"}
BLR = {"X-RideDesk-Region": "Bengaluru"}
LOCAL = {"X-RideDesk-Region": "Unknown"}


async def test_scoped_incidents_and_detail_endpoints(access, sign_in, monkeypatch):
    client, engine, _ = access
    monkeypatch.setenv("COPILOT_PAYMENT_TOKEN_KEY", secrets.token_hex(32))
    Importer(engine).ingest("alerts", [
        dict(city=city, zone=zone, service="payments", error_family="timeout_retry",
             event_id=city, occurred_at=START.isoformat())
        for city, zone in (("NYC", "1"), ("Bengaluru", "A"))])
    drain(engine)
    await sign_in()
    assert (await client.get("/incidents", headers={"X-RideDesk-Region": "bad"})).status_code == 422
    for region, other in ((NY, BLR), (BLR, NY)):
        response = (await client.get("/incidents", headers=region)).json()
        incident, = response["items"]
        assert incident["city"] == region["X-RideDesk-Region"] and response["total"] == 1
        assert (await client.get("/incidents?city=" + incident["city"], headers=other)).json()["total"] == 0
        for suffix in ("/members?source=alerts", "/payments"):
            path = "/incidents/" + incident["incident_id"] + suffix
            assert (await client.get(path, headers=region)).status_code == 200
            assert (await client.get(path, headers=other)).status_code == 404


async def test_ticket_chat_approval_audit_and_policy_scope(access, sign_in, request_headers):
    client, engine, _ = access
    await sign_in()
    with Session(engine) as db, db.begin():
        # Use registered trip provenance, independent of user-entered text and IDs.
        db.get(StoredTrip, "T-101").provenance = "fhvhv_tripdata_synthetic"
        db.get(Account, "ADM-01").grants = ["audit", "support", "safety_team"]
        record_report(db, SAMPLES["TKT-202"])
    for path in ("/tickets/TKT-101", "/tickets/TKT-101/report", "/tickets/TKT-101/chat-tools"):
        assert (await client.get(path, headers=BLR)).status_code == 404
    assert (await client.get("/tickets/TKT-101", headers=NY)).status_code == 200
    assert "TKT-101" in (await client.get("/tickets", headers=NY)).text
    assert "TKT-101" not in (await client.get("/tickets", headers=BLR)).text
    response = await client.post("/chat", headers=request_headers | BLR,
                                 json={"ticket_id": "TKT-101", "question": "What is the status?"})
    assert response.status_code == 404
    response = await client.post("/policies/search", headers=request_headers | NY,
                                 json={"city": "Bengaluru", "category": "payment",
                                       "query": "charge", "event_at": START.isoformat()})
    assert response.status_code == 404
    with Session(engine) as db, db.begin():
        db.get(StoredTrip, "T-101").provenance = "fixture:local"
    draft = (await client.get("/actions/draft/TKT-101?action_type=refund", headers=LOCAL)).json()
    assert (await client.post("/actions", json=draft, headers=request_headers | NY)).status_code == 404
    proposal = (await client.post("/actions", json=draft, headers=request_headers | LOCAL)).json()
    path = "/actions/" + proposal["action_id"]
    assert (await client.get("/actions", headers=NY)).json()["items"] == []
    assert (await client.get(path + "/details", headers=NY)).status_code == 404
    assert (await client.post(path + "/withdraw", json={"version": proposal["version"]},
                              headers=request_headers | NY)).status_code == 404
    assert (await client.get(path + "/details", headers=LOCAL)).json()["status"] == "proposed"
    await sign_in("ADM-01")
    for path in ("/tickets/admin-workbench", "/safety", "/audit?include_metrics=false"):
        assert (await client.get(path, headers=NY)).json()["items"] == []
        assert (await client.get(path, headers=LOCAL)).json()["items"]
    assert (await client.get("/audit", headers=NY)).json()["metrics"] == {"cities": []}
    assert (await client.get("/safety/TKT-202/report", headers=NY)).status_code == 404


async def test_routing_label_cannot_move_a_contact_to_another_city(access, sign_in):
    from scripts.demo.seed_incidents import seed_incidents

    client, engine, _ = access
    seed_incidents(engine)
    loader = Importer(engine)
    loader.load_links({"T-301"})
    signal = dict(city="NYC", zone="1", service="payments", error_family="timeout_retry",
                  occurred_at=START.isoformat())
    loader.ingest("alerts", [dict(signal, event_id="nyc")])
    loader.ingest("tickets", [dict(signal, ticket_id="mislabelled", trip_id="T-301",
                                   text="Payment pending", bitext_row=1, channel="ticket")])
    drain(engine)
    await sign_in()
    event, = (await client.get("/incidents", headers=NY)).json()["items"]
    assert event["alert_count"] == 1 and event["ticket_count"] == 0
    assert event["payment_events"] == 0


async def test_bengaluru_workbench_examples(access, sign_in, monkeypatch):
    from scripts.demo.seed_bengaluru_tickets import seed_bengaluru_tickets
    from scripts.demo.seed_incidents import seed_incidents

    client, engine, _ = access
    monkeypatch.setenv("COPILOT_PAYMENT_TOKEN_KEY", secrets.token_hex(32))
    with Session(engine) as db, db.begin():
        db.get(Account, "ADM-01").grants = ["support", "safety_team"]
    seed_incidents(engine)
    assert seed_bengaluru_tickets(engine) == 7
    assert seed_bengaluru_tickets(engine) == 0
    await sign_in("OP-01")
    rows = (await client.get("/tickets", headers=BLR)).json()["items"]
    assert len(rows) == 2882
    assert {"TKT-602", "TKT-603"} <= {row["ticket_id"] for row in rows}
    assert (await client.get("/tickets/TKT-602/report", headers=BLR)).status_code == 200
    assert (await client.get("/tickets/TKT-602/report", headers=NY)).status_code == 404
    await sign_in("ADM-01")
    path = "/tickets/admin-workbench"
    items = (await client.get(path, headers=BLR)).json()["items"]
    assert len(items) == 2887
    assert {f"TKT-{n}" for n in range(601, 608)} <= {row["ticket_id"] for row in items}
    assert sum(row["kind"] == "safety" for row in items) == 3
    for headers in (LOCAL, NY):
        assert not any(row["ticket_id"].startswith("TKT-60")
                       for row in (await client.get(path, headers=headers)).json()["items"])


async def test_presentation_database_preserves_logins_and_loads_distinct_examples(tmp_path, seed_database):
    from collections import Counter

    import httpx
    from sqlalchemy import select

    from app.database import open_database
    from app.main import create_app
    from app.models import ActionProposal, Ticket
    from scripts.demo.seed_ticket_demo import build_demo

    source = tmp_path / "source.sqlite3"
    presentation = tmp_path / "presentation.sqlite3"
    engine = open_database(source)
    try:
        passwords = seed_database(engine)
        build_demo(source, presentation, with_incidents=True)
        with Session(engine) as db:
            assert db.scalars(select(Ticket.id)).all() == ["TKT-101"]
    finally:
        engine.dispose()

    app = create_app(presentation)
    async with app.router.lifespan_context(app), httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="https://test",
    ) as client:
        with Session(app.state.engine) as db:
            assert len(db.scalars(select(Ticket.id)).all()) == 32 + 2880
            assert db.scalars(select(ActionProposal.id)).first() is None
        response = await client.post("/auth/login", headers={"X-Copilot-Request": "1"},
                                     json={"account_id": "OP-01", "password": passwords["OP-01"]})
        assert response.status_code == 200
        for ref, statuses in (("TKT-124", {"failed": 1}), ("TKT-125", {"settled": 2})):
            payment = (await client.get(f"/tickets/{ref}/payments")).json()
            assert payment["status"] == "available"
            assert Counter(row["status"] for row in payment["events"]) == statuses
        assert (await client.get("/tickets/TKT-202/report")).status_code == 404
        incidents = (await client.get("/incidents", headers=BLR)).json()
        assert incidents["total"] == 5
        payment, = (item for item in incidents["items"] if item["service"] == "payments")
        assert (payment["alert_count"], payment["ticket_count"]) == (120, 2400)


async def test_audit_local_day_boundaries(access, sign_in):
    from app.models import AuditEvent

    client, engine, _ = access
    with Session(engine) as db, db.begin():
        db.get(StoredTrip, "T-101").provenance = "fhvhv_tripdata_synthetic"
        db.get(Account, "ADM-01").grants = ["audit"]
        for at in ("2026-03-07T18:30", "2026-03-08T05:00", "2026-03-09T03:59", "2026-03-09T04:00"):
            db.add(AuditEvent(ticket_id="TKT-101", event="clock_test", occurred_at=at + ":00+00:00"))
    await sign_in("ADM-01")
    params = {"day": "2026-03-08", "event": "clock_test", "include_metrics": "false", "local_day": "true"}

    async def times(headers):
        response = await client.get("/audit", headers=headers, params=params)
        assert response.status_code == 200
        return {entry["occurred_at"][:16] for entry in response.json()["items"]}

    assert await times({}) == {"2026-03-07T18:30", "2026-03-08T05:00"}
    # The New York spring clock change makes this a 23-hour day.
    assert await times(NY) == {"2026-03-08T05:00", "2026-03-09T03:59"}
    assert await times(BLR) == set()
    params.pop("local_day")
    assert await times({}) == {"2026-03-08T05:00"}
