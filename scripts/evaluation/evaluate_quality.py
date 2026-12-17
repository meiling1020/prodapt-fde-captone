"""Evaluate the operations holdout, Safety cohorts and policy retrieval."""

import argparse
from collections import Counter, defaultdict
import csv
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
from time import monotonic_ns
from unittest.mock import patch

from pydantic import BaseModel, ConfigDict, Field, StrictBool
from pypdf import PdfReader
from sqlalchemy.orm import Session

from app.agents import compliance, support
from app.contracts import CaseType
from app.database import open_database
from app.models import Account, Role, SafetyQueueItem, SourceEvent
from app.services.evidence import fares, policy_pdfs, routes, search
from app.services.tickets.intake import RiderReport, SafetyIndicators, record_report
from app.settings import CAPSTONE_DIR
from app.tools import licence_documents
from ci.smoke import build_inputs
from scripts.datasets.build_operations_dataset import OUTPUT, write_licences
from scripts.evaluation.quality_gate import finalise, provider_score
from scripts.datasets.operations_data import checked_file, digest, rows, write_rows

FIXTURES = CAPSTONE_DIR / "tests/fixtures/quality"
REVIEW_DATE = date(2026, 12, 15)
ISSUES = {"expired": "expired", "identifier_changed": "identifier_changed",
          "unreadable": "missing_or_unreadable_evidence", "consistent": None}
SEVERITIES = {f"S{number}": 25 for number in range(1, 5)}

