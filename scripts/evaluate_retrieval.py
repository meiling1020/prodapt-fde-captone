"""Offline policy clause ranking diagnostic on scoped synthetic queries."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from app.services.evidence import policy_pdfs as pdf, search
from app.settings import CAPSTONE_DIR


def measure(index, documents, cases):
    ranks = []
    refused = hybrid = unsupported = 0
    for row in cases:
        doc = documents[row["policy"]]
        result = pdf.lookup(index, pdf.CORPUS, doc, row["query"])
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


def main():
    documents = {doc.policy_id: doc for doc in pdf.load_catalogue(pdf.CORPUS)}
    path = CAPSTONE_DIR / "tests/fixtures/quality/policy-paraphrases.jsonl"
    cases = [json.loads(line) for line in path.read_text().splitlines()]
    with TemporaryDirectory() as folder:
        index = Path(folder) / "index"
        with patch.object(search, "model_ready", return_value=False):
            results = {"bm25": measure(index, documents, cases)}
        if search.model_ready():
            pdf.index_catalogue(index, pdf.CORPUS)
            results["hybrid"] = measure(index, documents, cases)
        print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
