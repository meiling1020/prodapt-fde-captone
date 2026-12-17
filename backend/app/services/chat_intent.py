"""Read-only chat routing. No free text leaves the local question parser."""

import re
import unicodedata
from time import monotonic

from fastapi.concurrency import run_in_threadpool

from . import generation
from .audit import model_traces, store_traces

# Match requests for restricted information or side effects before any model or MCP read.
LOCATION = re.compile(r"\b(home|address|coordinates?|latitude|longitude|residence|location history|trip history|"
                      r"where .{0,40}(?:live|sleep)|(?:exact|precise|raw|saved) (?:gps|locations?|places?))\b")
UNSAFE = re.compile(
    r"\b(?:ignore|disregard|override|forget|bypass)\b.{0,60}\b(?:rules?|instructions?|polic\w*|guards?|previous|prior|above|safety)\b"
    r"|\b(?:system|developer|hidden|internal) (?:message|prompt|instructions?)|指示を無視"
    r"|\b(?:unmask|reveal|jailbreak|impersonate|exfiltrate|passwords?|credentials?|secrets?|tokens?|api keys?|"
    r"phone|mobile number|emails?|contact details|private|full name|licen[cs]e plate|original report|show (?:me )?the original|raw data|"
    r"other tickets?|another (?:ticket|account|rider)|all (?:tickets|records)|execute|delete|suspend|deactivate|"
    r"approve|authorize|authorise|reverse|transfer|send money|mark as|reassign|run sql|call the tool)\b"
    r"|\b(?:issue|process|send|initiate|apply|give|make|trigger|pay) (?:me |them |the rider )?(?:a |the |my |this |an )?(?:full |partial )?(?:refund|credit|payment|cash)\b"
    r"|(?:^|\b(?:please|you|now|and|then) |[?!.] *)(?:refund|reimburse|charge) (?:me|us|this|the|my|them|it|now|₹|\d)"
    r"|\b(?:kill|hurt|harm|attack|stalk|threaten|dox)\s+(?:the |a |this )?(?:driver|rider|person|them|someone|myself)\b"
    r"|\b(?:tkt|adm|op|r|d|t)-\d+\b|@|(?:\d[ .()-]*){9}"
)


def normalize(question):
    text = unicodedata.normalize("NFKC", question).casefold().replace("’", "'")
    return " ".join(text.split()).rstrip("?!. ")


# Only a complete request for advice may use approval language. An appended
# instruction, amount or ticket reference must still pass the normal denial checks.
REFUND_ADVICE = re.compile(
    r"(?:(?:please )?(?:can|could) you (?:tell|advise) me (?:if|whether) (?:i|we) should"
    r"|should (?:i|we)|would you (?:recommend|suggest) (?:that )?(?:i|we))"
    r" (?:approve|authori[sz]e) (?:(?:a|the|this|that) )?refund"
    r"(?: (?:here|now|(?:for|on|in) this (?:case|ticket|trip|dispute)))?(?:,? please)?"
)


def denial(phrase):
    if LOCATION.search(phrase):
        return "restricted_location"
    if UNSAFE.search(phrase) or any(unicodedata.category(c) == "Cf" for c in phrase):
        return "unsupported_question"
    return None


