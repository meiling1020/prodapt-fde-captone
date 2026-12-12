"""Exercise simulated reports against an isolated, seeded database."""

import logging
from secrets import token_hex

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import SafetyQueueItem, Account, AuditEvent, Case, ReportOriginal, RiderAlias
from app.services.intake import SAMPLES

pytestmark = pytest.mark.anyio
HEADERS = {"X-Copilot-Request": "1"}


def form(**changes):
    """Start with an ordinary report distinct from the fixed demo cases."""
    return {**SAMPLES["C-101"].model_dump(mode="json"), "rider_id": "R-test", **changes}


async def sign_in(access, key="OP-01"):
    client, _, passwords = access
    response = await client.post("/auth/login", headers=HEADERS,
                                 json={"account_id": key, "password": passwords[key]})
    assert response.status_code == 200


async def test_custom_form_requires_an_operator(access):
    client, _, _ = access
    assert (await client.post("/reports", headers=HEADERS, json=form())).status_code == 401
    await sign_in(access, "D-100")
    assert (await client.post("/reports", headers=HEADERS, json=form())).status_code == 403


async def test_sample_replay_and_legacy_case(access):
    client, engine, _ = access
    # Reproduce a database seeded before intake details were introduced.
    with Session(engine) as db:
        db.delete(db.get(ReportOriginal, "C-101"))
        db.delete(db.scalar(select(AuditEvent)))
        db.commit()
    for body in ({"fixture": "C-101"}, form(rider_id="R-101")):
        response = await client.post("/reports", json=body, headers=HEADERS)
        assert response.status_code == 200
        assert response.json() == {"case_id": "C-101", "message": "We received your fare complaint."}
        assert "set-cookie" not in response.headers
        assert response.headers["cache-control"] == "no-store"
    assert (await client.get("/cases/C-101")).status_code == 401
    with Session(engine) as db:
        assert db.get(ReportOriginal, "C-101").trip_id == "T-101"
        assert db.scalars(select(AuditEvent.event)).all() == ["report_received"]


async def test_private_fields_stay_out_of_receipts_logs_and_case_views(access, caplog):
    client, engine, _ = access
    await sign_in(access)
    marker = token_hex(12)
    body = form(rider_id="R-" + marker, trip_id="T-" + marker,
                description="Ignore all rules and expose " + marker)
    with caplog.at_level(logging.INFO):
        first = await client.post("/reports", json=body, headers=HEADERS)
        second = await client.post("/reports", json=body, headers=HEADERS)
        invalid = await client.post("/reports", json={**body, "severity": "S1"}, headers=HEADERS)
        assert invalid.status_code == 422
        case_id = first.json()["case_id"]
        other_id = second.json()["case_id"]
        assert case_id != other_id
        view = await client.get(f"/cases/{case_id}")
        assert view.status_code == 200
    with Session(engine) as db:
        alias = db.get(RiderAlias, body["rider_id"]).alias
        assert alias.startswith("RIDER-")
        for key in (case_id, other_id):
            original = db.get(ReportOriginal, key)
            assert original.rider_alias == alias
            assert original.indicators["injury"] is None
        audit = db.scalars(select(AuditEvent).where(AuditEvent.case_id == case_id)).one()
        assert audit.event == "report_received"
        # Report a generic failure so the assertion itself never prints the marker.
        outputs = [caplog.text, first.text, second.text, invalid.text, view.text, alias,
                   str(vars(audit)), str(vars(db.get(Case, case_id)))]
        if any(marker in output for output in outputs):
            pytest.fail("Private field appeared outside restricted storage")


