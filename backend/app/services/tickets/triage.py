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
    "safety_follow_up_unlinked": "S4",
}
POLICY = "DEMO-SAFETY-v1 §1"

SAFE_NOW = re.compile(
    r"\b(?:(?:i am|i'm|im) (?:safe now|now safe|safe at home|(?:now )?in a safe place|(?:with security and )?out of danger now|safe(?=[.!]?$)|somewhere safe|at a safe place|"
    r"home and safe|back home safely|out of the (?:car|vehicle) and safe|no longer near the (?:car|cab|vehicle)|"
    r"safely (?:inside|with) [^.!?]+(?=[.!]|$)|now at (?:a |the )?(?:police (?:station|counter|desk)|staffed reception))|"
    r"(?:got|made it|arrived) home safely|"
    r"(?:i|we|and|but) (?:have |finally )?(?:reached|arrived at) "
    r"(?:safety|(?:a |the )?(?:safe place|hospital|emergency department))|"
    r"(?:i|we|and|but) (?:have )?(?:got away|escaped|got out) safely|"
    r"(?:i am|i'm|im|and am) (?:now )?home(?=[.!]|$)|"
    r"(?:i am|i'm) (?:now )?with (?:a friend|my family|security) (?:now|and safe)|"
    r"(?:i am|i'm|im) no longer in (?:immediate )?danger)\b(?!\s*\?)"
)
# A narrator can establish separation through a protected location or responders.
SEPARATED_FROM_DRIVER = re.compile(
    r"\b(?:i (?:am|'m) (?:now )?(?:secure|safe) (?:behind|at|with) (?:the )?(?:reception|security|staff)|"
    r"(?:i|we) (?:reached|arrived at|got to) [^.!?]{1,70} (?:home|house|apartment|office)"
    r"[^.!?]{0,30}\b(?:driver|cab|car|vehicle) (?:left|was gone)|"
    r"(?:driver|they) (?:left|drove away|is gone) and (?:i am|i'm|we are|we're) (?:now )?with "
    r"(?:my (?:family|friends?)|security|staff)|"
    r"(?:driver|cab|car|vehicle) was gone (?:by the time|when) (?:the )?"
    r"(?:emergency (?:team|responders?)|police|security|paramedics) arrived)\b(?!\s*\?)"
)
RESOLVED_DANGER = re.compile(
    r"\b(?:was (?:trapped|locked in|in (?:immediate )?danger)|"
    r"no longer in (?:immediate )?danger)\b"
)
CURRENT_DANGER = re.compile(
    r"\b(?:(?:cannot|can't|can not|unable to) (?:get out|exit|leave)|"
    r"(?:won't|will not|refusing to|refuses to) let me (?:out|leave|exit)|"
    r"(?:holding|keeping|blocking) (?:the |my )?(?:car )?door (?:shut|closed) while i (?:try|am trying) to (?:leave|get out)|"
    r"(?:ignores|ignoring) my (?:requests?|pleas?) to (?:get out|leave|exit)|"
    r"pulls away before i can (?:escape|get out|exit)|"
    r"doors? only open(?:s)? from (?:the )?outside and (?:nobody|no one) will open (?:it|them)|"
    r"refuses to stop and i am still inside|trapped|locked in|"
    r"(?:in |immediate )danger|in immediate danger|being attacked|attacking me now|"
    r"(?:unsafe|not safe) right now)\b"
)
THREATENED_HARM = r"(?:hit|hurt|attack|injure|kill)"
URGENT_THREAT = re.compile(
    rf"\b(?:(?:threatens|threatening|just threatened) to {THREATENED_HARM}|"
    rf"(?:says?|tells? me) (?:they|he|she) will {THREATENED_HARM} me|"
    r"(?:says?|tells? me) (?:they|he|she) will (?:drive|swerve) into oncoming traffic)\b"
)
PAST_THREAT = re.compile(
    rf"\b(?:threatened to {THREATENED_HARM}|"
    rf"(?:said|told me) (?:they|he|she) would (?:{THREATENED_HARM} me|come after me))\b"
)
DENIED_THREAT = re.compile(
    rf"\b(?:did not threaten|didn't threaten|never threatened|(?:no one|nobody) threatened) to {THREATENED_HARM}\b"
)
ACTIVE_COERCION = re.compile(
    r"\b(?:is (?:outside the (?:car|cab|vehicle)[^.!?]*\band )?"
    r"trying to (?:force|drag) me (?:back )?(?:inside|into the (?:car|cab|vehicle))|"
    r"(?:i am|i'm) (?:beside|next to|outside) the (?:car|cab|vehicle)[^.!?]*\b"
    r"(?:is|are) trying to (?:force|drag|pull) me back into it|"
    r"is (?:chasing|pursuing) me[^.!?]*(?:[.!]\s+i )?\b(?:can't|cannot|can not|unable to) get away)\b"
)
REFUSED_EXIT = re.compile(
    r"\b(?:asked|tried) to (?:leave|exit|get out)[^.!?]*[.!?]?\s*"
    r"(?:the driver |they |he |she )[^.!?]*\b(?:says?|tells? me) "
    r"(?:(?:i am|i'm) staying in the (?:car|cab|vehicle)|i have to stay|i must stay)\b"
)
ACUTE_DISTRESS = re.compile(r"\b(?:struggling to breathe|(?:cannot|can't) breathe)\b")
DENIED_DISTRESS = re.compile(r"\b(?:not struggling to breathe|no longer (?:struggling to breathe|unable to breathe))\b")
REFUSES_TO_STOP = re.compile(r"\b(?:refuses to|will not|won't) (?:stop|pull over)\b")
SERIOUS_INCIDENT = re.compile(
    r"\b(?:was (?:trapped|locked in|in (?:immediate )?danger|assaulted|attacked)|"
    r"(?:i was|we were) (?:injured|threatened)|"
    r"(?:hit|struck|punched|kicked|slapped|tried to strike|threatened to hurt|shoved|pushed|grabbed|threatened|injured) me|"
    r"swung at me|forced me back (?:on(?:to)?|into) (?:the |my )?seat|"
    r"my (?:hand|arm|leg|head|face|shoulder) (?:is|was) injured|"
    r"(?:after|there was) (?:an?|the) (?:assault|attack|physical altercation)|"
    r"survived (?:an?|the) (?:assault|attack)|"
    r"(?:got away|escaped|got out)(?: safely)? after (?:a |the )?(?:serious|major) (?:crash|collision)|"
    r"(?:driver|passenger|someone) (?:assaulted|attacked) me|"
    r"was physically (?:attacked|assaulted)|"
    r"(?:pushed|shoved|struck|hit) (?:my companion|my passenger|my friend)|"
    r"tried to (?:force|pull|drag) me back into the (?:car|cab|vehicle))\b"
)
PAST_PURSUIT = re.compile(
    r"\b(?:someone|the driver) followed me after i (?:left|exited|got out of) the (?:car|cab|vehicle)\b"
)
DENIED_HARM = re.compile(
    r"\b(?:no one |nobody |did not |didn't )(?:hit|kick(?:ed)?|slap(?:ped)?|strike|struck|punch(?:ed)?|shov(?:e|ed)|push(?:ed)?|"
    r"grab(?:bed)?|threaten(?:ed)?|assault(?:ed)?|attack(?:ed)?|injur(?:e|ed)) (?:me|my companion|my passenger|my friend)\b"
)
COMPLETED_TRIP = re.compile(
    r"\b(?:(?:trip|ride) (?:that )?(?:just ended|ended|is over|was over|had ended)|"
    r"(?:completed|last|most recent) (?:trip|ride)|after (?:the )?drop[ -]?off|"
    r"(?:after|once) (?:i|we) (?:got out|left the (?:car|vehicle)))\b"
)
ONGOING_TRIP = re.compile(
    r"\b(?:(?:i am|i'm|we are|we're) still (?:in (?:the|this) (?:car|vehicle)|on (?:the|this) (?:trip|ride))|"
    r"(?:i am|i'm|we are|we're) (?:still )?in the (?:back seat|passenger seat|cab|car|vehicle) (?:now|right now)|"
    r"(?:i am|i'm|we are|we're) (?:still )?in the (?:car|cab|vehicle) and\b|"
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
    r"(?:took both hands off the (?:steering )?wheel|changed lanes without (?:looking|checking)|"
    r"drove the wrong way down a one-way (?:street|road)|(?:failed to|didn't|did not) yield at a crossing)|"
    r"(?:ignored|ignoring|driver ignore) (?:traffic |road )?signs|"
    r"(?:(?:texting|scrolling)(?: on (?:a|their|his|her) phone)?|using (?:a|their|his|her) phone) "
    r"(?:while driving|behind the wheel)|"
    r"(?:looking at|looked at|checking|checked) (?:a|their|his|her) phone (?:while driving|behind the wheel)|"
    r"(?:texting|scrolling) (?:on |throughout )?(?:the |my )?(?:trip|ride)|"
    r"(?:overtook|passed) (?:(?:another|a) (?:car|vehicle) )?(?:dangerously|unsafely)|"
    r"roll(?:ed|ing) (?:through|past) (?:a |the )?stop sign|"
    r"turn(?:ed|ing) sharply without signall?ing|"
    r"turn(?:ed|ing) into (?:fast |moving )?traffic[^.!?]*\b(?:had to|forced to) (?:brake|slow down)|"
    r"tailgating|follow(?:ed|ing) (?:the (?:car|vehicle) ahead )?too closely|"
    r"(?:weav(?:ing|ed)|swerv(?:ing|ed)) (?:through traffic|between lanes|across lanes))\b"
)
# These behaviours require the same completed-trip and harm checks as other driving cues.
UNSAFE_MANOEUVRE = re.compile(
    r"\b(?:used the shoulder to (?:get|go|drive) (?:around|past) traffic|"
    r"(?:glanced|looked) (?:down )?at (?:a |the |their |his |her )?phone[^.!?]*\bmissed (?:a |the )?(?:road sign|signal)|"
    r"took (?:the )?(?:wet )?(?:turns|bends|corners) (?:fast enough|(?:much |far |too )?faster)"
    r"[^.!?]*\b(?:slide|slid|felt (?:un)?safe|safe)|"
    r"(?:drove|driving|went|was|while) (?:well|far) above (?:the )?(?:posted )?speed(?: limit)?|"
    r"drift(?:ed|ing) (?:over|across|onto) (?:the )?(?:lane markings|lane line|shoulder)|"
    r"(?:kept|took) (?:one |a )hand off the wheel[^.!?]*\bdrift(?:ed|ing)|"
    r"wait(?:ed|ing) until the last moment to brake at (?:red lights?|traffic lights?)|"
    r"driver (?:passed|overtook)(?: [^.!?]{1,35})? across (?:a |the )?(?:single |double )?solid line|"
    r"driver crossed (?:a |the )?(?:single |double )?solid line to (?:pass|overtake)|"
    r"took (?:a |the )?sharp (?:corner|turn)[^.!?]{0,35}\b(?:startled|scared) (?:me|us))\b"
)
LANE_CHANGE_CONCERN = re.compile(r"\b(?:was|felt) (?:concerned|worried|uneasy) about (?:the )?lane changes\b")
NO_HARM = re.compile(r"\b(?:without (?:an? )?(?:injury|injuries|accident|collision|crash)|"
                     r"(?:there was|there has been) no (?:injury|accident|collision|crash))\b")
