"""Read the shared audit feed through the explicit Admin audit grant."""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ...database import get_db
from ...models import Account, Role
from ...security.access import current_account, permissions
from ...services.audit import audit_feed, record_access_denial

router = APIRouter()


@router.get("/audit")
def read_audit(limit: int = Query(default=50, ge=1, le=100),
               account: Account = Depends(current_account), db: Session = Depends(get_db)):
    if account.role != Role.ADMIN or "audit" not in permissions(account):
        record_access_denial(db, "audit", "permission_required", account.id)
        raise HTTPException(403, "Access denied")
    return {"items": audit_feed(db, limit)}
