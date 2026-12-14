"""One SQLite database with a fresh SQLAlchemy session per request."""

import os
from pathlib import Path

from fastapi import Request
from sqlalchemy import URL, create_engine, event
from sqlalchemy.orm import Session

from .models import Base, StoredTrip


def open_database(path: Path | None = None):
    """Open the local SQLite store or a separate file supplied by a test."""
    if path is None:
        default = Path(__file__).resolve().parents[2] / ".runtime" / "copilot.sqlite3"
        path = Path(os.environ.get("COPILOT_DB_PATH", default))
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    engine = create_engine(
        URL.create("sqlite", database=str(path)), hide_parameters=True,
        connect_args={"timeout": 3},
    )

    @event.listens_for(engine, "connect")
    def configure(connection, _):
        # SQLite needs this setting on each connection to enforce record relationships.
        connection.execute("PRAGMA foreign_keys=ON")

    with engine.connect() as connection:
        # Existing demo databases require an owner. SQLite needs a table copy
        # to relax that constraint while preserving cases and their child rows.
        columns = connection.exec_driver_sql("PRAGMA table_info(cases)").all()
        if any(c.name == "assigned_to" and c[3] for c in columns):
            connection.exec_driver_sql("PRAGMA foreign_keys=OFF")
            try:
                connection.exec_driver_sql("BEGIN IMMEDIATE")
                connection.exec_driver_sql("""
                    CREATE TABLE cases_new (
                        id VARCHAR PRIMARY KEY NOT NULL, access_label VARCHAR NOT NULL,
                        assigned_to VARCHAR REFERENCES accounts(id), category VARCHAR NOT NULL)
                """)
                connection.exec_driver_sql("""
                    INSERT INTO cases_new SELECT id, access_label, assigned_to, category FROM cases
                """)
                connection.exec_driver_sql("DROP TABLE cases")
                connection.exec_driver_sql("ALTER TABLE cases_new RENAME TO cases")
                if connection.exec_driver_sql("PRAGMA foreign_key_check").first():
                    raise RuntimeError("Case migration failed integrity checks")
                connection.commit()
            finally:
                connection.rollback()
                connection.exec_driver_sql("PRAGMA foreign_keys=ON")

    with engine.begin() as connection:
        # Rename existing tables and columns in place. SQLite updates dependent FKs.
        connection.exec_driver_sql("BEGIN IMMEDIATE")
        tables = set(connection.exec_driver_sql(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        ).scalars())
        if "cases" in tables:
            connection.exec_driver_sql("ALTER TABLE cases RENAME TO tickets")
        for table in ("restricted_reports", "audit_events", "safety_queue",
                      "safety_advisories", "gps_reviews", "restricted_suspension_reviews",
                      "action_proposals"):
            columns = {column.name for column in connection.exec_driver_sql(f"PRAGMA table_info({table})")}
            for old, new in (("case_id", "ticket_id"), ("follow_up_case_id", "follow_up_ticket_id")):
                if old in columns:
                    connection.exec_driver_sql(f"ALTER TABLE {table} RENAME COLUMN {old} TO {new}")
        if "cases" in tables or "tickets" in tables:
            # Rewrite primary and foreign keys as one transaction. No ID suffix changes.
            connection.exec_driver_sql("PRAGMA defer_foreign_keys=ON")
            connection.exec_driver_sql("UPDATE tickets SET id='TKT-' || substr(id, 3) WHERE id GLOB 'C-*'")
            for table in ("restricted_reports", "audit_events", "safety_queue",
                          "safety_advisories", "gps_reviews", "restricted_suspension_reviews",
                          "action_proposals"):
                columns = {col.name for col in connection.exec_driver_sql(f"PRAGMA table_info({table})")}
                for column in ("ticket_id", "follow_up_ticket_id"):
                    if column in columns:
                        connection.exec_driver_sql(f"""UPDATE {table}
                            SET {column}='TKT-' || substr({column}, 3) WHERE {column} GLOB 'C-*'""")
            if "restricted_source_events" in tables:
                connection.exec_driver_sql("""UPDATE restricted_source_events
                    SET reference='TKT-' || substr(reference, 3)
                    WHERE source IN ('disputes', 'safety') AND reference GLOB 'C-*'""")
        if connection.exec_driver_sql("PRAGMA foreign_key_check").first():
            raise RuntimeError("Ticket migration failed integrity checks")

    with engine.begin() as connection:
        # Write-ahead logging lets readers keep working while a write is in progress.
        connection.exec_driver_sql("PRAGMA journal_mode=WAL")
        connection.exec_driver_sql("BEGIN IMMEDIATE")
        existing_trips = connection.exec_driver_sql("PRAGMA table_info(trips)").first() is not None
        Base.metadata.create_all(connection)
        if not existing_trips:
            # Promote trips already in SQLite without rewriting or republishing their source events.
            connection.exec_driver_sql("""
                INSERT INTO drivers (id)
                SELECT DISTINCT json_extract(payload, '$.driver_id')
                FROM restricted_source_events WHERE source = 'trips'
            """)
            fields = [column.name for column in StoredTrip.__table__.columns if column.name != "id"]
            source_fields = ", ".join(f"json_extract(payload, '$.{field}')" for field in fields)
            connection.exec_driver_sql(f"""
                INSERT INTO trips (id, {', '.join(fields)})
                SELECT reference, {source_fields} FROM restricted_source_events WHERE source = 'trips'
            """)
        if not connection.exec_driver_sql("PRAGMA foreign_key_list(driver_earnings)").first():
            # SQLite requires a table copy to add the trip foreign key to existing earnings.
            connection.exec_driver_sql("""
                CREATE TABLE driver_earnings_new (
                    id VARCHAR PRIMARY KEY NOT NULL,
                    trip_id VARCHAR NOT NULL REFERENCES trips(id),
                    amount_minor INTEGER NOT NULL CHECK (amount_minor >= 0),
                    currency VARCHAR NOT NULL
                )
            """)
            connection.exec_driver_sql("""
                INSERT INTO driver_earnings_new (id, trip_id, amount_minor, currency)
                SELECT id, trip_id, amount_minor, currency FROM driver_earnings
            """)
            connection.exec_driver_sql("DROP TABLE driver_earnings")
            connection.exec_driver_sql("ALTER TABLE driver_earnings_new RENAME TO driver_earnings")
            connection.exec_driver_sql("CREATE INDEX ix_driver_earnings_trip_id ON driver_earnings (trip_id)")
        ticket_columns = {col.name for col in connection.exec_driver_sql("PRAGMA table_info(tickets)")}
        if "deleted_at" not in ticket_columns:
            connection.exec_driver_sql("ALTER TABLE tickets ADD COLUMN deleted_at VARCHAR")
        if "status" not in ticket_columns:
            connection.exec_driver_sql("""ALTER TABLE tickets ADD COLUMN status VARCHAR NOT NULL DEFAULT 'open'
                CHECK(status IN ('open', 'in_review', 'resolved'))""")
        if "created_at" not in ticket_columns:
            connection.exec_driver_sql("ALTER TABLE tickets ADD COLUMN created_at VARCHAR")
            # The intake audit is a server timestamp. The rider's report time is separate.
            connection.exec_driver_sql("""UPDATE tickets SET created_at=(
                SELECT MIN(occurred_at) FROM audit_events
                WHERE ticket_id=tickets.id AND event='report_received')""")
        audit_columns = {col.name for col in connection.exec_driver_sql("PRAGMA table_info(audit_events)")}
        if "actor_id" not in audit_columns:
            connection.exec_driver_sql("ALTER TABLE audit_events ADD COLUMN actor_id VARCHAR REFERENCES accounts(id)")
        queue_columns = connection.exec_driver_sql("PRAGMA table_info(safety_queue)").all()
        if not any(column.name == "follow_up_ticket_id" for column in queue_columns):
            # Old queue rows keep their timestamps and initially have no follow-up link.
            connection.exec_driver_sql(
                "ALTER TABLE safety_queue ADD COLUMN follow_up_ticket_id VARCHAR REFERENCES tickets(id)"
            )
        # Revoke every open session in the same transaction as the access change.
        connection.exec_driver_sql("""
            CREATE TRIGGER IF NOT EXISTS revoke_on_account_change
            AFTER UPDATE OF role, grants, active, password_hash ON accounts
            BEGIN
                DELETE FROM login_sessions WHERE account_id = NEW.id;
            END
        """)
    return engine


def get_db(request: Request):
    """Give one request a database session and close it when the request ends."""
    with Session(request.app.state.engine) as session:
        yield session
