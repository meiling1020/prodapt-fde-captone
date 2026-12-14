"""Assigned Admins can read synthetic licence reviews and masked previews."""

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...agents.compliance import review
from ...database import get_db
from ...models import Account, DriverReview, Role
from ...security.access import COOKIE, current_account, digest, permissions, session_account
from ...security.privacy import PrivacyError
from ...tools.licence_documents import load_document, preview

router = APIRouter(prefix="/compliance")


def compliance_admin(account: Account = Depends(current_account)):
    if account.role != Role.ADMIN or "compliance" not in permissions(account):
        raise HTTPException(403, "Access denied")
    return account


@router.get("")
def assigned_reviews(account: Account = Depends(compliance_admin), db: Session = Depends(get_db)):
    rows = db.execute(select(DriverReview.id, DriverReview.document_count)
                      .where(DriverReview.assigned_to == account.id).order_by(DriverReview.id))
    return {"items": [{"review_id": ref, "document_count": count} for ref, count in rows]}


@router.get("/{review_id}", dependencies=[Depends(compliance_admin)])
async def licence_review(review_id: str, request: Request):
    return await review(request.app.state.engine, request.cookies[COOKIE], review_id)


@router.get("/{review_id}/documents/{document_id}/preview")
def masked_preview(review_id: str, document_id: str, request: Request, account: Account = Depends(compliance_admin),
                   db: Session = Depends(get_db)):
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
                or load_document(db, review_id, document_id)[1] != original[1]):
            raise PermissionError
        return Response(masked, media_type="image/png")
    except (PermissionError, PrivacyError):
        raise HTTPException(404, "Document unavailable") from None
