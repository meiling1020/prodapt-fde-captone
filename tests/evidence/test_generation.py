"""Mock both HTTP providers. No network, credentials or model downloads."""

import asyncio
import json
from time import monotonic

import httpx
import pytest
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.models import Ticket
from app.services import generation
from app.services.tickets import reply_drafts
from app.settings import Settings

pytestmark = pytest.mark.anyio
FACTS = generation.FareFacts(recommendation="refund", route_deviation=True)
MARKER = "private-canary"


def test_openai_uses_one_key_name(tmp_path, monkeypatch):
    monkeypatch.setenv("RHC_OPENAI_API_KEY", "ignored-fixture-key")
    assert not Settings(_env_file=None).openai_api_key
    env_file = tmp_path / ".env"
    env_file.write_text("OPENAI_API_KEY=file-fixture-key\n")
    assert Settings(_env_file=env_file).openai_api_key.get_secret_value() == "file-fixture-key"
    monkeypatch.setenv("OPENAI_API_KEY", "env-fixture-key")
    assert Settings(_env_file=env_file).openai_api_key.get_secret_value() == "env-fixture-key"


def configured(monkeypatch, **options):
    monkeypatch.setenv("OPENAI_API_KEY", "fixture-key")
    return Settings(_env_file=None, **{
        "openai_model": "fixture-primary", "local_slm_model": "fixture-backup",
        "openai_session_budget_usd": "1", "openai_max_usd_per_million_tokens": "10",
        "chat_session_budget_usd": "1", "chat_max_usd_per_million_tokens": "10",
        **options,
    })


def reply(note="approval", *, finish="stop"):
    return httpx.Response(200, json={
        "choices": [{"message": {"content": json.dumps({"note": note})}, "finish_reason": finish}],
        "usage": {"total_tokens": 57},
    })


@pytest.mark.parametrize(("failure", "mode", "calls"), [
    (None, "openai", ["api.openai.com"]),
    ("timeout", "local_slm", ["api.openai.com", "127.0.0.1"]),
    (503, "local_slm", ["api.openai.com", "127.0.0.1"]),
    ("both_down", "rules_only", ["api.openai.com", "127.0.0.1"]),
    (403, "rules_only", ["api.openai.com"]),
    ("unsafe", "rules_only", ["api.openai.com"]),
    ("invalid", "rules_only", ["api.openai.com"]),
    ("truncated", "rules_only", ["api.openai.com"]),
])
async def test_provider_order_and_safe_output(monkeypatch, caplog, failure, mode, calls):
    seen = []

    async def endpoint(request):
        seen.append(request.url.host)
        payload = json.loads(request.content)
        assert set(json.loads(payload["messages"][1]["content"])["facts"]) == {"recommendation", "route_deviation"}
        assert MARKER not in str(payload) and "tools" not in payload
        if request.url.host == "127.0.0.1":
            assert str(request.url) == "http://127.0.0.1:8767/generate"
            assert "Authorization" not in request.headers and payload["max_tokens"] == 64
            assert "response_format" not in payload
            return httpx.Response(503) if failure == "both_down" else reply("balance")
        assert request.headers["Authorization"] == "Bearer fixture-key"
        assert payload["store"] is False and payload["max_completion_tokens"] == 64
        assert payload["response_format"] == {"type": "json_object"}
        if failure == "timeout":
            await asyncio.sleep(1)
        if isinstance(failure, int) or failure == "both_down":
            return httpx.Response(failure if isinstance(failure, int) else 503, content=MARKER)
        if failure == "invalid":
            return httpx.Response(200, content=MARKER)
        if failure == "truncated":
            return reply(finish="length")
        return reply(MARKER if failure == "unsafe" else "approval")

    caplog.set_level("INFO")
    adapter = generation.Generator(configured(monkeypatch, openai_timeout_seconds=.03),
                                   httpx.MockTransport(endpoint))
    result = await adapter.fare(FACTS, monotonic() + 1)
    assert result.mode == mode and seen == calls
    assert bool(result.note) == (mode != "rules_only")
    assert MARKER not in caplog.text + repr(result) and "fixture-key" not in caplog.text


