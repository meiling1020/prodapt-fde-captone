"""Bounded model assistance for a verified Support recommendation."""

import asyncio
import csv
import json
import logging
import re
from dataclasses import dataclass
from decimal import Decimal
from threading import Lock
from time import monotonic
from typing import Annotated, Literal

import httpx
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field

from . import support_routing
from ..settings import Settings, settings
from .operations import incident_brief, incident_chat
from .tickets.reply_drafts import (
    BITEXT_OPENERS, REPLY_PROMPT, RIDER_GUIDANCE, TOPICS, ReplyFacts, acknowledgements,
    bitext_style_cues, next_steps, validate_reply,
)

LOG = logging.getLogger(__name__)
INCIDENT_TOTAL_SECONDS = 20
INCIDENT_OPENAI_SECONDS = 8
OPENAI_URL = "https://api.openai.com/v1/chat/completions"
TRAINING_SLM_URL = "http://127.0.0.1:8767/generate"
# The fixed prompt is much smaller. Reserve extra input tokens for framing.
INPUT_TOKEN_RESERVE = 4096
NOTES = {
    "refund": {
        "approval": "An independent approver must review the recommendation before any refund.",
        "balance": "Prior corrections and available refundable funds limit the proposed amount.",
    },
    "no_refund": {
        "settlement": "The verified settlement and any prior corrections leave no refund due.",
        "estimate": "An original estimate can differ from the verified fare.",
    },
}


ChatTopic = Literal["severity", "severity_reason", "steps", "acknowledgement", "refund", "refund_reason",
                    "higher_fare", "policy", "route", "trip", "payment", "next_step"]


class IntentFacts(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)
    subject: ChatTopic
    explanation: bool
    alternatives: tuple[ChatTopic, ...] = ()
    previous: ChatTopic | None = None


def intent_options(facts):
    options = {"clarify": "Ask a follow-up if ambiguous or unrelated"}
    for subject in (facts.subject, *facts.alternatives):
        options[subject] = subject.replace("_", " ")
        if subject in {"severity", "refund"}:
            options[subject + "_reason"] = "Explain the evidence behind the " + subject
    return options


class IncidentCandidate(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True, revalidate_instances="always")
    cause: Literal["payment_outage", "network_timeout", "map_error", "gps_spoofing_ring",
                   "gps_sensor_error", "surge_bug", "fare_rule_error", "pricing_configuration"]
    signals: tuple[Literal["alert_family", "service", "matching_tickets", "payment_activity",
                           "public_news_match", "symptom_similarity"]
                   | Annotated[str, Field(pattern=r"^history_([1-9][0-9]?|100)$")], ...]


class IncidentCluster(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True, revalidate_instances="always")
    zone: int = Field(ge=1)
    matched: bool
    tickets: int = Field(ge=1)
    symptoms: tuple[Literal["connection timeout", "repeated attempts", "long wait",
                            "payment processing is taking too long", "transaction stalled", "duplicate charge",
                            "route offset", "location jump", "surge multiplier spike", "tariff mismatch",
                            "payment failed", "payment pending", "certificate issue"], ...] = Field(max_length=3)


class IncidentFacts(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)
    service: Literal["payments", "network", "maps", "location", "device", "pricing", "fares", "other"]
    signal: Literal["timeout_retry", "timeout", "route_offset", "position_jump", "multiplier_spike", "tariff_mismatch", "unknown"]
    rule_cause: Literal["payment_outage", "network_timeout", "map_error", "gps_spoofing_ring",
                        "gps_sensor_error", "surge_bug", "fare_rule_error", "pricing_configuration", "uncertain"]
    candidates: tuple[IncidentCandidate, ...]
    alerts: int
    tickets: int
    payment_events: int
    related_groups: int
    zone_alert_counts: tuple[int, ...] = Field(default=(), max_length=12)
    clusters: tuple[IncidentCluster, ...] = Field(default=(), max_length=12)


