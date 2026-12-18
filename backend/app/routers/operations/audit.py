"""Read the shared audit feed through the explicit Admin audit grant."""

from datetime import date, datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ...database import get_db
from ...models import Account, Role
from ...security.access import current_account, permissions
from ...services.audit import audit_feed, audit_metrics, city_metrics, record_access_denial
from ...services.operations.metrics import management_sources
from ...services.operations.windows import Window
from ...ticket_ids import TICKET_ID_PATTERN

router = APIRouter()


def audit_account(account: Account = Depends(current_account), db: Session = Depends(get_db)) -> Account:
    if account.role != Role.ADMIN or "audit" not in permissions(account):
        record_access_denial(db, "audit", "permission_required", account.id)
        raise HTTPException(403, "Access denied")
    return account


@router.get("/audit", dependencies=[Depends(audit_account)])
def read_audit(limit: int = Query(default=50, ge=1, le=100),
               ticket_id: str | None = Query(default=None, pattern=TICKET_ID_PATTERN),
               area: str | None = Query(None, max_length=32),
               actor_id: str | None = Query(None, max_length=64),
               event: str | None = Query(None, max_length=80),
               outcome: str | None = Query(None, max_length=48),
               day: date | None = None, local_day: bool = False,
               source: Literal["access", "action", "trace"] | None = None,
               include_metrics: bool = True, window: Window = "all", db: Session = Depends(get_db)):
    items = audit_feed(db, limit, ticket_id, area=area, actor_id=actor_id, event=event,
                       outcome=outcome, day=day.isoformat() if day else None, local_day=local_day, source=source)
    if not include_metrics:
        return {"items": items, "ticket_id": ticket_id}
    if region := db.info.get("region"):
        cities = city_metrics(db, window, datetime.now(timezone.utc))
        return {"items": items, "metrics": {"cities": [row for row in cities if row["city"] == region]}}
    return {"items": items, "metrics": audit_metrics(db, window)}


@router.get("/audit/metric-sources", dependencies=[Depends(audit_account)])
def read_metric_sources(window: Window = "24h", db: Session = Depends(get_db)):
    db.connection().exec_driver_sql("BEGIN")
    return management_sources(db, window, datetime.now(timezone.utc))
