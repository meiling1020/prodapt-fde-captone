"""Publish synthetic evidence for the browser checks in its temporary database."""

import json
import os
from datetime import timedelta

from sqlalchemy.orm import Session

from app.database import open_database
from app.models import Account, DriverEarning, Role
from app.security.access import PASSWORDS
from app.seeds.demo import seed
from app.services.operations.ingest import Importer, drain
from app.services.tickets.intake import SAMPLE_DIR
from scripts.generate_data import START, bengaluru


def main():
    engine = open_database()
    try:
        with Session(engine) as db, db.begin():
            seed(db)
            for key, role, variable, grants in (
                ("OP-02", Role.SUPPORT, "COPILOT_SECOND_SUPPORT_PASSWORD", []),
                ("ADM-03", Role.ADMIN, "COPILOT_SECOND_ADMIN_PASSWORD", ["trust_and_safety_lead"]),
            ):
                db.add(Account(id=key, role=role, grants=grants,
                               password_hash=PASSWORDS.hash(os.environ[variable])))
            # Cover both a second entry for one trip and a trip without a recorded payout.
            db.add(DriverEarning(id="E-401B", trip_id="T-401", amount_minor=1250, currency="INR"))
        driver_sample = json.loads((SAMPLE_DIR / "driver_records.json").read_text(encoding="utf-8"))
        driver_trip = dict(driver_sample["trips"][0], trip_id="T-405")
        assert Importer(engine, driver_sample["anchors"]).ingest("trips", [driver_trip])["accepted"] == 1
        trip = next(bengaluru())
        loader = Importer(engine, {"A": (12.95, 77.58), "B": (12.97, 77.59)})
        trace = dict(trip_id=trip.trip_id, interval_seconds=60, expected=11,
                     planned_metres=2200, planned_seconds=600)
        # A single jump makes the measured distance unsuitable for a refund.
        points = [dict(trip_id=trip.trip_id, sequence=i, lon=77.58,
                       lat=13.25 if i == 5 else 12.95 + i * .002,
                       occurred_at=(trip.pickup_time + timedelta(seconds=i * 60)).isoformat())
                  for i in range(11)]
        case = dict(ticket_id="TKT-301", trip_id=trip.trip_id, type="fare_dispute", assigned_to="OP-01",
                    description="Review this fare", access_label="support", evidence_version="v1")
        alerts = [dict(event_id="fixture-alert", city="Bengaluru", service="payments", zone="A",
                       occurred_at=START.isoformat(), error_family="timeout_retry")]
        # Two different successful charges for one obligation leave one unresolved amount.
        payments = [dict(event_id=f"fixture-event-{i}", payment_id=f"fixture-charge-{i}",
                         obligation="fixture-obligation", trip_id=trip.trip_id, currency="INR",
                         amount="380", status="settled",
                         occurred_at=(START + timedelta(seconds=i)).isoformat()) for i in (1, 2)]
        for source, rows in (("trips", [trip.model_dump(mode="json")]), ("traces", [trace]),
                             ("points", points), ("disputes", [case]), ("alerts", alerts),
                             ("payments", payments)):
            assert loader.ingest(source, rows)["accepted"] == len(rows)
        drain(engine)
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
