"""Verify restricted review writes and transient identifier reveals."""

from base64 import b64decode
from io import BytesIO

import pytest
from PIL import Image, ImageChops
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
    assert "phone_available" not in (await client.get("/safety/TKT-202/report")).json()
    assert (await client.post(path, json=body, headers=browser)).status_code == 403
    with Session(engine) as db, db.begin():
        db.get(Account, "ADM-01").grants = ["safety_team", "phone_unmask", "compliance", "licence_unmask"]
        seed_licences(db, "ADM-01")
    await sign_in("ADM-01")
    assert (await client.post(path, json=body, headers=request_headers)).status_code == 403
    assert (await client.get("/safety/TKT-202/report")).json()["phone_available"] is True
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
    assert (await client.get("/safety/TKT-202/report")).json()["phone_available"] is False
    response = await client.post("/review/TKT-202/reveal", json={"field": "phone", "purpose": "verify_contact"},
                                 headers={**request_headers, "Sec-Fetch-Site": "same-origin"})
    assert response.status_code == 404
    with Session(engine) as db:
        audit = db.scalar(select(RevealAudit))
        assert audit.outcome == "denied" and audit.resource_ref == "TKT-202"


async def test_licence_images_are_assigned_and_audited(access, sign_in, request_headers, monkeypatch):
    client, engine, _ = access
    path = "/review/LC-55120/reveal"
    body = {"field": "licence", "purpose": "verify_licence", "include_image": True, "include_previous": True}
    browser = {**request_headers, "Sec-Fetch-Site": "same-origin"}
    with Session(engine) as db, db.begin():
        db.get(Account, "ADM-01").grants = ["compliance", "licence_unmask"]
        seed_licences(db, "ADM-01")
        sources = {
            "image_png_base64": db.get(DriverLicence, "DOC-C01-current").image,
            "previous_image_png_base64": db.get(DriverLicence, "DOC-C01-prior").image,
        }
    await sign_in("OP-01")
    assert (await client.post(path, json=body, headers=browser)).status_code == 403
    await sign_in("ADM-01")
    assert (await client.post(path, json=body, headers=request_headers)).status_code == 403
    # Show a per-image result, including when OCR cannot read the current card.
    previous_scan = {"status": "readable", "identifier": "TEST-RD-731", "expiry": "2025-01-14"}
    monkeypatch.setattr(unmask, "read_fields", lambda document:
                        dict(previous_scan, raw_text="discarded OCR transcript")
                        if document.image == sources["previous_image_png_base64"] else {"status": "unreadable"})
    result = await client.post(path, json=body, headers=browser)
    assert result.status_code == 200 and result.headers["cache-control"] == "no-store"
    assert result.json()["value"] is None
    assert result.json()["ocr"] == {"current": {"status": "unreadable"}, "prior": previous_scan}
    for field, source in sources.items():
        revealed = b64decode(result.json()[field], validate=True)
        with Image.open(BytesIO(revealed)) as png, Image.open(BytesIO(source)) as original:
            assert png.format == "PNG" and not png.info
            assert ImageChops.difference(png, original).getbbox() is None
    previous_only = await client.post("/review/LC-55123/reveal", json=body, headers=browser)
    assert previous_only.status_code == 200
    assert previous_only.json().keys() == {"value", "previous_image_png_base64", "ocr"}
    assert previous_only.json()["value"] is None
    assert previous_only.json()["ocr"] == {"prior": previous_scan}
    with Session(engine) as db, db.begin():
        db.get(DriverReview, "LC-55120").evidence_version = "unapproved-source"
    denied = await client.post(path, json=body, headers=browser)
    assert denied.status_code == 404 and sources.keys().isdisjoint(denied.json())
    with Session(engine) as db:
        assert db.execute(select(RevealAudit.outcome, RevealAudit.resource_ref)
                          .where(RevealAudit.field == "licence_image").order_by(RevealAudit.id)).all() == [
            ("denied", None), ("denied", None), ("revealed", "LC-55120"), ("denied", None),
        ]
        assert db.execute(select(RevealAudit.outcome, RevealAudit.resource_ref)
                          .where(RevealAudit.field == "licence_previous_image").order_by(RevealAudit.id)).all() == [
            ("denied", None), ("denied", None), ("revealed", "LC-55120"), ("revealed", "LC-55123"), ("denied", None),
        ]
        assert db.execute(select(RevealAudit.outcome, RevealAudit.resource_ref)
                          .where(RevealAudit.field == "licence_previous_ocr").order_by(RevealAudit.id)).all() == [
            ("denied", None), ("denied", None), ("revealed", "LC-55120"), ("revealed", "LC-55123"), ("denied", None),
        ]


async def test_changed_previous_licence_blocks_both_images(access, sign_in, request_headers, monkeypatch):
    client, engine, _ = access
    with Session(engine) as db, db.begin():
        db.get(Account, "ADM-01").grants = ["compliance", "licence_unmask"]
        seed_licences(db, "ADM-01")

    def update_previous(_):
        with Session(engine) as db, db.begin():
            previous = db.get(DriverLicence, "DOC-C01-prior")
            replacement = db.get(DriverLicence, "DOC-C01-current")
            previous.image, previous.fingerprint = replacement.image, replacement.fingerprint
        return {"status": "unreadable"}

    # A previous document may change while the current document's OCR is running.
    monkeypatch.setattr(unmask, "read_fields", update_previous)
    await sign_in("ADM-01")
    response = await client.post("/review/LC-55120/reveal",
                                 json={"field": "licence", "purpose": "verify_licence",
                                       "include_image": True, "include_previous": True},
                                 headers={**request_headers, "Sec-Fetch-Site": "same-origin"})
    assert response.status_code == 404 and response.json() == {"detail": "Reveal unavailable"}
    with Session(engine) as db:
        assert db.execute(select(RevealAudit.field, RevealAudit.outcome).order_by(RevealAudit.id)).all() == [
            ("licence", "denied"), ("licence_image", "denied"), ("licence_previous_image", "denied"),
            ("licence_previous_ocr", "denied"),
        ]
