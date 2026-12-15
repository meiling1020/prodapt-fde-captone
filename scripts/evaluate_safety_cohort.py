"""Replay a fresh synthetic safety cohort and score separately reviewed labels."""

import argparse
import csv
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
from time import monotonic_ns

from pydantic import BaseModel, ConfigDict, Field, StrictBool
from sqlalchemy.orm import Session

from app.contracts import CaseType
from app.database import open_database
from app.models import Account, Role, SourceEvent
from app.services.tickets.intake import RiderReport, SafetyIndicators, record_report
from app.settings import CAPSTONE_DIR
from ci.smoke import build_inputs
from scripts.evaluate_quality import FIXTURES, SEVERITIES, indexed, linked, record_safety_sample, score_safety
from scripts.operations_data import digest

INPUTS = FIXTURES / "safety-v2-inputs.jsonl"
AT = datetime(2025, 1, 15, 12, tzinfo=timezone.utc)
REVIEW_COLUMNS = ("case_id", "submitted_category", "description", "rider_answers",
                  "verified_completed_trip", "owned_prior_receipt", "confirmed_severity")


class CohortCase(BaseModel):
    model_config = ConfigDict(extra="forbid")
    case_id: str = Field(pattern=r"^SV2-[0-9]{3}$")
    type: CaseType
    description: str = Field(min_length=1, max_length=2000, repr=False)
    safety_indicators: SafetyIndicators = Field(default_factory=SafetyIndicators)
    verified_completed_trip: StrictBool = False
    owned_prior_receipt: StrictBool = False


def read_jsonl(path):
    with path.open(encoding="utf-8") as stream:
        yield from map(json.loads, stream)


def load_cases(path):
    records = indexed(read_jsonl(path), "case_id")
    if len(records) != sum(SEVERITIES.values()):
        raise ValueError("Cohort must contain 100 unique cases")
    return [CohortCase.model_validate(row) for row in records.values()]


def review_fields(case):
    return dict(case_id=case.case_id, submitted_category=case.type, description=case.description,
                rider_answers=json.dumps(case.safety_indicators.model_dump(exclude_none=True), sort_keys=True),
                verified_completed_trip="yes" if case.verified_completed_trip else "no",
                owned_prior_receipt="yes" if case.owned_prior_receipt else "no")


def write_review_packet(path, cases):
    with path.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, REVIEW_COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(dict(review_fields(case), confirmed_severity="") for case in cases)


def reviewed_labels(path, cases):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if tuple(reader.fieldnames or ()) != REVIEW_COLUMNS:
            raise ValueError("Invalid review worksheet columns")
        reviewed = indexed(reader, "case_id")
    expected = {case.case_id: review_fields(case) for case in cases}
    if reviewed.keys() != expected.keys():
        raise ValueError("Review worksheet must contain every input case")
    for ref, fields in expected.items():
        entry = reviewed[ref]
        severity = entry.pop("confirmed_severity")
        if entry != fields or severity not in SEVERITIES:
            raise ValueError("Review worksheet contains altered inputs or unconfirmed severity")
        yield dict(case_id=ref, severity=severity)


def predict(cases, database):
    engine = open_database(database)
    try:
        with Session(engine) as db, db.begin():
            db.add_all([
                Account(id="ADM-01", role=Role.ADMIN, grants=["safety_team"], password_hash="unusable"),
                Account(id="OP-01", role=Role.SUPPORT, grants=["support"], password_hash="unusable"),
            ])
        for case in cases:
            rider = f"R-{case.case_id}"
            trip_id = f"T-{case.case_id}" if case.verified_completed_trip else None
            prior = None
            with Session(engine) as db, db.begin():
                if trip_id:
                    earlier = (AT - timedelta(minutes=15)).isoformat()
                    db.add(SourceEvent(source="trips", reference=trip_id, trip_id=trip_id, fingerprint="synthetic-cohort",
                                       payload={"rider_id": rider, "dropoff_time": earlier},
                                       received_at=earlier, processed_at=earlier))
                if case.owned_prior_receipt:
                    earlier = AT - timedelta(days=3)
                    previous = RiderReport(rider_id=rider, type="safety", reported_at=earlier,
                                           description="The rider previously submitted a safety concern.")
                    prior, _, _ = record_report(db, previous, validated_at=earlier, allow_sample_replay=False)
            ingress = monotonic_ns()
            form = RiderReport(rider_id=rider, type=case.type, trip_id=trip_id, follow_up_ticket_id=prior,
                               description=case.description, reported_at=AT, safety_indicators=case.safety_indicators)
            result = record_safety_sample(engine, form, ingress=ingress, verified_trip=trip_id is not None)
            yield dict(case_id=case.case_id, cohort="safety-v2", **result)
    finally:
        engine.dispose()


