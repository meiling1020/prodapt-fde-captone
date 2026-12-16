"""Ingest the reviewed synthetic PDF catalogue and retrieve its versioned clauses."""

import argparse
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import re

import httpx
from typing import Literal

from pydantic import AwareDatetime, BaseModel, Field
from pypdf import PdfReader

from ...settings import CAPSTONE_DIR, SAMPLE_DIR, DatabaseSettings
from . import pinecone, search
from .search import index_path

CORPUS = SAMPLE_DIR / "policy-rag"
City = Literal["NYC", "Bengaluru", "Demo"]
Category = Literal["fare", "payment", "cancellation", "lost_item", "safety", "suspension",
                   "licence", "fraud", "privacy"]
CATEGORY_GRANT = {"safety": "safety_team", "suspension": "safety_team", "licence": "compliance"}
GRANT_LABEL = {"support": "support", "safety_team": "safety", "compliance": "compliance"}


class CatalogueError(ValueError):
    """Report an unavailable source without exposing PDF text or internal paths."""


class Section(BaseModel):
    clause_id: str
    heading: str = Field(min_length=1)
    page: int = Field(ge=1)


class Document(BaseModel):
    doc_id: str = Field(pattern=r"^RD-[A-Z]{3,4}-[A-Z]{3}$")
    policy_id: str
    version: int = Field(ge=1)
    file: str
    sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    city: City | Literal["global"]
    category: Category
    access_label: Literal["support", "safety", "compliance"]
    effective_from: AwareDatetime
    effective_to: AwareDatetime
    event_basis: str = Field(pattern=r"^[a-z_]{1,32}$")
    overrides_global: bool
    sections: list[Section] = Field(min_length=1)


class Manifest(BaseModel):
    schema_version: Literal[1]
    synthetic: Literal[True]
    documents: list[Document] = Field(min_length=1)


def load_catalogue(root):
    try:
        catalogue = Manifest.model_validate_json((root / "manifest.json").read_bytes())
        ids = set()
        for doc in catalogue.documents:
            policy_id = f"{doc.doc_id}-v{doc.version}"
            required_label = GRANT_LABEL[CATEGORY_GRANT.get(doc.category, "support")]
            if (doc.policy_id != policy_id or doc.file != f"pdfs/{policy_id}.pdf"
                    or doc.policy_id in ids or doc.access_label != required_label
                    or doc.effective_from >= doc.effective_to):
                raise ValueError
            if [section.clause_id for section in doc.sections] != [
                f"{policy_id}-{number:02}" for number in range(1, len(doc.sections) + 1)
            ]:
                raise ValueError
            ids.add(doc.policy_id)
        return catalogue.documents
    except (OSError, ValueError):
        raise CatalogueError("Policy catalogue unavailable") from None


def extract_clauses(root, doc):
    """Verify the PDF and bind each extracted body to its printed ID and page."""
    try:
        path = (root / doc.file).resolve()
        if path.parent != (root / "pdfs").resolve():
            raise ValueError
        data = path.read_bytes()
        if sha256(data).hexdigest() != doc.sha256:
            raise ValueError
        pdf = PdfReader(BytesIO(data))
        markers = re.compile(rf"(?m)^({re.escape(doc.policy_id)}-\d+)\s+")
        found = {}
        for page_num, page in enumerate(pdf.pages, 1):
            # The fixed sample layout places provenance and footer after the body.
            body = page.extract_text().split("Public references for context", 1)[0]
            segments = markers.split(body)[1:]
            for ref, passage in zip(segments[::2], segments[1::2]):
                if ref in found:
                    raise ValueError
                found[ref] = (page_num, " ".join(passage.split()))
        if list(found) != [section.clause_id for section in doc.sections]:
            raise ValueError
        clauses = {}
        for section in doc.sections:
            page, passage = found[section.clause_id]
            if page != section.page or not passage.startswith(section.heading + " "):
                raise ValueError
            key = sha256(f"{section.clause_id}/{doc.sha256}".encode()).hexdigest()
            clauses[key] = {"clause_id": section.clause_id, "page": page, "passage": passage}
        return clauses
    except Exception:
        # The PDF parser can attach source data to its diagnostics.
        raise CatalogueError("Policy PDF unavailable or inconsistent with its manifest") from None


def partition(doc):
    return sha256(doc.policy_id.encode()).hexdigest()


def texts(clauses):
    return {key: row["passage"] for key, row in clauses.items()}


def vector_metadata(doc, clauses):
    shared = doc.model_dump(mode="json", include={
        "doc_id", "policy_id", "version", "file", "sha256", "city", "category", "access_label",
        "effective_from", "effective_to", "event_basis", "overrides_global",
    })
    shared.update(source_type="policy_pdf", effective_from_epoch=doc.effective_from.timestamp(),
                  effective_to_epoch=doc.effective_to.timestamp())
    return {key: dict(shared, clause_id=row["clause_id"], page=row["page"])
            for key, row in clauses.items()}


def index_catalogue(path, root):
    # Validate every file before any write. Replay only embeds changed and missing IDs.
    documents = [(doc, extract_clauses(root, doc)) for doc in load_catalogue(root)]
    if not search.model_ready():
        raise CatalogueError("Local MiniLM files are missing")
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    expected = set()
    for doc, clauses in documents:
        search.sync_vectors(path, partition(doc), texts(clauses), metadata=vector_metadata(doc, clauses),
                            collection_name=search.POLICY_PDF_COLLECTION)
        expected.update(clauses)
    store = search.collection(path, search.POLICY_PDF_COLLECTION)
    retired = set(store.get(include=[])["ids"]) - expected
    if retired:
        store.delete(ids=sorted(retired))
    if set(store.get(include=[])["ids"]) != expected:
        raise CatalogueError("Policy index did not reconcile")
    return len(documents), len(expected)


