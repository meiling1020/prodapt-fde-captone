"""Transient reveals of approved synthetic evidence for assigned reviewers."""

from base64 import b64encode
from datetime import datetime, timezone
from typing import Literal

from anyio import to_thread
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, StrictBool
from sqlalchemy.orm import Session

from ...models import DriverReview, ReportOriginal, RestrictedSampleContact, RevealAudit, Role, SafetyQueueItem, Ticket
from ...security.access import COOKIE, digest, permissions, session_account
from ...security.privacy import PrivacyError
from ...security.regions import check_ticket, includes_licence_reviews
from ...tools.licence_documents import (SUPPORTED_LICENCE_VERSIONS, evidence_records, load_document,
                                       read_fields, revealed_png)
from ..auth import require_same_origin

router = APIRouter()
LICENCE_IMAGES = {
    "current": ("image_png_base64", "licence_image"),
    "prior": ("previous_image_png_base64", "licence_previous_image"),
}
PREVIOUS_OCR_AUDIT = "licence_previous_ocr"
REVEAL_PURPOSES = {"phone": "verify_contact", "licence": "verify_licence", "statement": "review_safety_report"}

class Reveal(BaseModel):
    model_config = ConfigDict(extra="forbid")

    field: Literal["phone", "licence", "statement"]
    purpose: Literal["verify_contact", "verify_licence", "review_safety_report"]
    include_image: StrictBool = False
    include_previous: StrictBool = False


def authorised(db, token, ref, field, include_image):
    actor = session_account(db, token)
    grant = "safety_team" if field == "statement" else f"{field}_unmask"
    if actor.role != Role.ADMIN or grant not in permissions(actor):
        raise HTTPException(403, "Reveal unavailable")
    if field in ("phone", "statement"):
        ticket = db.get(Ticket, ref)
        if not ticket or ticket.deleted_at or ticket.access_label != "safety" or ticket.assigned_to != actor.id:
            raise HTTPException(404, "Reveal unavailable")
        if not db.get(ReportOriginal, ref):
            raise HTTPException(404, "Reveal unavailable")
        if field == "statement" and not db.get(SafetyQueueItem, ref):
            raise HTTPException(404, "Reveal unavailable")
    else:
        review = db.get(DriverReview, ref)
        if not review or review.assigned_to != actor.id:
            raise HTTPException(404, "Reveal unavailable")
        if include_image and review.evidence_version not in SUPPORTED_LICENCE_VERSIONS:
            raise HTTPException(404, "Reveal unavailable")
    return actor


@router.post("/review/{ref}/reveal", dependencies=[Depends(require_same_origin)])
async def reveal(ref: str, body: Reveal, request: Request, response: Response):
    engine, token = request.app.state.engine, digest(request.cookies.get(COOKIE, ""))
    actor_id, safe_ref, outcome = None, None, "denied"
    image_slots = ("current", "prior") if body.include_previous else ("current",)
    images = {}
    scans = {}
    try:
        with Session(engine) as db:
            actor_id = session_account(db, token).id
            # A direct API call without the browser's same-origin context is denied.
            if (request.headers.get("sec-fetch-site") != "same-origin"
                    or (body.include_image and body.field != "licence")
                    or (body.include_previous and not body.include_image)
                    or body.purpose != REVEAL_PURPOSES[body.field]):
                raise HTTPException(403, "Reveal unavailable")
            if body.field != "licence":
                db.info["region"] = request.state.region
                check_ticket(db, ref)
            authorised(db, token, ref, body.field, body.include_image)
            if body.field == "licence" and not includes_licence_reviews(request.state.region):
                raise HTTPException(404, "Reveal unavailable")
            safe_ref = ref
            if body.field == "licence":
                documents = licence_documents(db, ref, image_slots)
                if not documents:
                    raise HTTPException(404, "Reveal unavailable")
        if body.field == "licence":
            for slot, (_, document) in documents.items():
                fields = await to_thread.run_sync(read_fields, document)
                # Return only the parsed fields permitted in the temporary reveal.
                scans[slot] = {key: fields[key] for key in ("status", "identifier", "expiry") if key in fields}
            value = scans.get("current", {}).get("identifier")
            if value is None and not body.include_image:
                raise HTTPException(409, "Reveal unavailable")
            if body.include_image:
                for slot, (_, document) in documents.items():
                    images[slot] = await to_thread.run_sync(revealed_png, document)
        with Session(engine) as db, db.begin():
            db.connection().exec_driver_sql("BEGIN IMMEDIATE")
            # Recheck grants and evidence after OCR. Commit the audit before returning the value.
            authorised(db, token, ref, body.field, body.include_image)
            if body.field == "phone":
                # Read the restricted fixture only after confirming live access, in the audit transaction.
                contact = db.get(RestrictedSampleContact, ref)
                if contact is None:
                    raise HTTPException(404, "Reveal unavailable")
                value = contact.phone
            elif body.field == "statement":
                value = db.get(ReportOriginal, ref).description
            elif licence_documents(db, ref, image_slots) != documents:
                # A change to either document invalidates the entire reveal.
                raise HTTPException(404, "Reveal unavailable")
            db.add(entry(actor_id, safe_ref, body, "revealed" if value is not None else "unavailable"))
            for slot in images:
                db.add(entry(actor_id, safe_ref, body, "revealed", LICENCE_IMAGES[slot][1]))
            if previous := scans.get("prior"):
                previous_outcome = "revealed" if previous.get("identifier") else "unavailable"
                db.add(entry(actor_id, safe_ref, body, previous_outcome, PREVIOUS_OCR_AUDIT))
        outcome = "revealed"
        response.headers["Cache-Control"] = "no-store"
        result = {"value": value}
        for slot, image in images.items():
            result[LICENCE_IMAGES[slot][0]] = b64encode(image).decode("ascii")
        if images:
            result["ocr"] = scans
        return result
    except (PermissionError, PrivacyError):
        raise HTTPException(404, "Reveal unavailable") from None
    finally:
        if outcome == "denied":
            with Session(engine) as db, db.begin():
                db.add(entry(actor_id, safe_ref, body, "denied"))
                if body.include_image and body.field == "licence":
                    for slot in image_slots:
                        db.add(entry(actor_id, safe_ref, body, "denied", LICENCE_IMAGES[slot][1]))
                    if body.include_previous:
                        db.add(entry(actor_id, safe_ref, body, "denied", PREVIOUS_OCR_AUDIT))


def licence_documents(db, ref, slots):
    # Resolve document IDs from the assigned review, never from the browser.
    return {slot: (document_id, load_document(db, ref, document_id))
            for document_id, slot, _ in evidence_records(db, ref) if slot in slots}


def entry(actor, ref, body, outcome, field=None):
    return RevealAudit(actor_id=actor, resource_ref=ref, field=field or body.field,
                       purpose=body.purpose, outcome=outcome,
                       occurred_at=datetime.now(timezone.utc).isoformat())