async def test_budget_deadline_and_recovery(monkeypatch):
    calls = []

    def endpoint(request):
        calls.append(request.url.host)
        # The next request can verify the recovered primary.
        return httpx.Response(429) if len(calls) == 1 else reply()

    adapter = generation.Generator(configured(monkeypatch, openai_session_budget_usd=".09"),
                                   httpx.MockTransport(endpoint))
    assert (await adapter.fare(FACTS, monotonic() - 1)).mode == "rules_only"
    with pytest.raises(ValidationError):
        generation.FareFacts(recommendation="refund", route_deviation=True, raw=MARKER)
    assert (await adapter.fare({"raw": MARKER}, monotonic() + 2)).mode == "rules_only"
    assert not calls
    modes = [(await adapter.fare(FACTS, monotonic() + 2)).mode for _ in range(3)]
    assert modes == ["local_slm", "openai", "local_slm"]
    assert calls == ["api.openai.com", "127.0.0.1", "api.openai.com", "127.0.0.1"]


@pytest.mark.parametrize(("primary_status", "mode", "hosts"), [
    (200, "openai", ["api.openai.com"]),
    (503, "local_slm", ["api.openai.com", "127.0.0.1"]),
    (403, "rules_only", ["api.openai.com"]),
])
async def test_model_writes_reply_with_bitext_style_cues(
    monkeypatch, tmp_path, caplog, primary_status, mode, hosts,
):
    source = tmp_path / "bitext.csv"
    source.write_text(f"intent,response\npayment_issue,I'm sorry to hear. {MARKER}\ncomplaint,{MARKER}\n",
                      encoding="utf-8")
    monkeypatch.setattr(reply_drafts, "BITEXT", source)
    reply_drafts.bitext_style_cues.cache_clear()
    seen = []
    written = json.dumps({"opening": 1, "step": 1})

    def endpoint(request):
        seen.append(request.url.host)
        assert MARKER not in request.content.decode()
        payload = json.loads(request.content)
        context = json.loads(payload["messages"][1]["content"])
        assert "Check your bank activity" in context.pop("steps")["1"]
        assert len(context.pop("openings")) == 3
        assert context == {
            "ticket_details": {"category": "payment", "ticket_status": "open", "trip_linked": True,
                               "needs_trip_follow_up": False},
            "report_topic": "your trip payment", "bitext_style_cues": {"i'm sorry to hear": 1},
            "reviewed_policy_guidance": reply_drafts.RIDER_GUIDANCE["RD-PAY-GLB-v1-02"],
        }
        assert "RD-PAY-GLB-v1-02" not in request.content.decode()
        assert "Confirm two distinct settled transaction references" not in request.content.decode()
        prompt = payload["messages"][0]
        assert prompt["role"] == "system" and "rider support specialist" in prompt["content"]
        assert "Repeated toll" in prompt["content"] and "Immediate danger" in prompt["content"]
        if request.url.host == "127.0.0.1":
            assert "Authorization" not in request.headers
            assert payload["model"] == "fixture-backup"
            assert "temperature" not in payload
        else:
            assert "temperature" not in payload
            assert payload["reasoning_effort"] == "none"
            if primary_status != 200:
                return httpx.Response(primary_status, content=MARKER)
        return httpx.Response(200, json={"choices": [{
            "message": {"content": written}, "finish_reason": "stop",
        }]})

    caplog.set_level("INFO")
    adapter = generation.Generator(configured(monkeypatch, openai_model="gpt-6-luna"),
                                   httpx.MockTransport(endpoint))
    try:
        draft = await adapter.reply(reply_drafts.ReplyFacts(
            ticket_status="open", trip_linked=True, needs_trip_follow_up=False,
            category="payment", policy_clause_id="RD-PAY-GLB-v1-02"), monotonic() + 2)
    finally:
        reply_drafts.bitext_style_cues.cache_clear()
    assert draft.mode == mode and seen == hosts
    if mode == "rules_only":
        assert not draft.note
    else:
        assert reply_drafts.RIDER_GUIDANCE["RD-PAY-GLB-v1-02"] in draft.note
        assert draft.note.endswith(reply_drafts.NEXT_STEPS["payment"][0])
    assert MARKER not in draft.note + caplog.text


@pytest.mark.parametrize("message", [
    "Please reach us at rider@example.com for help.",
    "Thank you, Maria, for sharing your safety concern.",
    "We will resolve your safety concern by tomorrow.",
    "The refund is approved and we have confirmed your report.",
])
def test_reject_generated_identifiers_and_unverified_outcomes(message):
    with pytest.raises(ValueError, match="Invalid reply draft"):
        reply_drafts.validate_reply(reply_drafts.ReplyFacts(
            category="safety", ticket_status="open", trip_linked=False, needs_trip_follow_up=True), message)


