"""Evaluate the Safety Random Forest and optionally export the local reviewer model."""

import argparse
from collections import Counter
from datetime import datetime
from difflib import SequenceMatcher
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

import numpy as np
import scipy
from scipy.sparse import csr_matrix, hstack
import sklearn
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_extraction import DictVectorizer
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import confusion_matrix, f1_score

from app.services.evidence import search
from app.services.tickets.intake import SafetyIndicators
from app.services.tickets import severity_suggestion as advisory
from app.settings import CAPSTONE_DIR, settings
from scripts.evaluation.evaluate_quality import (CohortCase, FIXTURES, OUTPUT, SAFETY_COHORT_INPUTS,
                                      indexed, linked, predict_safety_cohort, read_jsonl,
                                      reviewed_labels, source_fingerprint)
from scripts.datasets.operations_data import checked_file, digest, rows

LEVELS = ["S1", "S2", "S3", "S4"]
SEED = 4402
DUPLICATE_SIMILARITY = 0.90
IDENTIFIER = re.compile(r"\b(?:TKT|R|C-SAFE|T|SV[2-9]|QE)-[\w-]+\b", re.IGNORECASE)
BOILERPLATE = re.compile(
    r"^(?:reporting from the app|please read this|message for the safety team|"
    r"i need help with my ride|this concerns my driver)[.!?]\s+",
    re.IGNORECASE,
)


def clean_text(text):
    clean = BOILERPLATE.sub("", " ".join(text.casefold().replace("’", "'").split()))
    return re.sub(r"\d+", " number ", IDENTIFIER.sub(" identifier ", clean))


def canonical_text(text):
    return " ".join(re.findall(r"\w+", clean_text(text)))


def features(case, *, protected=False):
    context = advisory.context_fields(case.get("safety_indicators", {}),
                                      case["verified_completed_trip"], case["owned_prior_receipt"])
    description = case["description"]
    return (advisory.projected_description(description) if protected else clean_text(description)), context


def archived_training(dataset, fingerprints):
    def load(name):
        path = checked_file(dataset, fingerprints, name + ".jsonl")
        return rows(path.parent, path.stem)

    reports = list(load("holdout/restricted/safety"))
    trip_ids = {r["trip_id"] for r in reports if r["trip_id"]}
    trips = indexed((t for t in load("holdout/restricted/trips") if t["trip_id"] in trip_ids), "trip_id")
    for report in reports:
        trip = trips.get(report["trip_id"])
        report["verified_completed_trip"] = bool(
            trip and report["rider_id"] == trip["rider_id"]
            and datetime.fromisoformat(trip["dropoff_time"]) <= datetime.fromisoformat(report["reported_at"])
        )
        report["owned_prior_receipt"] = False
    supplements = [
        row | {"verified_completed_trip": False, "owned_prior_receipt": bool(row.get("linked_follow_up"))}
        for row in rows(FIXTURES, "safety-reports")
    ]
    return linked(reports + supplements,
                  [*load("evaluation/holdout-safety"), *rows(FIXTURES, "safety-labels")], "case_id")


def reviewed_inputs(paths):
    cohorts = {}
    for path in paths:
        manifest_path = path / "manifest.json"
        manifest = json.loads(manifest_path.read_text())
        for name, key in (("inputs.jsonl", "inputs_sha256"), ("reviewed.csv", "reviewed_sha256")):
            if digest(path / name) != manifest[key]:
                raise ValueError("A reviewed snapshot differs from its recorded digest")
        cohorts[path] = [CohortCase.model_validate(row) for row in read_jsonl(path / "inputs.jsonl")]
    indexed((case.model_dump() for group in cohorts.values() for case in group), "case_id")
    return cohorts


