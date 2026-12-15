"""Small synthetic ledgers. No payment gateway or external service is used."""

import secrets
from datetime import timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import RiderAlias
from app.services.operations.incidents import correlate
from app.services.operations.ingest import Importer, drain
from app.services.operations.payments import reconcile
from scripts.operations_data import START, bengaluru

pytestmark = pytest.mark.anyio


def payment(ref, status="settled", trip="T-301", seconds=0, amount="380.00", **changes):
    return dict(dict(event_id=f"{trip}-{ref}-{status}", payment_id=ref, trip_id=trip,
                     obligation="O-"+trip, currency="INR", amount=amount, status=status,
                     occurred_at=(START+timedelta(seconds=seconds)).isoformat()), **changes)


def load(engine, events):
    loader = Importer(engine, {"A": (12.95, 77.58), "B": (12.97, 77.59)})
    loader.ingest("trips", [t.model_dump(mode="json") for t in bengaluru()])
    result = loader.ingest("payments", events)
    assert not result["rejected"]
    drain(engine)
    return loader


async def test_three_obligations_and_replay(access):
    _, engine, _ = access
    repeated = payment("P5", trip="T-303")
    rows = [payment("P1"), payment("P2"), payment("P3", trip="T-302"),
            payment("P4", "pending", "T-302"), repeated, repeated]
    loader = load(engine, rows)
    key = secrets.token_bytes(32)
    with Session(engine) as db, db.begin():
        result = reconcile(db, key)
        item, = result["affected"]
        assert result["rider_count"] == 1 and result["needs_review"] == 0
        assert item["trip_id"] == "T-301" and item["unresolved_cents"] == 38000
        assert db.get(RiderAlias, "R-301").alias == item["rider"]
        assert len(set(item["payments"])) == 2
        assert all(ref.startswith("PAYMENT-") for ref in item["payments"])
    assert loader.ingest("payments", rows)["duplicate"] == len(rows)
    with Session(engine) as db:
        assert reconcile(db, key) == result


@pytest.mark.parametrize("other", [
    payment("P2", "pending"), payment("P2", "failed"),
    payment("P1", event_id="another-notification"),
    payment("P2", obligation="separate"), payment("P2", trip="T-302", obligation="O-T-301"),
])
async def test_excludes_unrelated_or_unsuccessful_charges(access, other):
    _, engine, _ = access
    load(engine, [payment("P1"), other])
    with Session(engine) as db:
        assert reconcile(db, secrets.token_bytes(32))["affected"] == []


@pytest.mark.parametrize("ref", ["P1", "P2"])
async def test_partial_then_full_credit(access, ref):
    _, engine, _ = access
    credit = payment(ref, "correction", seconds=2400, amount="40.25")
    loader = load(engine, [credit, payment("P2", seconds=10), payment("P1"), credit])
    key = secrets.token_bytes(32)
    with Session(engine) as db, db.begin():
        row, = reconcile(db, key)["affected"]
        assert row["unresolved_cents"] == 33975
    loader.ingest("payments", [dict(credit, amount="339.75", event_id="last-credit")])
    drain(engine)
    with Session(engine) as db:
        assert reconcile(db, key)["affected"] == []


async def test_uncertain_evidence_is_withheld(access):
    _, engine, _ = access
    load(engine, [payment("P1"), payment("P2", amount="30.00")])
    with Session(engine) as db:
        result = reconcile(db, secrets.token_bytes(32))
        assert result == {"affected": [], "needs_review": 1, "rider_count": 0}


async def test_incident_scope_and_permissions(access, sign_in, monkeypatch, caplog):
    client, engine, _ = access
    # No ticket is needed. Zone B and the exact end of the window stay out.
    loader = load(engine, [payment("first", seconds=-1), payment("second"),
                           payment("other", trip="T-302"), payment("late", trip="T-302", seconds=1800),
                           payment("zone-b", trip="T-303"), payment("retry", trip="T-303")])
    loader.ingest("alerts", [dict(event_id="a", service="payments", city="Bengaluru", zone="A",
                                  occurred_at=START.isoformat(), error_family="timeout_retry")])
    drain(engine)
    with Session(engine) as db, db.begin():
        incident, = correlate(db)
    url = f"/incidents/{incident.incident_id}/payments"
    assert (await client.get(url)).status_code == 401
    for user in ("D-100", "ADM-01"):
        await sign_in(user)
        assert (await client.get(url)).status_code == 403
    await sign_in()
    monkeypatch.delenv("COPILOT_PAYMENT_TOKEN_KEY", raising=False)
    assert (await client.get(url)).status_code == 503
    monkeypatch.setenv("COPILOT_PAYMENT_TOKEN_KEY", secrets.token_urlsafe(32))
    assert (await client.get("http://test"+url)).status_code == 403
    assert (await client.get("/incidents/missing/payments")).status_code == 404
    response = await client.get(url)
    assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
    item, = response.json()["affected"]
    assert item["trip_id"] == "T-301" and item["rider"].startswith("RIDER-")
    assert (await client.get(url)).json() == response.json()
    for marker in ("R-301", "O-T-301", "first", "second"):
        assert marker not in response.text and marker not in caplog.text
    loader.ingest("payments", [payment("second", "correction", seconds=1900)])
    drain(engine)
    assert (await client.get(url)).json()["affected"] == []


async def test_multiple_retries_and_obligations_count_one_rider(access):
    _, engine, _ = access
    load(engine, [payment("P1"), payment("P2"), payment("P3"),
                  payment("P1", "correction", amount="50.00"),
                  payment("P4", obligation="second"), payment("P5", obligation="second")])
    with Session(engine) as db, db.begin():
        result = reconcile(db, secrets.token_bytes(32))
        assert result["rider_count"] == 1
        assert sorted(r["unresolved_cents"] for r in result["affected"]) == [38000, 71000]


async def test_unpublished_events_and_conflicting_or_unlinked_credits(access):
    _, engine, _ = access
    loader = load(engine, [payment("P1"), payment("P2", trip="T-302")])
    loader.ingest("payments", [payment("P3"), payment("P4", trip="T-302"),
                               payment("P1", event_id="conflict", amount="1.00"),
                               payment("unknown", "correction", trip="T-302")])
    key = secrets.token_bytes(32)
    with Session(engine) as db:
        assert reconcile(db, key) == dict(affected=[], rider_count=0, needs_review=0)
    drain(engine)
    with Session(engine) as db:
        assert reconcile(db, key) == dict(affected=[], rider_count=0, needs_review=2)
