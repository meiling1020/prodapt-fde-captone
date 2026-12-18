"""RideDesk routing contract. Only protected signals cross the model boundary."""

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .operations.incident_chat import VOCAB

# Domain vocabulary, never a list of example requests. Unknown words are dropped locally.
TERMS = VOCAB | set("""
fare refund refunds reimbursement reimburse compensation entitled eligible credit owed money back
expensive high higher cost bill paid pay charge charged overcharged estimate estimated quote extra
calculated amount figure justified explain breakdown difference double twice debit debited settled
passenger rider driver journey ride trip detour deviation gps jump jumps suspicious spoofed manipulated
distance longer duration path direction travelled travel unusual impossible speed fraud fraudulent unauthorized unauthorised scam scammed manipulation spoofing falsified tampered faked inflated legitimate
severity urgent urgency critical priority risk danger dangerous safe safety immediate assistance help
acknowledgement acknowledged acknowledge received human escalated response reason rationale triage
licence license document documents valid validity compliance expiry expired expires current prior older
previous renewed renewal compare differ mismatch discrepancies match ocr readable scans verification
review findings flagged next actions advice guidelines policy applies applicable rules clause
incident incidents platform disruption outage error group cluster grouped alert signals impact
lost item belongings return missing found summary summarize summarise assignee status responsible
handling assigned progress open closed resolved pending overview context details update working
want need please could would should can may did does has been any much eligible how come serious widespread happening investigate patterns getting whether
then about again more elaborate same across them us our these those take mine queue
""".split())

CAPABILITIES = {
    "support": "individual fare disputes, lost items or trip details",
    "safety": "danger, triage, severity or human acknowledgement",
    "compliance": "driver licence validity, OCR or comparison",
    "incident": "platform outage, alerts or groups of tickets",
}
TASKS = {
    "summary": "ticket overview", "assignment": "current owner", "status": "ticket progress",
    "payment_review": "suspected payment fraud, scam, unauthorized charge or duplicate settlement",
    "gps_review": "suspected fare fraud, scam, GPS spoofing or route manipulation, check GPS evidence",
    "route": "detour, GPS anomaly or distance", "trip": "ride duration and summary",
    "higher_fare": "fare breakdown or extra charge", "refund": "eligible reimbursement amount, money back",
    "refund_reason": "explain reimbursement calculation", "payment": "transaction or settlement",
    "policy": "applicable policy", "next_step": "recommended action",
    "severity": "seriousness of risk, severity, urgency or priority", "severity_reason": "explain risk rating",
    "steps": "immediate response", "acknowledgement": "human acknowledgement",
    "licence": "licence comparison and review findings",
    "analysis": "questions about this incident, impact, reasons, investigation or advice", "preview": "take over or assign matched tickets to the person asking",
    "clarify": "unclear, unrelated or conflicting requests",
}


class RouteFacts(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)
    workspace: Literal["support", "safety", "compliance", "incident"]
    words: tuple[str, ...] = Field(min_length=1, max_length=64)
    choices: tuple[str, ...] = Field(min_length=1, max_length=20)
    previous: str | None = None

    @field_validator("words")
    @classmethod
    def safe_words(cls, value):
        if not set(value) <= TERMS:
            raise ValueError("Invalid routing vocabulary")
        return value

    @field_validator("choices")
    @classmethod
    def safe_choices(cls, value):
        if not set(value) <= TASKS.keys():
            raise ValueError("Invalid routing choice")
        return value

    @field_validator("previous")
    @classmethod
    def safe_history(cls, value):
        if value is not None and value not in TASKS:
            raise ValueError("Invalid topic")
        return value


def options(facts):
    return {**{key: TASKS[key] for key in facts.choices},
            **{"open_" + key: label for key, label in CAPABILITIES.items() if key != facts.workspace},
            "clarify": TASKS["clarify"]}


def fraud_signal(words):
    """Identify explicit fraud concerns within an authorised review scope."""
    signals = set(words)
    if signals & {"danger", "dangerous", "safety", "urgent", "immediate", "licence", "license", "not", "no"}:
        return False
    return bool(signals & {"fraud", "fraudulent", "unauthorized", "unauthorised", "scam", "scammed", "spoofing", "spoofed"}
                or (signals & {"gps", "route", "distance", "fare"}
                    and signals & {"manipulation", "manipulated", "falsified", "tampered", "faked"}))


def protected_words(phrase):
    return tuple(word for word in re.findall(r"[a-z]+", phrase) if word in TERMS)[:64]


PROMPT = ("Route a RideDesk question using its filtered words, workspace and previous topic. "
          "Use gps_review for suspected fare fraud or GPS manipulation when available. "
          "Choose the most specific available capability. Use open_ only for a different specialist. "
          "Use preview only for an explicit request to take ownership. Never execute actions. "
          "Choose clarify for conflicting requests. ")
