"""Verify licensed-document isolation, protected OCR and review outcomes."""

import json
import os
import secrets
from datetime import date
from hashlib import sha256
from io import BytesIO

import pytest
from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents import compliance
from app.models import Account, DriverLicence, DriverReview, LicenceApproval, LicenceRejection, Role, ToolAudit
from app.security.access import COOKIE, PASSWORDS
from app.seeds.licences import seed_licences
from app.settings import SAMPLE_DIR
from app.tools import licence_documents
from app.tools.mcp_server import connect

pytestmark = pytest.mark.anyio
REVIEW = "/compliance/LC-55120"
PREVIEW = REVIEW + "/documents/DOC-C01-current/preview"
FIXTURES = SAMPLE_DIR / "licences"
EXPECTED = json.loads((FIXTURES / "expected_fields.json").read_text())


@pytest.fixture
async def review_access(access, monkeypatch, request_headers):
    client, engine, _ = access
    password = secrets.token_urlsafe()
    monkeypatch.setattr(compliance, "issuing_date", lambda: date.fromisoformat(EXPECTED["as_of"]))
    with Session(engine) as db, db.begin():
        db.add(Account(id="ADM-02", role=Role.ADMIN, grants=["compliance"],
                       password_hash=PASSWORDS.hash(password)))
        db.flush()
        seed_licences(db, "ADM-02")
        seed_licences(db, "ADM-02")

    async def login():
        response = await client.post("/auth/login", headers=request_headers,
                                     json={"account_id": "ADM-02", "password": password})
        assert response.status_code == 200

    return client, engine, login


@pytest.fixture
def offline_ocr(monkeypatch):
    digests = {}
    # Key the test OCR answers on the cropped bytes. The application never reads the answer file.
    for item in EXPECTED["fixtures"]:
        raw = (FIXTURES / item["file"]).read_bytes()
        document = licence_documents.LicenceDocument(
            raw, sha256(raw).hexdigest(), licence_documents.SYNTHETIC_LICENCE_VERSION)
        digests[sha256(licence_documents.ocr_input(document)).hexdigest()] = item

    def recognize(crop):
        item = digests[sha256(crop).hexdigest()]
        return [f"## {item['licence_id']} {item['expires']}"]

    monkeypatch.setattr(licence_documents, "recognize", recognize)


async def test_assigned_ocr_findings_and_no_enforcement(review_access, offline_ocr, caplog):
    client, engine, login = review_access
    await login()
    response = await client.get("/compliance")
    assert response.status_code == 200 and len(response.json()["items"]) == 4
    missing = "missing_or_unreadable_evidence"
    for ref, disposition, expired, changed, issues, slots in (
        ("LC-55120", "needs_review", False, True, ["identifier_changed"], {"prior", "current"}),
        ("LC-55121", "checks_passed", False, False, [], {"prior", "current"}),
        ("LC-55122", "needs_review", True, None, [missing, "expired"], {"current"}),
        ("LC-55123", "needs_review", None, None, [missing], {"prior"}),
    ):
        response = await client.get(f"/compliance/{ref}")
        assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
        result = response.json()
        assert (result["disposition"], result["expired"], result["identifier_changed"]) == (disposition, expired, changed)
        assert result["issues"] == issues
        assert {item["slot"] for item in result["evidence"]} == slots
        assert not any(marker in response.text + caplog.text for marker in (
            "TEST-RD-", "Mira Example", "Niko Example", "D-55120", "suspend"))
    with Session(engine) as db:
        assert len(db.scalars(select(DriverReview)).all()) == 4
        audits = db.scalars(select(ToolAudit)).all()
        assert len(audits) == 10 and all(a.allowed for a in audits)


async def test_licence_region_scope(review_access, offline_ocr, request_headers):
    client, engine, login = review_access
    with Session(engine) as db, db.begin():
        db.get(Account, "ADM-02").grants = ["compliance", "licence_unmask"]
    await login()
    local = {"X-RideDesk-Region": "Unknown"}
    all_reviews = (await client.get("/compliance")).json()
    assert len(all_reviews["items"]) == 4
    assert (await client.get("/compliance", headers=local)).json() == all_reviews
    details = await client.get(REVIEW, headers=local)
    assert details.status_code == 200
    version = {"evidence_version": details.json()["evidence_version"]}
    reveal = {"field": "licence", "purpose": "verify_licence", "include_image": True}
    for city in ("Bengaluru", "NYC"):
        region = {"X-RideDesk-Region": city}
        assert (await client.get("/compliance", headers=region)).json() == {"items": []}
        for path in (REVIEW, PREVIEW):
            assert (await client.get(path, headers=region)).status_code == 404
        for decision in ("approve", "reject"):
            assert (await client.post(REVIEW + "/" + decision, json=version,
                                      headers=request_headers | region)).status_code == 404
        assert (await client.post("/review/LC-55120/reveal", json=reveal, headers=(
            request_headers | region | {"Sec-Fetch-Site": "same-origin"}))).status_code == 404


