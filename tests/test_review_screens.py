"""Verify restricted review writes and transient identifier reveals."""

from base64 import b64decode

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Account, AuditEvent, DriverLicence, DriverReview, RestrictedSampleContact, RevealAudit, Role, SafetyQueueItem, Ticket
from app.routers.reviews import unmask
from app.seeds.licences import seed_licences

pytestmark = pytest.mark.anyio


@pytest.mark.parametrize("previous_owner", ["unassigned", "inactive", "grant_revoked"])
async def test_claim_and_acknowledge_preserve_receipt(access, sign_in, request_headers, previous_owner):
    client, engine, _ = access
    await sign_in()
    await client.post("/reports", json={"fixture": "TKT-202"}, headers=request_headers)
    with Session(engine) as db, db.begin():
        ticket = db.get(Ticket, "TKT-202")
        if previous_owner == "unassigned":
            ticket.assigned_to = None
        else:
            owner = Account(id="ADM-FORMER", role=Role.ADMIN, password_hash="disabled-test-account",
                            active=previous_owner != "inactive",
                            grants=["safety_team"] if previous_owner == "inactive" else [])
            db.add(owner)
            db.flush()
            ticket.assigned_to = owner.id
        item = db.get(SafetyQueueItem, ticket.id)
        original = (item.validated_at, item.queue_received_at, item.queue_deadline)
    await sign_in("OP-01")
    assert (await client.post("/safety/TKT-202/claim", headers=request_headers)).status_code == 403
    await sign_in("ADM-01")
    rows = (await client.get("/safety")).json()["items"]
    assert rows[0]["claimable"] and rows[0]["human_acknowledged_at"] is None
    assert (await client.post("/safety/TKT-202/acknowledge", headers=request_headers)).status_code == 404
    for step in ("claim", "acknowledge"):
        first = await client.post(f"/safety/TKT-202/{step}", headers=request_headers)
        retry = await client.post(f"/safety/TKT-202/{step}", headers=request_headers)
        assert first.status_code == retry.status_code == 200 and first.json() == retry.json()
        assert bool(first.json()["human_acknowledged_at"]) == (step == "acknowledge")
    with Session(engine) as db:
        ticket, item = db.get(Ticket, "TKT-202"), db.get(SafetyQueueItem, "TKT-202")
        assert ticket.assigned_to == "ADM-01" and ticket.status == "in_review"
        assert (item.validated_at, item.queue_received_at, item.queue_deadline) == original
        events = db.execute(select(AuditEvent.event, AuditEvent.actor_id)
                            .where(AuditEvent.ticket_id == ticket.id)).all()
        assert events.count(("safety_claimed", "ADM-01")) == events.count(("safety_acknowledged", "ADM-01")) == 1


async def test_reveal_requires_presence_grant_and_ui_context(access, sign_in, request_headers, monkeypatch):
    client, engine, _ = access
    await sign_in()
    await client.post("/reports", json={"fixture": "TKT-202"}, headers=request_headers)
    await sign_in("ADM-01")
    browser = {**request_headers, "Sec-Fetch-Site": "same-origin"}
    body = {"field": "phone", "purpose": "verify_contact"}
    path = "/review/TKT-202/reveal"
    assert (await client.post(path, json=body, headers=browser)).status_code == 403
    with Session(engine) as db, db.begin():
        db.get(Account, "ADM-01").grants = ["safety_team", "phone_unmask", "compliance", "licence_unmask"]
        seed_licences(db, "ADM-01")
    await sign_in("ADM-01")
    assert (await client.post(path, json=body, headers=request_headers)).status_code == 403
    allowed = await client.post(path, json=body, headers=browser)
    assert allowed.status_code == 200 and allowed.headers["cache-control"] == "no-store"
    assert allowed.json()["value"]
    assert (await client.post("/review/TKT-203/reveal", json=body, headers=browser)).status_code == 404

    # Offline OCR returns a synthetic identifier. Only the entitled UI response includes it.
    marker = "DEMOFIXTURE19"
    monkeypatch.setattr(unmask, "read_fields", lambda _: {"status": "readable", "identifier": marker})
    licence = {"field": "licence", "purpose": "verify_licence"}
    result = await client.post("/review/LC-55120/reveal", json=licence, headers=browser)
    assert result.status_code == 200 and result.json()["value"] == marker
    with Session(engine) as db:
        records = db.scalars(select(RevealAudit).order_by(RevealAudit.id)).all()
        assert [event.outcome for event in records] == ["denied", "denied", "revealed", "denied", "revealed"]
        assert [event.resource_ref for event in records] == [None, None, "TKT-202", None, "LC-55120"]
        assert all(marker not in str(vars(event)) for event in records)


async def test_phone_reveal_requires_the_stored_contact(access, sign_in, request_headers):
    client, engine, _ = access
    await sign_in()
    await client.post("/reports", json={"fixture": "TKT-202"}, headers=request_headers)
    with Session(engine) as db, db.begin():
        admin = db.get(Account, "ADM-01")
        admin.grants.append("phone_unmask")
        contact = db.get(RestrictedSampleContact, "TKT-202")
        assert contact is not None
        db.delete(contact)
    await sign_in("ADM-01")
    response = await client.post("/review/TKT-202/reveal", json={"field": "phone", "purpose": "verify_contact"},
                                 headers={**request_headers, "Sec-Fetch-Site": "same-origin"})
    assert response.status_code == 404
    with Session(engine) as db:
        audit = db.scalar(select(RevealAudit))
        assert audit.outcome == "denied" and audit.resource_ref == "TKT-202"


async def test_image_reveal_is_current_synthetic_only_and_audited(access, sign_in, request_headers, monkeypatch):
    client, engine, _ = access
    path = "/review/LC-55120/reveal"
    body = {"field": "licence", "purpose": "verify_licence", "include_image": True}
    browser = {**request_headers, "Sec-Fetch-Site": "same-origin"}
    with Session(engine) as db, db.begin():
        db.get(Account, "ADM-01").grants = ["compliance", "licence_unmask"]
        seed_licences(db, "ADM-01")
        source = db.get(DriverLicence, "DOC-C01-current").image
    await sign_in("OP-01")
    assert (await client.post(path, json=body, headers=browser)).status_code == 403
    await sign_in("ADM-01")
    assert (await client.post(path, json=body, headers=request_headers)).status_code == 403
    # Manual verification still works when OCR has no number to display.
    monkeypatch.setattr(unmask, "read_fields", lambda _: {"status": "unreadable"})
    result = await client.post(path, json=body, headers=browser)
    assert result.status_code == 200 and result.headers["cache-control"] == "no-store"
    assert result.json()["value"] is None
    assert b64decode(result.json()["image_png_base64"], validate=True) == source
    with Session(engine) as db, db.begin():
        db.get(DriverReview, "LC-55120").evidence_version = "unapproved-source"
    denied = await client.post(path, json=body, headers=browser)
    assert denied.status_code == 404 and "image_png_base64" not in denied.json()
    with Session(engine) as db:
        assert db.execute(select(RevealAudit.outcome, RevealAudit.resource_ref)
                          .where(RevealAudit.field == "licence_image").order_by(RevealAudit.id)).all() == [
            ("denied", None), ("denied", None), ("revealed", "LC-55120"), ("denied", None),
        ]