def unique_training(examples, held_out):
    # Compare input text only. Labels in the test snapshots never control the split.
    held_out_text = [canonical_text(case.description) for case in held_out]
    unique = {}
    excluded = set()
    train_overlap = conflicting = duplicate = 0
    for case, label in examples:
        text = canonical_text(case["description"])
        if any(SequenceMatcher(None, text, candidate, autojunk=False).ratio() >= DUPLICATE_SIMILARITY
               for candidate in held_out_text):
            train_overlap += 1
            continue
        key = (text, tuple(sorted(features(case)[1].items())))
        if key in excluded:
            conflicting += 1
            continue
        existing = unique.get(key)
        if existing:
            _, old_label = existing
            if old_label["severity"] != label["severity"]:
                del unique[key]
                excluded.add(key)
                conflicting += 2
            else:
                duplicate += 1
            continue
        unique[key] = (case, label)
    return list(unique.values()), {
        "excluded_overlap_with_test": train_overlap, "excluded_conflicting_labels": conflicting,
        "excluded_duplicate_text": duplicate,
    }


def export_forest(model, columns, holdout, path):
    trees = [estimator.tree_ for estimator in model.estimators_]
    roots = np.cumsum([0] + [tree.node_count for tree in trees[:-1]])
    arrays = dict(version=np.array(advisory.VERSION), levels=np.asarray(model.classes_, dtype=str),
                  columns=np.asarray(columns, dtype=str), roots=roots)
    for key, field in (("left", "children_left"), ("right", "children_right")):
        arrays[key] = np.concatenate([np.where(getattr(tree, field) < 0, -1, getattr(tree, field) + root)
                                      for tree, root in zip(trees, roots, strict=True)])
    arrays["features"] = np.concatenate([tree.feature for tree in trees])
    arrays["thresholds"] = np.concatenate([tree.threshold for tree in trees])
    values = np.concatenate([tree.value[:, 0, :] for tree in trees])
    arrays["values"] = values / values.sum(axis=1, keepdims=True)
    forest = advisory.SafetyForest(arrays)
    np.testing.assert_allclose([forest.probabilities(row) for row in holdout.toarray()],
                               model.predict_proba(holdout), rtol=0, atol=1e-12)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        np.savez_compressed(stream, **arrays)


def predict_model(training, test, use_minilm, *, hybrid=False, export_path=None):
    protected = export_path is not None
    train_text, train_context = zip(*(features(case, protected=protected)
                                      for case, _ in training), strict=True)
    test_text, test_context = zip(*(features(case.model_dump(), protected=protected)
                                    for case in test), strict=True)
    context = DictVectorizer()
    vectors = [(context.fit_transform(train_context), context.transform(test_context))]
    if use_minilm:
        embed = search.model()
        vectors.append((csr_matrix(embed(list(train_text))), csr_matrix(embed(list(test_text)))))
    else:
        for encoder in (TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True),
                        TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True)):
            vectors.append((encoder.fit_transform(train_text), encoder.transform(test_text)))
    model = RandomForestClassifier(n_estimators=400, class_weight="balanced_subsample",
                                   random_state=SEED, n_jobs=1)
    model.fit(hstack([train for train, _ in vectors], format="csr"),
              [label["severity"] for _, label in training])
    holdout_matrix = hstack([held_out for _, held_out in vectors], format="csr")
    if export_path:
        export_forest(model, context.get_feature_names_out(), holdout_matrix, export_path)
    predictions = model.predict(holdout_matrix).tolist()
    scores = ([dict(zip(model.classes_.tolist(), row, strict=True))
               for row in model.predict_proba(holdout_matrix).tolist()] if hybrid else [])
    groups = []
    for name in context.get_feature_names_out():
        field = name.split("=", 1)[0]
        groups.append("rider_answers" if field in SafetyIndicators.model_fields else field)
    groups.extend(["description"] * sum(train.shape[1] for train, _ in vectors[1:]))
    column_counts = Counter(groups)
    used_columns = Counter(group for group, importance in zip(groups, model.feature_importances_, strict=True)
                           if importance > 0)
    return predictions, scores, {
        group: {"encoded_columns": count, "used_for_splits": used_columns[group]}
        for group, count in sorted(column_counts.items())
    }


