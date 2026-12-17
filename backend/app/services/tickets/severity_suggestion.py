"""Local confidence-gated scoring for cases already awaiting Safety review."""

import re
from datetime import datetime
from functools import lru_cache
from threading import Lock

import numpy as np
from sqlalchemy import select

from ...models import ReportOriginal, RiderAlias, SafetyReviewContext, Ticket
from ...settings import CAPSTONE_DIR, settings
from ...ticket_ids import canonical_ticket_id
from ..evidence import search
from .intake import SafetyIndicators, owned_report_trip, trip_completed_before

ARTIFACT = CAPSTONE_DIR / ".runtime" / "safety-hybrid" / "forest.npz"
VERSION = 1
LEVELS = ("S1", "S2", "S3", "S4")
SCORING_SLOT = Lock()

# Only fixed safety vocabulary goes to the local encoder. For example, a
# sentence about a crossing can keep "driver ... didn't yield" but loses names,
# numbers, street names, account references and other arbitrary input.
SAFETY_WORDS = frozenset("""
    a about after again ago already am an and are at away back before behind being
    but by can can't could couldn't did didn't do does doesn't doing down during
    end ended enough even ever for from get getting go going got had has have he
    her here him his how i i'm if in inside into is isn't it just keep kept let
    like me might more my near never no none nor not now of off on once only or
    our out over past please same she should so some someone still than that the
    their them then there they this through to today too under up us very want was
    wasn't we were weren't what when where while who why will with won't would
    wouldn't yesterday yet you your
    abrupt abuse abusive acceleration aggressive aggressively alarm alone ambulance
    apologized argument arm assault attacked attempts avoid avoided
    barricade belt bleeding blocked blocking brake braked brakes braking bumped
    call called calling car careless case chase chased child close complaint
    collision complete completed concern contact control corner crash crashed
    cross crossing crosswalk cut cyclist danger
    dangerous distraction dizzy door drank driver driving dropoff drunk emergency
    exit fast fear felt fight finish finished follow followed following followup
    frightened grabbed grip hand handle harass harassed harassment harm hit hurt
    immediate incident injured injury intersection issue lane lanes late left
    light lights lock locked locking lost medical message messages mirror moved
    moving news open opened outside panic passenger passed passing pedestrian
    phone pickup police previous prior pulled push pushed ran reckless recklessly
    red report reported response restrain restrained ride rider road route rude
    safe safety scared seat seatbelt sharp shouted shouting shoved slowed speed
    speeding stop stopped stopping swerve swerved swerving ticket threatened
    threatening threat traffic trapped trip turn turned turning uncomfortable
    unlock unlocked unsafe update vehicle walked walking watch weapon window
    wrong yelled yield yielded
""".split())
WORD = re.compile(r"\b[a-z]+(?:'[a-z]+)?\b|[.!?,]")
REFERENCE = re.compile(r"\b(?:TKT|RIDER|R|C-SAFE|T|SV[2-9]|QE)-[\w-]+\b", re.I)
CONTACT = re.compile(r"\S+@\S+|(?:https?://|www\.)\S+", re.I)


def projected_description(text):
    text = CONTACT.sub(" ", REFERENCE.sub(" ", text))
    tokens = [word for word in WORD.findall(text.casefold().replace("’", "'"))
              if word in SAFETY_WORDS or word in ".!?,"]
    return re.sub(r"\s+([.!?,])", r"\1", " ".join(tokens)).strip(" .!?,")


def context_fields(indicators, verified_completed_trip, owned_prior_receipt):
    answers = SafetyIndicators.model_validate({
        key: value for key, value in indicators.items() if key in SafetyIndicators.model_fields
    })
    return {name: str(value) for name, value in answers.model_dump().items()} | {
        "verified_completed_trip": str(verified_completed_trip),
        "owned_prior_receipt": str(owned_prior_receipt),
    }


def verified_context(db, original, queue):
    rider = db.scalar(select(RiderAlias.reference).where(RiderAlias.alias == original.rider_alias))
    trip = owned_report_trip(db, original.trip_id, rider) if rider and original.trip_id else None
    completed = trip_completed_before(trip, datetime.fromisoformat(original.reported_at),
                                       datetime.fromisoformat(queue.validated_at))
    receipt = (queue.follow_up_ticket_id or original.indicators.get("follow_up_ticket_id")
               or original.indicators.get("follow_up_case_id"))
    receipt = canonical_ticket_id(receipt) if isinstance(receipt, str) else None
    owned = bool(receipt and receipt != original.ticket_id and db.scalar(
        select(Ticket.id).join(ReportOriginal).where(
            Ticket.id == receipt, Ticket.access_label == "safety", Ticket.deleted_at.is_(None),
            ReportOriginal.rider_alias == original.rider_alias,
        )
    ))
    return completed, owned