POSSIBLE_HARM = re.compile(r"\b(?:injur\w*|hurt|bleeding|accident|crash\w*|assault\w*|attack\w*|threat\w*)\b")
OTHER_RISK = re.compile(
    r"\b(?:unsafe|danger|"
    r"trapped|locked in|asked (?:him|her|them|the driver) to stop|keeps driving|"
    r"harass\w*|stalk\w*|followed me|following me|being followed|blocked (?:the|my) exit|"
    r"scared|not safe|reckless\w*|erratic|speeding)\b"
)
SAFETY_MENTION = re.compile(r"\bsafety\b")
FOLLOW_UP_CONTEXT = re.compile(r"\b(?:update|status|outcome|receipt|case|report|ticket|reviewer|follow[ -]?up)\b")
ADMINISTRATIVE_FOLLOW_UP = re.compile(
    r"\b(?:following up on (?:the same|my (?:existing|previous)) safety (?:receipt|report|case|ticket)|"
    r"(?:change|reschedule|confirm) (?:the |my )?callback(?: time)? (?:for|on|about) "
    r"(?:my |the )?(?:existing |previous )?safety (?:report|ticket|case)|"
    r"(?:can|could) you (?:tell|let) me (?:know )?(?:if|whether) the review "
    r"(?:on|of) (?:the |my )?safety (?:ticket|report|case)[^.!?]*\b(?:closed|complete|finished))\b"
)
FOLLOW_UP = re.compile(
    r"(?:please |could you )?(?:"
    r"(?:share an update|checking for an update|following up|follow-up)(?: on my (?:safety )?(?:case|report))?|"
    r"update my earlier safety report|"
    r"(?:tell me the status of|confirm receipt of|give me an update on) "
    r"my (?:earlier |previous |existing |open )?(?:safety )?(?:case|report|complaint)|"
    r"(?:what is the status of|any update on) my (?:earlier |previous |existing |open |old )?"
    r"(?:safety )?(?:case|report|complaint)|"
    r"has my (?:earlier |previous |existing )?(?:safety )?(?:case|report) been reviewed|"
    r"confirm (?:if |whether )?my (?:earlier |previous |existing )?(?:safety )?(?:case|report) is still open|"
    r"does my (?:earlier |previous |existing )?(?:safety )?(?:case|report) have (?:an )?assigned reviewer(?: yet)?|"
    r"(?:email|send) (?:me )?(?:the )?(?:reference|case number) for "
    r"(?:my |the )?(?:earlier |existing )?safety (?:case|report|ticket)(?: i already submitted)?|"
    r"i (?:only )?want to know when i (?:should|will) hear back about my (?:existing|open) (?:safety )?(?:case|report)|"
    r"i (?:would like|need) (?:a summary of )?(?:the )?next steps? on my (?:existing|open) safety (?:case|report)|"
    r"i am checking my (?:existing|open) (?:safety )?(?:case|report) because i missed the (?:follow-up )?call"
    r")[.!?]?(?: (?:no new (?:issues|incidents)|nothing new has (?:occurred|happened)|"
    r"i am safe and nothing changed|this is just an administrative request|this message is an update request only)[.!?]?)?"
)
# Require both an earlier Safety report and an administrative request.
# Unknown sentences keep a text-only follow-up in review.
PRIOR_SAFETY_REPORT = (
    r"(?:my|our|the) (?:(?:old|older|previous|prior|earlier|existing|open|original) "
    r"safety (?:case|ticket|report|complaint|receipt|issue)|"
    r"safety (?:case|ticket|report|complaint|issue) (?:i|we) (?:already )?(?:filed|submitted|opened|reported|raised)"
    r"(?: (?:earlier|before|previously|yesterday|last week))?)"
    r"(?: #?tkt-[a-z0-9_-]{1,48})?"
)
SEMANTIC_FOLLOW_UP = re.compile(
    rf"(?:any (?:news|updates?) (?:on|about) {PRIOR_SAFETY_REPORT}|"
    rf"(?:what is|what's) (?:the )?(?:status|outcome) (?:of|on|for) {PRIOR_SAFETY_REPORT}|"
    rf"(?:has|was) {PRIOR_SAFETY_REPORT} (?:been )?(?:reviewed|assigned|closed)|"
    rf"(?:can|could|may) i (?:check|review|get (?:an update|the status) (?:on|about|of)) {PRIOR_SAFETY_REPORT}|"
    rf"(?:i (?:need|want|would like)(?: to know)?|"
    rf"(?:please |could you |can you )(?:send|share|confirm|provide|tell)(?: me)?) "
    rf"(?:(?:the )?(?:case |ticket )?(?:number|reference|status|outcome) (?:for|of) {PRIOR_SAFETY_REPORT}|"
    rf"{PRIOR_SAFETY_REPORT}(?: case| ticket)? (?:number|reference|status|outcome))|"
    rf"(?:please |could you )?confirm (?:if|whether) {PRIOR_SAFETY_REPORT} is still open|"
    rf"(?:please |could you )?(?:reschedule|change|confirm) (?:the |my )?callback(?: time)? "
    rf"(?:for|on|about) {PRIOR_SAFETY_REPORT}|"
    rf"(?:i am|i'm) (?:following up|checking in) (?:on|about) {PRIOR_SAFETY_REPORT})"
)
FOLLOW_UP_CONTEXT_ONLY = frozenset({
    "hello", "hi", "thank you", "thanks", "reporting from the app", "please read this",
    "i need help with my ride", "message for the safety team",
    "no new incident", "no new incidents", "no new safety concern", "nothing new has happened",
})


