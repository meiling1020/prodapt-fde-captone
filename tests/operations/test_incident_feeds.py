"""FR-02 and BR-05 coverage with offline upstream HTTP responses."""

from datetime import timedelta

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Account, IncidentRevision, SourceEvent, Ticket
from app.services.operations.incident_analysis import model_facts, retrieve, snapshot
from app.services.operations.incident_feeds import FeedSettings, sync
from app.services.operations.incident_ticket_metadata import member_metadata
from app.services.operations.ingest import Importer
from app.services.tickets.intake import RiderReport, record_report
from scripts.demo.incident_feed_api import sample_alerts
from scripts.demo.seed_incidents import START, seed_incidents

pytestmark = pytest.mark.anyio


async def test_platform_pull_correlates_seeded_news_and_existing_tickets(access, sign_in, tmp_path, monkeypatch):
    client, engine, _ = access
    seed_incidents(engine, include_alerts=False)
    with Session(engine) as db, db.begin():
        def report(ref, category, trip, description, at=START + timedelta(minutes=12)):
            record_report(db, RiderReport(rider_id=db.get(SourceEvent, ("trips", trip)).payload["rider_id"],
                                          trip_id=trip, type=category, description=description, reported_at=at),
                          source_ticket_id=ref, verified_rider_trip=True)

        report("TKT-9701", "payment", "T-301", "Payment timed out. PRIVATE-TICKET-MARKER")
        report("TKT-9702", "lost_item", "T-301", "I left my umbrella on the trip.")
        report("TKT-9703", "safety", "T-301", "The driver threatened me. My payment timed out.")
        report("TKT-9704", "route", "T-INC-1", "The app showed a map data error.",
               START - timedelta(minutes=46))
        assert db.get(Ticket, "TKT-9703").access_label == "safety"

    await sign_in()
    assert (await client.get("/incidents")).json()["total"] == 0
    # Retired environment options must not trigger any news calls.
    monkeypatch.setenv("COPILOT_NEWS_API_URL", "https://news.test/old-endpoint")
    monkeypatch.setenv("COPILOT_NEWS_API_KEY", "placeholder")
    config = FeedSettings(_env_file=None, COPILOT_PLATFORM_ALERTS_URL="https://platform.test/alerts",
                          COPILOT_PLATFORM_ALERTS_TOKEN="platform-credential")
    failing_platform = False

    def upstream(request):
        assert request.url.host == "platform.test"
        assert request.headers["Authorization"] == "Bearer platform-credential"
        assert "X-Api-Key" not in request.headers
        if failing_platform:
            return httpx.Response(503, text="PRIVATE-FEED-ERROR")
        alerts = sample_alerts()
        bogus_zone = dict(alerts[0], event_id="bogus", zone="PRIVATE-UNREGISTERED-ZONE")
        return httpx.Response(200, json={"alerts": [*alerts, bogus_zone]})

    transport = httpx.MockTransport(upstream)
    with httpx.Client(transport=transport) as feeds:
        assert sync(engine, feeds, config) == {"platform": {
            "status": "partial", "accepted": 600, "duplicate": 0, "rejected": 1, "invalid_record": 1,
        }}
        assert sync(engine, feeds, config)["platform"]["duplicate"] == 600
        failing_platform = True
        assert sync(engine, feeds, config) == {"platform": {"status": "unavailable"}}

    response = await client.get("/incidents?city=Bengaluru")
    board = response.json()
    assert "PRIVATE" not in response.text
    assert board["total"] == 5
    items = {item["service"]: item for item in board["items"]}
    for service, expected, ticket_count in (("payments", "payment_outage", 2401), ("maps", "map_error", 121)):
        item = items[service]
        assert item["alert_count"] == 120 and item["ticket_count"] == ticket_count and item["news_count"] == 1
        cause = item["ranked_causes"][0]
        assert cause["cause"] == expected and "public_news_match" in cause["evidence"]
        path = f"/incidents/{item['incident_id']}/members"
        page = (await client.get(path, params={"source": "news"})).json()
        assert page["total"] == len(page["items"]) == 1 and page["items"][0]["zone"] is None
        assert (await client.get(path, params={"source": "tickets"})).json()["total"] == ticket_count
        with Session(engine) as db:
            facts = snapshot(db, {"Bengaluru"}, item["incident_id"])
            result = retrieve(facts, tmp_path / "index")
            model_input = model_facts(facts, result)
            assert "public_news_match" in model_input.candidates[0].signals
            assert "PRIVATE" not in model_input.model_dump_json()
            if service == "payments":
                actor = db.get(Account, "OP-01")
                ticket = db.get(Ticket, "TKT-9701")
                ticket.assigned_to = None
                assert ticket.id not in member_metadata(db, facts.item, actor)
                ticket.assigned_to = actor.id
                visible = member_metadata(db, facts.item, actor)
                assert visible[ticket.id]["name"] == "Payment issue"
                assert "TKT-9703" not in visible
                assert "TKT-9701" not in model_input.model_dump_json()

    payment = items["payments"]
    feed = (await client.get("/incidents/feed?source=news")).json()
    assert feed["total"] == 5
    assert len([row for row in feed["items"] if row["incident_ids"]]) == 2
    assert all(row["sample_headline"] for row in feed["items"])
    assert all(row["sample_headline"] not in model_input.model_dump_json() for row in feed["items"])
    assert (await client.get("/incidents?city=NYC")).json()["total"] == 0
    with Session(engine) as db:
        news = list(db.scalars(select(SourceEvent).where(SourceEvent.source == "incident_news")))
        assert len(news) == 5 and all(row.processed_at and "PRIVATE" not in str(row.payload) for row in news)
        assert db.scalars(select(IncidentRevision.event).where(
            IncidentRevision.incident_id == payment["incident_id"])).all() == ["initial"]
    await sign_in("ADM-01")
    assert (await client.get(f'/incidents/{payment["incident_id"]}/members?source=news')).status_code == 403


async def test_news_only_seed_is_idempotent_and_keeps_existing_sources(access, sign_in):
    client, engine, _ = access
    loader = Importer(engine)
    loader.ingest("alerts", [sample_alerts()[0]])
    assert seed_incidents(engine, news_only=True)["accepted"] == 5
    replay = seed_incidents(engine, news_only=True)
    assert replay["duplicate"] == 5 and not replay.get("accepted")
    with Session(engine) as db:
        sources = db.scalars(select(SourceEvent.source)).all()
        assert sources.count("alerts") == 1
        assert sources.count("incident_news") == 5
        assert db.get(SourceEvent, ("alerts", sample_alerts()[0]["event_id"])).processed_at is None
    await sign_in()
    assert (await client.get("/incidents/feed?source=news")).json()["total"] == 5
