"""One SQLite database with a fresh SQLAlchemy session per request."""

from pathlib import Path

from fastapi import Request
from sqlalchemy import URL, create_engine, event
from sqlalchemy.orm import Session

from .models import Base
from .settings import CAPSTONE_DIR, DatabaseSettings


def open_database(path: Path | None = None):
    """Open SQLite and create the current schema when needed."""
    if path is None:
        # Seed and API start from different directories and need the same configured file.
        path = CAPSTONE_DIR / DatabaseSettings().database_path
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    engine = create_engine(
        URL.create("sqlite", database=str(path)), hide_parameters=True,
        connect_args={"timeout": 3},
    )

    @event.listens_for(engine, "connect")
    def configure(connection, _):
        # SQLite needs this setting on each connection to enforce record relationships.
        connection.execute("PRAGMA foreign_keys=ON")

    with engine.begin() as connection:
        # Write-ahead logging lets readers keep working while a write is in progress.
        connection.exec_driver_sql("PRAGMA journal_mode=WAL")
        connection.exec_driver_sql("BEGIN IMMEDIATE")
        Base.metadata.create_all(connection)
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
    with Session(request.app.state.engine, info={"region": getattr(request.state, "region", None)}) as session:
        yield session
