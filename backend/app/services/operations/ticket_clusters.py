"""Incident-scoped ticket projections and deterministic cosine clustering."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from hashlib import sha256
import re
from time import monotonic

import numpy as np

from ..evidence import pinecone, search

# Preserve the order of operational terms, including negation. Discard all other
# tokens before encoding. Names, references and free-form instructions are never fields.
WORDS = frozenset("""
payment payments charged charge retry tried again retrying failed pending transaction
waiting still longer slow receipt arrived timeout timed out twice double duplicate
refunded refund declined processing did not never completed stuck
card cash balance deducted debited error wrong rate price fare pricing fares tariff
cost expensive surge high estimate higher lower changed after before booking booked
ride trip driver rider cancelled fee toll discount coupon missing applied incorrect
route detour street different map maps navigation location gps jump jumped
marker position offset destination pickup dropoff delayed delay issue unavailable
crash app crashed freezes frozen loading reported following up
""".split())
CONTACT = re.compile(r"\S*@\S+|(?:https?://|www\.)\S+|\S*\d\S*", re.I)


@dataclass(frozen=True)
class TicketSignal:
    key: str
    zone: str
    text: str
    labels: tuple[str, ...]
    exact: bool


def project(revision, zone, text, labels, exact):
    words = [word for word in re.findall("[a-z]+", CONTACT.sub(" ", text.lower())) if word in WORDS]
    # Canonical symptoms preserve paraphrases. Keep ordered details for clustering.
    content = " ".join((*labels, *words[:32])).strip()
    if not content:
        return None
    key = sha256(f"ticket-v1|{revision}|{zone}|{content}".encode()).hexdigest()
    return TicketSignal(key, zone, content, labels, exact)


def local_vectors(path, data, phrases):
    chunks = {sha256(t.encode()).hexdigest(): t for t in phrases}
    partition = "window-" + data.item.incident_id
    store = search.sync_vectors(path, partition, chunks, collection_name="ticket_content_v1")
    records = store.read(partition=partition)
    return {text: records[key][0] for key, text in chunks.items()}


def hosted_inputs(data, by_text, anchor):
    rows = {t.key: by_text[t.text] for t in data.tickets}
    zones = {t.key: t.zone for t in data.tickets}
    return data.item.city, data.item.service, int(data.item.start.timestamp()), zones, rows, anchor


def vectors(path, data, phrases, query):
    started = monotonic()
    by_text = local_vectors(path, data, phrases)
    anchor = search.model()([query])[0]
    # Historical symptoms and cause profiles remain local. Only ticket rows are hosted.
    scores = {text: search.cosine_similarity(anchor, vector) for text, vector in by_text.items()}
    backend = "sqlite"
    if data.tickets:
        remote = search.hosted_scores(started, pinecone.rank_tickets, *hosted_inputs(data, by_text, anchor))
        if remote is not None and remote.keys() == {t.key for t in data.tickets}:
            scores.update((t.text, remote[t.key]) for t in data.tickets)
            backend = "pinecone"
    return scores, by_text, backend


def cluster(tickets, embeddings, relevance=None, *, membership=None):
    """Frequency-first leader clustering within each zone and membership type."""
    relevance = relevance or {}
    buckets = defaultdict(Counter)
    labels = {}
    for t in tickets:
        buckets[t.zone, t.exact][t.text] += 1
        labels[t.text] = t.labels
    groups = []
    for (zone, exact), counts in sorted(buckets.items()):
        ordered = sorted(counts, key=lambda t: (-counts[t], -relevance.get(t, 0), t))
        leaders, clusters = [], []
        for text in ordered:
            vector = np.asarray(embeddings.get(text, ()), dtype=float)
            if vector.size:
                vector = vector / max(np.linalg.norm(vector), 1e-12)
            if vector.size and leaders:
                similarities = np.asarray(leaders) @ vector
                best = int(similarities.argmax())
                if similarities[best] >= search.settings.threshold:
                    clusters[best].append(text)
                    continue
            leaders.append(vector)
            clusters.append([text])
        for members in clusters:
            topics = list(dict.fromkeys(label for text in members for label in labels[text]))
            groups.append(dict(zone=zone, matched=exact, tickets=sum(counts[t] for t in members),
                               symptoms=topics[:3], summary=members[0][:120] if not topics else None))
            if exact and membership is not None:
                for text in members:
                    membership[zone, text] = groups[-1]
    return sorted(groups, key=lambda g: (not g["matched"], -g["tickets"], g["zone"]))
