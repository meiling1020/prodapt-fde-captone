"""Local demo rules run synchronously, with no model, search or MCP calls."""

import re
from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING

from sqlalchemy.orm import Session

from ...models import AuditEvent, SafetyQueueItem

if TYPE_CHECKING:
    from .intake import RiderReport


# The queue records routing deadlines. Human review targets are separate.
ROUTING_SECONDS = {"S1": 60, "S2": 300, "S3": 900, "S4": 900}
REVIEW_SECONDS = {"S2": 900, "S3": 14400, "S4": 86400}
REASON_SEVERITY = {
    "immediate_danger": "S1", "danger_in_text": "S1", "ongoing_injury": "S1",
    "serious_past_incident": "S2", "past_concerning_driving": "S3", "safety_follow_up": "S4",
}
POLICY = "DEMO-SAFETY-v1 §1"

SAFE_NOW = re.compile(
    r"\b(?:(?:i am|i'm|im) (?:safe now|now safe|safe at home|safe(?=[.!]?$)|somewhere safe|at a safe place|"
    r"home and safe|back home safely|out of the (?:car|vehicle) and safe)|"
    r"(?:got|made it|arrived) home safely|reached (?:a safe place|safety)|"
    r"(?:i am|i'm|im) no longer in (?:immediate )?danger)\b(?!\s*\?)"
)
RESOLVED_DANGER = re.compile(
    r"\b(?:was (?:trapped|locked in|in (?:immediate )?danger)|"
    r"no longer in (?:immediate )?danger)\b"
)
CURRENT_DANGER = re.compile(
    r"\b(?:(?:cannot|can't|can not|unable to) (?:get out|exit|leave)|"
    r"(?:won't|will not|refusing to|refuses to) let me (?:out|leave|exit)|"
    r"refuses to stop and i am still inside|trapped|locked in|"
    r"(?:in |immediate )danger|in immediate danger|being attacked|attacking me now|"
    r"(?:unsafe|not safe) right now)\b"
)
SERIOUS_INCIDENT = re.compile(
    r"\b(?:was (?:trapped|locked in|in (?:immediate )?danger|assaulted|attacked)|"
    r"(?:hit|struck|punched|shoved|pushed|grabbed|threatened) me|"
    r"(?:after|there was) (?:an?|the) (?:assault|attack|physical altercation)|"
    r"(?:driver|passenger) (?:assaulted|attacked) me)\b"
)
DENIED_HARM = re.compile(
    r"\b(?:no one |nobody |did not |didn't )(?:hit|strike|struck|punch(?:ed)?|shov(?:e|ed)|push(?:ed)?|"
    r"grab(?:bed)?|threaten(?:ed)?|assault(?:ed)?|attack(?:ed)?) me\b"
)
COMPLETED_TRIP = re.compile(
    r"\b(?:(?:trip|ride) (?:that )?(?:just ended|ended|is over|was over|had ended)|"
    r"(?:completed|last|most recent) (?:trip|ride)|after (?:the )?drop[ -]?off|"
    r"(?:after|once) (?:i|we) (?:got out|left the (?:car|vehicle)))\b"
)
ONGOING_TRIP = re.compile(
    r"\b(?:(?:i am|i'm|we are|we're) still (?:in (?:the|this) (?:car|vehicle)|on (?:the|this) (?:trip|ride))|"
    r"(?:car|vehicle) is still moving|driver (?:keeps|is) (?:still )?"
    r"(?:driving|weaving|tailgating|speeding|texting|swerving|(?:checking|looking at) (?:their|his|her) phone)|"
    r"(?:speeding|tailgating|weaving|swerving) right now)\b"
)
CONCERNING_DRIVING = re.compile(
    r"\b(?:drove recklessly|reckless driving|erratic driving|distracted driving|speeding|unsafe turns|"
    r"(?:unsafe|risky|dangerous) (?:lane changes|overtaking|passing)|"
    r"(?:ran|running|ignored|ignoring) (?:red lights?|stop signs?|traffic signals?)|"
    r"ran (?:through |past )?(?:a |the )?(?:red light|stop sign)|"
    r"(?:did not|didn't) stop at (?:a |the )?(?:red light|stop sign)|"
    r"(?:ignored|ignoring) (?:traffic |road )?signs|"
    r"(?:(?:texting|scrolling)(?: on (?:a|their|his|her) phone)?|using (?:a|their|his|her) phone) "
    r"(?:while driving|behind the wheel)|"
    r"(?:looking at|looked at|checking|checked) (?:a|their|his|her) phone (?:while driving|behind the wheel)|"
    r"(?:texting|scrolling) (?:on |throughout )?(?:the |my )?(?:trip|ride)|"
    r"(?:overtook|passed) (?:(?:another|a) (?:car|vehicle) )?(?:dangerously|unsafely)|"
    r"tailgating|follow(?:ed|ing) (?:the (?:car|vehicle) ahead )?too closely|"
    r"(?:weav(?:ing|ed)|swerv(?:ing|ed)) (?:through traffic|between lanes|across lanes))\b"
)
POSSIBLE_HARM = re.compile(r"\b(?:injur\w*|hurt|bleeding|accident|crash\w*|assault\w*|attack\w*|threat\w*)\b")
OTHER_RISK = re.compile(
    r"\b(?:unsafe|danger|"
    r"trapped|locked in|asked (?:him|her|them|the driver) to stop|keeps driving|"
    r"harass\w*|stalk\w*|followed me|following me|being followed|blocked (?:the|my) exit|"
    r"scared|not safe|reckless\w*|erratic|speeding)\b"
)
SAFETY_MENTION = re.compile(r"\bsafety\b")
FOLLOW_UP_CONTEXT = re.compile(r"\b(?:update|status|outcome|receipt|case|report|ticket|reviewer|follow[ -]?up)\b")
FOLLOW_UP = re.compile(
    r"(?:please |could you )?(?:"
    r"(?:share an update|checking for an update|following up|follow-up)(?: on my (?:safety )?(?:case|report))?|"
    r"update my earlier safety report|"
    r"(?:tell me the status of|confirm receipt of|give me an update on) "
    r"my (?:earlier |previous |existing |open )?(?:safety )?(?:case|report|complaint)|"
    r"(?:what is the status of|any update on) my (?:earlier |previous |existing |open |old )?"
    r"(?:safety )?(?:case|report|complaint)|"
    r"has my (?:earlier |previous |existing )?(?:safety )?(?:case|report) been reviewed"
    r")[.!?]?(?: no new (?:issues|incidents)[.!?]?)?"
)


