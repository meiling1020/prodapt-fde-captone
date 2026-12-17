"""Assigned Admins can read and decide synthetic licence reviews."""

from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...agents import compliance
from ...database import get_db
from ...models import Account, DriverReview, LicenceApproval, LicenceRejection, Role
from ...security.access import COOKIE, current_account, digest, permissions, session_account
from ...security.privacy import PrivacyError
from ...security.regions import includes_licence_reviews
from ...tools.licence_documents import load_document, preview
from ...tools.mcp_server import binding
from ..auth import require_same_origin

router = APIRouter(prefix="/compliance")


def compliance_admin(account: Account = Depends(current_account)):
    if account.role != Role.ADMIN or "compliance" not in permissions(account):
        raise HTTPException(403, "Access denied")
    return account


def local_compliance_admin(request: Request, account: Account = Depends(compliance_admin)):
    if not includes_licence_reviews(request.state.region):
        raise HTTPException(404, "Compliance review unavailable")
    return account


@router.get("")
def assigned_reviews(account: Account = Depends(compliance_admin), db: Session = Depends(get_db)):
    if not includes_licence_reviews(db.info.get("region")):
        return {"items": []}
    rows = db.execute(select(DriverReview.id, DriverReview.document_count)
                      .where(DriverReview.assigned_to == account.id).order_by(DriverReview.id))
    return {"items": [{"review_id": ref, "document_count": count} for ref, count in rows]}


@router.get("/{review_id}", dependencies=[Depends(local_compliance_admin)])
async def licence_review(review_id: str, request: Request):
    engine = request.app.state.engine
    result = await compliance.review(engine, request.cookies[COOKIE], review_id)
    with Session(engine) as db:
        approval, rejection = review_decisions(db, review_id, result["evidence_version"])
        return dict(result, approval=decision_view(approval) if approval else None,
                    rejection=decision_view(rejection) if rejection else None)


class DecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    evidence_version: str = Field(pattern=r"^[a-f0-9]{64}$")


def review_decisions(db, review_id, version):
    approval = db.scalar(select(LicenceApproval).where(
        LicenceApproval.review_id == review_id, LicenceApproval.evidence_version == version))
    rejection = db.scalar(select(LicenceRejection).where(
        LicenceRejection.review_id == review_id, LicenceRejection.evidence_version == version))
    return approval, rejection


def decision_view(recorded):
    if isinstance(recorded, LicenceRejection):
        return {"rejected_by": recorded.rejected_by, "rejected_at": recorded.rejected_at}
    return {"approved_by": recorded.approved_by, "approved_at": recorded.approved_at}


@router.post("/{review_id}/{decision}", dependencies=[Depends(require_same_origin), Depends(local_compliance_admin)])
async def decide_licence(review_id: str, decision: Literal["approve", "reject"], body: DecisionRequest,
                         request: Request):
    engine, token = request.app.state.engine, request.cookies[COOKIE]
    # Approval requires passing checks. A reviewer can reject the evidence regardless of the OCR outcome.
    result = await compliance.review(engine, token, review_id) if decision == "approve" else None
    try:
        with Session(engine) as db, db.begin():
            db.connection().exec_driver_sql("BEGIN IMMEDIATE")
            actor = session_account(db, digest(token))
            scope = binding(db, actor, "driver_compliance", "licence_review", review_id)
            if (scope.evidence_version != body.evidence_version
                    or (result is not None and result["evidence_version"] != scope.evidence_version)):
                raise HTTPException(409, "Licence evidence changed. Reopen the review.")
            # One write lock protects both decisions. A retry returns the same record.
            approval, rejection = review_decisions(db, review_id, scope.evidence_version)
            recorded, opposite = (approval, rejection) if decision == "approve" else (rejection, approval)
            if recorded:
                return decision_view(recorded)
            if opposite:
                raise HTTPException(409, "A decision is already recorded for this licence evidence.")
            decided_at = datetime.now(timezone.utc).isoformat()
            if result is not None:
                # Compare against the same issuing date source used for the OCR review.
                if (result["disposition"] != "checks_passed"
                        or result["review_date"] != compliance.issuing_date().isoformat()):
                    raise HTTPException(409, "Licence checks must pass before approval.")
                recorded = LicenceApproval(review_id=review_id, evidence_version=scope.evidence_version,
                                           approved_by=actor.id, approved_at=decided_at)
            else:
                recorded = LicenceRejection(review_id=review_id, evidence_version=scope.evidence_version,
                                            rejected_by=actor.id, rejected_at=decided_at)
            db.add(recorded)
            return decision_view(recorded)
    except PermissionError:
        raise HTTPException(404, "Compliance review unavailable") from None


@router.get("/{review_id}/documents/{document_id}/preview")
def masked_preview(review_id: str, document_id: str, request: Request,
                   account: Account = Depends(local_compliance_admin), db: Session = Depends(get_db)):
    assignment = db.get(DriverReview, review_id)
    if not assignment or assignment.assigned_to != account.id:
        raise HTTPException(404, "Document unavailable")
    try:
        # Never serve the restricted source image, even to a compliance reviewer.
        original = load_document(db, review_id, document_id)
        db.rollback()
        masked = preview(original)
        live = session_account(db, digest(request.cookies[COOKIE]))
        assignment = db.get(DriverReview, review_id)
        if (live.role != Role.ADMIN or "compliance" not in permissions(live) or not assignment
                or assignment.assigned_to != live.id
                or load_document(db, review_id, document_id) != original):
            raise PermissionError
        return Response(masked, media_type="image/png")
    except (PermissionError, PrivacyError):
        raise HTTPException(404, "Document unavailable") from None
