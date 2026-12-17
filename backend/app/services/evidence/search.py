"""Rank protected records only. SQLite decides what can be cited."""

import logging
import re
import httpx
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from functools import lru_cache
from hashlib import sha256
from math import fsum, hypot
from pathlib import Path
from time import monotonic

from rank_bm25 import BM25Plus
from sqlalchemy import select

from ...models import SourceEvent
from ...settings import settings
from . import minilm, pinecone
from .fares import tariff
from .vector_store import VectorStore

LOG = logging.getLogger(__name__)
MODEL = Path(__file__).resolve().parents[4] / ".runtime" / "minilm"
MODEL_FILES = minilm.MODEL_FILES
WORKER = ThreadPoolExecutor(max_workers=1)
HOSTED_WORKER = ThreadPoolExecutor(max_workers=1)
EVIDENCE_COLLECTION = "protected_minilm_v1"
POLICY_PDF_COLLECTION = "policy_pdf_minilm_v1"


def index_path(db_path):
    return Path(db_path).resolve().with_suffix(".vectors")


def fuse(*rankings):
    """Each branch gets one vote per chunk. Rank starts at one."""
    scores = defaultdict(float)
    for branch in rankings:
        for rank, key in enumerate(dict.fromkeys(branch), 1):
            scores[key] += 1 / (settings.rrf_k + rank)
    return sorted(scores, key=lambda key: (-scores[key], key))[:settings.top_k]


def terms(text):
    return re.findall(r"\w+", text.casefold())


def keywords(chunks, query):
    """Rebuild the small lexical index from the current permitted records."""
    keys = sorted(chunks)
    index = BM25Plus([terms(chunks[k]) for k in keys], delta=0)
    scores = dict(zip(keys, index.get_scores(terms(query))))
    return [k for k in sorted(keys, key=lambda k: (-scores[k], k)) if scores[k] > 0][:settings.search_candidates]


def model():
    return minilm.encoder(MODEL / "onnx")


@lru_cache(maxsize=8)
def collection(path, name=EVIDENCE_COLLECTION):
    return VectorStore(path, name)


def sync_vectors(path, partition, chunks, *, metadata=None, collection_name=EVIDENCE_COLLECTION):
    """Reconcile only the chosen partition. Cache vectors and metadata without passages."""
    store = collection(path, collection_name)
    existing = store.read(partition=partition)
    missing = sorted(chunks.keys() - existing.keys())
    if missing:
        existing.update((key, (vector, {})) for key, vector in
                        zip(missing, model()([chunks[key] for key in missing]), strict=True))
    rows = {key: (existing[key][0], dict(metadata[key] if metadata else {}, partition=partition))
            for key in chunks}
    if rows != existing:
        store.reconcile(partition, rows)
    return store


def model_ready():
    return all((MODEL / "onnx" / name).is_file() for name in MODEL_FILES)


def cosine_similarity(query, vector):
    scale = hypot(*query) * hypot(*vector)
    return fsum(q * v for q, v in zip(query, vector, strict=True)) / scale if scale else 0.0


def cosine_relevance(query, vector):
    return min(1.0, max(0.0, cosine_similarity(query, vector)))


def score_vectors(store, partition, chunks, embedding):
    records = store.get(ids=sorted(chunks), where={"partition": partition}, include=["embeddings"])
    if set(records["ids"]) != chunks.keys():
        return {}
    return {key: cosine_similarity(embedding, vector)
            for key, vector in zip(records["ids"], records["embeddings"], strict=True)}


def vectors(path, partition, chunks, query):
    store = sync_vectors(path, partition, chunks)
    scores = score_vectors(store, partition, chunks, model()([query])[0])
    return sorted(scores, key=lambda key: (-scores[key], key))[:settings.search_candidates]


def hosted_scores(started, operation, *args):
    """Reserve time for local cosine search if the provider cannot answer."""
    remaining = settings.vector_timeout_seconds - (monotonic() - started)
    if remaining <= 0.25 or not pinecone.configured():
        return None
    request = HOSTED_WORKER.submit(operation, *args)
    try:
        return request.result(timeout=min(4.0, remaining - 0.25))
    except (httpx.HTTPError, KeyError, TypeError, ValueError, TimeoutError):
        # Provider diagnostics can include request details.
        return None
    finally:
        request.cancel()


def indexed_vectors(path, partition, chunks, query, *, hosted=False):
    """Try hosted policy search, then score the authorised SQLite vectors exactly."""
    started = monotonic()
    embedding = model()([query])[0]
    if hosted:
        scores = hosted_scores(started, pinecone.rank, partition, chunks.keys(), embedding)
        if scores:
            return scores, "pinecone"
    if not (path / "vectors.sqlite3").is_file():
        return {}, None
    store = collection(path, POLICY_PDF_COLLECTION)
    return score_vectors(store, partition, chunks, embedding), "sqlite"