class GroupSignal(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True, revalidate_instances="always")
    id: int = Field(ge=1, le=12)
    city: int = Field(ge=1, le=2)
    zone: int | None = Field(ge=1, le=12)
    window: int = Field(ge=1, le=12)
    service: Literal["payments", "network", "maps", "location", "device", "pricing", "fares"]
    symptom: Literal["timeout_retry", "timeout", "route_offset", "position_jump", "multiplier_spike", "tariff_mismatch"]
    source: Literal["alerts", "news"]
    count: int = Field(ge=1)
    tickets: int = Field(ge=0)
    first_minute: int = Field(ge=0, le=29)
    last_minute: int = Field(ge=0, le=29)


class IncidentGroupingFacts(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)
    signals: tuple[GroupSignal, ...] = Field(min_length=2, max_length=12)


def group_options(signals):
    signatures = {}
    for signal in signals:
        key = signal.city, signal.window, signal.service, signal.symptom
        signatures.setdefault(key, []).append(signal)
    options = []
    for (_, _, service, _), rows in signatures.items():
        alerts = [row for row in rows if row.source == "alerts"]
        news = [row for row in rows if row.source == "news"]
        if not alerts:
            continue
        if service != "payments":
            lead = max(alerts, key=lambda row: (row.tickets, row.count))
            alerts = [row for row in alerts if row.zone == lead.zone]
        if len(alerts) + len(news) >= 2:
            options.append([*alerts, *news])
    return options


class FareFacts(BaseModel):
    # This schema is the entire egress boundary. It has no free text or identifiers.
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)
    recommendation: Literal["refund", "no_refund"]
    route_deviation: bool


class SafetyFacts(BaseModel):
    # Vocabulary is fixed. The original wording, identity and location never enter it.
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)
    category: Literal["safety", "ordinary"]
    access_obstacle: bool
    movement_control: bool
    explicit_risk_word: bool
    ongoing: bool | None
    injury: bool | None


@dataclass(frozen=True)
class ModelAttempt:
    provider: str
    outcome: str
    duration_ms: int
    tokens: int | None = None
    cost_microusd: int | None = None


@dataclass(frozen=True)
class Guidance:
    mode: Literal["openai", "local_slm", "rules_only"] = "rules_only"
    note: str = ""
    attempts: tuple[ModelAttempt, ...] = ()
    groups: tuple[tuple[int, ...], ...] = ()
    conversation: tuple[str, str] | None = None
    brief: incident_brief.Brief | None = None

    def fields(self):
        return {
            "generation_mode": self.mode,
            "generation_notice": {
                "openai": "OpenAI assistance is active.",
                "local_slm": "Local backup assistance is active.",
                "rules_only": "Model assistance is unavailable for this result. Showing rules-based findings.",
            }[self.mode],
            **({"generation_note": self.note} if self.note else {}),
        }


class ProviderUnavailable(Exception):
    """A transport or service failure allows one local attempt."""


class RejectedOutput(Exception):
    """An unsafe, denied or malformed result ends model assistance."""


def checked_facts(facts):
    """Rebuild the permitted record even for unchecked Pydantic copies."""
    schema = type(facts)
    if (schema not in (support_routing.RouteFacts, incident_chat.Facts, FareFacts, SafetyFacts, ReplyFacts, IntentFacts, IncidentFacts, IncidentGroupingFacts)
            or vars(facts).keys() != schema.model_fields.keys()):
        raise ValueError("Invalid model input")
    safe = schema.model_validate(vars(facts), strict=True)
    if isinstance(safe, IncidentGroupingFacts):
        if [row.id for row in safe.signals] != list(range(1, len(safe.signals) + 1)):
            raise ValueError("Invalid signal numbering")
    if isinstance(safe, ReplyFacts):
        family = {"fare_dispute": "FAR", "route": "FAR", "payment": "PAY",
                  "lost_item": "LOST", "safety": "SAF"}.get(safe.category)
        if (not family or (safe.policy_excluded and safe.policy_clause_id is not None)
                or (not safe.policy_excluded and not (safe.policy_clause_id or "").startswith(f"RD-{family}-"))):
            raise ValueError("Unverified policy topic")
        if safe.refund_verified and safe.category not in {"payment", "fare_dispute"}:
            raise ValueError("Invalid outcome")
    return safe