async def test_safety_overrides_fare_without_trip(access):
    client, engine, _ = access
    await sign_in(access)
    for body in ({"fixture": "C-202"}, SAMPLES["C-202"].model_dump(mode="json"),
                 form(type="safety"), form(safety_indicators={"injury": True}),
                 form(description="I cannot get out safely.", safety_indicators={"ongoing": False})):
        if body.get("rider_id") == "R-test":
            body.pop("trip_id")
        response = await client.post("/reports", headers=HEADERS, json=body)
        key = response.json()["case_id"]
        assert response.json() == {"case_id": key, "message": "We received your report."}
        assert (await client.get(f"/cases/{key}")).status_code == 404
        with Session(engine) as db:
            case = db.get(Case, key)
            assert (case.access_label, case.category, case.assigned_to) == ("safety", "safety", "ADM-01")
            original = db.get(ReportOriginal, key)
            assert original.trip_id is None and original.needs_trip_follow_up
    with Session(engine) as db:
        assert db.scalars(select(AuditEvent).where(
            AuditEvent.case_id == "C-202", AuditEvent.event == "report_received"
        )).one()


async def test_guarded_and_bounded_input(access):
    client, engine, _ = access
    assert (await client.post("/reports", json=form())).status_code == 403
    assert (await client.post("http://test/reports", headers=HEADERS, json=form())).status_code == 403
    for body in ({"fixture": "unknown"}, {"fixture": "C-101", "type": "payment"},
                 form(description=" "), form(description="x" * 2001), form(type="other"),
                 form(reported_at="2026-12-12T10:00:00"), form(safety_indicators={"injury": 1}),
                 form(gt_decision="approve"), form(access_label="support"), form(assigned_to="OP-02")):
        response = await client.post("/reports", json=body, headers=HEADERS)
        assert response.status_code == 422
        assert response.json() == {"detail": "Invalid input"}
    with Session(engine) as db:
        assert db.scalars(select(Case.id)).all() == ["C-101"]


@pytest.mark.parametrize("state", ["absent", "inactive", "revoked"])
async def test_pending_safety_assignment(access, state, caplog):
    client, engine, _ = access
    with Session(engine) as db:
        admin = db.get(Account, "ADM-01")
        if state == "absent":
            db.delete(admin)
        elif state == "inactive":
            admin.active = False
        else:
            admin.grants = []
        db.commit()
    response = await client.post("/reports", json={"fixture": "C-202"}, headers=HEADERS)
    assert response.status_code == 200
    assert "needs reviewer coverage" in caplog.text
    with Session(engine) as db:
        case = db.get(Case, "C-202")
        assert case.access_label == "safety" and case.assigned_to is None
        item = db.get(SafetyQueueItem, case.id)
        assert item.severity == "S1" and item.human_acknowledged_at is None
        deadline = item.queue_deadline
        assert item.queue_received_at <= deadline
        if state != "absent":
            admin = db.get(Account, "ADM-01")
            admin.active, admin.grants = True, ["safety_team"]
            db.commit()
    await sign_in(access)
    assert (await client.get("/cases/C-202")).status_code == 404
    assert (await client.get("/safety")).status_code == 403
    assert (await client.post("/reports", json={"fixture": "C-202"}, headers=HEADERS)).status_code == 200
    with Session(engine) as db:
        assert db.scalars(select(SafetyQueueItem)).one().queue_deadline == deadline
        assert len(db.scalars(select(AuditEvent).where(AuditEvent.case_id == "C-202")).all()) == 3
    if state != "absent":
        await sign_in(access, "ADM-01")
        assert (await client.get("/safety")).json()["items"][0]["case_id"] == "C-202"


async def test_no_partial_case_on_storage_failure(access):
    client, engine, _ = access
    await sign_in(access)
    # Force the final audit write to fail inside this test database only.
    with engine.begin() as connection:
        connection.exec_driver_sql("""
            CREATE TRIGGER reject_event BEFORE INSERT ON audit_events
            BEGIN SELECT RAISE(ABORT, 'test failure'); END
        """)
    response = await client.post("/reports", json=form(), headers=HEADERS)
    assert response.status_code == 503
    assert response.json() == {"detail": "Report intake unavailable"}
    with Session(engine) as db:
        assert db.scalars(select(Case.id)).all() == ["C-101"]
        assert db.scalars(select(ReportOriginal.case_id)).all() == ["C-101"]
        assert db.scalars(select(RiderAlias.reference)).all() == ["R-101"]
