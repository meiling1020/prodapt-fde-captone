"""Convert published routing events to Workbench references, retaining replay fingerprints."""

import argparse
import sqlite3
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import open_database
from app.models import SourceEvent, StoredTrip
from app.services.operations.ingest import INCIDENT_CATEGORIES, Ticket, workbench_payload
from app.settings import CAPSTONE_DIR, DatabaseSettings


def migrate(engine):
    with Session(engine) as db, db.begin():
        db.connection().exec_driver_sql("BEGIN IMMEDIATE")
        payload = SourceEvent.payload
        rows = db.scalars(select(SourceEvent).where(
            SourceEvent.source == "tickets", SourceEvent.processed_at.is_not(None),
            payload["service"].as_string().in_(INCIDENT_CATEGORIES),
            payload["access_label"].as_string().is_(None),
            payload["workbench_id"].as_string().is_(None),
        ).order_by(SourceEvent.event_time, SourceEvent.reference)).all()
        for event in rows:
            item = Ticket.model_validate(event.payload)
            trip = db.get(StoredTrip, item.trip_id)
            if not trip or event.trip_id != item.trip_id or item.ticket_id != event.reference:
                raise ValueError("Unverified trip or source reference. Migration rolled back.")
            event.payload = workbench_payload(db, item, trip)
        return len(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=CAPSTONE_DIR / DatabaseSettings().database_path)
    args = parser.parse_args()
    path = args.database.resolve(strict=True)
    backup = path.with_suffix(".before-incident-workbench.sqlite3")
    if not backup.exists():
        backup.touch(mode=0o600, exist_ok=False)
        with sqlite3.connect(path) as src, sqlite3.connect(backup) as dest:
            src.backup(dest)
    engine = open_database(path)
    try:
        print("Migrated", migrate(engine), "incident tickets")
    finally:
        engine.dispose()