def unique_fields(pairs):
    # Duplicate JSON fields can give different parsers different instructions.
    record = dict(pairs)
    if len(record) != len(pairs):
        raise RejectedOutput()
    return record


def checked_groups(facts, output):
    if not isinstance(output, dict) or set(output) != {"groups"} or type(output["groups"]) is not list:
        raise RejectedOutput()
    options = group_options(facts.signals)
    ids = output["groups"]
    if len(ids) > len(options) or any(type(i) is not int or not 1 <= i <= len(options) for i in ids):
        raise RejectedOutput()
    if len(set(ids)) != len(ids):
        raise RejectedOutput()
    return tuple(tuple(signal.id for signal in options[i - 1]) for i in ids)


class Generator:
    def __init__(self, config: Settings, transport: httpx.AsyncBaseTransport | None = None):
        self.config = config
        self.transport = transport
        self.reserved_usd = Decimal(0)
        self.lock = Lock()
        self.chat_reserved_usd = Decimal(0)

    def output_limit(self, facts):
        if isinstance(facts, IncidentFacts):
            return self.config.incident_analysis_max_output_tokens
        return self.config.generation_max_output_tokens

    def reserve_openai(self, *, chat: bool, rate: Decimal, output_limit: int):
        # Charge the full estimate before sending. A timeout may still be billed.
        cost = (INPUT_TOKEN_RESERVE + output_limit) * rate / 1_000_000
        limit = self.config.chat_session_budget_usd if chat else self.config.openai_session_budget_usd
        with self.lock:
            reserved = self.chat_reserved_usd if chat else self.reserved_usd
            if cost <= 0 or reserved + cost > limit:
                return False
            if chat:
                self.chat_reserved_usd += cost
            else:
                self.reserved_usd += cost
            return True

    async def fare(self, facts: FareFacts, deadline: float) -> Guidance:
        if type(facts) is not FareFacts:
            return Guidance()
        return await self._generate(facts, deadline)

    async def safety(self, facts: SafetyFacts, deadline: float) -> Guidance:
        if type(facts) is not SafetyFacts:
            return Guidance()
        return await self._generate(facts, deadline)

    async def reply(self, facts: ReplyFacts, deadline: float) -> Guidance:
        if type(facts) is not ReplyFacts:
            return Guidance()
        return await self._generate(facts, deadline)

    async def route(self, facts: support_routing.RouteFacts, deadline: float) -> Guidance:
        if type(facts) is not support_routing.RouteFacts:
            return Guidance()
        return await self._generate(facts, deadline)

    async def incident_question(self, facts: incident_chat.Facts, deadline: float) -> Guidance:
        if type(facts) is not incident_chat.Facts:
            return Guidance()
        return await self._generate(facts, deadline)

    async def intent(self, facts: IntentFacts, deadline: float) -> Guidance:
        if type(facts) is not IntentFacts:
            return Guidance()
        return await self._generate(facts, deadline)

    async def incident(self, facts: IncidentFacts, deadline: float) -> Guidance:
        if type(facts) is not IncidentFacts:
            return Guidance()
        return await self._generate(facts, deadline)

    async def group_incidents(self, facts: IncidentGroupingFacts, deadline: float) -> Guidance:
        if type(facts) is not IncidentGroupingFacts:
            return Guidance()
        return await self._generate(facts, deadline)

    async def _generate(self, facts: support_routing.RouteFacts | incident_chat.Facts | IntentFacts | FareFacts | SafetyFacts | ReplyFacts | IncidentFacts | IncidentGroupingFacts,
                        deadline: float) -> Guidance:
        try:
            facts = checked_facts(facts)
        except (ValueError, TypeError):
            LOG.warning("generation outcome=blocked reason=invalid_facts")
            return Guidance()
        config = self.config
        incident_task = isinstance(facts, (IncidentGroupingFacts, IncidentFacts))
        total_limit = INCIDENT_TOTAL_SECONDS if incident_task else config.generation_timeout_seconds
        openai_limit = INCIDENT_OPENAI_SECONDS if incident_task else config.openai_timeout_seconds
        deadline = min(deadline, monotonic() + total_limit)
        chat = isinstance(facts, (support_routing.RouteFacts, IntentFacts, incident_chat.Facts))
        rate = config.chat_max_usd_per_million_tokens if chat else config.openai_max_usd_per_million_tokens
        attempts = []
        for mode, model, url in (
            ("openai", config.openai_model, OPENAI_URL),
            ("local_slm", config.local_slm_model, TRAINING_SLM_URL),
        ):
            if not model or (mode == "openai" and not config.openai_api_key):
                continue
            remaining = deadline - monotonic()
            if remaining <= 0:
                break
            if mode == "openai" and not self.reserve_openai(chat=chat, rate=rate, output_limit=self.output_limit(facts)):
                LOG.info("generation provider=openai outcome=budget_blocked")
                attempts.append(ModelAttempt(mode, "budget_blocked", 0))
                continue
            # Leave room for the backup inside the same overall deadline.
            timeout = min(remaining, openai_limit) if mode == "openai" else remaining
            started = monotonic()
            try:
                async with asyncio.timeout(timeout):
                    note, usage = await self.request(mode, model, url, facts)
            except (TimeoutError, httpx.TransportError, ProviderUnavailable):
                attempts.append(ModelAttempt(mode, "unavailable", round((monotonic() - started) * 1000)))
                LOG.info("generation provider=%s model=%s outcome=unavailable latency_ms=%d",
                         mode, model, (monotonic() - started) * 1000)
                continue
            except (RejectedOutput, ValueError, TypeError, KeyError, IndexError, AttributeError, RecursionError):
                attempts.append(ModelAttempt(mode, "rejected", round((monotonic() - started) * 1000)))
                LOG.info("generation provider=%s model=%s outcome=rejected latency_ms=%d",
                         mode, model, (monotonic() - started) * 1000)
                break
            LOG.info("generation provider=%s model=%s outcome=accepted latency_ms=%d tokens=%s",
                     mode, model, (monotonic() - started) * 1000, usage)
            tokens = usage if isinstance(usage, int) else None
            # Use the configured upper rate for an estimate. Missing usage stays unknown.
            cost = (round(tokens * rate)
                    if mode == "openai" and tokens is not None else None)
            attempts.append(ModelAttempt(mode, "accepted", round((monotonic() - started) * 1000), tokens, cost))
            if isinstance(facts, incident_chat.Facts):
                return Guidance(mode, attempts=tuple(attempts), conversation=note)
            if isinstance(facts, IncidentGroupingFacts):
                return Guidance(mode, attempts=tuple(attempts), groups=note)
            if isinstance(facts, IncidentFacts):
                return Guidance(mode, note.hypothesis, tuple(attempts), brief=note)
            return Guidance(mode, note, tuple(attempts))
        return Guidance(attempts=tuple(attempts))

    async def request(self, mode, model, url, facts):
        if (mode, url) not in {("openai", OPENAI_URL), ("local_slm", TRAINING_SLM_URL)}:
            raise RejectedOutput()
        facts = checked_facts(facts)
        context = {"facts": facts.model_dump()}
        if isinstance(facts, ReplyFacts):
            try:
                cues = (await run_in_threadpool(bitext_style_cues)).get(facts.category)
            except (OSError, UnicodeError, KeyError, AttributeError, csv.Error):
                raise ProviderUnavailable() from None
            if not cues:
                raise ProviderUnavailable()
            # Bitext is external data. Never forward its rows or arbitrary cue keys.
            if type(cues) is not dict or any(
                    key not in BITEXT_OPENERS or type(count) is not int or not 1 <= count <= 26872
                    for key, count in cues.items()):
                raise RejectedOutput()
            context = {"report_topic": TOPICS[facts.category], "bitext_style_cues": dict(cues),
                       "ticket_details": facts.model_dump(include={
                           "category", "ticket_status", "trip_linked", "needs_trip_follow_up", "reported_issue", "severity",
                       }, exclude_none=True)}
            if not facts.policy_excluded:
                context["reviewed_policy_guidance"] = RIDER_GUIDANCE[facts.policy_clause_id]
            context["openings"] = dict(enumerate(acknowledgements(facts.category), 1))
            context["steps"] = dict(enumerate(next_steps(facts), 1))
            instruction = REPLY_PROMPT
        elif isinstance(facts, IncidentGroupingFacts):
            context = {"candidates": [{
                "id": index,
                "service": rows[0].service,
                "symptom": rows[0].symptom,
                "alerts": [{"zone": row.zone, "count": row.count, "tickets": row.tickets,
                            "minutes": [row.first_minute, row.last_minute]}
                           for row in rows if row.source == "alerts"],
                "news": [{"count": row.count, "minutes": [row.first_minute, row.last_minute]}
                         for row in rows if row.source == "news"],
            } for index, rows in enumerate(group_options(facts.signals), 1)]}
            instruction = (
                "Choose which candidate IDs describe one possible ride-hailing incident each. Each candidate "
                "contains evidence from one city, one service and one 30-minute window. Minutes are relative "
                "to that window. Prefer nearby alert and news activity or closely timed alert zones with "
                "matching tickets. Omit weak candidates. Return a JSON object containing only a list of integer "
                'candidate IDs. Example: {"groups":[1,3]}. If none qualify, return {"groups":[]}.'
            )
        elif isinstance(facts, IncidentFacts):
            context = {"service": facts.service, "alert": facts.signal,
                       "total_alerts": facts.alerts, "matched_tickets": facts.tickets,
                       "candidates": [c.model_dump() for c in facts.candidates],
                       "evidence": incident_brief.evidence_rows(facts)}
            instruction = incident_brief.PROMPT
            vocabulary = incident_brief.WORDS | set(incident_brief.TOPICS.get(facts.service, "").split())
            instruction += ("\nUse words from the supplied alert and symptoms, ticket or tickets if present, "
                            "and this vocabulary. " + " ".join(sorted(vocabulary)))
            if mode == "local_slm":
                instruction = incident_brief.LOCAL_PROMPT
                context = incident_brief.local_context(facts)
        elif isinstance(facts, support_routing.RouteFacts):
            field, choices = "route", support_routing.options(facts)
            context = facts.model_dump(exclude={"choices"})
            instruction = support_routing.PROMPT
        elif isinstance(facts, incident_chat.Facts):
            instruction = incident_chat.PROMPT
            if mode == "local_slm":
                instruction = incident_chat.LOCAL_PROMPT
                context = incident_chat.local_context(facts)
        elif isinstance(facts, IntentFacts):
            context["facts"] = facts.model_dump(exclude_defaults=True)
            field, choices = "intent", intent_options(facts)
            instruction = ("Classify the question using the protected signals. If explanation is true, "
                           "prefer the matching reason option. Consider alternatives and previous topic. If ambiguous choose clarify. ")
        elif isinstance(facts, SafetyFacts):
            field = "decision"
            choices = {"review": "Request human safety review", "clear": "No additional flag"}
            instruction = ("Review only the supplied protected indicators. An access obstacle or movement control "
                           "can raise a concern even with no explicit risk word. Choose review for possible danger. "
                           "Clear only means no additional flag. ")
        else:
            field, choices = "note", NOTES[facts.recommendation]
            instruction = "Choose one approved note for the verified fare result. "
        if isinstance(facts, support_routing.RouteFacts) and mode == "local_slm":
            instruction = ("Classify the question. Reply with one label only. Prefer the current workspace. "
                           "Use open_ labels only for an explicit change of subject.\n"
                           + "\n".join(f"{key}: {value}" for key, value in choices.items()))
            context = f"Workspace: {facts.workspace}. Previous: {facts.previous or 'none'}. Question: {' '.join(facts.words)}?"
        elif not isinstance(facts, (incident_chat.Facts, ReplyFacts, IncidentGroupingFacts, IncidentFacts)):
            instruction += f'Return only a JSON object with one key, "{field}", and its option ID.'
            context["options"] = choices
        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": instruction},
                {"role": "user", "content": context if isinstance(context, str) else json.dumps(context)},
            ],
        }
        headers = {}
        if mode == "openai":
            headers["Authorization"] = "Bearer " + self.config.openai_api_key.get_secret_value()
            payload["response_format"] = {"type": "json_object"}
            if isinstance(facts, (support_routing.RouteFacts, incident_chat.Facts, IntentFacts, ReplyFacts, IncidentGroupingFacts, IncidentFacts)) and model == "gpt-6-luna":
                payload["reasoning_effort"] = "none"
            payload.update(store=False, max_completion_tokens=self.output_limit(facts))
        else:
            payload["max_tokens"] = self.output_limit(facts)

        # No environment proxy, redirects, tools or credential forwarding to the local model.
        async with httpx.AsyncClient(transport=self.transport, trust_env=False) as client:
            if isinstance(facts, (IncidentGroupingFacts, IncidentFacts)):
                # The outer asyncio timeout enforces the remaining shared budget.
                client.timeout = httpx.Timeout(INCIDENT_OPENAI_SECONDS if mode == "openai" else INCIDENT_TOTAL_SECONDS)
            async with client.stream("POST", url, json=payload, headers=headers) as response:
                if response.status_code in (408, 429) or response.status_code >= 500:
                    raise ProviderUnavailable()
                if response.status_code != 200:
                    raise RejectedOutput()
                body = bytearray()
                async for chunk in response.aiter_bytes(chunk_size=4096):
                    if len(body) + len(chunk) > 32768:
                        raise RejectedOutput()
                    body.extend(chunk)
        reply = json.loads(body, object_pairs_hook=unique_fields)
        choice, = reply["choices"]
        message = choice["message"]
        if (choice.get("finish_reason") != "stop" or message.get("role", "assistant") != "assistant"
                or message.get("refusal") or message.get("tool_calls") or message.get("function_call")
                or type(message.get("content")) is not str):
            raise RejectedOutput()
        usage = reply.get("usage") or {}
        tokens = usage.get("total_tokens") if isinstance(usage, dict) else None
        if isinstance(facts, incident_chat.Facts):
            value = ({"topic": incident_chat.fallback(facts.words, facts.previous_topic),
                      "answer": message["content"].strip()} if mode == "local_slm" else
                     json.loads(message["content"], object_pairs_hook=unique_fields))
            answer = incident_chat.checked_reply(value)
        elif isinstance(facts, (ReplyFacts, IncidentGroupingFacts, IncidentFacts)):
            content = message["content"].strip()
            fence = re.fullmatch(r"```(?:json)?\s*(\{.*\})\s*```", content, flags=re.DOTALL)
            if isinstance(facts, IncidentFacts) and mode == "local_slm":
                selection = incident_brief.local_selection(facts, content)
            else:
                selection = json.loads(fence[1] if fence else content, object_pairs_hook=unique_fields)
            answer = (validate_reply(facts, selection) if isinstance(facts, ReplyFacts)
                      else incident_brief.checked_brief(facts, selection) if isinstance(facts, IncidentFacts)
                      else checked_groups(facts, selection))
        else:
            if isinstance(facts, support_routing.RouteFacts) and mode == "local_slm":
                # Normalise the local model's read-only owner label before the scope check.
                label = message["content"].strip()
                note = {field: "assignment" if label == "current_owner" else label}
            else:
                note = json.loads(message["content"], object_pairs_hook=unique_fields)
            if not isinstance(note, dict) or set(note) != {field} or note[field] not in choices:
                raise RejectedOutput()
            answer = note[field] if isinstance(facts, (SafetyFacts, IntentFacts, support_routing.RouteFacts)) else choices[note[field]]
        limit = INPUT_TOKEN_RESERVE + self.output_limit(facts)
        return answer, tokens if type(tokens) is int and 0 <= tokens <= limit else "unmeasured"


generator = Generator(settings)
