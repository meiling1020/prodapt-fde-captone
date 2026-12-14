"""Verify licensed-document isolation, protected OCR and review outcomes."""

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
from app.models import Account, DriverLicence, DriverReview, Role, ToolAudit
from app.security.access import COOKIE, PASSWORDS
from app.seeds.licences import seed_licences
from app.settings import SAMPLE_DIR
from app.tools import licence_documents
from app.tools.mcp_server import connect

pytestmark = pytest.mark.anyio
REVIEW = "/compliance/LC-55120"
PREVIEW = REVIEW + "/documents/DOC-C01-current/preview"


@pytest.fixture
async def review_access(access, monkeypatch, request_headers):
    client, engine, _ = access
    password = secrets.token_urlsafe()
    monkeypatch.setattr(compliance, "issuing_date", lambda: date(2026, 12, 13))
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
def offline_ocr(review_access, monkeypatch):
    _, engine, _ = review_access
    # Match the crop to its fixture without relying on filename or OCR execution order.
    with Session(engine) as db:
        digests = {}
        for item in db.scalars(select(DriverLicence)):
            with Image.open(BytesIO(item.image)) as image:
                crop = BytesIO()
                image.crop(licence_documents.TEXT_REGION).save(crop, format="PNG")
            digests[sha256(crop.getvalue()).hexdigest()] = item.id

    def recognize(crop):
        ref = digests[sha256(crop).hexdigest()]
        if ref == "DOC-C04-current":
            return ["UNREADABLE-MARKER"]
        slot = "A" if ref.endswith("prior") or not ref.startswith("DOC-C01") else "B"
        expiry = "2020-01-01" if ref == "DOC-C03-current" else "2028-12-31"
        return [f"## LICENCE: DEMOFIXTURE{slot} **EXPIRES: {expiry}**"]

    monkeypatch.setattr(licence_documents, "recognize", recognize)


async def test_assigned_ocr_findings_and_no_enforcement(review_access, offline_ocr, caplog):
    client, engine, login = review_access
    await login()
    response = await client.get("/compliance")
    assert response.status_code == 200 and len(response.json()["items"]) == 4
    for ref, disposition, expired, changed, issue in (
        ("LC-55120", "needs_review", False, True, "identifier_changed"),
        ("LC-55121", "checks_passed", False, False, None),
        ("LC-55122", "needs_review", True, False, "expired"),
        ("LC-55123", "needs_review", None, None, "missing_or_unreadable_evidence"),
    ):
        response = await client.get(f"/compliance/{ref}")
        assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
        result = response.json()
        assert (result["disposition"], result["expired"], result["identifier_changed"]) == (disposition, expired, changed)
        assert result["issues"] == ([issue] if issue else [])
        assert {item["slot"] for item in result["evidence"]} == {"prior", "current"}
        assert not any(marker in response.text + caplog.text for marker in (
            "DEMOFIXTURE", "UNREADABLE-MARKER", "LICENCE-", "D-55120", "suspend"))
    with Session(engine) as db:
        assert len(db.scalars(select(DriverReview)).all()) == 4
        audits = db.scalars(select(ToolAudit)).all()
        assert len(audits) == 12 and all(a.allowed for a in audits)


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
        # Replacing all protected pixels must produce the same preview, including its labels.
        changed = BytesIO()
        original.paste("red", (560, 48, 800, 320))
        original.paste("blue", (0, 80, 560, 320))
        original.save(changed, format="PNG")
        source = changed.getvalue()
        assert licence_documents.preview((source, sha256(source).hexdigest())) == response.content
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


async def test_uncertain_fields_and_expiry_boundary(monkeypatch):
    raw = (SAMPLE_DIR / "licences" / "LC-55121-matching-prior.png").read_bytes()
    fixture = raw, sha256(raw).hexdigest()
    for lines in ([], ["LICENCE: DEMOBOUNDARY"],
                  ["LICENCE: DEMOBOUNDARY", "EXPIRES: 2026-02-30"],
                  ["LICENCE: DEMOBOUNDARY", "LICENCE: DEMOAMBIGUOUS", "EXPIRES: 2026-12-31"]):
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
    for reference, expected in (("LC-55120", "identifier_changed"), ("LC-55122", "expired"),
                                ("LC-55123", "missing_or_unreadable_evidence")):
        response = await client.get("/compliance/" + reference)
        assert response.status_code == 200
        result = response.json()
        assert result["issues"] == [expected]
        assert "ocr_unavailable" not in result["document_status"].values()
    matching = await client.get("/compliance/LC-55121")
    assert matching.json()["disposition"] == "checks_passed"
