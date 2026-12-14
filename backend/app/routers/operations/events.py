"""Bounded machine-to-machine stream. Human sessions cannot submit event batches."""

import os
import secrets
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.exc import SQLAlchemyError

from ...services.operations.ingest import Importer, drain

router = APIRouter()


class Batch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: Literal["v4"]
    source: Literal["points", "alerts", "payments"]
    records: list[dict] = Field(min_length=1, max_length=250)


@router.post("/events")
def receive(batch: Batch, request: Request):
    # Leave streaming disabled until a separate ingestion secret is configured.
    token = os.environ.get("COPILOT_INGEST_TOKEN", "")
    supplied = request.headers.get("authorization", "")
    if len(token) < 32 or not secrets.compare_digest(supplied.encode(), f"Bearer {token}".encode()):
        raise HTTPException(401, "Ingestion identity required")
    importer = Importer(request.app.state.engine)
    try:
        if batch.source != "alerts":
            importer.load_links({r["trip_id"] for r in batch.records if isinstance(r.get("trip_id"), str)})
        counts = importer.ingest(batch.source, batch.records)
        drain(importer.engine)
        return counts
    except SQLAlchemyError:
        raise HTTPException(503, "Storage unavailable. Replay the batch.") from None
