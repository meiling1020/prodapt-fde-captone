"""Incident rules on isolated, synthetic operational evidence."""

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import IncidentRevision
from app.services.operations.incidents import correlate, rank
from app.services.operations.metrics import snapshot as prometheus_snapshot
from app.services.operations.ingest import Importer, drain
from scripts.datasets.operations_data import bengaluru

pytestmark = pytest.mark.anyio
START = datetime(2026, 12, 12, 12, 30, tzinfo=timezone.utc)


def alert(ref, seconds=0, zone="A", city="Bengaluru", service="payments", family="timeout_retry"):
    return dict(event_id=ref, city=city, zone=zone, service=service, error_family=family,
                occurred_at=(START+timedelta(seconds=seconds)).isoformat())


def ticket(event, ref, text="Synthetic marker"):
    row = event.copy()
    row.pop("event_id")
    return dict(row, ticket_id=ref, text=text, bitext_row=1, channel="chat", trip_id="T-301")


def snapshot(engine, minutes=30):
    with Session(engine) as db, db.begin():
        return correlate(db, minutes)


async def test_scope_and_controls(access):
    _, engine, _ = access
    loader = Importer(engine)
    loader.trips["T-301"] = next(bengaluru())
    rows = [alert("a"), alert("b", zone="B"), alert("c", zone="C"),
            alert("d", city="other"), alert("e", family="timeout"),
            alert("f", service="maps", family="route_offset"),
            alert("g", service="maps", family="route_offset", zone="B")]
    loader.ingest("alerts", rows + rows)
    loader.ingest("tickets", [ticket(r, "k"+r["event_id"]) for r in rows if r["zone"] != "C"] + [
        ticket(alert("x", family="other"), "unrelated"),
        ticket(rows[0], "urgent", "I cannot exit right now."),
    ])
    assert snapshot(engine) == []  # Pending events and safety reports are excluded.
    drain(engine)
    items = snapshot(engine)
    assert len(items) == 6
    merged, = [i for i in items if len(i.zones) > 1]
    assert [z.zone for z in merged.zones] == ["A", "B"]
    assert merged.ticket_count == merged.alert_count == 2
    assert len([i for i in items if i.service == "maps"]) == 2
    assert sum(i.ticket_count for i in items) == 6
    assert sum(i.alert_count for i in items) == 7
    assert all(marker not in repr(items) for marker in ("Synthetic marker", "unrelated", "urgent", "T-301"))


async def test_board_is_protected_and_projects_aggregate_evidence(access, sign_in):
    client, engine, _ = access
    loader = Importer(engine)
    known = alert("private-alert-id")
    loader.ingest("alerts", [known, alert("unknown-zone", zone="private-zone", city="NYC")])
    loader.trips["T-301"] = next(bengaluru())
    loader.ingest("tickets", [ticket(known, "private-ticket-id", "private-ticket-text")])
    drain(engine)
    assert (await client.get("/incidents")).status_code == 401
    for account in ("D-100", "ADM-01"):
        await sign_in(account)
        assert (await client.get("/incidents")).status_code == 403
    await sign_in()
    assert (await client.get("http://test/incidents")).status_code == 403
    response = (await client.get("/incidents?city=Bengaluru"))
    assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
    incident, = response.json()["items"]
    assert incident["zones"] == ["A"] and incident["alert_count"] == incident["ticket_count"] == 1
    assert set(incident) == {"incident_id", "city", "service", "start", "end", "zones",
                             "alert_count", "ticket_count", "ranked_causes", "uncertainty",
                             "signal", "zone_totals", "payment_events", "news_count"}
    assert incident["news_count"] == 0
    assert incident["zone_totals"] == [{"zone": "A", "alerts": 1, "tickets": 1}]
    assert incident["signal"] == "timeout_retry"
    path = f"/incidents/{incident['incident_id']}/members"
    for source in ("alerts", "tickets"):
        page = await client.get(path, params={"source": source})
        assert page.json() == {"items": [{"zone": "A", "at": START.isoformat()}], "total": 1}
        assert "private-" not in page.text
    assert (await client.get(path + "?source=payments")).status_code == 422
    assert (await client.get("/incidents/missing/members?source=alerts")).status_code == 404
    assert (await client.get("/incidents?zone=A&service=payments")).json()["total"] == 1
    assert (await client.get("/incidents?zone=private-zone")).json()["total"] == 0
    assert (await client.get("/incidents?service=maps")).json()["total"] == 0
    assert not (await client.get("/incidents?offset=50")).json()["items"]
    assert "private-" not in response.text
    assert response.json()["total"] == 1
    assert (await client.get("/incidents?window=invalid")).status_code == 422
    nyc, = (await client.get("/incidents?city=NYC")).json()["items"]
    assert nyc["zones"] == []
    assert nyc["zone_totals"][0]["zone"] is None
    await sign_in("D-100")
    assert (await client.get(path + "?source=tickets")).status_code == 403
    with Session(engine) as db:
        exported = prometheus_snapshot(db)
        for city in ("NYC", "Bengaluru"):
            assert f'ridedesk_board_incidents{{city="{city}",window="all"}} 1.0' in exported
        assert "private-" not in exported
        assert db.scalar(select(IncidentRevision)) is None


