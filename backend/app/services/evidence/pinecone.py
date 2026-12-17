"""Pinecone transport for synthetic policies and sanitised ticket vectors."""

from functools import lru_cache
from hashlib import sha256
from math import isfinite
import re

import httpx

from ...settings import settings

API = "https://api.pinecone.io"
VERSION = "2025-10"
DIMENSION = 384
# Approximate cosine search returned 1.00012875 on identical demo embeddings.
COSINE_TOLERANCE = 0.001
CLIENT = httpx.Client(timeout=4, trust_env=False)


def namespace(partition, ids):
    revision = sha256("".join(sorted(ids)).encode()).hexdigest()
    return f"ridedesk-minilm-{partition[:16]}-{revision[:32]}"


def request(method, url, **kwargs):
    return CLIENT.request(
        method, url, headers={"Api-Key": settings.pinecone_api_key.get_secret_value(),
                              "X-Pinecone-Api-Version": VERSION},
        **kwargs,
    )


@lru_cache(maxsize=2)
def index_host(name):
    response = request("GET", f"{API}/indexes/{name}")
    response.raise_for_status()
    index = response.json()
    if index["metric"] != "cosine" or index["dimension"] != DIMENSION or not index["status"]["ready"]:
        raise ValueError("Pinecone index must be ready and use 384-dimensional cosine vectors")
    host = index["host"]
    if not re.fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+)*\.pinecone\.io", host):
        raise ValueError("Invalid Pinecone index host")
    return f"https://{host}"


def configured():
    return bool(settings.pinecone_index and settings.pinecone_api_key.get_secret_value())


def publish(partition, vectors):
    _upsert(namespace(partition, vectors), vectors)


def _upsert(space, vectors, *, metadata=None):
    host = index_host(settings.pinecone_tickets_index if metadata is not None else settings.pinecone_index)
    response = request("POST", f"{host}/vectors/upsert", timeout=8, json={
        "namespace": space,
        "vectors": [{"id": key, "values": embedding, "metadata": {"chunk_id": key, **(metadata[key] if metadata else {})}}
                    for key, embedding in vectors.items()],
    })
    response.raise_for_status()
    if response.json()["upsertedCount"] != len(vectors):
        raise ValueError("Pinecone upsert did not reconcile")


def rank(partition, ids, embedding):
    return _query(namespace(partition, ids), ids, embedding)


def _query(space, ids, embedding, *, scope=None, allow_missing=False):
    host = index_host(settings.pinecone_tickets_index if scope else settings.pinecone_index)
    response = request("POST", f"{host}/query", json={
        "namespace": space,
        "vector": embedding,
        "topK": len(ids),
        "includeValues": False,
        "includeMetadata": False,
        "filter": {**(scope or {}), "chunk_id": {"$in": sorted(ids)}},
    })
    response.raise_for_status()
    matches = response.json()["matches"]
    scores = {match["id"]: float(match["score"]) for match in matches}
    if (len(scores) != len(matches) or not scores.keys() <= ids
            or (not allow_missing and scores.keys() != ids)
            or not all(isfinite(score) and abs(score) <= 1 + COSINE_TOLERANCE for score in scores.values())):
        raise ValueError("Pinecone returned invalid or out-of-scope matches")
    return {key: max(-1.0, min(1.0, score)) for key, score in scores.items()}


def rank_tickets(city, service, window, zones, vectors, embedding):
    """Search only the locally authorised ticket revisions in this window."""
    if city not in ("Bengaluru", "NYC") or service not in {
        "payments", "network", "maps", "location", "device", "pricing", "fares"
    } or type(window) is not int:
        raise ValueError("Invalid incident scope")
    if not vectors or len(vectors) > 5000 or vectors.keys() != zones.keys() or any(
        not re.fullmatch("[0-9a-f]{64}", key) or not re.fullmatch("[A-Z0-9_-]{1,12}", zone)
        for key, zone in zones.items()
    ):
        raise ValueError("Invalid ticket selection")
    space = "tickets-v1-" + city.lower()
    scope = {"service": service, "window": window}
    filters = {**scope, "zone": {"$in": sorted(set(zones.values()))}}
    ids = vectors.keys()
    scores = _query(space, ids, embedding, scope=filters, allow_missing=True)
    missing = sorted(ids - scores.keys())
    if not missing:
        return scores
    for start in range(0, len(missing), 100):
        batch = missing[start:start + 100]
        _upsert(space, {k: vectors[k] for k in batch},
                metadata={k: {**scope, "zone": zones[k]} for k in batch})
    return _query(space, ids, embedding, scope=filters)
