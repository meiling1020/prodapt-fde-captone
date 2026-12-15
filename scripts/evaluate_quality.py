"""Measure the protected RHC-029 holdout without loading labels into predictions."""

import argparse
from collections import Counter, defaultdict
from datetime import date, datetime, timezone
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
from time import monotonic_ns
from unittest.mock import patch

from pypdf import PdfReader
from sqlalchemy.orm import Session

from app.agents import compliance, support
from app.database import open_database
from app.models import Account, Role, SafetyQueueItem, SourceEvent
from app.services.evidence import fares, routes, search
from app.services.tickets.intake import RiderReport, record_report
from app.settings import CAPSTONE_DIR
from app.tools import licence_documents
from ci.smoke import build_inputs
from scripts.build_operations_dataset import OUTPUT, write_licences
from scripts.operations_data import checked_file, digest, rows, write_rows

FIXTURES = CAPSTONE_DIR / "tests/fixtures/quality"
REVIEW_DATE = date(2026, 12, 15)
ISSUES = {"expired": "expired", "identifier_changed": "identifier_changed",
          "unreadable": "missing_or_unreadable_evidence", "consistent": None}
SEVERITIES = {f"S{number}": 25 for number in range(1, 5)}


def indexed(records, key):
    result = {}
    for row in records:
        ref = row[key]
        if ref in result:
            raise ValueError("Duplicate evaluation reference")
        result[ref] = row
    return result


def disputes(load):
    trips = indexed(load("holdout/restricted/trips"), "trip_id")
    traces = indexed(load("holdout/traces"), "trip_id")
    meters = indexed(load("holdout/fares"), "trip_id")
    policies = indexed(load("reference/policies"), "policy_id")
    points, payments = defaultdict(list), defaultdict(list)
    for row in load("holdout/restricted/points"):
        points[row["trip_id"]].append(row)
    for row in load("holdout/payments"):
        payments[row["trip_id"]].append(row)
    for ticket in load("holdout/tickets"):
        trip_id, case_id = ticket["trip_id"], ticket["case_id"]
        if trip_id not in meters or case_id != f"C-FARE-{trip_id}":
            continue
        trip, meter = trips[trip_id], meters[trip_id]
        route = routes.reconstruct(trip, traces[trip_id], points[trip_id])
        payment = fares.balance(payments[trip_id], trip["currency"])
        if route.issue or "settled" not in payment:
            yield dict(case_id=case_id, currency=trip["currency"], decision="needs_review", amount=None)
            continue
        tariff = fares.tariff(trip, meter, policies[meter["policy_id"]])
        evidence = fares.calculate(trip_id, trip, route, tariff, payment)
        result = support.analyse_dispute(case_id, evidence, trip_id=trip_id, policy=evidence.policy)
        decision = result["recommendation"]
        yield dict(case_id=case_id, currency=trip["currency"], decision=decision,
                   amount=result["amount"] if decision == "refund" else None)


def record_safety_sample(engine, form, *, ingress, verified_trip=False):
    validated = datetime.now(timezone.utc)
    validated_clock = monotonic_ns()
    with Session(engine) as db, db.begin():
        ticket_id, _, _ = record_report(db, form, validated_at=validated, allow_sample_replay=False,
                                       verified_rider_trip=verified_trip)
    committed = monotonic_ns()
    with Session(engine) as db:
        item = db.get(SafetyQueueItem, ticket_id)
        return dict(severity=item.severity if item else None,
                    prior_link_verified=bool(item and item.follow_up_ticket_id and
                                             item.follow_up_ticket_id == form.follow_up_ticket_id),
                    ingress_ms=round((committed - ingress) / 1_000_000, 3),
                    commit_ms=round((committed - validated_clock) / 1_000_000, 3))