def rank(path, partition, chunks, query, *, preindexed=False, hosted=False):
    """A missing model or a slow vector index must never widen permissions."""
    started = monotonic()
    lexical = keywords(chunks, query) if chunks else []
    mode, ids = "bm25_only", lexical[:settings.top_k]
    relevance = {}
    backend = None
    try:
        # Only explicit setup may download model files. Offline starts remain usable.
        if chunks and model_ready():
            vector_search = indexed_vectors if preindexed else vectors
            job = WORKER.submit(vector_search, path, partition, chunks, query,
                                **({"hosted": hosted} if preindexed else {}))
            try:
                ranked = job.result(timeout=settings.vector_timeout_seconds)
            finally:
                # Drop queued requests if the local index is stalled.
                job.cancel()
            if preindexed:
                scores, backend = ranked
                semantic = sorted(scores, key=lambda key: (-scores[key], key))[:settings.search_candidates]
                relevance = {key: min(1.0, max(0.0, score)) for key, score in scores.items()}
            else:
                semantic = ranked
            if not semantic or not set(semantic) <= chunks.keys():
                raise ValueError("Stale vector results")
            mode, ids = "hybrid", fuse(lexical, semantic)
    except Exception:
        # Library errors can include document bodies. Log only operational metadata.
        pass
    generation = sha256("".join(sorted(chunks)).encode()).hexdigest()[:16]
    LOG.info("retrieval mode=%s generation=%s latency_ms=%d", mode, generation,
             (monotonic()-started)*1000)
    result = {"mode": mode, "generation": generation, "ids": ids}
    if preindexed:
        if mode == "bm25_only":
            query_terms = set(terms(query))
            relevance = {key: len(query_terms.intersection(terms(chunks[key]))) / len(query_terms) for key in ids}
        result["relevance"] = {key: relevance[key] for key in ids}
        result["vector_backend"] = backend if mode == "hybrid" else None
    return result


def resolve(policies, city, category, when):
    """An explicit local override is the only tie-breaker between city and global."""
    candidates = [p for p in policies if p["category"] == category and p["city"] in (city, "global")
                  and datetime.fromisoformat(p["effective_from"]) <= when < datetime.fromisoformat(p["effective_to"])]
    local = [p for p in candidates if p["city"] == city]
    if len(candidates) == 2 and len(local) == 1 and local[0].get("overrides_global") is True:
        return local[0]
    return candidates[0] if len(candidates) == 1 else None


def fare_source(db, scope):
    """Resolve from the bound trip. An overlapping publication also invalidates a read."""
    row = db.get(SourceEvent, ("fares", scope.trip_id))
    if not row or not row.processed_at:
        return None
    fare = row.payload
    trip = db.get(SourceEvent, ("trips", scope.trip_id)).payload
    policies = db.scalars(select(SourceEvent.payload).where(
        SourceEvent.source == "policies", SourceEvent.processed_at.is_not(None)))
    policy = resolve(policies, fare["city"], "fare", datetime.fromisoformat(trip["pickup_time"]))
    if not policy:
        return None
    # The meter adapter verifies the linked version and the reviewed clause digest.
    citation = tariff(trip, fare, policy)["policy"]
    # Join continuation lines before ranking the reviewed fare clauses.
    lines = policy["clauses"][1:]
    clauses = re.split(r" (?=\d+\. )", " ".join(lines))
    return citation, clauses


def policy_search(db, scope, route=None):
    source = fare_source(db, scope)
    if not source:
        return {"status": "needs_review"}
    citation, clauses = source
    # The stable key binds the exact reviewed wording to its source and version.
    chunks = {sha256(f"{citation}/{line}".encode()).hexdigest(): line for line in clauses}
    path = index_path(db.get_bind().url.database)
    partition = sha256(citation.encode()).hexdigest()
    # The full policy already passed the mandatory checks. Rank explanatory text only.
    query = "fare fixed fee rate refundable balance"
    if route and route.change:
        query = "verified rider change dispatch alternative measured travel"
    elif route and route.deviation:
        query = "detour excess planned distance overcharge corrections"
    result = rank(path, partition, chunks, query)
    chosen = result.pop("ids")
    if not chosen or not set(chosen) <= chunks.keys():
        return {"status": "needs_review"}
    result["citations"] = [chunks[k] for k in chosen]
    return dict(result, policy=citation)


if __name__ == "__main__":
    if not model_ready():
        minilm.provision(MODEL)
    print("Local embedding dimensions:", len(model()(["fare policy"])[0]))