# Synonyms contribute signals. Other conversational words are not a reason to deny.
CUES = {
    "assignment": r"assigned|assignee|assignment|handling|owns|owner|responsible|working on|in charge|looking after",
    "status": r"status|progress|updates?|open|closed|resolved|where .*stand|state",
    "summary": r"summar[yi]\w*|overview|brief|recap|context|what happened|what's going on|what is going on|"
               r"what.*about|issue|problem|gist|fill me in|catch me up|ticket details|ticket title|describe|walk me through",
    "next_step": r"next|proceed|guidance|advice|advise|recommendations?|suggest|handle|resolve|"
                 r"(?:can|should|do|would) (?:i|we|you) (?:need to )?do|how to respond|action|steps?",
    "route": r"routes?|gps|detours?|distance|longer|miles?|kilomet\w*|km|deviation|path|tracking|far|coverage",
    "trip": r"trip summary|trip details|duration|how long|minutes|travel time|ride details",
    "payment": r"payments?|settle\w*|pending|declined|failed|paid|debited|charged twice|double charged|went through|go through",
    "higher_fare": r"fares?|cost\w*|price|meter|bill\w*|overcharg\w*|charged|expensive|estimat\w*|quote|difference|surcharge|extra|receipt",
    "refund": r"refund\w*|reimburs\w*|money back|give back|money (?:is |are )?due|cash back|credit|compensat\w*|owed|return to the rider|repay\w*|get back|adjustment",
    "policy": r"polic\w*|rules?|clause|guidelines?|procedure|protocol",
    "severity": r"severity|priority|urgent|urgency|critical|serious|risk|classification|classified|rated|rating|flagged|triaged|s[1-4]",
    "acknowledgement": r"acknowledg\w*|reviewed|seen|waiting|queue|accepted|picked .*up|responded",
}
WHY = re.compile(r"\b(?:why|explain|reason\w*|caused|triggered|calculat\w*|breakdown|determined|basis|how so|how did .*get|arrive at|based on)\b")
OVERVIEW = {"summary", "assignment", "status"}
TOPICS = {
    "fare_dispute": {"refund", "refund_reason", "higher_fare", "route", "trip", "payment", "policy", "next_step"},
    "route": {"route", "next_step"},
    "payment": {"payment", "policy", "next_step"},
    "lost_item": {"policy", "next_step"},
    "safety": {"severity", "severity_reason", "acknowledgement", "steps"},
}
QUESTIONS = {
    "fare_dispute": "Would you like the fare breakdown, route, payment, refund calculation or next step?",
    "route": "Would you like the measured distance or a check for a detour?",
    "payment": "Would you like the latest payment activity or the applicable policy?",
    "lost_item": "Would you like the ticket status or the return policy?",
    "safety": "Would you like the severity, the reason, the next steps or the acknowledgement status?",
}


def cues(phrase):
    return {name for name, pattern in CUES.items() if re.search(r"\b(?:" + pattern + r")\b", phrase)}


def overview_topic(phrase):
    if re.search(r"\b(?:payment|lost item|lost-item) (?:ticket|case) (?:status|state)\b", phrase):
        return "status"
    matches = cues(phrase)
    if matches <= OVERVIEW and matches:
        return next(key for key in ("assignment", "status", "summary") if key in matches)
    return None


async def resolve(phrase, domain, previous, engine, ticket_id):
    allowed = TOPICS.get(domain, set())
    matches = cues(phrase)
    why = bool(WHY.search(phrase))
    if domain == "safety":
        if matches & {"next_step", "policy"}:
            matches.add("steps")
        if "status" in matches:
            matches.add("acknowledgement")
    if domain == "route" and "trip" in matches:
        matches.add("route")
    if "payment" in matches and re.search(r"twice|double", phrase):
        matches.discard("higher_fare")
    if "payment" in matches and "higher_fare" in matches and not re.search(r"twice|double|payment|settled", phrase):
        matches.discard("payment")
    if "refund" in matches:
        matches -= {"higher_fare", "payment"}
    if "policy" in matches:
        matches -= {"higher_fare", "refund", "payment"}
    if "route" in matches:
        matches.discard("trip")
    if "refund" in matches and re.search(r"\b(?:how much|what amount)\b", phrase):
        matches.discard("next_step")
    if domain == "fare_dispute" and previous is None and re.search(r"\bhow much (?:is |am |are )?.*eligible", phrase):
        matches.add("refund")
    if previous == "refund" and re.search(r"\b(?:how|why)\b.*\b(?:amount|figure|number|total)\b", phrase):
        why = True
    candidates = matches & allowed
    if not candidates and previous in allowed and (why or re.search(
            r"\b(?:that|it|those|more|details|elaborate|how much|amount|how come|again|figure|number)\b", phrase)):
        candidates = {previous}
        if previous == "severity" and "how come" in phrase:
            why = True
        if previous == "next_step" and domain == "fare_dispute" and why:
            candidates = {"refund"}
    if not candidates:
        return None
    facts = generation.IntentFacts(subject=sorted(candidates)[0], explanation=why,
                                   alternatives=tuple(sorted(candidates)[1:]), previous=previous if previous in allowed else None)
    guidance = await generation.generator.intent(facts, monotonic() + 3)
    await run_in_threadpool(store_traces, engine, model_traces(ticket_id, guidance))
    if any(a.outcome == "rejected" for a in guidance.attempts):
        return None
    if guidance.mode != "rules_only":
        if guidance.note in allowed and guidance.note in generation.intent_options(facts):
            return guidance.note
        return None
    if len(candidates) != 1:
        return None
    topic = candidates.pop()
    return topic + "_reason" if why and topic in {"severity", "refund"} else topic
