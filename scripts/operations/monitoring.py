"""Prepare local Grafana credentials and publish read-only snapshots."""
import argparse
import os
from secrets import token_urlsafe
import sqlite3
from time import sleep

from sqlalchemy import create_engine
from sqlalchemy.exc import SQLAlchemyError

from app.services.operations.metrics import HOME, publish
from app.settings import CAPSTONE_DIR, DatabaseSettings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--watch", action="store_true", help="Refresh every 15 seconds until interrupted")
    args = parser.parse_args()
    database = (CAPSTONE_DIR / DatabaseSettings().database_path).resolve()
    if not database.is_file():
        raise SystemExit("Seed the RideDesk database before starting monitoring.")
    HOME.mkdir(mode=0o700, parents=True, exist_ok=True)
    folder = HOME / "public"
    folder.mkdir(exist_ok=True)
    secret = HOME / "admin_password"
    if not secret.exists():
        with os.fdopen(os.open(secret, os.O_CREAT | os.O_WRONLY | os.O_EXCL, 0o600), "w") as file:
            file.write(token_urlsafe(32))
    engine = create_engine("sqlite://", creator=lambda: sqlite3.connect(database.as_uri() + "?mode=ro", uri=True))
    try:
        while True:
            try:
                publish(engine, folder)
            except (OSError, SQLAlchemyError, ValueError, TypeError):
                if not args.watch:
                    raise SystemExit("Snapshot unavailable. Check the database and local permissions.") from None
                print("Snapshot unavailable. Retrying in 15 seconds.", flush=True)
            if not args.watch:
                break
            sleep(15)
    except KeyboardInterrupt:
        pass
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