def score(predictions, labels, *, reviewed):
    pairs = linked(predictions, labels, "case_id")
    metrics = score_safety(pairs)
    expected_s4 = [(result, label) for result, label in pairs if label["severity"] == "S4"]
    s4_with_link = sum(result["severity"] == "S4" and result["prior_link_verified"] for result, _ in expected_s4)
    any_unlinked_s4 = any(result["severity"] == "S4" and not result["prior_link_verified"] for result, _ in pairs)
    metrics["s4_correct_with_verified_link"] = s4_with_link
    status = "blocked"
    if reviewed and "blocked" not in (metrics["severity_status"], metrics["s1_status"]):
        status = "passed" if (metrics["severity_status"] == metrics["s1_status"] == "passed"
                              and not any_unlinked_s4) else "failed"
    return dict(metrics=metrics, label_status="reviewed_sheet_supplied" if reviewed else "draft",
                safety_acceptance=status)


def write_json(path, output):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(output, stream, indent=2, sort_keys=True)
        stream.write("\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, default=INPUTS)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("review-packet", "predict", "score"):
        commands.add_parser(name).add_argument("--output", type=Path, required=True)
    scorer = commands.choices["score"]
    scorer.add_argument("--predictions", type=Path, required=True)
    labels = scorer.add_mutually_exclusive_group(required=True)
    labels.add_argument("--draft-labels", type=Path)
    labels.add_argument("--reviewed-packet", type=Path)
    scorer.add_argument("--reviewer", help="Reviewer reference for the independently completed packet")
    args = parser.parse_args()

    try:
        cases = load_cases(args.inputs)
        inputs_hash = digest(args.inputs)
        if args.command == "review-packet":
            write_review_packet(args.output, cases)
            return 0
        if args.command == "predict":
            sources = {path.relative_to(CAPSTONE_DIR).as_posix(): digest(path) for path in build_inputs()}
            with TemporaryDirectory(prefix="safety-cohort-") as folder:
                results = list(predict(cases, Path(folder) / "safety.sqlite3"))
            write_json(args.output, dict(inputs_sha256=inputs_hash, mode="rules_only", predictions=results,
                                        sources_sha256=sha256(json.dumps(sources, sort_keys=True).encode()).hexdigest()))
            return 0

        prediction_record = json.loads(args.predictions.read_text(encoding="utf-8"))
        if prediction_record["inputs_sha256"] != inputs_hash or prediction_record["mode"] != "rules_only":
            raise ValueError("Predictions do not match the current input cohort")
        predictions = prediction_record["predictions"]
        if indexed(predictions, "case_id").keys() != {case.case_id for case in cases}:
            raise ValueError("Predictions do not cover the frozen cohort")
        if args.reviewed_packet:
            if not re.fullmatch(r"[A-Za-z0-9_-]{2,40}", args.reviewer or ""):
                raise ValueError("An independent reviewer reference is required")
            labels_path = args.reviewed_packet
            answers = list(reviewed_labels(labels_path, cases))
        else:
            labels_path = args.draft_labels
            answers = list(read_jsonl(labels_path))
        output = score(predictions, answers, reviewed=args.reviewed_packet is not None)
        output.update(inputs_sha256=inputs_hash, sources_sha256=prediction_record["sources_sha256"],
                      predictions_sha256=digest(args.predictions), labels_sha256=digest(labels_path))
        if args.reviewed_packet:
            output["reviewer"] = args.reviewer
        write_json(args.output, output)
        print(f"Safety acceptance {output['safety_acceptance']}. Sanitised report written.")
        return int(output["safety_acceptance"] != "passed")
    except (OSError, ValueError, KeyError, csv.Error):
        print("Could not evaluate the safety cohort. Check the inputs, predictions, worksheet and output path.",
              file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
