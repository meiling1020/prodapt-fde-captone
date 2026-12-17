"""Prewarm incident-window ticket embeddings locally. Use --publish for Pinecone."""

import argparse
from time import sleep

import httpx
from sqlalchemy import create_engine, URL
from sqlalchemy.orm import Session

from app.services.evidence import pinecone, search
from app.services.operations import incident_analysis, ticket_clusters
from app.services.operations.incidents import correlate
from app.settings import CAPSTONE_DIR, DatabaseSettings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--publish", action="store_true")
    args = parser.parse_args()
    database = CAPSTONE_DIR / DatabaseSettings().database_path
    if not database.is_file() or not search.model_ready():
        parser.error("Seed the demo database and provision MiniLM first.")
    if args.publish and not pinecone.configured():
        parser.error("Configure the ticket index and Pinecone key first.")
    engine = create_engine(URL.create("sqlite", database=str(database)))
    path = search.index_path(database)
    cities = {"NYC", "Bengaluru"}
    failed = 0
    try:
        with Session(engine) as db:
            items = correlate(db, record=False, cities=cities)
        for item in items:
            with Session(engine) as db:
                data = incident_analysis.snapshot(db, cities, item.incident_id, items=items)
            if not data.tickets:
                continue
            texts = {t.text for t in data.tickets}
            vectors = ticket_clusters.local_vectors(path, data, texts)
            state = "sqlite"
            if args.publish:
                inputs = ticket_clusters.hosted_inputs(data, vectors, vectors[min(texts)])
                for attempt in range(2):
                    try:
                        pinecone.rank_tickets(*inputs)
                        state = "pinecone"
                        break
                    except (ValueError, KeyError, TypeError, httpx.HTTPError) as error:
                        if attempt:
                            failed += 1
                            state = f"failed ({type(error).__name__})"
                        else:
                            sleep(3)
            print(item.city, item.service, len(data.tickets), "tickets", len(texts), "distinct projections", state,
                  flush=True)
    finally:
        engine.dispose()
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