def applicable(root, city, category, event_at):
    eligible = [doc.model_dump(mode="json") for doc in load_catalogue(root)]
    selected = search.resolve(eligible, city, category, event_at)
    return Document.model_validate(selected) if selected else None


# Rewrite only known policy concepts. The final allowlist still comes from the
# authorised PDF. Never embed arbitrary query text or split identifiers into words.
STOP_WORDS = frozenset("""
a an the at and or in on from to of for after before with by as this that these it
is are was were be been do does did has have had i my we our me you your can could
what which when how who why where may will should there about policy rule rules
""".split())
CONCEPTS = {
    "twice": "duplicate capture", "double": "duplicate", "debits": "capture",
    "reserved": "pending hold", "authorize": "approval", "authorise": "approval",
    "reimbursement": "refund", "tolls": "toll", "reconciled": "reconciliation",
    "call": "contact", "phone": "contact", "close": "closure",
    "license": "licence", "expired": "expiry", "compare": "comparison",
    "reveal": "unmasking", "undo": "reversal", "impossible": "implausible",
}
PHRASES = {
    "off course": "distance excess", "never showed up": "no show arrival",
    "cannot get out": "immediate danger", "can't get out": "immediate danger",
    "can't leave": "immediate danger", "unable to exit": "immediate danger",
}


def rank_policy(path, partition_id, passages, category, query, *, hosted=False):
    """Search a single pre-authorised version. Broad questions use its topic field."""
    topic = category.replace("_", " ")
    words = [word.strip(".,!?;:()[]\"'") for word in query.casefold().split()]
    question = " ".join(words)
    overview = re.fullmatch(
        r"(?:which (?:rule|policy) applies|what does (?:the )?policy require|what is the next step|"
        r"(?:show|explain|summarise|summarize) (?:the )?(?:policy|rules)|policy overview)"
        rf"(?: for {re.escape(topic)})?", question)
    if overview:
        # The caller already resolved an authorised, effective document. Its
        # source order is meaningful here, but a similarity score would not be.
        # A complete overview must retain later clauses such as mandatory approval.
        ids = list(passages)
        return {"mode": "scoped_overview", "ids": ids, "relevance": dict.fromkeys(ids)}

    vocabulary = set(re.findall(r"[a-z]{2,}", " ".join(passages.values()).casefold()))
    # A generic fee clause cannot establish a specific charge for a subject
    # absent from the policy. Keep the qualifier attached to its head noun.
    for modifier, noun in zip(words, words[1:]):
        if (noun in {"fee", "surcharge", "rate", "discount", "charge"}
                and modifier not in STOP_WORDS and modifier not in vocabulary
                and not vocabulary.intersection(CONCEPTS.get(modifier, "").split())):
            return None
    expanded = []
    for word in words:
        if word not in STOP_WORDS:
            expanded.append(word)
            expanded.extend(CONCEPTS.get(word, "").split())
    for phrase, synonyms in PHRASES.items():
        if f" {phrase} " in f" {question} ":
            expanded.extend(synonyms.split())
    protected = list(dict.fromkeys(word for word in expanded if word in vocabulary))
    if not protected:
        return None
    return search.rank(path, partition_id, passages, " ".join(protected), preindexed=True, hosted=hosted)


def lookup(path, root, doc, query):
    clauses = extract_clauses(root, doc)
    result = rank_policy(path, partition(doc), texts(clauses), doc.category, query, hosted=root == CORPUS)
    if not result or not set(result["ids"]) <= clauses.keys():
        return {"status": "needs_review", "reason": "no_policy_terms", "citations": []}
    citations = [
        dict(clauses[key], policy_id=doc.policy_id, version=doc.version, file=doc.file, city=doc.city,
             retrieval_score=result["relevance"][key], rank=position)
        for position, key in enumerate(result["ids"], start=1)
    ]
    return {"status": "matches" if citations else "needs_review",
            "mode": result["mode"], "vector_backend": result.get("vector_backend"), "citations": citations}


def main():
    parser = argparse.ArgumentParser(description="Index the bundled RideDesk policy PDFs locally.")
    parser.add_argument("--database", type=Path, default=CAPSTONE_DIR / DatabaseSettings().database_path,
                        help="Application database path used to locate the local vector index")
    parser.add_argument("--publish-pinecone", action="store_true",
                        help="Also upload bundled synthetic policy embeddings to the configured index")
    args = parser.parse_args()
    path = index_path(args.database.resolve())
    try:
        documents, clauses = index_catalogue(path, CORPUS)
    except CatalogueError as exc:
        parser.exit(1, f"{exc}\n")
    except Exception:
        parser.exit(1, "Policy index unavailable\n")
    print(f"Indexed {documents} PDFs and reconciled {clauses} SQLite vectors in {path}")
    if args.publish_pinecone:
        if not pinecone.configured():
            parser.exit(1, "Pinecone configuration missing. The SQLite index is ready.\n")
        store = search.collection(path, search.POLICY_PDF_COLLECTION)
        try:
            for doc in load_catalogue(CORPUS):
                part = partition(doc)
                records = store.read(partition=part)
                pinecone.publish(part, {key: vector for key, (vector, _) in records.items()})
        except (httpx.HTTPError, KeyError, TypeError, ValueError):
            parser.exit(1, "Pinecone publication failed. The SQLite index is ready.\n")
        print(f"Published {clauses} synthetic policy vectors to Pinecone")


if __name__ == "__main__":
    main()
