"""Rank protected records only. SQLite decides what can be cited."""

import logging
import re
import httpx
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from functools import lru_cache
from hashlib import sha256
from math import fsum, hypot
from pathlib import Path
from time import monotonic

from rank_bm25 import BM25Plus
from sqlalchemy import select
from sqlalchemy.orm import Session, aliased

from ...models import Account, Ticket, Role, SourceEvent
from ...security.access import permissions
from ...settings import settings
from . import minilm, pinecone
from .fares import tariff
from .vector_store import VectorStore
from ..operations.incidents import correlate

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
    return sorted(scores, key=lambda key: (-scores[key], key))[:settings.search_top_k]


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


def indexed_vectors(path, partition, chunks, query, *, hosted=False):
    """Try hosted policy search, then score the authorised SQLite vectors exactly."""
    started = monotonic()
    embedding = model()([query])[0]
    remaining = settings.vector_timeout_seconds - (monotonic() - started)
    if hosted and remaining > 0.25 and pinecone.configured():
        request = HOSTED_WORKER.submit(pinecone.rank, partition, chunks.keys(), embedding)
        try:
            scores = request.result(timeout=min(4.0, remaining - 0.25))
            if scores:
                return scores, "pinecone"
        except (httpx.HTTPError, KeyError, TypeError, ValueError, TimeoutError):
            # Network and provider diagnostics can include request details.
            pass
        finally:
            request.cancel()
    if not (path / "vectors.sqlite3").is_file():
        return {}, None
    store = collection(path, POLICY_PDF_COLLECTION)
    return score_vectors(store, partition, chunks, embedding), "sqlite"


def rank(path, partition, chunks, query, *, preindexed=False, hosted=False):
    """A missing model or a slow vector index must never widen permissions."""
    started = monotonic()
    lexical = keywords(chunks, query) if chunks else []
    mode, ids = "bm25_only", lexical[:settings.search_top_k]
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
    chosen = result.pop("ids")[:settings.policy_top_k]
    if not chosen or not set(chosen) <= chunks.keys():
        return {"status": "needs_review"}
    result["citations"] = [chunks[k] for k in chosen]
    return dict(result, policy=citation)


def related_sources(db, actor_id, city, category, start, end):
    """Build assigned case summaries and incident counts without report text."""
    actor = db.get(Account, actor_id)
    if (not actor or "support" not in permissions(actor) or city not in ("NYC", "Bengaluru")
            or category not in ("fare", "payment") or start >= end):
        return {}
    sources = {}
    if category == "fare":
        fare = aliased(SourceEvent)
        trace = aliased(SourceEvent)
        change = trace.payload["verified_change"]["source"].as_string()
        rows = db.execute(select(Ticket.id, SourceEvent.fingerprint, change).join_from(
            Ticket, SourceEvent, Ticket.id == SourceEvent.reference
        ).join(fare, fare.trip_id == SourceEvent.trip_id).outerjoin(trace,
            (trace.trip_id == SourceEvent.trip_id) & (trace.source == "traces")
            & trace.processed_at.is_not(None)
        ).where(
            Ticket.deleted_at.is_(None), Ticket.access_label == "support", Ticket.category == "fare_dispute",
            Ticket.assigned_to == actor_id, SourceEvent.source == "disputes",
            SourceEvent.payload["access_label"].as_string() == "support",
            SourceEvent.processed_at.is_not(None), fare.source == "fares",
            fare.processed_at.is_not(None), fare.payload["city"].as_string() == city,
            SourceEvent.event_time >= start.isoformat(), SourceEvent.event_time < end.isoformat()))
        for ref, version, change in rows:
            if re.fullmatch(r"TKT-[a-zA-Z0-9_-]{1,48}", ref):
                # Use approved facts only. Never embed a rider's report.
                summary = {"rider": "fare dispute rider change", "dispatch": "fare dispute dispatch alternative"}
                text = summary.get(change, "fare dispute trip route review")
                sources[sha256((version + text).encode()).hexdigest()] = (ref, text)
    # Incident access currently belongs to Support operators only.
    if actor.role == Role.SUPPORT:
        for item in correlate(db, record=False):
            if (item.city == city and start <= item.start < end
                    and item.service == {"payment": "payments", "fare": "fares"}[category]):
                summary = category + " incident " + str(item.alert_count) + " alerts"
                version = sha256((item.incident_id + summary).encode()).hexdigest()
                sources[version] = (item.incident_id, summary)
    return sources


def similar(engine, actor_id, city, category, start, end):
    """Internal search for a trusted caller. Never pass chat text or IDs to the encoder."""
    if start.tzinfo is None or end.tzinfo is None:
        return []
    args = actor_id, city, category, start.astimezone(timezone.utc), end.astimezone(timezone.utc)
    with Session(engine) as db:
        # SQLite's data_version changes when another connection commits. Only rebuild
        # the authorised set after a concurrent change, using the same connection.
        connection = db.connection()
        version = connection.exec_driver_sql("PRAGMA data_version").scalar()
        sources = related_sources(db, *args)
        if not sources:
            return []
        chunks = {key: text for key, (_, text) in sources.items()}
        partition = sha256(str(args).encode()).hexdigest()
        result = rank(index_path(engine.url.database), partition, chunks, category)
        if connection.exec_driver_sql("PRAGMA data_version").scalar() != version:
            db.expire_all()
            current = related_sources(db, *args)
            sources = {k: v for k, v in sources.items() if current.get(k) == v}
        return [sources[k][0] for k in result["ids"] if k in sources]


if __name__ == "__main__":
    if not model_ready():
        minilm.provision(MODEL)
    print("Local embedding dimensions:", len(model()(["fare policy"])[0]))
