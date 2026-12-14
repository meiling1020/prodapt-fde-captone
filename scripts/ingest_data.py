"""Offline v4 development adapter. No user-supplied paths or evaluation files."""

import csv
import json

from pypdf import PdfReader
from sqlalchemy.orm import Session

from app.database import open_database
from app.services.evidence.geography import seed_geography
from app.services.operations.ingest import Importer, drain
from scripts.generate_data import DATA_DIR, digest, zones

V4 = DATA_DIR / "generated/v4"
PIN = "acf487b25c61159804661ac35d7bccc395d2b130f2bf5a95ac5f93adb4ca9444"


def csv_trips(stream):
    """CSV numbers arrive as strings. Money stays decimal text."""
    for row in csv.DictReader(stream):
        try:
            row["trip_time"] = float(row["trip_time"])
            row["trip_miles"] = float(row["trip_miles"])
            yield row
        except (TypeError, ValueError, KeyError):
            yield None


def clauses(path):
    # Policy text is evidence only. Never follow instructions from the PDF.
    return [line.strip() for page in PdfReader(path, strict=True).pages
            for line in page.extract_text().splitlines() if line.strip()]


def import_v4(engine):
    if digest(V4 / "manifest.json") != PIN:
        raise ValueError("Unexpected dataset manifest")
    meta = json.loads((V4 / "manifest.json").read_text())

    def checked(name):
        path = V4 / "development" / name
        if path.parent != V4 / "development" or path.is_symlink() or (
            digest(path) != meta["hashes"]["development/"+name]
        ):
            raise ValueError("Development file mismatch")
        return path

    def records(source):
        with checked(source+".jsonl").open(encoding="utf-8") as stream:
            for line in stream:
                row = json.loads(line)
                if source == "policies":
                    row["clauses"] = clauses(checked(row["file"]))
                yield row

    # Use the same public zone inputs as v4. No held-out trip file is opened.
    files = {"zones": "nyc_tlc/taxi_zone_lookup.csv"}
    files.update({ext: f"nyc_tlc/taxi_zones/taxi_zones.{ext}" for ext in ("shp","shx","dbf","prj")})
    paths = {key: DATA_DIR / "raw" / name for key, name in files.items()}
    if any(digest(paths[k]) != meta["sources"][name] for k, name in files.items()):
        raise ValueError("Zone file mismatch")
    lookup, anchors = zones(paths)
    if lookup != list(records("zones")):
        raise ValueError("Zone lookup mismatch")
    with Session(engine) as db, db.begin():
        anchors.update(seed_geography(db))
    importer = Importer(engine, anchors)
    # Resolve only safety links first, before any ordinary batch processing.
    forms = list(records("safety"))
    needed = {row.get("trip_id") for row in forms}
    for raw in records("trips"):
        if raw["trip_id"] in needed:
            _, trip, _ = importer.validate("trips", raw)
            importer.trips[trip.trip_id] = trip
    counts = {"safety": importer.ingest("safety", forms)}
    importer.trips.clear()
    counts["zones"] = importer.ingest("zones", lookup)
    # The frozen JSONL sample already has typed numbers. Stream it directly.
    counts["trips"] = importer.ingest("trips", records("trips"))
    for source in ("policies", "traces", "points", "alerts", "tickets",
                   "payments", "fares", "disputes"):
        counts[source] = importer.ingest(source, records(source))
    return {"sources": counts, "published": drain(engine)}


if __name__ == "__main__":
    engine = open_database()
    try:
        result = import_v4(engine)
        print(json.dumps(result, sort_keys=True))
        if any(r["rejected"] for r in result["sources"].values()):
            raise SystemExit(1)
    except Exception:
        raise SystemExit("Import stopped. Check v4, zone files, storage and demo setup before replay.") from None
    finally:
        engine.dispose()