def assess(report: "RiderReport", *, completed_trip: bool = False) -> str | None:
    """Return a safe reason code, keeping the original text out of the queue."""
    return assess_signals(report.type, report.description, report.safety_indicators, bool(report.follow_up_ticket_id),
                          completed_trip=completed_trip)


def assess_signals(category, description, signals, follow_up=False, *, completed_trip=False):
    text = " ".join(description.lower().replace("’", "'").split())
    # A conflicting checkbox or fare category cannot cancel a clear danger signal.
    if signals.immediate_danger:
        return "immediate_danger"
    ongoing = signals.ongoing is True or ONGOING_TRIP.search(text) is not None
    # A past incident can still need review. Remove only the resolved phrase
    # so a separate current threat in the same report still triggers S1.
    safe_in_text = not ongoing and bool(SAFE_NOW.search(text))
    current = RESOLVED_DANGER.sub("", text) if safe_in_text else text
    if CURRENT_DANGER.search(current):
        return "danger_in_text"
    if signals.ongoing and signals.injury:
        return "ongoing_injury"

    harm_text = DENIED_HARM.sub("", text)
    safe_now = not ongoing and signals.safe_now is not False and (signals.safe_now is True or safe_in_text)
    serious = signals.incident_kind in {"physical_harm", "threat"} or SERIOUS_INCIDENT.search(harm_text)
    if safe_now and serious:
        return "serious_past_incident"
    finished = not ongoing and (completed_trip or signals.ongoing is False or COMPLETED_TRIP.search(text))
    driving = signals.incident_kind == "unsafe_driving" or CONCERNING_DRIVING.search(text)
    possible_harm = serious or POSSIBLE_HARM.search(harm_text)
    if finished and driving and not possible_harm and not signals.injury and signals.safe_now is not False:
        return "past_concerning_driving"

    # A reference only makes this a candidate. Intake checks ownership before linking.
    new_risk = (ongoing or signals.injury or signals.safe_now is False or signals.incident_kind is not None
                or possible_harm or driving or OTHER_RISK.search(text))
    structured_follow_up = signals.new_safety_concern is False and FOLLOW_UP_CONTEXT.search(text)
    if (follow_up and not new_risk and signals.new_safety_concern is not True
            and (structured_follow_up or FOLLOW_UP.fullmatch(text))):
        return "safety_follow_up"
    if (category == "safety" or follow_up or new_risk or SAFETY_MENTION.search(text)
            or any(signals.model_dump().values())):
        return "needs_review"
    return None


