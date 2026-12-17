"""Publish synthetic evidence for the browser checks in its temporary database."""

import json
import os
from datetime import timedelta

from sqlalchemy.orm import Session

from app.database import open_database
from app.models import Account, DriverEarning, Role, Ticket
from app.security.access import PASSWORDS
from app.seeds.demo import seed, seed_workbench
from app.services.operations.ingest import Importer, drain
from app.settings import SAMPLE_DIR
from scripts.datasets.operations_data import START, bengaluru


def main():
    engine = open_database()
    try:
        with Session(engine) as db, db.begin():
            seed(db)
            seed_workbench(db, examples={"TKT-810": {
                "rider_id": "R-810", "type": "lost_item", "description": "I left my green backpack behind.",
                "reported_at": "2026-12-12T08:22:00Z",
            }})
            db.get(Ticket, "TKT-810").assigned_to = None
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
                       occurred_at=START.isoformat(), error_family="timeout_retry"),
                  dict(event_id="earlier-alert", city="Bengaluru", service="pricing", zone="B",
                       occurred_at=(START - timedelta(hours=2)).isoformat(), error_family="multiplier_spike")]
        tickets = [dict(ticket_id=f"demo-pricing-B-ticket-{i}", trip_id=trip.trip_id, bitext_row=0,
                        channel="ticket", city="Bengaluru", zone="B", service="pricing",
                        error_family="multiplier_spike", text="The price jumped after booking.",
                        occurred_at=(START - timedelta(hours=2) + timedelta(seconds=i)).isoformat())
                   for i in range(21)]
        news = [dict(event_id="a" * 64, city="Bengaluru", service="payments",
                     error_family="timeout_retry", occurred_at=(START + timedelta(minutes=5)).isoformat(),
                     sample_headline="Payment disruption reported across Bengaluru"),
                dict(event_id="b" * 64, city="Bengaluru", service="maps",
                     error_family="route_offset", occurred_at=(START - timedelta(hours=4)).isoformat())]
        # Two different successful charges for one obligation leave one unresolved amount.
        payments = [dict(event_id=f"fixture-event-{i}", payment_id=f"fixture-charge-{i}",
                         obligation="fixture-obligation", trip_id=trip.trip_id, currency="INR",
                         amount="380", status="settled",
                         occurred_at=(START + timedelta(seconds=i)).isoformat()) for i in (1, 2)]
        for source, rows in (("trips", [trip.model_dump(mode="json")]), ("traces", [trace]),
                             ("points", points), ("disputes", [case]), ("alerts", alerts),
                             ("tickets", tickets), ("payments", payments), ("incident_news", news)):
            assert loader.ingest(source, rows)["accepted"] == len(rows)
        drain(engine)
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
