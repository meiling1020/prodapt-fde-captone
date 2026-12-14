"""Read the shared audit feed through the explicit Admin audit grant."""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ...database import get_db
from ...models import Account, Role
from ...security.access import current_account, permissions
from ...services.audit import audit_feed, audit_metrics, record_access_denial
from ...ticket_ids import TICKET_ID_PATTERN

router = APIRouter()


@router.get("/audit")
def read_audit(limit: int = Query(default=50, ge=1, le=100),
               ticket_id: str | None = Query(default=None, pattern=TICKET_ID_PATTERN),
               account: Account = Depends(current_account), db: Session = Depends(get_db)):
    if account.role != Role.ADMIN or "audit" not in permissions(account):
        record_access_denial(db, "audit", "permission_required", account.id)
        raise HTTPException(403, "Access denied")
    return {"items": audit_feed(db, limit, ticket_id), "metrics": audit_metrics(db)}