def safety(load, workspace, *, verified_trips=False):
    engine = open_database(workspace / "safety.sqlite3")
    rider = "R-QUALITY"
    reported_at = datetime(2026, 12, 15, tzinfo=timezone.utc)
    holdout = list(load("holdout/restricted/safety"))
    trip_ids = {row["trip_id"] for row in holdout if row["trip_id"]}
    owned_trips = {}
    try:
        with Session(engine) as db, db.begin():
            db.add(Account(id="ADM-01", role=Role.ADMIN, grants=["safety_team"], password_hash="unusable"))
            prior, _, _ = record_report(db, RiderReport(rider_id=rider, type="safety",
                description="The rider submitted a prior safety concern.", reported_at=reported_at))
            if verified_trips:
                for trip in load("holdout/restricted/trips"):
                    trip_id = trip["trip_id"]
                    if trip_id not in trip_ids:
                        continue
                    owned_trips[trip_id] = trip["rider_id"]
                    payload = {key: trip[key] for key in ("rider_id", "dropoff_time")}
                    at = reported_at.isoformat()
                    db.add(SourceEvent(source="trips", reference=trip_id, trip_id=trip_id, payload=payload,
                                       fingerprint="offline-holdout", received_at=at, processed_at=at))
        supplement = (dict(row, rider_id=rider, reported_at=reported_at)
                      for row in rows(FIXTURES, "safety-reports"))
        for cohort, records in (("holdout", holdout), ("supplement", supplement)):
            for row in records:
                ingress = monotonic_ns()
                form = RiderReport(rider_id=row["rider_id"], trip_id=row.get("trip_id"), type=row["type"],
                    description=row["description"], reported_at=row["reported_at"],
                    safety_indicators=row.get("safety_indicators", {}),
                    follow_up_ticket_id=prior if row.get("linked_follow_up") else None)
                result = record_safety_sample(engine, form, ingress=ingress,
                                              verified_trip=owned_trips.get(form.trip_id) == form.rider_id)
                # Keep the archived evaluator's prediction fields stable.
                result.pop("prior_link_verified")
                yield dict(case_id=row["case_id"], cohort=cohort, **result)
    finally:
        engine.dispose()


def licences(dataset, load, supplement):
    for root, records in ((dataset / "holdout", load("holdout/driver_documents")),
                          (supplement, rows(supplement, "driver_documents"))):
        reviews = defaultdict(dict)
        for record in records:
            reviews[record["driver_id"]][record["version"]] = record
        for pair in reviews.values():
            findings = {}
            for slot, record in pair.items():
                source = root / record["original"]
                if root != supplement:
                    source = load(f"holdout/{record['original']}", binary=True)
                content = source.read_bytes()
                doc = licence_documents.LicenceDocument(content, sha256(content).hexdigest(),
                                                         record["evidence_version"])
                findings[slot] = licence_documents.evaluate(doc)
            comparison = compliance.compare(findings, review_date=REVIEW_DATE)
            yield dict(document_id=pair["current"]["document_id"], issues=comparison["issues"],
                       unavailable="ocr_unavailable" in comparison["document_status"].values())


def policy_lookup(load, workspace):
    catalogue = list(load("reference/policies"))
    passages = {}
    for document in catalogue:
        pdf = load(f"reference/{document['file']}", binary=True)
        text = " ".join(PdfReader(pdf).pages[0].extract_text().split())
        clauses = {str(index): clause for index, clause in enumerate(document["clauses"][1:], 1)}
        if any(" ".join(clause.split()) not in text for clause in clauses.values()):
            raise ValueError("Policy clause does not match its source")
        passages[document["policy_id"]] = clauses
    scope = re.compile(r" in (NYC|Bengaluru)(?: for (.+))? in (2025|2026)\?$|"
                       r" for (.+) in (NYC|Bengaluru) in (2025|2026)\?$")
    # The frozen questions name the city, topic and year expected by the lookup.
    with patch.object(search, "MODEL", workspace / "offline-encoder"):
        for row in load("holdout/questions"):
            match = scope.search(row["question"])
            if match is None:
                raise ValueError("Evaluation question has no structured scope")
            city, topic, year, alt_topic, alt_city, alt_year = match.groups()
            city, category = city or alt_city, (topic or alt_topic).replace(" ", "_")
            when = datetime(int(year or alt_year), 1, 1, tzinfo=timezone.utc)
            document = search.resolve(catalogue, city, category, when)
            citation = None
            if document:
                policy_id = document["policy_id"]
                result = search.rank(workspace / "offline-index", policy_id, passages[policy_id], row["question"])
                if result["ids"]:
                    citation = policy_id
            yield dict(question_id=row["question_id"], citation=citation,
                       applicable_policy=document is not None)


