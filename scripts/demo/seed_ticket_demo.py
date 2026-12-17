"""Build a separate, repeatable Workbench demo with five tickets per category."""

import argparse
from collections import Counter
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import open_database
from app.models import Account, SourceEvent, Ticket
from app.seeds import load_sample
from app.seeds.demo import (
    DEMO_ACCOUNTS, seed_admin_trip, seed_base, seed_driver_records, seed_licences,
    seed_suspension, seed_workbench,
)
from app.services.operations.ingest import Importer, TripLink
from app.services.tickets.intake import RiderReport, SAMPLES, owned_report_trip, record_report
from app.settings import CAPSTONE_DIR, DatabaseSettings
from scripts.demo.seed_bengaluru_tickets import CASES as BENGALURU_CASES, seed_bengaluru_tickets
from scripts.demo.seed_incidents import seed_incidents


# Use an existing trip for the payment correction example. The other linked
# reports get independent synthetic trips and payment references.
EXTRA_REPORTS = (
    (121, "fare_dispute", "T-121", "baseline", "The fare looked high. Please check it against the route."),
    (122, "fare_dispute", "T-122", "sparse", "The app lost tracking for part of my ride. Can you check the fare?"),
    (123, "payment", "T-101", "existing", "Can you explain the charge and later adjustment on my receipt?"),
    (124, "payment", "T-124", "failed", "The first payment attempt was declined. Did the payment go through?"),
    (125, "payment", "T-125", "duplicate", "My receipt appears to show two payments for the same ride."),
    (126, "lost_item", "T-126", "standard", "I left my reading glasses in the front passenger seat."),
    (127, "lost_item", "T-127", "standard", "I think my headphones fell between the back seats."),
    (128, "lost_item", None, "standard", "My grey hoodie is missing and I cannot find the trip reference."),
    (129, "route", "T-129", "baseline", "The streets were unfamiliar. Did the trip match the planned route?"),
    (130, "route", "T-130", "sparse", "The route disappeared from the map during my ride."),
    (131, "route", "T-131", "standard", "We took a longer road after leaving the pickup area."),
)
EXPECTED_COUNTS = dict(fare_dispute=5, payment=5, lost_item=5, route=5, safety=5)


def existing_accounts(source: Path) -> list[Account]:
    with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as db:
        rows = db.execute("SELECT id, role, password_hash FROM accounts WHERE active = 1")
        accounts = [Account(id=account_id, role=role, password_hash=password_hash,
                            grants=list(DEMO_ACCOUNTS[account_id].get("grants", [])))
                    for account_id, role, password_hash in rows if account_id in DEMO_ACCOUNTS]
    if {account.id for account in accounts} != DEMO_ACCOUNTS.keys():
        raise ValueError("The source database is missing an active standard demo login.")
    return accounts


def add_payment_examples(db: Session, trip_id: str, scenario: str) -> None:
    trip = db.get(SourceEvent, ("trips", trip_id)).payload
    dropoff = datetime.fromisoformat(trip["dropoff_time"])
    statuses = ("failed",) if scenario == "failed" else ("settled", "settled")
    events = [
        dict(event_id=f"{trip_id}-{status}-{attempt}", payment_id=f"P-{trip_id}-{attempt}",
             obligation=f"O-{trip_id}", trip_id=trip_id, currency=trip["currency"], amount=trip["final_fare"],
             occurred_at=(dropoff + timedelta(minutes=attempt)).isoformat(), status=status)
        for attempt, status in enumerate(statuses, start=1)
    ]
    loader = Importer(db.get_bind())
    # The trip is published in this transaction and invisible to another connection.
    loader.remember("trips", {trip_id: TripLink(**{key: trip[key] for key in TripLink.model_fields})})
    batch = [loader.validate("payments", event) for event in events]
    counts = Counter()
    loader.stage(db, "payments", batch, counts, publish=True)
    if counts["accepted"] != len(events):
        raise ValueError("Conflicting demo payments.")


def add_extra_reports(db: Session) -> None:
    reported_at = datetime.fromisoformat("2026-12-12T10:10:00+00:00")
    for number, category, trip_id, scenario, description in EXTRA_REPORTS:
        report = RiderReport(rider_id="R-101", reported_at=reported_at + timedelta(minutes=number - 121),
                             type=category, trip_id=trip_id, description=description)
        if scenario == "existing" and owned_report_trip(db, trip_id, report.rider_id) is None:
            raise ValueError("Demo rider trip is unavailable.")
        ticket_id, _, _ = record_report(db, report, source_ticket_id=f"TKT-{number}",
                                        verified_rider_trip=scenario == "existing")
        ticket = db.get(Ticket, ticket_id)
        if number == 122:
            ticket.assigned_to = "ADM-01"
        if trip_id and scenario != "existing":
            example = load_sample("fare.json")
            if scenario == "baseline":
                example["trace"]["planned_metres"] = 13000
            if scenario == "sparse":
                # Keep the final scheduled point so route review reaches the coverage check.
                points = example["points"]
                example["points"] = [*points[:-1:10], points[-1]]
            has_payment_examples = scenario in ("failed", "duplicate")
            seed_admin_trip(db, ticket, report, template=example, seed_pending_payment=not has_payment_examples)
            if has_payment_examples:
                add_payment_examples(db, trip_id, scenario)


def build_demo(source: Path, output: Path, *, with_incidents: bool = False) -> None:
    accounts = existing_accounts(source)
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists():
        raise FileExistsError(f"Choose a new demo database path: {output}")
    with TemporaryDirectory(dir=output.parent) as directory:
        stage = Path(directory) / "demo.sqlite3"
        stage.touch(mode=0o600, exist_ok=False)
        engine = open_database(stage)
        try:
            with Session(engine) as db, db.begin():
                db.add_all(accounts)
                seed_base(db)
                seed_licences(db)
                seed_suspension(db)
                examples = load_sample("workbench.json")
                del examples["C-203"]
                examples["C-206"]["rider_id"] = "R-101"
                seed_workbench(db, examples=examples)
                record_report(db, SAMPLES["TKT-202"])
                seed_driver_records(db)
                add_extra_reports(db)
                counts = Counter(db.scalars(select(Ticket.category).where(Ticket.deleted_at.is_(None))))
                if counts != EXPECTED_COUNTS:
                    raise ValueError(f"Unexpected demo ticket counts: {dict(counts)}")
            if with_incidents:
                seed_incidents(engine)
                if seed_bengaluru_tickets(engine) != len(BENGALURU_CASES):
                    raise ValueError("Incomplete Bengaluru Workbench examples.")
        finally:
            engine.dispose()
        output.hardlink_to(stage)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=CAPSTONE_DIR / DatabaseSettings().database_path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--with-incidents", action="store_true",
                        help="Include the five incident exercises and their seven Workbench examples.")
    args = parser.parse_args()
    build_demo(args.source.resolve(), args.output.resolve(), with_incidents=args.with_incidents)
    print(f"Created {args.output} with the Workbench examples.")


if __name__ == "__main__":
    main()