def mentions_prior_safety_follow_up(text):
    requests = [part.strip() for part in re.split(r"[.!?]+", text)
                if part.strip() and part.strip() not in FOLLOW_UP_CONTEXT_ONLY]
    return bool(requests) and all(SEMANTIC_FOLLOW_UP.fullmatch(request) for request in requests)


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
    safe_in_text = not ongoing and bool(SAFE_NOW.search(text) or SEPARATED_FROM_DRIVER.search(text))
    current = RESOLVED_DANGER.sub("", text) if safe_in_text else text
    current = DENIED_DISTRESS.sub("", DENIED_THREAT.sub("", current))
    if (CURRENT_DANGER.search(current) or ACTIVE_COERCION.search(current) or REFUSED_EXIT.search(current)
            or (ongoing and (URGENT_THREAT.search(current)
                             or (ACUTE_DISTRESS.search(current) and REFUSES_TO_STOP.search(current))))):
        return "danger_in_text"
    if signals.ongoing and signals.injury:
        return "ongoing_injury"

    harm_text = NO_HARM.sub("", DENIED_THREAT.sub("", DENIED_HARM.sub("", text)))
    safe_now = not ongoing and signals.safe_now is not False and (signals.safe_now is True or safe_in_text)
    serious = (signals.incident_kind in {"physical_harm", "threat"} or SERIOUS_INCIDENT.search(harm_text)
               or PAST_THREAT.search(harm_text) or URGENT_THREAT.search(harm_text)
               or (category == "safety" and PAST_PURSUIT.search(harm_text)))
    if safe_now and serious:
        return "serious_past_incident"
    finished = not ongoing and (completed_trip or signals.ongoing is False or COMPLETED_TRIP.search(text))
    driving = (signals.incident_kind == "unsafe_driving" or CONCERNING_DRIVING.search(text)
               or UNSAFE_MANOEUVRE.search(text) or LANE_CHANGE_CONCERN.search(text))
    possible_harm = serious or POSSIBLE_HARM.search(harm_text)
    if finished and driving and not possible_harm and not signals.injury and signals.safe_now is not False:
        return "past_concerning_driving"

    # A reference only makes this a candidate. Intake checks ownership before linking.
    new_risk = (ongoing or signals.injury or signals.safe_now is False or signals.incident_kind is not None
                or possible_harm or driving or OTHER_RISK.search(text))
    structured_follow_up = signals.new_safety_concern is False and FOLLOW_UP_CONTEXT.search(text)
    if not new_risk and signals.new_safety_concern is not True:
        semantic_follow_up = mentions_prior_safety_follow_up(text)
        if follow_up and (semantic_follow_up or structured_follow_up or FOLLOW_UP.fullmatch(text)
                          or ADMINISTRATIVE_FOLLOW_UP.search(text)):
            return "safety_follow_up"
        if semantic_follow_up:
            return "safety_follow_up_unlinked"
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
        "S4": "Review the follow-up for new risk indicators and verify ownership before linking a prior Safety ticket.",
    }
    rule = rules.get(severity)
    if rule is None:
        return "Send unclear safety concerns for prompt human review. Leave unanswered indicators unknown."
    seconds = ROUTING_SECONDS[severity]
    routing = f"Route immediately within {seconds} seconds." if severity == "S1" else f"Route within {seconds // 60} minutes."
    return f"{rule} {routing} Record human acknowledgement separately from queue receipt."


def policy_steps(severity, missing_trip, assigned, *, prior_link_verified=False):
    steps = {
        "S1": "Follow up with the rider immediately to confirm their current safety.",
        "S2": "Confirm the rider is safe and prioritise human review.",
        "S3": "Review the reported driving concern and clarify missing facts.",
        "S4": ("Check the linked case for changes and assign follow-up." if prior_link_verified
               else "Confirm the prior Safety ticket with the rider and verify ownership before linking it."),
    }
    actions = [steps.get(severity, "Review promptly to determine severity."),
               "Record human acknowledgement separately."]
    if not assigned:
        actions.append("Assignment pending. Alert the safety lead.")
    if missing_trip:
        actions.append("Follow up on the missing trip reference without delaying review.")
    return actions
