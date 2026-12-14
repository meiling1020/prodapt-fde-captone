"""Event intake and protected incident reads for the Support workbench."""

import os
import secrets
from time import monotonic
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ...database import get_db
from ...models import Account, Role
from ...security.access import current_account, permissions
from ...services.audit import store_traces, trace_event
from ...services.evidence.geography import coarse_zone
from ...services.operations.incidents import RULES, correlate
from ...services.operations.ingest import Importer, drain
from ...services.operations.payments import reconcile

router = APIRouter()


CITIES = ("Bengaluru", "NYC")
SERVICES = {service for service, _ in RULES.values()}


class Batch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: Literal["v4"]
    source: Literal["points", "alerts", "payments"]
    records: list[dict] = Field(min_length=1, max_length=250)


@router.post("/events")
def receive(batch: Batch, request: Request):
    # Streaming needs its own configured ingestion secret. Human sessions cannot submit batches.
    token = os.environ.get("COPILOT_INGEST_TOKEN", "")
    supplied = request.headers.get("authorization", "")
    if len(token) < 32 or not secrets.compare_digest(supplied.encode(), f"Bearer {token}".encode()):
        raise HTTPException(401, "Ingestion identity required")
    importer = Importer(request.app.state.engine)
    started = monotonic()
    try:
        if batch.source != "alerts":
            importer.load_links({r["trip_id"] for r in batch.records if isinstance(r.get("trip_id"), str)})
        counts = importer.ingest(batch.source, batch.records)
        drain(importer.engine)
        store_traces(importer.engine, [trace_event("event_ingestion", "rejected_records" if counts["rejected"] else "processed",
                                                   duration_ms=round((monotonic() - started) * 1000))])
        return counts
    except SQLAlchemyError:
        store_traces(importer.engine, [trace_event("event_ingestion", "error", duration_ms=round((monotonic() - started) * 1000))])
        raise HTTPException(503, "Storage unavailable. Replay the batch.") from None


def require_support(account: Account = Depends(current_account)):
    # Admin incident assignments are not available yet.
    if account.role != Role.SUPPORT or "support" not in permissions(account):
        raise HTTPException(403, "Access denied")


@router.get("/incidents", dependencies=[Depends(require_support)])
def incident_list(city: Literal["Bengaluru", "NYC"] | None = None, db: Session = Depends(get_db)):
    # Correlation includes member references internally. Project aggregates explicitly.
    traces = []
    incidents = [item for item in reversed(correlate(db, record=False, traces=traces))
                 if item.city in CITIES and (city is None or item.city == city)]
    store_traces(db.get_bind(), traces)
    return {"has_more": len(incidents) > 50, "items": [{
        "incident_id": item.incident_id, "city": item.city,
        "service": item.service if item.service in SERVICES else "other",
        "start": item.start, "end": item.end,
        "zones": [zone for group in item.zones if (zone := coarse_zone(db, item.city, group.zone))],
        "alert_count": item.alert_count, "ticket_count": item.ticket_count,
        "ranked_causes": item.ranked_causes, "uncertainty": item.uncertainty,
    } for item in incidents[:50]]}


@router.get("/incidents/{incident_id}/payments", dependencies=[Depends(require_support)])
def incident_payments(incident_id: str, db: Session = Depends(get_db)):
    key = os.environ.get("COPILOT_PAYMENT_TOKEN_KEY", "").encode()
    if len(key) < 32:
        raise HTTPException(503, "Payment evidence unavailable")
    # The caller cannot widen the incident window or select arbitrary trips.
    traces = []
    incident = next((item for item in correlate(db, traces=traces)
                     if item.incident_id == incident_id and item.service == "payments"), None)
    if not incident:
        raise HTTPException(404, "Record unavailable")
    result = reconcile(db, key, incident)
    db.commit()  # Keep the same opaque rider alias on the next authorised read.
    store_traces(db.get_bind(), traces)
    return result