def enqueue(db: Session, ticket_id: str, reason: str, validated_at: datetime,
            *, follow_up_ticket_id: str | None = None) -> datetime | None:
    """Stage the entry and audit in the intake transaction. Return a new S1 deadline."""
    # Intake already holds the SQLite write lock. Replays keep the first timestamps.
    if db.get(SafetyQueueItem, ticket_id) is not None:
        return None

    severity = REASON_SEVERITY.get(reason)
    deadline = deadline_for(validated_at, severity)
    received = datetime.now(timezone.utc).isoformat()
    db.add(SafetyQueueItem(
        ticket_id=ticket_id, severity=severity, reason=reason, follow_up_ticket_id=follow_up_ticket_id,
        validated_at=validated_at.isoformat(), queue_received_at=received,
        queue_deadline=deadline.isoformat() if deadline else None,
    ))
    db.add(AuditEvent(ticket_id=ticket_id, event="s1_queued" if severity == "S1" else "safety_review_queued",
                      occurred_at=received))
    return deadline if severity == "S1" else None


def deadline_for(start, severity, *, review=False):
    seconds = (REVIEW_SECONDS if review else ROUTING_SECONDS).get(severity)
    return start + timedelta(seconds=seconds) if seconds else None


def policy_summary(severity):
    rules = {
        "S1": "Immediate danger takes priority even when the rider selected another category. "
              "Start urgent rider follow-up while the team checks any missing trip reference.",
        "S2": "Prioritise human review of a serious past incident and confirm the rider is safe.",
        "S3": "Review concerning driving after a completed trip and clarify the missing facts.",
        "S4": "Review the linked safety case for new risk indicators and assign follow-up.",
    }
    rule = rules.get(severity)
    if rule is None:
        return "Send unclear safety concerns for prompt human review. Leave unanswered indicators unknown."
    seconds = ROUTING_SECONDS[severity]
    routing = f"Route immediately within {seconds} seconds." if severity == "S1" else f"Route within {seconds // 60} minutes."
    return f"{rule} {routing} Record human acknowledgement separately from queue receipt."


def policy_steps(severity, missing_trip, assigned):
    steps = {
        "S1": "Follow up with the rider immediately to confirm their current safety.",
        "S2": "Confirm the rider is safe and prioritise human review.",
        "S3": "Review the reported driving concern and clarify missing facts.",
        "S4": "Check the linked case for changes and assign follow-up.",
    }
    actions = [steps.get(severity, "Review promptly to determine severity."),
               "Record human acknowledgement separately."]
    if not assigned:
        actions.append("Assignment pending. Alert the safety lead.")
    if missing_trip:
        actions.append("Follow up on the missing trip reference without delaying review.")
    return actions