@pytest.mark.parametrize("gap,linked", [(300, True), (301, False)])
async def test_adjacent_windows_and_boundaries(access, gap, linked):
    _, engine, _ = access
    loader = Importer(engine)
    loader.ingest("alerts", [alert("right", 1800), alert("left", 1800-gap)])
    drain(engine)
    left, right = snapshot(engine)
    assert left.end == right.start == START+timedelta(minutes=30)
    assert left.zones[0].alerts == ["left"] and right.zones[0].alerts == ["right"]
    assert left.zones[0].linked_windows == ([right.start.isoformat()] if linked else [])
    assert right.zones[0].linked_windows == ([left.start.isoformat()] if linked else [])
    assert snapshot(engine, 15)[0].end-left.start == timedelta(minutes=30)
    assert snapshot(engine, 15)[0].start == START+timedelta(minutes=15)
    with pytest.raises(ValueError):
        snapshot(engine, 0)


async def test_visible_signal_feed(access, sign_in):
    client, engine, _ = access
    loader = Importer(engine)
    loader.ingest("alerts", [
        alert(f"private-alert-{i}", i, zone="A" if i % 2 else "B", service="maps", family="route_offset")
        for i in range(51)
    ] + [alert("private-nyc-alert", city="NYC"), alert("private-zone-alert", zone="secret-zone")])
    loader.ingest("incident_news", [
        dict(event_id="a" * 64, city="Bengaluru", service="maps", error_family="route_offset",
             occurred_at=(START+timedelta(minutes=2)).isoformat()),
        dict(event_id="b" * 64, city="Bengaluru", service="maps", error_family="route_offset",
             occurred_at=(START-timedelta(minutes=2)).isoformat()),
        dict(event_id="c" * 64, city="NYC", service="payments", error_family="timeout_retry",
             occurred_at=(START+timedelta(minutes=3)).isoformat()),
    ])
    endpoint = "/incidents/feed"
    assert (await client.get(endpoint)).status_code == 401
    await sign_in()
    assert (await client.get(endpoint)).json()["total"] == 0
    drain(engine)

    news_page = await client.get(endpoint, params={"source": "news", "service": "maps"})
    assert news_page.status_code == 200 and news_page.headers["cache-control"] == "no-store"
    news = news_page.json()
    latest, earlier = news["items"]
    assert latest["zone"] is None and latest["source"] == "news"
    assert len(latest["incident_ids"]) == 2 and earlier["incident_ids"] == []
    assert latest["incident_ids"] == list(news["incidents"])
    assert {tuple(item["zones"]) for item in news["incidents"].values()} == {("A",), ("B",)}
    assert "a" * 64 not in news_page.text

    params = {"source": "alerts", "service": "maps"}
    first = (await client.get(endpoint, params=params)).json()
    second = (await client.get(endpoint, params={**params, "offset": 50})).json()
    assert first["total"] == 51 and first["has_more"] and len(first["items"]) == 50
    assert second["total"] == 51 and not second["has_more"] and len(second["items"]) == 1
    assert first["items"][-1]["at"] > second["items"][0]["at"]
    assert all(len(row["incident_ids"]) == 1 for row in first["items"])
    zone = (await client.get(endpoint, params={"zone": "A"})).json()
    assert zone["total"] == 25 and all(row["source"] == "alerts" and row["zone"] == "A" for row in zone["items"])
    hidden = await client.get(endpoint, params={"source": "alerts", "service": "payments"})
    assert all(marker not in hidden.text for marker in ("private-", "secret-zone"))
    assert all(row["zone"] is None for row in hidden.json()["items"])
    assert (await client.get(endpoint, params={"source": "tickets"})).status_code == 422

    await sign_in("ADM-01")
    assert (await client.get(endpoint)).status_code == 403
    from app.models import Account
    with Session(engine) as db, db.begin():
        db.get(Account, "ADM-01").grants = ["incidents_bengaluru"]
    await sign_in("ADM-01")
    scoped = (await client.get(endpoint, params={"source": "news"})).json()
    assert [row["city"] for row in scoped["items"]] == ["Bengaluru", "Bengaluru"]


