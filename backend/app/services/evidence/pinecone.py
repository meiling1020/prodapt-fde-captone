"""Pinecone transport for reviewed, bundled synthetic policy vectors."""

from functools import lru_cache
from hashlib import sha256
from math import isfinite
import re

import httpx

from ...settings import settings

API = "https://api.pinecone.io"
VERSION = "2025-10"
DIMENSION = 384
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


@lru_cache(maxsize=1)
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
    host = index_host(settings.pinecone_index)
    response = request("POST", f"{host}/vectors/upsert", timeout=8, json={
        "namespace": namespace(partition, vectors),
        "vectors": [{"id": key, "values": embedding, "metadata": {"chunk_id": key}}
                    for key, embedding in vectors.items()],
    })
    response.raise_for_status()
    if response.json()["upsertedCount"] != len(vectors):
        raise ValueError("Pinecone upsert did not reconcile")


def rank(partition, ids, embedding):
    host = index_host(settings.pinecone_index)
    response = request("POST", f"{host}/query", json={
        "namespace": namespace(partition, ids),
        "vector": embedding,
        "topK": len(ids),
        "includeValues": False,
        "includeMetadata": False,
        "filter": {"chunk_id": {"$in": sorted(ids)}},
    })
    response.raise_for_status()
    matches = response.json()["matches"]
    scores = {match["id"]: float(match["score"]) for match in matches}
    if len(scores) != len(matches) or scores.keys() != ids or not all(isfinite(score) for score in scores.values()):
        raise ValueError("Pinecone results do not match the authorised policy version")
    return scores
