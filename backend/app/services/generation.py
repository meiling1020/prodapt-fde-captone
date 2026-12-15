"""Bounded model assistance for a verified Support recommendation."""

import asyncio
import csv
import json
import logging
from dataclasses import dataclass
from decimal import Decimal
from threading import Lock
from time import monotonic
from typing import Literal

import httpx
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict

from ..settings import Settings, settings
from .tickets.reply_drafts import RIDER_GUIDANCE, ReplyFacts, TOPICS, bitext_style_cues, validate_reply

LOG = logging.getLogger(__name__)
OPENAI_URL = "https://api.openai.com/v1/chat/completions"
LOCAL_URL = "http://127.0.0.1:11434/v1/chat/completions"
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


class Generator:
    def __init__(self, config: Settings, transport: httpx.AsyncBaseTransport | None = None):
        self.config = config
        self.transport = transport
        self.reserved_usd = Decimal(0)
        self.lock = Lock()

    def reserve_openai(self):
        # Charge the full estimate before sending. A timeout may still be billed.
        cost = ((INPUT_TOKEN_RESERVE + self.config.generation_max_output_tokens)
                * self.config.openai_max_usd_per_million_tokens / 1_000_000)
        with self.lock:
            if cost <= 0 or self.reserved_usd + cost > self.config.openai_session_budget_usd:
                return False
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

    async def _generate(self, facts: FareFacts | SafetyFacts | ReplyFacts, deadline: float) -> Guidance:
        deadline = min(deadline, monotonic() + self.config.generation_timeout_seconds)
        config = self.config
        local_model = config.local_slm_model
        if isinstance(facts, ReplyFacts):
            local_model = config.reply_local_slm_model or local_model
        attempts = []
        for mode, model, url in (
            ("openai", config.openai_model, OPENAI_URL),
            ("local_slm", local_model, LOCAL_URL),
        ):
            if not model or (mode == "openai" and not config.openai_api_key):
                continue
            remaining = deadline - monotonic()
            if remaining <= 0:
                break
            if mode == "openai" and not self.reserve_openai():
                LOG.info("generation provider=openai outcome=budget_blocked")
                attempts.append(ModelAttempt(mode, "budget_blocked", 0))
                continue
            # Leave room for the backup inside the same overall deadline.
            timeout = min(remaining, config.openai_timeout_seconds) if mode == "openai" else remaining
            started = monotonic()
            try:
                async with asyncio.timeout(timeout):
                    note, usage = await self.request(mode, model, url, facts)
            except (TimeoutError, httpx.TransportError, ProviderUnavailable):
                attempts.append(ModelAttempt(mode, "unavailable", round((monotonic() - started) * 1000)))
                LOG.info("generation provider=%s model=%s outcome=unavailable latency_ms=%d",
                         mode, model, (monotonic() - started) * 1000)
                continue
            except (RejectedOutput, ValueError, TypeError, KeyError, IndexError, AttributeError):
                attempts.append(ModelAttempt(mode, "rejected", round((monotonic() - started) * 1000)))
                LOG.info("generation provider=%s model=%s outcome=rejected latency_ms=%d",
                         mode, model, (monotonic() - started) * 1000)
                break
            LOG.info("generation provider=%s model=%s outcome=accepted latency_ms=%d tokens=%s",
                     mode, model, (monotonic() - started) * 1000, usage)
            tokens = usage if isinstance(usage, int) else None
            # Use the configured upper rate for an estimate. Missing usage stays unknown.
            cost = (round(tokens * config.openai_max_usd_per_million_tokens)
                    if mode == "openai" and tokens is not None else None)
            attempts.append(ModelAttempt(mode, "accepted", round((monotonic() - started) * 1000), tokens, cost))
            return Guidance(mode, note, tuple(attempts))
        return Guidance(attempts=tuple(attempts))

    async def request(self, mode, model, url, facts):
        context = {"facts": facts.model_dump()}
        if isinstance(facts, ReplyFacts):
            try:
                cues = (await run_in_threadpool(bitext_style_cues)).get(facts.category)
            except (OSError, UnicodeError, KeyError, AttributeError, csv.Error):
                raise ProviderUnavailable() from None
            if not cues:
                raise ProviderUnavailable()
            context = {"report_topic": TOPICS[facts.category], "bitext_style_cues": cues}
            instruction = (
                f"The rider contacted RideDesk about {TOPICS[facts.category]}. "
                "Write an empathetic reply in two short English sentences under thirty words. "
                "Mention what the rider reported and invite any further details through RideDesk. "
                "Use the Bitext phrases for style inspiration. Write a fresh reply in your own words. "
                "Use no names, locations, numbers, contact information, links, findings, promises or refund claims. "
                "Return the reply as plain text."
            )
            if facts.policy_clause_id:
                context["reviewed_policy_guidance"] = RIDER_GUIDANCE[facts.policy_clause_id]
                instruction += (" Use the policy context to frame the acknowledgement. An approved policy sentence "
                                "will follow your reply, so avoid repeating it or making separate policy claims.")
        elif isinstance(facts, SafetyFacts):
            field = "decision"
            choices = {"review": "Request human safety review", "clear": "No additional flag"}
            instruction = ("Review only the supplied protected indicators. An access obstacle or movement control "
                           "can raise a concern even with no explicit risk word. Choose review for possible danger. "
                           "Clear only means no additional flag. ")
        else:
            field, choices = "note", NOTES[facts.recommendation]
            instruction = "Choose one approved note for the verified fare result. "
        if not isinstance(facts, ReplyFacts):
            instruction += f'Return only a JSON object with one key, "{field}", and its option ID.'
            context["options"] = choices
        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": instruction},
                {"role": "user", "content": json.dumps(context)},
            ],
        }
        if not isinstance(facts, ReplyFacts):
            payload["response_format"] = {"type": "json_object"}
        headers = {}
        if mode == "openai":
            headers["Authorization"] = "Bearer " + self.config.openai_api_key.get_secret_value()
            payload.update(store=False, max_completion_tokens=self.config.generation_max_output_tokens)
        else:
            payload["max_tokens"] = self.config.generation_max_output_tokens
        if isinstance(facts, ReplyFacts):
            payload["temperature"] = 0.5

        # No environment proxy, redirects, tools or credential forwarding to the local model.
        async with httpx.AsyncClient(transport=self.transport, trust_env=False) as client:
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
        reply = json.loads(body)
        choice, = reply["choices"]
        message = choice["message"]
        if choice.get("finish_reason") != "stop" or message.get("refusal") or message.get("tool_calls"):
            raise RejectedOutput()
        usage = reply.get("usage") or {}
        tokens = usage.get("total_tokens") if isinstance(usage, dict) else None
        if isinstance(facts, ReplyFacts):
            answer = validate_reply(facts, message["content"])
        else:
            note = json.loads(message["content"])
            if not isinstance(note, dict) or set(note) != {field} or note[field] not in choices:
                raise RejectedOutput()
            answer = note[field] if isinstance(facts, SafetyFacts) else choices[note[field]]
        return answer, tokens if type(tokens) is int and tokens >= 0 else "unmeasured"


generator = Generator(settings)
