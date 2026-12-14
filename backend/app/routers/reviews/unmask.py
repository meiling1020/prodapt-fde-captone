"""Transient reveals of approved synthetic evidence for assigned reviewers."""

from base64 import b64encode
from datetime import datetime, timezone
from typing import Literal

from anyio import to_thread
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, StrictBool
from sqlalchemy.orm import Session

from ...models import DriverReview, ReportOriginal, RestrictedSampleContact, RevealAudit, Role, Ticket
from ...security.access import COOKIE, digest, permissions, session_account
from ...security.privacy import PrivacyError
from ...tools.licence_documents import SYNTHETIC_LICENCE_VERSION, evidence_records, load_document, read_fields
from ..auth import require_same_origin

router = APIRouter()

class Reveal(BaseModel):
    model_config = ConfigDict(extra="forbid")

    field: Literal["phone", "licence"]
    purpose: Literal["verify_contact", "verify_licence"]
    include_image: StrictBool = False


def authorised(db, token, ref, field, include_image):
    actor = session_account(db, token)
    if actor.role != Role.ADMIN or f"{field}_unmask" not in permissions(actor):
        raise HTTPException(403, "Reveal unavailable")
    if field == "phone":
        ticket = db.get(Ticket, ref)
        if not ticket or ticket.deleted_at or ticket.access_label != "safety" or ticket.assigned_to != actor.id:
            raise HTTPException(404, "Reveal unavailable")
        if not db.get(ReportOriginal, ref):
            raise HTTPException(404, "Reveal unavailable")
    else:
        review = db.get(DriverReview, ref)
        if not review or review.assigned_to != actor.id:
            raise HTTPException(404, "Reveal unavailable")
        if include_image and review.evidence_version != SYNTHETIC_LICENCE_VERSION:
            raise HTTPException(404, "Reveal unavailable")
    return actor


@router.post("/review/{ref}/reveal", dependencies=[Depends(require_same_origin)])
async def reveal(ref: str, body: Reveal, request: Request, response: Response):
    engine, token = request.app.state.engine, digest(request.cookies.get(COOKIE, ""))
    actor_id, safe_ref, outcome = None, None, "denied"
    try:
        with Session(engine) as db:
            actor_id = session_account(db, token).id
            # A direct API call without the browser's same-origin context is denied.
            if (request.headers.get("sec-fetch-site") != "same-origin"
                    or (body.include_image and body.field != "licence")
                    or body.purpose != ("verify_contact" if body.field == "phone" else "verify_licence")):
                raise HTTPException(403, "Reveal unavailable")
            authorised(db, token, ref, body.field, body.include_image)
            safe_ref = ref
            if body.field == "licence":
                document_id = current_document(db, ref)
                document = load_document(db, ref, document_id)
        if body.field == "licence":
            fields = await to_thread.run_sync(read_fields, document)
            value = fields.get("identifier")
            if value is None and not body.include_image:
                raise HTTPException(409, "Reveal unavailable")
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
            elif (
                current_document(db, ref) != document_id or load_document(db, ref, document_id)[1] != document[1]
            ):
                raise HTTPException(404, "Reveal unavailable")
            db.add(entry(actor_id, safe_ref, body, "revealed" if value is not None else "unavailable"))
            if body.include_image:
                db.add(entry(actor_id, safe_ref, body, "revealed", "licence_image"))
        outcome = "revealed"
        response.headers["Cache-Control"] = "no-store"
        result = {"value": value}
        if body.include_image:
            # Keep the current synthetic image in this audited response. There is no original-image URL.
            result["image_png_base64"] = b64encode(document[0]).decode("ascii")
        return result
    except (PermissionError, PrivacyError):
        raise HTTPException(404, "Reveal unavailable") from None
    finally:
        if outcome == "denied":
            with Session(engine) as db, db.begin():
                db.add(entry(actor_id, safe_ref, body, "denied"))
                if body.include_image and body.field == "licence":
                    db.add(entry(actor_id, safe_ref, body, "denied", "licence_image"))


def current_document(db, ref):
    current = [doc for doc, slot, _ in evidence_records(db, ref) if slot == "current"]
    if len(current) != 1:
        raise HTTPException(404, "Reveal unavailable")
    return current[0]


def entry(actor, ref, body, outcome, field=None):
    return RevealAudit(actor_id=actor, resource_ref=ref, field=field or body.field,
                       purpose=body.purpose, outcome=outcome,
                       occurred_at=datetime.now(timezone.utc).isoformat())