def review_indicators(original, context):
    answers = dict(original.indicators)
    if context:
        for key, value in context.demo_answers.items():
            if key in SafetyIndicators.model_fields and answers.get(key) is None:
                answers[key] = value
    return answers


def reviewer_inputs(db, original, queue):
    completed, owned = verified_context(db, original, queue)
    answers = review_indicators(original, db.get(SafetyReviewContext, original.ticket_id))
    return projected_description(original.description), context_fields(answers, completed, owned)


def eligible(queue):
    return queue is not None and queue.severity is None and queue.reason == "needs_review"


def review_suggestion(scores):
    (level, strongest), (_, runner_up), *_ = sorted(scores.items(), key=lambda pair: -pair[1])
    if strongest >= settings.safety_threshold and strongest - runner_up >= settings.safety_margin:
        return level
    return None


class SafetyForest:
    """Score offline-exported numeric trees without loading Python objects."""

    def __init__(self, arrays):
        if int(arrays["version"]) != VERSION or tuple(arrays["levels"]) != LEVELS:
            raise ValueError("Unsupported Safety forest")
        self.columns = tuple(str(name) for name in arrays["columns"])
        self.roots = arrays["roots"]
        self.left = arrays["left"]
        self.right = arrays["right"]
        self.features = arrays["features"]
        self.thresholds = arrays["thresholds"]
        self.values = arrays["values"]
        size = len(self.left)
        if (not 0 < size <= 100_000 or not 0 < len(self.roots) <= 400
                or self.values.shape != (size, len(LEVELS))
                or any(array.shape != (size,) for array in (self.left, self.right, self.features, self.thresholds))
                or any(array.dtype.kind != "i" for array in (self.roots, self.left, self.right, self.features))
                or any(np.any((array < -1) | (array >= size)) for array in (self.left, self.right))
                or np.any((self.roots < 0) | (self.roots >= size))
                or np.any((self.features < 0) & (self.left >= 0))
                or np.any(self.features >= len(self.columns) + 384)
                or np.any((self.left < 0) != (self.right < 0))):
            raise ValueError("Invalid Safety forest")

    def probabilities(self, vector):
        vector = np.asarray(vector, dtype=np.float32)
        if vector.shape != (len(self.columns) + 384,) or not np.all(np.isfinite(vector)):
            raise ValueError("Invalid Safety features")
        nodes = self.roots.copy()
        for _ in range(128):
            active = self.left[nodes] >= 0
            if not active.any():
                return self.values[nodes].mean(axis=0)
            parents = nodes[active]
            nodes[active] = np.where(vector[self.features[parents]] <= self.thresholds[parents],
                                     self.left[parents], self.right[parents])
        raise ValueError("Safety forest depth exceeded")


@lru_cache(maxsize=1)
def load_forest(path, _revision):
    with np.load(path, allow_pickle=False) as arrays:
        return SafetyForest(arrays)


class ScoringUnavailable(Exception):
    """The local model could not produce usable probabilities."""


def classify(text, context, *, timeout=0):
    if not text:
        return None
    if not SCORING_SLOT.acquire(timeout=timeout):
        raise ScoringUnavailable
    try:
        stat = ARTIFACT.stat()
        if not search.model_ready():
            raise ScoringUnavailable
        forest = load_forest(ARTIFACT, (stat.st_mtime_ns, stat.st_size))
        active = {f"{key}={value}" for key, value in context.items()}
        embedding, = search.model()([text])
        vector = [float(column in active) for column in forest.columns] + list(embedding)
        scores = forest.probabilities(vector)
        if (not np.all(np.isfinite(scores)) or np.any(scores < 0) or np.any(scores > 1)
                or not np.isclose(sum(scores), 1)):
            raise ScoringUnavailable
        return review_suggestion(dict(zip(LEVELS, scores, strict=True)))
    except Exception:
        # Never expose private inputs or native encoder diagnostics.
        raise ScoringUnavailable from None
    finally:
        SCORING_SLOT.release()


def suggest(text, context):
    try:
        return classify(text, context)
    except ScoringUnavailable:
        return None