async def test_masked_preview_permissions_and_portrait(review_access, sign_in):
    client, engine, login = review_access
    for who in ("OP-01", "ADM-01", "D-100"):
        await sign_in(who)
        assert (await client.get(REVIEW)).status_code == 403
        assert (await client.get(PREVIEW)).status_code == 403
    await login()
    assert (await client.get("http://test" + REVIEW)).status_code == 403
    assert (await client.get(REVIEW + "/documents/DOC-C02-current/preview")).status_code == 404
    response = await client.get(PREVIEW)
    assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
    with Session(engine) as db:
        raw = db.get(DriverLicence, "DOC-C01-current").image
    assert raw != response.content
    with Image.open(BytesIO(raw)) as original, Image.open(BytesIO(response.content)) as masked:
        # Replacing every source pixel must produce the same masked preview.
        changed = BytesIO()
        original.paste("red", (0, 0, *original.size))
        original.save(changed, format="JPEG")
        source = changed.getvalue()
        document = licence_documents.LicenceDocument(
            source, sha256(source).hexdigest(), licence_documents.SYNTHETIC_LICENCE_VERSION)
        assert licence_documents.preview(document) == response.content
        assert not masked.info


async def test_mcp_document_binding_and_live_recheck(review_access, offline_ocr, monkeypatch):
    client, engine, login = review_access
    await login()
    async with connect(engine, client.cookies[COOKIE], agent="driver_compliance",
                       task="licence_review", ticket_id="LC-55120") as (tools, args):
        assert "D-55120" not in str(args)
        assert (await tools.call_tool("licence_ocr", {**args, "document_id": "DOC-C02-current"})).isError
        assert (await tools.call_tool("licence_ocr", args)).isError

    original = licence_documents.evaluate

    def change_assignment(document):
        with Session(engine) as db, db.begin():
            db.get(DriverReview, "LC-55120").assigned_to = None
        return original(document)

    monkeypatch.setattr(licence_documents, "evaluate", change_assignment)
    response = await client.get(REVIEW)
    assert response.status_code == 404 and "LICENCE-" not in response.text
    with Session(engine) as db:
        assert not db.scalars(select(ToolAudit.allowed).order_by(ToolAudit.id.desc())).first()
    assert (await client.get(PREVIEW)).status_code == 404


async def test_review_graph_rechecks_assignment_after_comparison(review_access, offline_ocr, monkeypatch):
    client, engine, login = review_access
    await login()
    compare = compliance.compare

    def reassign_after_comparison(findings, *, review_date):
        result = compare(findings, review_date=review_date)
        # Access expires after the last document read and before the graph returns its result.
        with Session(engine) as db, db.begin():
            db.get(DriverReview, "LC-55120").assigned_to = None
        return result

    monkeypatch.setattr(compliance, "compare", reassign_after_comparison)
    response = await client.get(REVIEW)
    assert response.status_code == 404
    assert response.json() == {"detail": "Compliance review unavailable"}


async def test_licence_approval_is_assigned_versioned_and_audited(
    review_access, offline_ocr, sign_in, request_headers,
):
    client, engine, login = review_access
    path = "/compliance/LC-55121"
    stale = {"evidence_version": "0" * 64}
    await sign_in()
    assert (await client.post(path + "/approve", headers=request_headers, json=stale)).status_code == 403
    await login()
    matching = (await client.get(path)).json()
    body = {"evidence_version": matching["evidence_version"]}
    assert matching["approval"] is None
    assert (await client.post(path + "/approve", json=body)).status_code == 403
    assert (await client.post(path + "/approve", headers=request_headers, json=stale)).status_code == 409
    mismatch = (await client.get(REVIEW)).json()
    assert (await client.post(REVIEW + "/approve", headers=request_headers,
                              json={"evidence_version": mismatch["evidence_version"]})).status_code == 409
    approved = await client.post(path + "/approve", headers=request_headers, json=body)
    assert approved.status_code == 200 and approved.json()["approved_by"] == "ADM-02"
    assert (await client.post(path + "/approve", headers=request_headers, json=body)).json() == approved.json()
    assert (await client.post(path + "/reject", headers=request_headers, json=body)).status_code == 409
    assert (await client.get(path)).json()["approval"] == approved.json()

    with Session(engine) as db, db.begin():
        saved, = db.scalars(select(LicenceApproval)).all()
        assert saved.review_id == "LC-55121" and saved.evidence_version == body["evidence_version"]
        current = db.get(DriverLicence, "DOC-C02-current")
        replacement = db.get(DriverLicence, "DOC-C01-current")
        current.image, current.fingerprint = replacement.image, replacement.fingerprint
        audit_admin = db.get(Account, "ADM-01")
        audit_admin.grants.append("audit")
    changed = (await client.get(path)).json()
    assert changed["approval"] is None and changed["disposition"] == "needs_review"
    await sign_in("ADM-01")
    audit = (await client.get("/audit")).json()["items"]
    row, = [item for item in audit if item["event"] == "licence_review_approved"]
    assert row["review_id"] == "LC-55121" and row["actor_id"] == "ADM-02"


