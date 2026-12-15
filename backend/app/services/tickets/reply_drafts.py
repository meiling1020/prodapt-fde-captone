"""Project Bitext style cues and validate model-written rider drafts."""

import csv
import re
from functools import lru_cache
from typing import Literal

from pydantic import BaseModel, ConfigDict, field_validator

from ...settings import CAPSTONE_DIR

Category = Literal["fare_dispute", "route", "payment", "lost_item", "safety", "general"]

TOPICS = {
    "fare_dispute": "your trip fare",
    "route": "the route taken on your trip",
    "payment": "your trip payment",
    "lost_item": "the item you reported missing",
    "safety": "your safety concern",
    "general": "your trip concern",
}
BITEXT_OPENERS = ("thank you for reaching out", "thank you for contacting us",
                  "i'm sorry to hear", "i understand")
BITEXT_INTENTS = {
    "fare_dispute": "get_refund",
    "route": "track_order",
    "payment": "payment_issue",
    "lost_item": "contact_human_agent",
    "safety": "complaint",
    "general": "contact_customer_service",
}
BITEXT = (CAPSTONE_DIR / "data/customer_support/raw"
          / "Bitext_Sample_Customer_Support_Training_Dataset_27K_responses-v11.csv")

# Rider-facing summaries reviewed against these exact PDF versions. The raw
# retrieved passages can contain internal procedures and never reach the model.
REVIEWED_POLICY_HASHES = {
    "RD-FAR-BLR-v1": "6ae71fd3b464d8aacca77124bb7f5fd6ddc7a0ac6c6a29c8c423f2bc8248b8da",
    "RD-FAR-BLR-v2": "72d48ea07e4e484803cb5558a3e4bd0277288442c1214d38cf0d7bbf9f5cadc9",
    "RD-FAR-NYC-v1": "2df0bb282a7aceca0334734770e6f05962dba869cfc30b41d1cee951d6c52a55",
    "RD-FAR-DEM-v1": "85d5953813bc837afa6e9eab7f2990d4ad6b052ceba36b16044a9912399bc79f",
    "RD-PAY-GLB-v1": "f17b2a13d8b32527cfc21e1d9253d20e49738754ba4c6b449e23f13ffbf29e69",
    "RD-PAY-BLR-v1": "ccd06231786c6598133b984d45b2980e35866a9d1e2dfb00c089ca51f2ba8566",
    "RD-LOST-GLB-v1": "bef5cdc158aefe51a06cd80a3798086e4a41b91a60a08d7e45e0be65bf6474c8",
    "RD-SAF-GLB-v1": "71e6ebaf145edb92a77d555eee0eabc0bf6ee484f2b01ca2e77aa25135aafe8e",
}
ROUTE_GUIDANCE = "We compare the route taken with the planned route using reliable trip records."
REFUND_REVIEW = "We review the settled fare against the verified trip fare and account for any prior corrections."
INDEPENDENT_APPROVAL = "A proposed refund requires a separate review before it can be processed."
RIDER_GUIDANCE = {
    "RD-FAR-BLR-v1-01": "We compare the booking estimate and settled fare using verified trip and route information.",
    "RD-FAR-BLR-v1-02": ROUTE_GUIDANCE,
    "RD-FAR-BLR-v1-03": REFUND_REVIEW,
    "RD-FAR-BLR-v1-04": "Please share the itemised receipt through RideDesk so it can be considered in the fare review.",
    "RD-FAR-BLR-v1-05": INDEPENDENT_APPROVAL,
    "RD-FAR-BLR-v2-01": "We check the itemised receipt against the quote and verified changes to the trip.",
    "RD-FAR-BLR-v2-02": ROUTE_GUIDANCE,
    "RD-FAR-BLR-v2-03": REFUND_REVIEW,
    "RD-FAR-BLR-v2-04": "We check each disputed receipt item against the quote, settled payment and verified trip changes.",
    "RD-FAR-BLR-v2-05": INDEPENDENT_APPROVAL,
    "RD-FAR-NYC-v1-01": "We use the trip quote, itemised receipt and confirmed trip changes to review the fare.",
    "RD-FAR-NYC-v1-02": ROUTE_GUIDANCE,
    "RD-FAR-NYC-v1-03": REFUND_REVIEW,
    "RD-FAR-NYC-v1-04": "We check whether a disputed toll or surcharge was included more than once in the settled fare.",
    "RD-FAR-NYC-v1-05": INDEPENDENT_APPROVAL,
    "RD-FAR-DEM-v1-01": REFUND_REVIEW,
    "RD-FAR-DEM-v1-02": ROUTE_GUIDANCE,
    "RD-FAR-DEM-v1-03": "We check whether a stop or route change was agreed and review any gaps in the trip evidence.",
    "RD-FAR-DEM-v1-04": INDEPENDENT_APPROVAL,
    "RD-PAY-GLB-v1-01": "A pending authorisation can reserve funds and is separate from a completed charge.",
    "RD-PAY-GLB-v1-02": "To confirm a duplicate charge, we check whether two payments settled for the same trip payment obligation.",
    "RD-PAY-GLB-v1-03": "Any previous correction for the same charge is taken into account.",
    "RD-PAY-GLB-v1-04": "A payment needs further review when the settlement status is unclear.",
    "RD-PAY-BLR-v1-01": "We compare the pending bank entry with the settled payment record to check whether it completed.",
    "RD-PAY-BLR-v1-02": "Matching amounts alone are insufficient to confirm a duplicate payment. We check whether both payments settled.",
    "RD-PAY-BLR-v1-03": "We check the in-app payment record and any masked receipt for a reported cash payment.",
    "RD-PAY-BLR-v1-04": "Previous corrections are taken into account, and a refund proposal requires a separate review.",
    "RD-LOST-GLB-v1-01": "Please share a brief item description and where you last saw it so we can check the trip report.",
    "RD-LOST-GLB-v1-02": "Lost-item follow-up can be handled through RideDesk without sharing personal contact details.",
    "RD-LOST-GLB-v1-03": "We record whether an item was found and whether its return was confirmed.",
    "RD-LOST-GLB-v1-04": "Please submit any safety concerns about a return arrangement through the RideDesk Safety report flow.",
    "RD-SAF-GLB-v1-01": "Reports of immediate danger are prioritised for urgent review by the Safety team.",
    "RD-SAF-GLB-v1-02": "Serious incidents receive priority Safety review, including when the rider has reached safety.",
    "RD-SAF-GLB-v1-03": "The Safety team reviews concerning driving after trips and can link updates to an earlier report.",
    "RD-SAF-GLB-v1-04": "The Safety team can review your report and any details that still need to be clarified.",
}


