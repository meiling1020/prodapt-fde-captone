import sqlite3
from contextlib import closing

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import open_database
from app.models import AccessAudit, Account, Driver, DriverEarning, ServiceZone, SourceEvent, StoredTrip
from app.seeds.demo import seed_driver_records

pytestmark = pytest.mark.anyio


@pytest.fixture
def driver_data(access):
    _, engine, _ = access
    # Seed twice to exercise the same repeatable setup that a local reviewer uses.
    for _ in range(2):
        with Session(engine) as db, db.begin():
            seed_driver_records(db)


async def test_driver_reads_only_owned_records(access, sign_in, driver_data):
    client, _, _ = access
    await sign_in("D-100")

    trips = (await client.get("/driver/trips")).json()["trips"]
    assert [trip["trip_id"] for trip in trips] == ["T-401", "T-403", "T-404"]
    assert trips[0] == {"trip_id": "T-401", "pickup_zone": "Z-12", "dropoff_zone": "Z-18",
                        "pickup_time": "2026-12-12T09:55:00Z", "dropoff_time": "2026-12-12T10:15:00Z"}
    earnings = (await client.get("/driver/earnings")).json()["earnings"]
    assert earnings == [
        {"earning_id": "E-401", "trip_id": "T-401", "amount": "320.00", "currency": "INR"},
        {"earning_id": "E-403", "trip_id": "T-403", "amount": "240.00", "currency": "INR"},
        {"earning_id": "E-404", "trip_id": "T-404", "amount": "376.00", "currency": "INR"},
    ]
    for path, record in (("trips/T-401", trips[0]), ("earnings/E-401", earnings[0])):
        response = await client.get(f"/driver/{path}")
        assert response.status_code == 200
        assert response.headers["cache-control"] == "no-store"
        assert response.json() == record


async def test_other_and_missing_driver_refs_have_identical_responses(access, sign_in, driver_data):
    client, engine, _ = access
    await sign_in("D-100")
    with Session(engine) as db:
        assert db.get(StoredTrip, "T-402").driver_id != "D-100"
        assert db.get(DriverEarning, "E-402").trip_id == "T-402"
    for path in ("trips/T-402", "trips/T-999", "earnings/E-402", "earnings/E-999"):
        response = await client.get(f"/driver/{path}")
        assert response.status_code == 404
        assert response.json() == {"detail": "Record unavailable."}

    with Session(engine) as db:
        rows = db.scalars(select(AccessAudit).order_by(AccessAudit.id)).all()
        assert [row.resource for row in rows] == ["driver_trip"] * 2 + ["driver_earning"] * 2
        assert all((row.actor_id, row.event, row.reason) ==
                   ("D-100", "access_denied", "ownership_check_failed") for row in rows)


async def test_driver_reads_require_active_driver_session_and_published_trip(access, sign_in, driver_data):
    client, engine, _ = access
    assert (await client.get("/driver/trips")).status_code == 401
    await sign_in("OP-01")
    for path in ("trips", "earnings", "trips/T-401", "earnings/E-401"):
        assert (await client.get(f"/driver/{path}")).status_code == 403

    await sign_in("D-100")
    with Session(engine) as db, db.begin():
        for ref in ("T-401", "T-403", "T-404"):
            db.get(SourceEvent, ("trips", ref)).processed_at = None
    for path in ("trips", "earnings"):
        assert (await client.get(f"/driver/{path}")).json() == {path: []}
    assert (await client.get("/driver/earnings/E-401")).status_code == 404

    # A login cookie cannot restore access once its account is inactive.
    with Session(engine) as db, db.begin():
        db.get(Account, "D-100").active = False
    assert (await client.get("/driver/earnings")).status_code == 401
    assert (await client.get("http://test/driver/trips")).json() == {"detail": "HTTPS required"}


async def test_driver_zone_display_uses_database_catalogue(access, sign_in, driver_data):
    client, engine, _ = access
    await sign_in("D-100")
    with Session(engine) as db, db.begin():
        db.delete(db.get(ServiceZone, ("Driver sample", "Z-12")))
    trip = (await client.get("/driver/trips/T-401")).json()
    assert trip["pickup_zone"] is None
    assert trip["dropoff_zone"] == "Z-18"


def test_driver_schema_upgrade_preserves_existing_trips_and_earnings(tmp_path):
    path = tmp_path / "legacy-driver.sqlite3"
    engine = open_database(path)
    try:
        with Session(engine) as db, db.begin():
            seed_driver_records(db)
    finally:
        engine.dispose()
    # Recreate the old layout in this disposable database. The legacy ledger retains trips.
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.executescript("""
            CREATE TABLE old_earnings AS SELECT * FROM driver_earnings;
            DROP TABLE driver_earnings;
            ALTER TABLE old_earnings RENAME TO driver_earnings;
            DROP TABLE trips;
            DROP TABLE drivers;
        """)

    for _ in range(2):
        engine = open_database(path)
        try:
            with Session(engine) as db:
                assert db.get(StoredTrip, "T-401").driver_id == "D-100"
                assert db.get(Driver, "D-100") is not None
                assert db.get(DriverEarning, "E-401").amount_minor == 32000
                assert db.get(SourceEvent, ("trips", "T-401")).processed_at is not None
            with pytest.raises(IntegrityError), Session(engine) as db, db.begin():
                db.add(DriverEarning(id="unlinked", trip_id="missing", amount_minor=100, currency="INR"))
        finally:
            engine.dispose()