def linked(predictions, labels, key):
    expected, observed = indexed(labels, key), indexed(predictions, key)
    if expected.keys() != observed.keys():
        raise ValueError("Evaluation labels and prediction references differ")
    return [(observed[ref], label) for ref, label in expected.items()]


def outcome(complete, passed):
    if not complete:
        return "blocked"
    return "passed" if passed else "failed"


def score_disputes(pairs):
    correct, refunds, amount_correct = 0, 0, 0
    for result, label in pairs:
        matches = result["decision"] == label["gt_decision"]
        if label["amount"] is not None:
            refunds += 1
            amount_match = result["amount"] is not None and abs(
                Decimal(result["amount"]) - Decimal(label["amount"])) <= Decimal("0.01")
            amount_correct += int(amount_match)
            matches = matches and amount_match
        correct += int(matches)
    return dict(status=outcome(len(pairs) == 50, correct >= 40), correct=correct, cases=len(pairs),
                refunds=refunds, correct_amounts=amount_correct,
                reviews=sum(result["decision"] == "needs_review" for result, _ in pairs),
                currencies=sorted({result["currency"] for result, _ in pairs}))


def score_safety(pairs):
    matrix = defaultdict(Counter)
    misses = Counter()
    for result, label in pairs:
        expected, observed = label["severity"], result["severity"] or "unclassified"
        matrix[expected][observed] += 1
        if expected != observed:
            misses[result["cohort"]] += 1
    correct = sum(counts[severity] for severity, counts in matrix.items())
    s1 = [result for result, label in pairs if label["severity"] == "S1"]
    recognized = [result for result in s1 if result["severity"] == "S1"]
    timely = [result for result in recognized if 0 <= result["commit_ms"] <= 60_000]
    balanced = {key: sum(counts.values()) for key, counts in matrix.items()} == SEVERITIES
    return dict(severity_status=outcome(balanced, correct >= 90), correct=correct, cases=len(pairs),
                matrix=matrix, misses_by_cohort=misses, s1_status=outcome(len(s1) == 25, len(timely) == 25),
                s1_cases=len(s1), s1_recognized=len(recognized), s1_on_time=len(timely),
                s1_false_positives=sum(counts["S1"] for severity, counts in matrix.items() if severity != "S1"),
                max_s1_validation_to_commit_ms=max((row["commit_ms"] for row in recognized), default=None),
                max_s1_ingress_to_commit_ms=max((row["ingress_ms"] for row in recognized), default=None))


def score_licences(pairs):
    expected = [ISSUES[label["gt_decision"]] for _, label in pairs]
    true = sum(issue in result["issues"] for (result, _), issue in zip(pairs, expected, strict=True))
    flags = sum(len(result["issues"]) for result, _ in pairs)
    required = sum(issue is not None for issue in expected)
    unavailable = sum(result["unavailable"] for result, _ in pairs)
    return dict(status=outcome(len(pairs) == 50 and unavailable == 0, flags > 0 and true * 100 >= flags * 90),
                reviews=len(pairs), reviews_flagged=sum(bool(result["issues"]) for result, _ in pairs),
                ocr_unavailable=unavailable, flags=flags, true_flags=true, expected_issues=required,
                precision=round(true / flags, 4) if flags else None,
                recall=round(true / required, 4) if required else None)