async def test_licence_rejection_blocks_approval_for_same_evidence(
    review_access, offline_ocr, sign_in, request_headers,
):
    client, engine, login = review_access
    path = REVIEW + "/reject"
    stale = {"evidence_version": "0" * 64}
    await sign_in()
    assert (await client.post(path, headers=request_headers, json=stale)).status_code == 403
    await login()
    review = (await client.get(REVIEW)).json()
    body = {"evidence_version": review["evidence_version"]}
    assert review["disposition"] == "needs_review" and review["rejection"] is None
    assert (await client.post(path, json=body)).status_code == 403
    assert (await client.post(path, headers=request_headers, json=stale)).status_code == 409
    rejected = await client.post(path, headers=request_headers, json=body)
    assert rejected.status_code == 200 and rejected.json()["rejected_by"] == "ADM-02"
    assert (await client.post(path, headers=request_headers, json=body)).json() == rejected.json()
    assert (await client.post(REVIEW + "/approve", headers=request_headers, json=body)).status_code == 409
    assert (await client.get(REVIEW)).json()["rejection"] == rejected.json()
    with Session(engine) as db, db.begin():
        saved, = db.scalars(select(LicenceRejection)).all()
        assert saved.review_id == "LC-55120" and saved.evidence_version == body["evidence_version"]
        assert db.scalar(select(LicenceApproval)) is None
        audit_admin = db.get(Account, "ADM-01")
        audit_admin.grants.append("audit")
    await sign_in("ADM-01")
    audit = (await client.get("/audit")).json()["items"]
    row, = [item for item in audit if item["event"] == "licence_review_rejected"]
    assert row["review_id"] == "LC-55120" and row["actor_id"] == "ADM-02"


async def test_uncertain_fields_and_expiry_boundary(monkeypatch):
    raw = (FIXTURES / "01_prior_reference.jpg").read_bytes()
    fixture = licence_documents.LicenceDocument(
        raw, sha256(raw).hexdigest(), licence_documents.SYNTHETIC_LICENCE_VERSION)
    for lines in ([], ["TEST-RD-731"], ["TEST-RD-731", "2026-02-30"],
                  ["TEST-RD-731", "TEST-RD-642", "2026-12-31"]):
        monkeypatch.setattr(licence_documents, "recognize", lambda _: lines)
        assert licence_documents.evaluate(fixture) == {"status": "unreadable"}
    monkeypatch.setattr(licence_documents, "recognize", lambda _: None)
    assert licence_documents.evaluate(fixture) == {"status": "ocr_unavailable"}
    same = {"status": "readable", "licence_token": "fixture", "expiry": "2026-12-31"}
    findings = {"current": same, "prior": same}
    assert compliance.compare(findings, review_date=date(2026, 12, 31))["expired"] is False
    assert compliance.compare(findings, review_date=date(2027, 1, 1))["expired"] is True


@pytest.mark.skipif(os.environ.get("COPILOT_VERIFY_LITEPARSE_OCR") != "1", reason="Requires LiteParse and the locally provisioned OCRia-nano model")
async def test_liteparse_end_to_end(review_access):
    client, _, login = review_access
    await login()
    missing = "missing_or_unreadable_evidence"
    for reference, expected in (("LC-55120", ["identifier_changed"]), ("LC-55122", [missing, "expired"]),
                                ("LC-55123", [missing])):
        response = await client.get("/compliance/" + reference)
        assert response.status_code == 200
        result = response.json()
        assert result["issues"] == expected
        assert "ocr_unavailable" not in result["document_status"].values()
    matching = await client.get("/compliance/LC-55121")
    assert matching.json()["disposition"] == "checks_passed"
    assert matching.json()["current_expiry"] == "2030-01-14"
    assert matching.json()["prior_expiry"] == "2025-01-14"


async def test_ridedesk_compliance(review_access, offline_ocr, request_headers):
    client, _, login = review_access
    await login()
    payload = {"record_id": "LC-55120", "question": "Do the two documents agree?"}
    result = (await client.post("/ridedesk/chat", headers=request_headers, json=payload)).json()
    assert (result["coordinator"], result["specialist"]) == ("support", "compliance")
    assert "identifier changed" in result["answer"] and "DOC-" not in str(result)