def metrics(expected, predicted):
    table = confusion_matrix(expected, predicted, labels=[*LEVELS, "unclassified"])
    return {
        "cases": len(expected),
        "exact": sum(a == b for a, b in zip(expected, predicted, strict=True)),
        "macro_f1": round(float(f1_score(expected, predicted, labels=LEVELS, average="macro", zero_division=0)), 4),
        "s1_expected": expected.count("S1"),
        "s1_detected": sum(a == b == "S1" for a, b in zip(expected, predicted, strict=True)),
        "false_s1": sum(a != "S1" and b == "S1" for a, b in zip(expected, predicted, strict=True)),
        "unclassified": predicted.count("unclassified"),
        "confusion": {level: {col: int(count) for col, count in zip([*LEVELS, "unclassified"], row, strict=True)
                              if count} for level, row in zip(LEVELS, table[:4], strict=True)},
    }


def review_suggestion(baseline, scores):
    if baseline["severity"] is not None or baseline["reason"] != "needs_review":
        return None
    (level, strongest), (_, runner_up), *_ = sorted(scores.items(), key=lambda pair: -pair[1])
    margin = strongest - runner_up
    return {"suggestion": advisory.review_suggestion(scores), "top_label": level, "score": round(strongest, 4),
            "margin": round(margin, 4)}


