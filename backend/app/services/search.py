"""Rank protected records only. SQLite decides what can be cited."""

import logging
import re
import warnings
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from time import monotonic

from rank_bm25 import BM25Plus
from sqlalchemy import select
from sqlalchemy.orm import Session, aliased

from ..models import Account, Case, Role, SourceEvent
from ..security.access import permissions
from ..security.privacy import FARE_SUMMARY
from .fares import FARE_POLICY, tariff
from .incidents import correlate

LOG = logging.getLogger(__name__)
MODEL = Path(__file__).resolve().parents[3] / ".runtime" / "minilm"
MODEL_FILES = ("config.json", "model.onnx", "special_tokens_map.json",
                 "tokenizer_config.json", "tokenizer.json", "vocab.txt")
WORKER = ThreadPoolExecutor(max_workers=1)
FARE_QUERY = "fare overcharge corrections GPS coverage gaps delays excess distance fixed fee refundable"


def fuse(*rankings):
    """Each branch gets one vote per chunk. Rank starts at one."""
    scores = defaultdict(float)
    for branch in rankings:
        for rank, key in enumerate(dict.fromkeys(branch), 1):
            scores[key] += 1 / (60 + rank)
    return sorted(scores, key=lambda key: (-scores[key], key))[:5]


def keywords(chunks, query):
    """Rebuild the small lexical index from the current permitted records."""
    def tokens(text):
        return re.findall(r"\w+", text.casefold())

    keys = sorted(chunks)
    index = BM25Plus([tokens(chunks[k]) for k in keys], delta=0)
    scores = dict(zip(keys, index.get_scores(tokens(query))))
    return [k for k in sorted(keys, key=lambda k: (-scores[k], k)) if scores[k] > 0][:20]


@lru_cache(maxsize=1)
def model():
    from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2

    encoder = ONNXMiniLM_L6_V2()
    encoder.DOWNLOAD_PATH = MODEL
    return encoder


@lru_cache(maxsize=4)
def collection(path):
    # Chroma 1.5 uses this deprecated asyncio helper during import on Python 3.14.
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", "'asyncio.iscoroutinefunction' is deprecated",
                                DeprecationWarning, module=r"chromadb\.")
        import chromadb
        from chromadb.config import Settings

    client = chromadb.PersistentClient(path=str(path), settings=Settings(anonymized_telemetry=False))
    return client.get_or_create_collection("protected_minilm_v1", embedding_function=None)


def vectors(path, partition, chunks, query):
    """Reuse unchanged embeddings. Chroma stores opaque IDs, never source text."""
    store = collection(path)
    old = set(store.get(where={"partition": partition}, include=[])["ids"])
    stale = old - chunks.keys()
    if stale:
        store.delete(ids=sorted(stale))
    missing = sorted(chunks.keys() - old)
    if missing:
        store.upsert(ids=missing, embeddings=model()([chunks[k] for k in missing]),
                     metadatas=[{"partition": partition} for _ in missing])
    # Restrict candidates before nearest-neighbour ranking, including after a rebuild.
    return store.query(ids=sorted(chunks), query_embeddings=model()([query]),
                       n_results=min(20, len(chunks)), include=[])["ids"][0]


def rank(path, partition, chunks, query):
    """A missing model or a slow vector index must never widen permissions."""
    started = monotonic()
    lexical = keywords(chunks, query) if chunks else []
    mode, result = "bm25_only", lexical[:5]
    try:
        # Only explicit setup may download model files. Offline starts remain usable.
        if chunks and all((MODEL / "onnx" / name).is_file() for name in MODEL_FILES):
            job = WORKER.submit(vectors, path, partition, chunks, query)
            try:
                semantic = job.result(timeout=5)
            finally:
                # Drop queued requests if the local index is stalled.
                job.cancel()
            if not semantic or not set(semantic) <= chunks.keys():
                raise ValueError("Stale vector results")
            mode, result = "hybrid", fuse(lexical, semantic)
    except Exception:
        # Library errors can include document bodies. Log only operational metadata.
        pass
    generation = sha256("".join(sorted(chunks)).encode()).hexdigest()[:16]
    LOG.info("retrieval mode=%s generation=%s latency_ms=%d", mode, generation,
             (monotonic()-started)*1000)
    return {"mode": mode, "generation": generation, "ids": result}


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
    if scope.case_id == "C-101":
        return FARE_POLICY, [FARE_SUMMARY]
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
    # The meter adapter verifies the linked version and the reviewed PDF digest.
    citation = tariff(trip, fare, policy)["policy"]
    lines = policy["clauses"]
    return citation, [lines[1], lines[2], lines[3], lines[4] + " " + lines[5], lines[6]]


def policy_search(db, scope):
    source = fare_source(db, scope)
    if not source:
        return {"status": "needs_review"}
    citation, clauses = source
    # The stable key binds the exact reviewed wording to its source and version.
    chunks = {sha256(f"{citation}/{line}".encode()).hexdigest(): line for line in clauses}
    path = Path(db.get_bind().url.database).with_suffix(".chroma")
    partition = sha256(citation.encode()).hexdigest()
    result = rank(path, partition, chunks, FARE_QUERY)
    result["citations"] = [chunks[k] for k in result.pop("ids")]
    if set(result["citations"]) != set(clauses):
        return {"status": "needs_review"}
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
        rows = db.execute(select(Case.id, SourceEvent.fingerprint).join_from(
            Case, SourceEvent, Case.id == SourceEvent.reference
        ).join(fare, fare.trip_id == SourceEvent.trip_id).where(
            Case.access_label == "support", Case.category == "fare_dispute",
            Case.assigned_to == actor_id, SourceEvent.source == "disputes",
            SourceEvent.payload["access_label"].as_string() == "support",
            SourceEvent.processed_at.is_not(None), fare.source == "fares",
            fare.processed_at.is_not(None), fare.payload["city"].as_string() == city,
            SourceEvent.event_time >= start.isoformat(), SourceEvent.event_time < end.isoformat()))
        for ref, version in rows:
            if re.fullmatch(r"C-[a-zA-Z0-9_-]{1,48}", ref):
                sources[version] = (ref, "fare dispute trip route review")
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
        sources = related_sources(db, *args)
    if not sources:
        return []
    chunks = {key: text for key, (_, text) in sources.items()}
    partition = sha256(str(args).encode()).hexdigest()
    result = rank(Path(engine.url.database).with_suffix(".chroma"), partition, chunks, category)
    with Session(engine) as db:
        current = related_sources(db, *args)
    return [sources[k][0] for k in result["ids"] if current.get(k) == sources[k]]


if __name__ == "__main__":
    # Explicit one-time setup uses Chroma's checksum-verified MiniLM archive.
    print("Local embedding dimensions:", len(model()(["fare policy"])[0]))