async def test_change_audit_and_duplicate_replay(access):
    _, engine, _ = access
    loader = Importer(engine)
    loader.ingest("alerts", [alert("newer", 100)])
    drain(engine)
    initial, = snapshot(engine)
    loader.ingest("alerts", [alert("earlier", 20), alert("newer", 100)])
    drain(engine)
    revised, = snapshot(engine)
    assert revised.incident_id == initial.incident_id
    assert revised.zones[0].alerts == ["earlier", "newer"]
    assert snapshot(engine) == [revised]
    with Session(engine) as db:
        entries = db.scalars(select(IncidentRevision).order_by(IncidentRevision.alert_count)).all()
        assert [(e.event, e.alert_count) for e in entries] == [("initial", 1), ("late_update", 2)]


async def test_unrelated_bursts_in_same_window(access):
    _, engine, _ = access
    loader = Importer(engine)
    loader.trips["T-301"] = next(bengaluru())
    rows = [alert("a"), alert("b", 1799, zone="B")]
    loader.ingest("alerts", rows)
    loader.ingest("tickets", [ticket(r, "k"+r["event_id"]) for r in rows])
    drain(engine)
    assert len(snapshot(engine)) == 2


async def test_uncertainty_and_evidence_weights():
    assert rank("other", "unrecognised", 1, 0) == ([], "unknown")
    candidates, status = rank("other", "timeout_retry", 2, 0)
    assert status == "tie" and candidates[0]["score"] == candidates[1]["score"]
    causes, status = rank("payments", "timeout_retry", 2400, 5)
    assert status == "hypothesis" and causes[0]["cause"] == "payment_outage"
    assert causes == rank("payments", "timeout_retry", 1, 1)[0]
    assert causes[0]["score"] > rank("payments", "timeout_retry", 0, 0)[0][0]["score"]


async def test_late_zone_changes_anchor_without_losing_history(access):
    _, engine, _ = access
    loader = Importer(engine)
    loader.trips["T-301"] = next(bengaluru())
    for i, event in enumerate([alert("later", 30, "B"), alert("earlier", 0, "A")], 1):
        loader.ingest("alerts", [event])
        loader.ingest("tickets", [ticket(event, f"k{i}")])
        drain(engine)
        current, = snapshot(engine)
        assert current.alert_count == current.ticket_count == i
    with Session(engine) as db:
        assert db.scalar(select(IncidentRevision.event).where(
            IncidentRevision.incident_id == current.incident_id)) == "late_update"


