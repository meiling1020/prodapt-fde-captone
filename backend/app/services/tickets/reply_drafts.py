"""Compose rider drafts from reviewed text and local Bitext tone signals."""

import csv
from functools import lru_cache
from typing import Literal

from pydantic import BaseModel, ConfigDict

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
TONE_OPTIONS = {
    "acknowledge": "Thank the rider for reporting the issue.",
    "empathy": "Acknowledge the rider's concern with empathy.",
    "direct": "Confirm receipt in a concise and neutral tone.",
}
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


class ReplyFacts(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)
    category: Category
    refund_verified: bool = False


@lru_cache(maxsize=1)
def bitext_tone_signals() -> dict[str, dict[str, int]]:
    """Count recognised tones per intent. Raw responses stay outside both model prompts."""
    counts = {intent: dict.fromkeys(TONE_OPTIONS, 0) for intent in BITEXT_INTENTS.values()}
    with BITEXT.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            tones = counts.get(row["intent"])
            if tones is None:
                continue
            response = row["response"].casefold()
            if "sorry" in response or "apolog" in response or "i understand" in response:
                tones["empathy"] += 1
            elif "thank you" in response or "thanks for" in response:
                tones["acknowledge"] += 1
            else:
                tones["direct"] += 1
    return {category: counts[intent] for category, intent in BITEXT_INTENTS.items() if any(counts[intent].values())}


def compose_reply(facts: ReplyFacts, tone: str) -> str:
    topic = TOPICS[facts.category]
    opening = {
        "acknowledge": f"Thank you for contacting us about {topic}.",
        "empathy": f"I'm sorry to hear about {topic}. Thank you for letting us know.",
        "direct": f"We received your report about {topic}.",
    }[tone]
    follow_up = ("You can use RideDesk to share any further updates with the Safety team."
                 if facts.category == "safety" else
                 "If you have any further questions about this report, please contact us through RideDesk.")
    refund = " A refund has been processed for this report." if facts.refund_verified else ""
    return f"{opening}{refund} {follow_up}"