class ReplyFacts(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)
    category: Category
    refund_verified: bool = False
    policy_clause_id: str | None = None

    @field_validator("policy_clause_id")
    @classmethod
    def reviewed_clause(cls, value: str | None) -> str | None:
        if value is not None and value not in RIDER_GUIDANCE:
            raise ValueError("Unknown policy guidance")
        return value


@lru_cache(maxsize=1)
def bitext_style_cues() -> dict[str, dict[str, int]]:
    """Count reviewed phrases found in responses with a matching Bitext intent."""
    counts = {intent: dict.fromkeys(BITEXT_OPENERS, 0) for intent in BITEXT_INTENTS.values()}
    with BITEXT.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            matches = counts.get(row["intent"])
            if matches is None:
                continue
            response = row["response"].casefold()
            for phrase in matches:
                matches[phrase] += phrase in response
    return {
        category: {phrase: count for phrase, count in counts[intent].items() if count}
        for category, intent in BITEXT_INTENTS.items()
    }


UNSUPPORTED_REPLY = re.compile(
    r"\b(?:refund\w*|reimburs\w*|credit(?:ed|s)?|guarantee\w*|resolved|approved|deactivat\w*|suspend\w*"
    r"|police|emergency|address|street|avenue|coordinates|password|licen[cs]e|phone|email"
    r"|(?:we|i)\s+(?:will|shall|promise)|(?:already|have|has)\s+(?:reviewed|confirmed|investigated|escalated))\b",
    re.IGNORECASE,
)


def validate_reply(facts: ReplyFacts, value: str) -> str:
    """Accept short, unformatted prose and attach only verified financial outcomes."""
    if not isinstance(value, str):
        raise ValueError("Invalid reply draft")
    draft = " ".join(value.split())
    if (not 20 <= len(draft) <= 360 or not re.fullmatch(r"[A-Za-z ,.!?'’-]+", draft)
            or draft[-1] not in ".!?" or UNSUPPORTED_REPLY.search(draft)):
        raise ValueError("Invalid reply draft")
    for word in re.finditer(r"\b[A-Z][A-Za-z]*\b", draft):
        if word.group() not in {"I", "RideDesk", "Safety"} and draft[:word.start()].rstrip()[-1:] not in ("", ".", "!", "?"):
            raise ValueError("Invalid reply draft")
    if facts.refund_verified:
        draft += " A refund has been processed for this report."
    return draft