async def test_analysis_keeps_rules_amount_and_rechecks_access(access, sign_in, request_headers, monkeypatch):
    client, engine, _ = access
    await sign_in()
    path = "/tickets/TKT-101/analysis"
    baseline = (await client.post(path, headers=request_headers)).json()
    assert baseline["generation_mode"] == "rules_only"
    revoke = False
    calls = []

    def endpoint(request):
        payload = json.loads(request.content)
        if "decision" in payload["messages"][0]["content"]:
            # The app's background Safety worker uses the same adapter.
            return httpx.Response(200, json={"choices": [{
                "message": {"content": '{"decision":"clear"}'}, "finish_reason": "stop",
            }]})
        calls.append(request.url.host)
        content = request.content.decode()
        assert all(marker not in content for marker in ("TKT-101", "T-101", "R-101", MARKER, "100.00"))
        if revoke:
            with Session(engine) as db, db.begin():
                db.get(Ticket, "TKT-101").access_label = "safety"
        return reply()

    monkeypatch.setattr(generation, "generator", generation.Generator(
        configured(monkeypatch), httpx.MockTransport(endpoint)))
    denied = await client.post(path, headers=request_headers, json={"question": MARKER})
    assert denied.status_code == 403 and not calls
    result = (await client.post(path, headers=request_headers)).json()
    for field in ("recommendation", "amount", "evidence", "policy_clauses", "explanation", "next_step"):
        assert result[field] == baseline[field]
    assert result["generation_mode"] == "openai" and "generation_note" in result
    revoke = True
    result = (await client.post(path, headers=request_headers)).json()
    assert result["recommendation"] == "needs_review" and result["evidence"] == []
    assert "amount" not in result and "generation_note" not in result
    assert calls == ["api.openai.com", "api.openai.com"]


@pytest.mark.parametrize("mode", ["openai", "local_slm", "rules_only", "rejected"])
async def test_intent_has_only_protected_features(monkeypatch, mode):
    calls = []

    def endpoint(request):
        calls.append(request.url.host)
        payload = json.loads(request.content)
        context = json.loads(payload["messages"][1]["content"])
        assert context["facts"] == {"subject": "severity", "explanation": True}
        assert "tools" not in payload
        if mode == "rules_only" or (mode == "local_slm" and len(calls) == 1):
            return httpx.Response(503)
        intent = "refund" if mode == "rejected" else "severity_reason"
        return httpx.Response(200, json={"choices": [{"finish_reason": "stop",
            "message": {"content": json.dumps({"intent": intent})}}]})

    generator = generation.Generator(configured(monkeypatch), httpx.MockTransport(endpoint))
    result = await generator.intent(generation.IntentFacts(subject="severity", explanation=True), monotonic() + 3)
    assert len(calls) == (2 if mode in {"local_slm", "rules_only"} else 1)
    if mode == "rejected":
        assert result.attempts[-1].outcome == "rejected" and not result.note
    else:
        assert result.mode == mode
        assert result.note == ("" if mode == "rules_only" else "severity_reason")


@pytest.mark.parametrize("mode", ["openai", "local_slm", "unsafe"])
async def test_incident_chat_provider(monkeypatch, mode):
    facts = generation.incident_chat.Facts(words=("how", "many", "tickets"), previous_topic="overview",
                                           service="payments", signal="timeout_retry",
                                           alerts=8, tickets=6, zones=2, news=1)

    async def endpoint(request):
        payload = json.loads(request.content)
        assert "tools" not in payload and "tickets" in payload["messages"][1]["content"]
        content = "Check payment logs for repeated attempts."
        if request.url.host == "api.openai.com":
            if mode == "local_slm":
                return httpx.Response(503)
            content = json.dumps({"topic": "impact", "answer": MARKER if mode == "unsafe" else content})
        else:
            assert mode == "local_slm"
        return httpx.Response(200, json={"choices": [{"message": {"content": content}, "finish_reason": "stop"}]})

    adapter = generation.Generator(configured(monkeypatch), httpx.MockTransport(endpoint))
    result = await adapter.incident_question(facts, monotonic() + 2)
    assert result.mode == ("rules_only" if mode == "unsafe" else mode)
    assert MARKER not in repr(result)
    if mode != "unsafe":
        assert result.conversation[0] == "impact"