def run(dataset, workspace, local_ocr, *, verified_trips=False):
    manifest_path = dataset / "manifest.json"
    fingerprints = json.loads(manifest_path.read_text())["hashes"]

    def load(name, *, binary=False):
        path = checked_file(dataset, fingerprints, name if binary else name + ".jsonl")
        return path if binary else rows(path.parent, path.stem)

    def freeze(name, records):
        path = workspace / f"{name}.jsonl"
        write_rows(path, records)
        return digest(path)

    predictions = {
        "disputes": freeze("disputes", disputes(load)),
        "safety": freeze("safety", safety(load, workspace, verified_trips=verified_trips)),
        "questions": freeze("questions", policy_lookup(load, workspace)),
    }
    document_score = {"status": "untested", "reason": "local_ocr_not_requested"}
    if local_ocr:
        supplement = workspace / "licence-supplement"
        (supplement / "restricted").mkdir(parents=True)
        drivers = [{"driver_id": f"D-QUALITY-{i:02d}"} for i in range(30)]
        supplement_labels = workspace / "licence-labels.jsonl"
        write_rows(supplement_labels, write_licences(supplement, drivers, 60, 700))
        predictions["licences"] = freeze("licences", licences(dataset, load, supplement))
        document_score = score_licences(linked(rows(workspace, "licences"), [
            *load("evaluation/holdout-licences"), *rows(workspace, "licence-labels")], "document_id"))
        document_score["supplement_labels_sha256"] = digest(supplement_labels)

    question_pairs = linked(rows(workspace, "questions"), load("evaluation/questions"), "question_id")
    answerable = [(result, label) for result, label in question_pairs if label["answerable"]]
    unsupported = [result for result, label in question_pairs if not label["answerable"]]
    sources = {path.relative_to(CAPSTONE_DIR).as_posix(): digest(path) for path in build_inputs()}
    sources["scripts/evaluate_quality.py"] = digest(Path(__file__))
    return {
        "dataset_manifest_sha256": digest(manifest_path),
        "sources_sha256": sha256(json.dumps(sources, sort_keys=True).encode()).hexdigest(),
        "safety_fixture_sha256": {name: digest(FIXTURES / f"{name}.jsonl")
                                  for name in ("safety-reports", "safety-labels")},
        "predictions_sha256": predictions,
        "safety_input_mode": "verified_trip_context" if verified_trips else "report_only",
        "rules_only": {
            "disputes": score_disputes(linked(rows(workspace, "disputes"), load("evaluation/holdout-disputes"), "case_id")),
            "safety": score_safety(linked(rows(workspace, "safety"), [
                *load("evaluation/holdout-safety"), *rows(FIXTURES, "safety-labels")], "case_id")),
            "policy_lookup": {"status": "blocked", "reason": "free_text_answers_not_evaluated",
                              "answerable": len(answerable),
                              "with_applicable_policy": sum(r["applicable_policy"] for r, _ in answerable),
                              "with_expected_citation": sum(r["citation"] == label["policy_id"] for r, label in answerable),
                              "unsupported": len(unsupported), "without_match": sum(r["citation"] is None for r in unsupported)},
        },
        "local_ocr": document_score,
        "fixture": {"status": "untested", "reason": "mock_workflow_checks_reported_separately"},
        "openai": {"status": "untested"}, "local_slm": {"status": "untested"},
        "release_gate": "blocked",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=OUTPUT)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--local-ocr", action="store_true")
    parser.add_argument("--verified-safety-trips", action="store_true",
                        help="Publish owned holdout trip metadata in the disposable safety database")
    args = parser.parse_args()
    try:
        with TemporaryDirectory(prefix="rhc-029-") as folder:
            report = run(args.dataset, Path(folder), args.local_ocr, verified_trips=args.verified_safety_trips)
        with args.output.open("x", encoding="utf-8") as stream:
            json.dump(report, stream, indent=2, sort_keys=True)
            stream.write("\n")
    except (OSError, ValueError, KeyError):
        print("RHC-029 could not complete. Check the frozen dataset, fixtures and output destination.", file=sys.stderr)
        return 2
    print("RHC-029 release gate blocked. Sanitised report written.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
