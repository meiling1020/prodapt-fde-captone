"""One SQLite database with a fresh SQLAlchemy session per request."""

import os
from pathlib import Path

from fastapi import Request
from sqlalchemy import URL, create_engine, event
from sqlalchemy.orm import Session

from .models import Base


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
        # Write-ahead logging lets readers keep working while a write is in progress.
        connection.exec_driver_sql("PRAGMA journal_mode=WAL")
        Base.metadata.create_all(connection)
        queue_columns = connection.exec_driver_sql("PRAGMA table_info(safety_queue)").all()
        if not any(column.name == "follow_up_case_id" for column in queue_columns):
            # Old queue rows keep their timestamps and initially have no follow-up link.
            connection.exec_driver_sql(
                "ALTER TABLE safety_queue ADD COLUMN follow_up_case_id VARCHAR REFERENCES cases(id)"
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