async def test_incident_demo_replay_and_member_pages(access, sign_in, monkeypatch):
    import secrets
    from scripts.demo.seed_incidents import seed_incidents

    client, engine, _ = access
    monkeypatch.setenv("COPILOT_PAYMENT_TOKEN_KEY", secrets.token_hex(32))
    assert seed_incidents(engine)["accepted"] > 0
    assert seed_incidents(engine).get("accepted", 0) == 0
    await sign_in()
    items = (await client.get("/incidents")).json()["items"]
    assert [i["ranked_causes"][0]["cause"] for i in items] == [
        "payment_outage", "map_error", "surge_bug", "gps_spoofing_ring", "fare_rule_error"]
    item, = (await client.get("/incidents?zone=B&service=payments")).json()["items"]
    assert item["zone_totals"] == [{"zone": "A", "alerts": 70, "tickets": 1400},
                                   {"zone": "B", "alerts": 50, "tickets": 1000}]
    path = f"/incidents/{item['incident_id']}"
    last = (await client.get(path + "/members?source=tickets&offset=2380")).json()
    assert last["total"] == 2400 and len(last["items"]) == 20
    affected = (await client.get(path + "/payments")).json()
    assert affected["potential_rider_count"] == 1200
    assert affected["rider_count"] == len({row["rider"] for row in affected["affected"]}) == 123
    assert affected["exposure_cents"] == {"INR": 4942600}
    assert sum(row["unresolved_cents"] for row in affected["affected"]) == 4942600
    trips = {row["trip_id"] for row in affected["affected"]}
    assert not trips.intersection({"T-302", "T-303", "T-INC-A-0003", "T-INC-B-0019"})
    assert "T-INC-A-0004" in trips
    assert affected["affected"][0]["trip_id"] == "T-301"
    assert affected["affected"][0]["unresolved_cents"] == 38000


async def test_admin_city_assignment_and_revocation(access, sign_in, monkeypatch):
    import secrets
    from app.models import AccessAudit, Account

    client, engine, _ = access
    monkeypatch.setenv("COPILOT_PAYMENT_TOKEN_KEY", secrets.token_hex(32))
    Importer(engine).ingest("alerts", [alert("local"), alert("other", city="NYC", zone="1")])
    drain(engine)
    await sign_in()
    ids = {i["city"]: i["incident_id"] for i in (await client.get("/incidents")).json()["items"]}
    with Session(engine) as db, db.begin():
        db.get(Account, "ADM-01").grants = ["incidents_bengaluru"]
    await sign_in("ADM-01")
    board = (await client.get("/incidents")).json()
    assert board["total"] == 1 and board["items"][0]["city"] == "Bengaluru"
    assert (await client.get("/incidents?city=NYC")).json()["total"] == 0
    for suffix in ("/members?source=alerts", "/payments"):
        assert (await client.get("/incidents/" + ids["Bengaluru"] + suffix)).status_code == 200
        assert (await client.get("/incidents/" + ids["NYC"] + suffix)).status_code == 404
    with Session(engine) as db, db.begin():
        db.get(Account, "ADM-01").grants = ["compliance", "support", "refund_approval"]
    assert (await client.get("/incidents")).status_code == 401
    await sign_in("ADM-01")
    for path in ("/incidents", "/incidents/" + ids["Bengaluru"] + "/members?source=tickets",
                 "/incidents/" + ids["Bengaluru"] + "/payments"):
        assert (await client.get(path)).status_code == 403
    with Session(engine) as db:
        denied = db.scalars(select(AccessAudit).where(AccessAudit.resource == "incidents")).all()
        assert len(denied) == 3 and all(row.actor_id == "ADM-01" for row in denied)


async def test_legacy_demo_upgrade_preserves_conflicts(access, monkeypatch):
    from app.models import SourceEvent
    from scripts.demo import seed_incidents as demo

    _, engine, _ = access
    generate = demo.examples
    with monkeypatch.context() as patch:
        patch.setattr(demo, "examples", lambda: generate(legacy=True))
        demo.seed_incidents(engine)
    ref = ("tickets", "demo-payments-A-ticket-2")
    conflict = ("tickets", "demo-payments-B-ticket-9")
    with Session(engine) as db, db.begin():
        old = db.get(SourceEvent, conflict).fingerprint
        db.get(SourceEvent, conflict).fingerprint = "different"
    with pytest.raises(ValueError, match="Demo source conflict"):
        demo.seed_incidents(engine)
    with Session(engine) as db, db.begin():
        assert db.get(SourceEvent, ref).trip_id == "T-301"
        assert db.get(SourceEvent, conflict).fingerprint == "different"
        db.get(SourceEvent, conflict).fingerprint = old
    demo.seed_incidents(engine)
    with Session(engine) as db:
        assert db.get(SourceEvent, ref).trip_id == "T-INC-A-0001"