def hybrid_metrics(cases, expected, intake, scores):
    unresolved = []
    for case, label, case_scores in zip(cases, expected, scores, strict=True):
        proposal = review_suggestion(intake[case.case_id], case_scores)
        if proposal is not None:
            unresolved.append({"case_id": case.case_id, "expected": label, **proposal})
    return {
        "eligible_reviews": len(unresolved),
        "suggestions": sum(row["suggestion"] is not None for row in unresolved),
        "correct_suggestions": sum(row["suggestion"] == row["expected"] for row in unresolved),
        "false_s1_suggestions": sum(row["suggestion"] == "S1" and row["expected"] != "S1" for row in unresolved),
        "minimum_score": settings.safety_threshold,
        "minimum_margin": settings.safety_margin,
        "reviews": unresolved,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=OUTPUT)
    parser.add_argument("--manifest-sha256", required=True)
    test_data = parser.add_mutually_exclusive_group(required=True)
    test_data.add_argument("--review", type=Path, action="append", default=[])
    test_data.add_argument("--draft-sv2-holdout", action="store_true",
                           help="Score the SV2 development cohort and exclude it completely from training")
    parser.add_argument("--train-review", type=Path, action="append", default=[],
                        help="Optional reviewed training snapshot, separate from the test snapshots")
    parser.add_argument("--minilm", action="store_true", help="Use preprovisioned local MiniLM embeddings instead of TF-IDF")
    parser.add_argument("--hybrid", action="store_true", help="Measure advisory-only Random Forest suggestions")
    parser.add_argument("--export-advisory", type=Path, help="Export a local forest trained on protected text")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.export_advisory and not (args.hybrid and args.minilm):
        parser.error("--export-advisory requires --hybrid --minilm")

    manifest = args.dataset / "manifest.json"
    if digest(manifest) != args.manifest_sha256:
        raise SystemExit("The archived dataset manifest differs from the pinned digest.")
    if args.minilm and not search.model_ready():
        raise SystemExit("Provision the local MiniLM assets before using --minilm.")
    forecasts = reviewed_inputs(args.review)
    if args.draft_sv2_holdout:
        forecasts[SAFETY_COHORT_INPUTS] = [CohortCase.model_validate(row) for row in read_jsonl(SAFETY_COHORT_INPUTS)]
    held_out = [case for cases in forecasts.values() for case in cases]
    archived = archived_training(args.dataset, json.loads(manifest.read_text())["hashes"])
    draft_labels = CAPSTONE_DIR / "docs/evidence/tasks/RHC-029-ai-quality-evaluation/safety-v2-draft-labels.jsonl"
    draft_inputs = (CohortCase.model_validate(row).model_dump() for row in read_jsonl(SAFETY_COHORT_INPUTS))
    development = [] if args.draft_sv2_holdout else linked(draft_inputs, read_jsonl(draft_labels), "case_id")
    supervised = reviewed_inputs(args.train_review)
    held_out_ids = {case.case_id for case in held_out}
    if any(case.case_id in held_out_ids for cases in supervised.values() for case in cases):
        raise SystemExit("Reviewed training and test case IDs must be disjoint.")
    additional = [pair for path, cases in supervised.items()
                  for pair in linked((case.model_dump() for case in cases),
                                     reviewed_labels(path / "reviewed.csv", cases), "case_id")]
    all_training = archived + development + additional
    training, exclusion = unique_training(all_training, held_out)
    if {label["severity"] for _, label in training} != set(LEVELS):
        raise SystemExit("The training set needs at least one non-overlapping case per level.")

    predicted, scores, feature_usage = predict_model(
        training, held_out, args.minilm, hybrid=args.hybrid, export_path=args.export_advisory,
    )
    if set(feature_usage) != {
        "description", "rider_answers", "verified_completed_trip", "owned_prior_receipt",
    }:
        raise SystemExit("The worksheet model did not receive all four input groups.")
    labels = indexed(read_jsonl(draft_labels) if args.draft_sv2_holdout else
                     (label for path, cases in forecasts.items() for label in reviewed_labels(path / "reviewed.csv", cases)),
                     "case_id")
    if {case.case_id for case in held_out} != labels.keys():
        raise SystemExit("Test labels do not match the frozen case IDs.")
    expected = [labels[c.case_id]["severity"] for c in held_out]
    by_review = {}
    start = 0
    for path, cases in forecasts.items():
        stop = start + len(cases)
        by_review[path.name] = metrics(expected[start:stop], predicted[start:stop])
        start = stop
    report = {
        "mode": "offline_shadow", "seed": SEED, "estimator": "random_forest", "input_fields": feature_usage,
        "text_features": ("protected_minilm" if args.export_advisory
                          else "minilm" if args.minilm else "word_and_character_tfidf"),
        "sources_sha256": source_fingerprint(), "dataset_manifest_sha256": args.manifest_sha256,
        "draft_labels_sha256": digest(draft_labels), "draft_inputs_sha256": digest(SAFETY_COHORT_INPUTS),
        "scikit_learn": sklearn.__version__, "scipy": scipy.__version__,
        "reviews": {path.name: digest(path / "manifest.json") for path in args.review},
        "test_label_source": "sv2_draft" if args.draft_sv2_holdout else "reviewed_snapshots",
        "reviewed_training": {path.name: digest(path / "manifest.json") for path in args.train_review},
        "training_candidates": len(all_training), "training_cases": len(training), "training_exclusions": exclusion,
        "training_counts": {level: sum(label["severity"] == level for _, label in training) for level in LEVELS},
        "random_forest": metrics(expected, predicted), "by_review": by_review,
        "misclassifications": [
            {"case_id": case.case_id, "expected": target, "random_forest": prediction}
            for case, target, prediction in zip(held_out, expected, predicted, strict=True)
            if target != prediction
        ],
    }
    if args.hybrid:
        with TemporaryDirectory(prefix="rhc-safety-forest-") as folder:
            intake = {row["case_id"]: row for row in predict_safety_cohort(held_out, Path(folder) / "intake.sqlite3")}
        report["hybrid_review"] = hybrid_metrics(held_out, expected, intake, scores)
    if args.export_advisory:
        report["advisory_export"] = {"sha256": digest(args.export_advisory), "holdout_probability_parity": True}
    if args.minilm:
        report["minilm_assets_sha256"] = {name: digest(search.MODEL / "onnx" / name) for name in search.MODEL_FILES}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, sort_keys=True, indent=2)
        stream.write("\n")
    result = report["random_forest"]
    print(f'random_forest exact={result["exact"]}/{result["cases"]} S1={result["s1_detected"]}/{result["s1_expected"]} '
          f'false_S1={result["false_s1"]} macro_F1={result["macro_f1"]}')
    if args.hybrid:
        review = report["hybrid_review"]
        print(f'hybrid eligible={review["eligible_reviews"]} suggestions={review["suggestions"]} '
              f'correct={review["correct_suggestions"]} false_S1_suggestions={review["false_s1_suggestions"]}')


if __name__ == "__main__":
    main()
