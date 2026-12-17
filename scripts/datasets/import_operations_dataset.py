"""Validate the export and ingest only shared and development records."""

import json

from sqlalchemy.orm import Session

from app.services.evidence.geography import seed_geography
from app.services.operations.ingest import Importer, drain
from scripts.datasets.operations_data import (
    DATASET_VERSION, DatasetError, checked_file, rows, verified_zones,
)


def import_operations(engine, output):
    meta = json.loads((output / "manifest.json").read_text())
    if meta.get("version") != DATASET_VERSION:
        raise DatasetError(f"expected {DATASET_VERSION} dataset")
    locations = {
        "zones": "reference/zones.jsonl", "policies": "reference/policies.jsonl",
        "trips": "development/restricted/trips.jsonl", "points": "development/restricted/points.jsonl",
        "safety": "development/restricted/safety.jsonl",
        **{name: f"development/{name}.jsonl"
           for name in ("traces", "alerts", "tickets", "payments", "fares")},
    }
    paths = {name: checked_file(output, meta["hashes"], relative) for name, relative in locations.items()}
    lookup, anchors = verified_zones(meta)
    fare_refs = {row["trip_id"] for row in rows(paths["fares"].parent, "fares")}

    def records(source):
        if source == "disputes":
            for row in rows(paths["tickets"].parent, "tickets"):
                if row["trip_id"] in fare_refs and row["case_id"] == "C-FARE-" + row["trip_id"]:
                    yield {key: row[key] for key in ("case_id", "trip_id", "type", "description", "access_label")} | {
                        "assigned_to": "OP-01", "evidence_version": "v1",
                    }
            return
        path = paths[source]
        for raw in rows(path.parent, path.stem):
            if source == "tickets":
                yield {
                    "ticket_id": raw["case_id"], "text": raw["description"], "city": raw.get("city", "NYC"),
                    "zone": raw["zone"], "service": raw.get("service", "support"),
                    "error_family": raw.get("error_family", "inquiry"),
                    **{key: raw[key] for key in ("channel", "bitext_row", "trip_id", "occurred_at")},
                }
            else:
                remove = {"trips": ("pickup_latlon", "dropoff_latlon"), "alerts": ("trip_id",),
                          "safety": ("access_label", "rider_id")}
                yield {key: value for key, value in raw.items() if key not in remove.get(source, ())}

    return import_development(engine, lookup, anchors, records)


def import_development(engine, lookup, anchors, records):
    if lookup != list(records("zones")):
        raise ValueError("Zone lookup mismatch")
    with Session(engine) as db, db.begin():
        anchors.update(seed_geography(db))
    importer = Importer(engine, anchors, number_external_tickets=True)
    # Resolve safety links before any ordinary batch processing.
    forms = list(records("safety"))
    needed = {row.get("trip_id") for row in forms}
    for raw in records("trips"):
        if raw["trip_id"] in needed:
            _, trip, _ = importer.validate("trips", raw)
            importer.trips[trip.trip_id] = trip
    counts = {"safety": importer.ingest("safety", forms)}
    importer.trips.clear()
    counts["zones"] = importer.ingest("zones", lookup)
    # JSONL records already contain typed numbers. Stream them directly.
    counts["trips"] = importer.ingest("trips", records("trips"))
    for source in ("policies", "traces", "points", "alerts", "tickets",
                   "payments", "fares", "disputes"):
        counts[source] = importer.ingest(source, records(source))
    return {"sources": counts, "published": drain(engine)}
