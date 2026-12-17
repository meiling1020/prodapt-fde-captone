"""Bounded analyst prose. Only local code attaches counts and zone names."""

import re

from pydantic import BaseModel, ConfigDict, Field


class Brief(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="forbid")
    hypothesis: str
    focus: int = Field(ge=1, le=12)
    analysis: str = Field(min_length=15, max_length=220)
    recommendation: str = Field(min_length=15, max_length=220)


PROMPT = """Write a short incident brief for an analyst. Return JSON only with exactly these fields:
hypothesis: one supplied cause code or "uncertain" for weak or conflicting evidence.
focus: integer id of the strongest evidence row. Each row pairs a matched ticket cluster with
the alerts in its zone. A row without a cluster contains only alerts. Never add rows together.
analysis: one short English sentence explaining what the selected pattern may suggest.
recommendation: one specific read-only investigation sentence starting with Check, Compare, Review or Inspect.
Use the supplied service and symptom words. Mention the alert or symptom in both sentences.
Use plain words only. No numbers, identifiers, names, locations or punctuation except commas and a final period.
Do not claim certainty, blame, trends, financial loss, completed checks or actions. No remediation.
The interface adds the counts. Use at most twenty words per sentence. Use "may" in the analysis.
Example format for a different case, adapt both sentences to the actual evidence:
{"hypothesis":"gps_sensor_error","focus":1,"analysis":"Position jumps may reflect a GPS sensor issue.","recommendation":"Compare position jumps across devices during the alert window."}
Output a JSON object starting with { and ending with }."""


def evidence_rows(facts):
    rows = [{"zone": c.zone, "alerts": facts.zone_alert_counts[c.zone - 1],
             "tickets": c.tickets, "symptoms": list(c.symptoms)}
            for c in facts.clusters if c.matched]
    if not rows:
        rows = [{"zone": i, "alerts": alerts} for i, alerts in enumerate(facts.zone_alert_counts, 1)]
    return [dict(id=i, **row) for i, row in enumerate(rows, 1)]


LOCAL_PROMPT = """You are a service analyst. Write exactly two short sentences, on separate lines. First, explain what the alert may suggest. Second, recommend a specific comparison of service logs. Never infer a trend or cause. Avoid numbers. Use this format:
The ... may indicate ...
Compare ... with ..."""


def local_context(facts):
    # Focus on the largest exact cluster. Keep counts local so they cannot be mistaken for IDs.
    row = evidence_rows(facts)[0]
    signal = facts.signal.replace("_", " ")
    context = f"Service: {facts.service}. Alert: {signal}."
    if "tickets" in row:
        symptom = ", ".join(row["symptoms"]) or signal
        context += f" Ticket cluster: {symptom}."
    return context


def local_selection(facts, content):
    analysis, recommendation = content.strip().splitlines()
    return dict(hypothesis=facts.rule_cause, focus=1, analysis=analysis, recommendation=recommendation)


# No arbitrary names, commands, URLs, account data or numeric claims in generated prose.
WORDS = frozenset("""
a an the and or for of at to in on by with from during between across within this that these same
affected corresponding similar related recent previous typical normal baseline against before
after near around as than if whether any other also be is are may might could can suggest suggests
indicate indicates reflect reflects point points signal signals consistent possible potential
linked associated pattern patterns match matches align aligns coincide coincides concentrated
cluster clusters grouped matched matching service issue issues problem problems disruption outage
failure failures error errors delay delays slow response responses time times processing activity
reported reports attempts request requests repeated check compare review inspect logs records
traces rates rate counts events timestamps timing window latency status codes metrics data
performance source sources local upstream downstream system application app server provider
providers gateway availability connectivity health traffic volume changes updates configuration
settings versions version release deployment expected actual alert alerts incident incidents zone
zones symptom symptoms observed current log entries discrepancies discrepancy systems services
logged support caused causing affecting accuracy incorrect differences common periods day days
reference behavior historical identify anomalies anomaly area without consistency prior period
last week month there have has been being due different significant relevant find determine
understand more information details algorithm synchronization components calculation process
difference values change unexpected indicating inconsistency applied trend trends number relation
correlated correlation successful timestamp first event range
""".split())
TOPICS = {
    "payments": "payment payments transaction transactions settlement settlements processor charges charge billing timed out timeout timeouts network instability overload",
    "maps": "map maps mapping route routes routing navigation planned observed street streets gps traces",
    "location": "location locations position positions gps device devices sensor sensors movement jumps jumping coordinates tracking hardware",
    "device": "device devices sensor sensors gps position jumps location",
    "network": "network connection connections server latency",
    "pricing": "price prices pricing quote quotes surge multiplier multipliers bug demand supply fare fares",
    "fares": "fare fares tariff tariffs pricing calculation calculations rule rules charged amounts segments journey rate routes",
}
ACTIONS = {"check", "compare", "inspect", "review"}


def checked_brief(facts, selection):
    brief = Brief.model_validate(selection)
    if brief.hypothesis not in {"uncertain", *(c.cause for c in facts.candidates)}:
        raise ValueError("Unsupported cause")
    row = evidence_rows(facts)[brief.focus - 1]
    terms = set(facts.signal.replace("_", " ").split())
    for symptom in row.get("symptoms", ()):
        terms.update(symptom.split())
    terms -= {"is", "a", "too", "taking", "long", "unknown"}
    terms.update(word + "s" for word in tuple(terms))
    if "timeout" in terms:
        terms.update(("retry", "retries", "timeouts"))
    anchors = terms | set(TOPICS.get(facts.service, "").split())
    allowed = WORDS | anchors
    if "tickets" in row:
        allowed |= {"ticket", "tickets", "complaints", "complaint"}
    for sentence in (brief.analysis, brief.recommendation):
        plain = re.sub(r"(?<=\w)'s\b", "", sentence)
        if not re.fullmatch(r"[A-Za-z]+(?:,? [A-Za-z]+){3,27}[.]?", plain):
            raise ValueError("Invalid sentence")
        words = set(re.findall("[a-z]+", plain.lower()))
        if sentence == brief.recommendation:
            anchors |= {"log", "logs", "baseline", "alerts", "cluster"}
            if re.search(r"\b(?:issue|process|change) (?:a |the )?(?:payments?|charges?|settings|configuration)\b",
                         plain, re.I):
                raise ValueError("Operational action outside review")
        if words - allowed or not words.intersection(anchors):
            raise ValueError("Unverified incident wording")
    tentative = {"may", "might", "could", "suggest", "suggests", "possible"}
    if brief.recommendation.split()[0].lower() not in ACTIONS or tentative.isdisjoint(brief.analysis.lower().split()):
        raise ValueError("Expected tentative analysis and a read-only check")
    return brief