# Bind the two reviewed SV3 batches without packaging reports or labels.
GOLDEN_COUNTS = {"S1": 14, "S2": 14, "S3": 16, "S4": 16}
GOLDEN_BATCHES = (
    ("safety-gold-first-30-v2",
     "a09b77c86c6cd71cd49ba51c3910649d4caa4ba831d63a412fd4a3e5f6b82410",
     "d8ddb7b571fda8eeabd0a7da960b336c04f3d07a6c1a78038b667809efbd4a4c"),
    ("safety-sv3-follow-up-30",
     "73aa3deec547d7304eb50f45f0afd0524f65449cb3151f3431a7191514ea6a03",
     "dc21b8396890a7fdd18e60bdd5dfe36a34d0c1ebbfb9859226fb9a6febe3ed0b"),
)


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
        return dict(severity=item.severity if item else None, reason=item.reason if item else None,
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
                result.pop("reason")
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


def numbered_clauses(text):
    """Join PDF line wraps without losing the printed clause numbers."""
    sections = re.split(r"(?:^| )([0-9]+)[.] ", " ".join(text.split()))
    ids = sections[1::2]
    if not ids or len(set(ids)) != len(ids) or not all(sections[2::2]):
        raise ValueError("Incomplete policy source")
    return dict(zip(ids, sections[2::2], strict=True))


def score_policy(pairs, sources):
    """Compare frozen outputs against independently parsed source PDFs and labels."""
    hits = answered = refused = claims = supported = correct = 0
    answerable = sum(label["answerable"] for _, label in pairs)
    for result, label in pairs:
        expected = label["policy_id"]
        reference = sources[expected] if label["answerable"] else {}
        excerpts = result["claims"]
        claims += len(excerpts)
        hit = bool(expected and result["citation"] == expected)
        verified = sum(hit and reference.get(key) == value and bool(value)
                       for key, value in excerpts.items())
        supported += verified
        if label["answerable"]:
            hits += hit
            answered += bool(excerpts)
            correct += hit and excerpts == reference and not result["missing_evidence"]
        else:
            refused += not excerpts and result["citation"] is None and result["missing_evidence"]
    unsupported = len(pairs) - answerable
    complete = answerable == 50 and unsupported == 20
    return dict(status=outcome(complete, claims > 0 and supported * 100 >= claims * 95
                               and correct >= 45 and refused == 20),
                claims=claims, supported=supported, answered=answered, refused=refused,
                answerable=answerable, unsupported=unsupported, correct_answers=correct,
                correct_decisions=correct + refused, with_expected_citation=hits,
                recall=hits / answerable if answerable else None,
                faithfulness=supported / claims if claims else None,
                accuracy=(correct + refused) / len(pairs) if pairs else None)


def policy_lookup(load, workspace):
    catalogue = list(load("reference/policies"))
    passages = {doc["policy_id"]: numbered_clauses(" ".join(doc["clauses"][1:])) for doc in catalogue}
    scope = re.compile(r" in (NYC|Bengaluru)(?: for (.+))? in (2025|2026)\?$|"
                       r" for (.+) in (NYC|Bengaluru) in (2025|2026)\?$")
    with patch.object(search, "MODEL", workspace / "offline-encoder"):
        for row in load("holdout/questions"):
            match = scope.search(row["question"])
            if match is None:
                raise ValueError("Evaluation question has no structured scope")
            city, topic, year, alt_topic, alt_city, alt_year = match.groups()
            city, category = city or alt_city, (topic or alt_topic).replace(" ", "_")
            when = datetime(int(year or alt_year), 1, 1, tzinfo=timezone.utc)
            document = search.resolve(catalogue, city, category, when)
            excerpts = {}
            if document:
                policy_id = document["policy_id"]
                chunks = passages[policy_id]
                # City, category and year already constrain the eligible source.
                query = row["question"][:match.start()]
                result = policy_pdfs.rank_policy(workspace / "offline-index", policy_id, chunks, category, query)
                if result and set(result["ids"]) <= chunks.keys():
                    excerpts = {key: chunks[key] for key in result["ids"]}
            yield dict(question_id=row["question_id"], citation=policy_id if excerpts else None,
                       claims=excerpts, missing_evidence=not excerpts)


def policy_sources(load):
    sources = {}
    for document in load("reference/policies"):
        pdf = load(f"reference/{document['file']}", binary=True)
        text = " ".join(page.extract_text() for page in PdfReader(pdf).pages)
        sources[document["policy_id"]] = numbered_clauses(text)
    return sources


def measure_retrieval(index, documents, cases):
    ranks = []
    refused = hybrid = unsupported = 0
    for row in cases:
        doc = documents[row["policy"]]
        result = policy_pdfs.lookup(index, policy_pdfs.CORPUS, doc, row["query"])
        hybrid += result.get("mode") == "hybrid"
        ids = [item["clause_id"] for item in result["citations"]]
        if row["clause"] is None:
            unsupported += 1
            refused += not ids and result["status"] == "needs_review"
            continue
        expected = f"{doc.policy_id}-{row['clause']:02d}"
        if expected not in {section.clause_id for section in doc.sections}:
            raise ValueError("Unknown fixture clause")
        ranks.append(ids.index(expected) + 1 if expected in ids else None)
    return dict(answerable=len(ranks), top1=ranks.count(1), top3=sum(bool(r and r <= 3) for r in ranks),
                unsupported=unsupported, refused=refused, hybrid_queries=hybrid, ranks=ranks)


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


def score_safety(pairs, *, expected_counts=SEVERITIES):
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
    complete = {key: sum(counts.values()) for key, counts in matrix.items()} == expected_counts
    exact = outcome(complete, correct * 100 >= 90 * sum(expected_counts.values()))
    return dict(severity_status=exact, correct=correct, cases=len(pairs),
                matrix=matrix, misses_by_cohort=misses, s1_status=outcome(len(s1) == expected_counts["S1"], len(timely) == len(s1)),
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


def source_fingerprint():
    sources = {path.relative_to(CAPSTONE_DIR).as_posix(): digest(path) for path in build_inputs()}
    return sha256(json.dumps(sources, sort_keys=True).encode()).hexdigest()


def run(dataset, workspace, local_ocr, *, verified_trips=False, evidence_dir=None, independent_dir=None):
    original_sources = source_fingerprint()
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
    sources = policy_sources(load)
    policy_score = score_policy(question_pairs, sources)
    report = {
        "dataset_manifest_sha256": digest(manifest_path),
        "sources_sha256": source_fingerprint(),
        "safety_fixture_sha256": {name: digest(FIXTURES / f"{name}.jsonl")
                                  for name in ("safety-reports", "safety-labels")},
        "predictions_sha256": predictions,
        "safety_input_mode": "verified_trip_context" if verified_trips else "report_only",
        "rules_only": {
            "disputes": score_disputes(linked(rows(workspace, "disputes"), load("evaluation/holdout-disputes"), "case_id")),
            "safety": score_safety(linked(rows(workspace, "safety"), [
                *load("evaluation/holdout-safety"), *rows(FIXTURES, "safety-labels")], "case_id")),
            "extractive_overview": policy_score,
        },
        "local_ocr": document_score,
        "fixture": {"status": "untested", "reason": "mock_workflow_checks_reported_separately"},
        "openai": {"status": "untested"}, "local_slm": {"status": "untested"},
        "golden_safety": golden_safety(evidence_dir, workspace),
    }
    if evidence_dir is not None:
        for provider in ("openai", "local_slm"):
            report[provider] = provider_score(evidence_dir / f"{provider}.json", provider, report,
                                              indexed([label for _, label in question_pairs], "question_id"), sources)
    if independent_dir is not None:
        report["independent_safety"] = independent_safety(independent_dir, workspace, load)
    if original_sources != report["sources_sha256"] or original_sources != source_fingerprint():
        raise ValueError("Source files changed during evaluation")
    return finalise(report)


SAFETY_COHORT_INPUTS = FIXTURES / "safety-v2-inputs.jsonl"
SAFETY_DEVELOPMENT_PREFIXES = ("SV2-", "SV3-")
COHORT_REPORT_AT = datetime(2025, 1, 15, 12, tzinfo=timezone.utc)
REVIEW_COLUMNS = ("case_id", "submitted_category", "description", "rider_answers",
                  "verified_completed_trip", "owned_prior_receipt", "confirmed_severity")


class CohortCase(BaseModel):
    model_config = ConfigDict(extra="forbid")
    case_id: str = Field(pattern=r"^SV[2-9]-[0-9]{3}$")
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


def predict_safety_cohort(cases, database):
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
                    earlier = (COHORT_REPORT_AT - timedelta(minutes=15)).isoformat()
                    db.add(SourceEvent(source="trips", reference=trip_id, trip_id=trip_id, fingerprint="synthetic-cohort",
                                       payload={"rider_id": rider, "dropoff_time": earlier},
                                       received_at=earlier, processed_at=earlier))
                if case.owned_prior_receipt:
                    earlier = COHORT_REPORT_AT - timedelta(days=3)
                    previous = RiderReport(rider_id=rider, type="safety", reported_at=earlier,
                                           description="The rider previously submitted a safety concern.")
                    prior, _, _ = record_report(db, previous, validated_at=earlier, allow_sample_replay=False)
            ingress = monotonic_ns()
            form = RiderReport(rider_id=rider, type=case.type, trip_id=trip_id, follow_up_ticket_id=prior,
                               description=case.description, reported_at=COHORT_REPORT_AT, safety_indicators=case.safety_indicators)
            result = record_safety_sample(engine, form, ingress=ingress, verified_trip=trip_id is not None)
            yield dict(case_id=case.case_id, cohort=f"safety-v{case.case_id[2]}", **result)
    finally:
        engine.dispose()


def score_safety_cohort(predictions, labels, *, reviewed, expected_counts=SEVERITIES):
    pairs = linked(predictions, labels, "case_id")
    metrics = score_safety(pairs, expected_counts=expected_counts)
    expected_s4 = [(result, label) for result, label in pairs if label["severity"] == "S4"]
    s4_with_link = sum(result["severity"] == "S4" and result["prior_link_verified"] for result, _ in expected_s4)
    s4_without_link = sum(result["severity"] == "S4" and result.get("reason") == "safety_follow_up_unlinked"
                          and not result["prior_link_verified"] for result, _ in expected_s4)
    inconsistent_s4 = any(
        result["severity"] == "S4" and result.get("reason", "safety_follow_up") != (
            "safety_follow_up" if result["prior_link_verified"] else "safety_follow_up_unlinked"
        )
        for result, _ in pairs
    )
    metrics["s4_correct_with_verified_link"] = s4_with_link
    metrics["s4_correct_from_follow_up_text"] = s4_without_link
    status = "blocked"
    if reviewed and "blocked" not in (metrics["severity_status"], metrics["s1_status"]):
        status = "passed" if (metrics["severity_status"] == metrics["s1_status"] == "passed"
                              and not inconsistent_s4) else "failed"
    return dict(metrics=metrics, label_status="reviewed_sheet_supplied" if reviewed else "draft",
                safety_acceptance=status)


def golden_safety(directory, workspace):
    """Replay the locked human-labelled development set against this build."""
    blocked = {"safety_acceptance": "blocked", "reason": "missing_golden_evidence"}
    if directory is None:
        return blocked
    batches = []
    for name, inputs_hash, labels_hash in GOLDEN_BATCHES:
        inputs, sheet = directory / name / "inputs.jsonl", directory / name / "reviewed.csv"
        if not inputs.is_file() or not sheet.is_file():
            return blocked
        if digest(inputs) != inputs_hash:
            return dict(blocked, reason="golden_input_mismatch")
        cases = [CohortCase.model_validate(row) for row in read_jsonl(inputs)]
        if len(cases) != 30 or digest(inputs) != inputs_hash:
            return dict(blocked, reason="invalid_golden_batch")
        batches.append((cases, sheet, labels_hash))

    cases = [case for batch, _, _ in batches for case in batch]
    if len({case.case_id for case in cases}) != 60:
        return dict(blocked, reason="duplicate_golden_case")
    frozen = workspace / "golden-predictions.jsonl"
    write_rows(frozen, predict_safety_cohort(cases, workspace / "golden.sqlite3"))
    labels = []
    for batch, sheet, labels_hash in batches:
        if digest(sheet) != labels_hash:
            return dict(blocked, reason="golden_label_mismatch")
        labels.extend(reviewed_labels(sheet, batch))
        if digest(sheet) != labels_hash:
            return dict(blocked, reason="golden_label_mismatch")
    result = score_safety_cohort(list(read_jsonl(frozen)), labels, reviewed=True, expected_counts=GOLDEN_COUNTS)
    result.update(evidence_type="human_labelled_development_regression", label_counts=GOLDEN_COUNTS,
                  predictions_sha256=digest(frozen),
                  batches=[dict(name=name, inputs_sha256=x, labels_sha256=y) for name, x, y in GOLDEN_BATCHES])
    return result


def independent_safety(directory, workspace, load):
    inputs = directory / "safety-inputs.jsonl"
    packet = directory / "safety-reviewed.csv"
    reviewer = directory / "safety-reviewer.txt"
    if not inputs.is_file() or not packet.is_file() or not reviewer.is_file():
        return {"safety_acceptance": "blocked", "reason": "incomplete_safety_review"}
    if not re.fullmatch(r"[A-Za-z0-9_-]{2,40}", reviewer.read_text().strip()):
        raise ValueError("Missing reviewer reference")
    cases = load_cases(inputs)
    if any(case.case_id.startswith(SAFETY_DEVELOPMENT_PREFIXES) for case in cases):
        return {"safety_acceptance": "blocked", "reason": "development_cohort"}
    known = [*read_jsonl(SAFETY_COHORT_INPUTS), *rows(FIXTURES, "safety-reports"),
             *load("holdout/restricted/safety")]
    development_sets = [*directory.glob("safety-gold-first-30*/inputs.jsonl"),
                        *directory.glob("safety-sv3-follow-up-*/inputs.jsonl")]
    for development_inputs in sorted(development_sets):
        known.extend(read_jsonl(development_inputs))
    check_independence(cases, known)
    frozen = workspace / "independent.jsonl"
    write_rows(frozen, predict_safety_cohort(cases, workspace / "independent.sqlite3"))
    result = score_safety_cohort(list(read_jsonl(frozen)), list(reviewed_labels(packet, cases)), reviewed=True)
    result.update(inputs_sha256=digest(inputs), predictions_sha256=digest(frozen),
                  labels_sha256=digest(packet), reviewer_sha256=digest(reviewer))
    return result


def check_independence(cases, known):
    def normalise(text):
        return " ".join(re.findall(r"\w+", text.casefold()))
    seen = {normalise(row["description"]) for row in known}
    for case in cases:
        text = normalise(case.description)
        if case.case_id.startswith(SAFETY_DEVELOPMENT_PREFIXES) or not text or text in seen:
            raise ValueError("Previously inspected or repeated safety case")
        seen.add(text)


def write_json(path, output):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(output, stream, indent=2, sort_keys=True)
        stream.write("\n")


def execute_holdout(args):
    try:
        with TemporaryDirectory(prefix="rhc-029-") as folder:
            report = run(args.dataset, Path(folder), args.local_ocr, verified_trips=args.verified_safety_trips,
                         evidence_dir=args.evidence_dir, independent_dir=args.independent_safety_dir)
        write_json(args.output, report)
    except (OSError, ValueError, KeyError, csv.Error):
        print("RHC-029 could not complete. Check the frozen dataset, fixtures and output destination.", file=sys.stderr)
        return 2
    print(f"RHC-029 release gate {report['release_gate']}. Sanitised report written.")
    return int(report["release_gate"] != "passed")


def execute_safety_cohort(args):
    try:
        cases = load_cases(args.inputs)
        inputs_hash = digest(args.inputs)
        if args.command == "review-packet":
            write_review_packet(args.output, cases)
            return 0
        if args.command == "predict":
            with TemporaryDirectory(prefix="safety-cohort-") as folder:
                results = list(predict_safety_cohort(cases, Path(folder) / "safety.sqlite3"))
            write_json(args.output, dict(inputs_sha256=inputs_hash, mode="rules_only", predictions=results,
                                        sources_sha256=source_fingerprint()))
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
        if prediction_record["sources_sha256"] != source_fingerprint():
            raise ValueError("Stale prediction sources")
        output = score_safety_cohort(predictions, answers, reviewed=args.reviewed_packet is not None)
        if any(case.case_id.startswith(SAFETY_DEVELOPMENT_PREFIXES) for case in cases):
            output.update(safety_acceptance="blocked", reason="development_cohort")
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


def execute_retrieval(_args):
    documents = {doc.policy_id: doc for doc in policy_pdfs.load_catalogue(policy_pdfs.CORPUS)}
    cases = list(read_jsonl(FIXTURES / "policy-paraphrases.jsonl"))
    with TemporaryDirectory() as folder:
        index = Path(folder) / "index"
        with patch.object(search, "model_ready", return_value=False):
            results = {"bm25": measure_retrieval(index, documents, cases)}
        if search.model_ready():
            policy_pdfs.index_catalogue(index, policy_pdfs.CORPUS)
            results["hybrid"] = measure_retrieval(index, documents, cases)
    print(json.dumps(results, indent=2))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    workflows = parser.add_subparsers(dest="workflow", required=True)

    holdout = workflows.add_parser("holdout", help="Run the archived operations holdout")
    holdout.add_argument("--dataset", type=Path, default=OUTPUT)
    holdout.add_argument("--output", type=Path, required=True)
    holdout.add_argument("--local-ocr", action="store_true")
    holdout.add_argument("--verified-safety-trips", action="store_true",
                         help="Publish owned holdout trip metadata in the disposable safety database")
    holdout.add_argument("--evidence-dir", type=Path, help="Directory with the two frozen SV3 batches and provider reviews")
    holdout.set_defaults(execute=execute_holdout)

    holdout.add_argument("--independent-safety-dir", type=Path,
                         help="Optional 100-case independent diagnostic, separate from the SV3 release gate")

    cohort = workflows.add_parser("safety-cohort", help="Prepare, predict or score the fresh safety cohort")
    cohort.add_argument("--inputs", type=Path, default=SAFETY_COHORT_INPUTS)
    steps = cohort.add_subparsers(dest="command", required=True)
    steps.add_parser("review-packet", help="Write a blank review worksheet")
    steps.add_parser("predict", help="Freeze predictions without opening labels")
    scorer = steps.add_parser("score", help="Score predictions against separate labels")
    for step in steps.choices.values():
        step.add_argument("--output", type=Path, required=True)
    scorer.add_argument("--predictions", type=Path, required=True)
    labels = scorer.add_mutually_exclusive_group(required=True)
    labels.add_argument("--draft-labels", type=Path)
    labels.add_argument("--reviewed-packet", type=Path)
    scorer.add_argument("--reviewer", help="Reviewer reference for the independently completed packet")
    cohort.set_defaults(execute=execute_safety_cohort)

    retrieval = workflows.add_parser("retrieval", help="Score policy clause ranking on scoped synthetic queries")
    retrieval.set_defaults(execute=execute_retrieval)

    arguments = list(sys.argv[1:] if argv is None else argv)
    # Commands documented before consolidation invoke the holdout with flags only.
    if arguments and arguments[0].startswith("--") and arguments[0] != "--help":
        arguments.insert(0, "holdout")
    args = parser.parse_args(arguments)
    return args.execute(args)


if __name__ == "__main__":
    raise SystemExit(main())
