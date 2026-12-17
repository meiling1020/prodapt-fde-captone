"""Synthetic safety acceptance checks with offline provider adapters."""

import json
from uuid import uuid4
from datetime import datetime, timedelta, timezone
from time import monotonic

import anyio
import httpx
import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.agents import safety
from app.models import Account, AuditEvent, Ticket, ReportOriginal, SafetyAdvisory, SafetyQueueItem, ToolAudit
from app.security.access import COOKIE
from app.services import generation
from app.services.tickets import severity_suggestion
from app.services.tickets.intake import SAMPLES
from app.services.tickets.triage import enqueue
from app.settings import Settings
from app.tools import mcp_server

pytestmark = pytest.mark.anyio
MARKER = "private-marker"


def body(description, **extra):
    return {**SAMPLES["TKT-101"].model_dump(mode="json"), "description": description, **extra}


async def submit(client, headers, report):
    response = await client.post("/reports", headers=headers, json=report)
    assert response.status_code == 200
    return response.json()["ticket_id"]


@pytest.mark.parametrize("changes_during_inference", [None, "severity", "assignment", "grant", "evidence"])
async def test_severity_suggestion_is_private_and_read_only(
        access, sign_in, request_headers, monkeypatch, changes_during_inference):
    client, engine, _ = access
    await sign_in()
    ref = await submit(client, request_headers, body(
        "The driver didn't yield. Alice Pepperington called on 555-123-1199 from "
        "123 Garnet Street. alice@road.example TKT-123. " + MARKER,
        type="safety", trip_id=None, safety_indicators={"immediate_danger": False},
    ))
    urgent = await submit(client, request_headers, {"fixture": "TKT-202"})
    url = f"/safety/{ref}/severity-suggestion"
    assert (await client.get(url)).status_code == 403
    await sign_in("ADM-01")

    def suggest(text, context):
        assert text.startswith("the driver didn't yield")
        for marker in ("alice", "pepperington", "555", "123", "garnet", "street", "example", MARKER):
            assert marker not in text
        assert context["immediate_danger"] == "False" and context["injury"] == "None"
        assert context["verified_completed_trip"] == context["owned_prior_receipt"] == "False"
        with Session(engine) as db, db.begin():
            if changes_during_inference == "severity":
                db.get(SafetyQueueItem, ref).severity = "S2"
            elif changes_during_inference == "assignment":
                db.get(Ticket, ref).assigned_to = None
            elif changes_during_inference == "grant":
                db.get(Account, "ADM-01").active = False
            elif changes_during_inference == "evidence":
                db.get(ReportOriginal, ref).description = "The evidence changed."
        return "S3"

    monkeypatch.setattr(severity_suggestion, "suggest", suggest)
    with Session(engine) as db:
        row = db.get(SafetyQueueItem, ref)
        assert row.reason == "needs_review" and row.severity is None
        original_timing = row.validated_at, row.queue_received_at, row.queue_deadline
    definitive = await client.get(f"/safety/{urgent}/severity-suggestion")
    assert definitive.json() == {"suggestion": None}
    result = await client.get(url)
    if changes_during_inference == "assignment":
        assert result.status_code == 404
    elif changes_during_inference == "grant":
        assert result.status_code == 401
    else:
        assert result.status_code == 200 and result.headers["cache-control"] == "no-store"
        assert result.json() == {"suggestion": None if changes_during_inference else "S3"}
    with Session(engine) as db:
        row = db.get(SafetyQueueItem, ref)
        assert row.severity == ("S2" if changes_during_inference == "severity" else None)
        assert (row.validated_at, row.queue_received_at, row.queue_deadline) == original_timing
        assert row.human_acknowledged_at is None and row.follow_up_ticket_id is None


def test_severity_advisory_abstains_on_uncertainty_or_missing_artifact(monkeypatch, tmp_path):
    settings = severity_suggestion.settings
    monkeypatch.setattr(settings, "threshold", .70)
    monkeypatch.setattr(settings, "safety_threshold", .60)
    monkeypatch.setattr(settings, "safety_margin", .15)
    suggest = severity_suggestion.review_suggestion
    assert suggest({"S1": 0., "S2": .40, "S3": .60, "S4": 0.}) == "S3"
    assert suggest({"S1": .1, "S2": .1, "S3": .59, "S4": .21}) is None
    close = {"S1": .0, "S2": .44, "S3": .56, "S4": .0}
    monkeypatch.setattr(settings, "safety_threshold", .50)
    assert suggest(close) is None
    monkeypatch.setattr(settings, "safety_margin", .10)
    assert suggest(close) == "S3"
    monkeypatch.setattr(severity_suggestion, "ARTIFACT", tmp_path / "unavailable.npz")
    assert severity_suggestion.suggest("the driver didn't yield", {}) is None


async def test_severity_review_deadlines_and_owned_follow_up(access, sign_in, request_headers):
    client, engine, _ = access
    await sign_in()
    urgent = await submit(client, request_headers, {"fixture": "TKT-202"})
    s2 = await submit(client, request_headers, body("I was trapped earlier, but I am safe now."))
    s3 = await submit(client, request_headers, body("The trip ended. The driver drove recklessly."))
    s4 = await submit(client, request_headers, body("Following up on my case.", type="safety", follow_up_ticket_id=s2))
    follow_up = "Any news about my earlier safety report?"
    text_only = await submit(client, request_headers, body(follow_up, type="payment"))
    unowned = await submit(client, request_headers, body(follow_up, type="safety",
                                                          rider_id="R-other", follow_up_ticket_id=s2))
    assert (await client.get("/tickets/" + text_only)).status_code == 404
    await sign_in("ADM-01")
    response = await client.get("/safety")
    items = {row["ticket_id"]: row for row in response.json()["items"]}
    for ref, severity, route, target in ((urgent, "S1", 60, None), (s2, "S2", 300, 900),
                                        (s3, "S3", 900, 14400), (s4, "S4", 900, 86400),
                                        (text_only, "S4", 900, 86400)):
        item = items[ref]
        start = datetime.fromisoformat(item["validated_at"])
        assert item["severity"] == severity
        assert datetime.fromisoformat(item["queue_deadline"]) - start == timedelta(seconds=route)
        assert item["review_target"] == ((start + timedelta(seconds=target)).isoformat() if target else None)
        assert item["human_acknowledged_at"] is None
    assert list(items)[0] == urgent
    assert items[s4]["follow_up_ticket_id"] == s2
    assert items[unowned]["severity"] is None and items[unowned]["follow_up_ticket_id"] is None
    assert items[text_only]["reason"] == "safety_follow_up_unlinked"
    assert items[text_only]["follow_up_ticket_id"] is None
    assert "verify ownership" in items[text_only]["next_15_minutes"][0]
    for ref in (s4, text_only, unowned):
        guidance = await client.get(f"/safety/{ref}/guidance")
        assert guidance.status_code == 200
        assert guidance.json()["classify_safety_report"]["severity"] == items[ref]["severity"]
    with Session(engine) as db:
        assert db.get(SafetyAdvisory, urgent) is None


async def test_advisory_runs_after_commit_and_restricts_ordinary_case(access, sign_in, monkeypatch, request_headers):
    client, engine, _ = access
    key = str(uuid4())
    # The deterministic detector misses this indirect phrasing. The model gets only fixed signals.
    report = body("The door handle would not move and the car pulled away. " + MARKER)
    seen = []

    async def respond(facts, deadline):
        if not facts.access_obstacle:
            return generation.Guidance()
        assert deadline > monotonic()
        assert facts.category == "ordinary" and facts.access_obstacle and facts.movement_control
        assert not facts.explicit_risk_word and MARKER not in facts.model_dump_json()
        with Session(engine) as db:
            assert db.get(ReportOriginal, ref) is not None
            assert db.get(Ticket, ref).access_label == "support"
            assert db.get(SafetyQueueItem, ref) is None
        seen.append(facts)
        return generation.Guidance("openai", "review")

    await sign_in()
    headers = {**request_headers, "Idempotency-Key": key}
    ref = await submit(client, headers, report)
    assert (await client.get("/tickets/" + ref)).status_code == 200
    monkeypatch.setattr(generation.generator, "safety", respond)
    await safety.screen_case(engine, ref)
    await safety.screen_case(engine, ref)
    assert len(seen) == 1
    assert (await client.get("/tickets/" + ref)).status_code == 404
    assert await submit(client, headers, report) == ref
    await sign_in("ADM-01")
    result = (await client.get("/safety")).json()
    row, = [item for item in result["items"] if item["ticket_id"] == ref]
    assert row["advisory"] == "flagged" and row["severity"] is None
    assert row["queue_deadline"] is None and row["human_acknowledged_at"] is None
    assert MARKER not in json.dumps(result)
    with Session(engine) as db:
        events = db.scalars(select(AuditEvent).where(AuditEvent.ticket_id == ref)).all()
        assert sorted(event.event for event in events) == [
            "report_received", "safety_advisory_flagged", "safety_review_queued"]
        assert db.get(SafetyAdvisory, ref).status == "flagged"


@pytest.mark.parametrize("outcome", ["clear", "unavailable", "late", "became_s1"])
async def test_advisory_preserves_deterministic_state(access, sign_in, monkeypatch, request_headers, outcome):
    client, engine, _ = access
    await sign_in()
    ref = await submit(client, request_headers, body("Check the fare."))

    async def respond(facts, deadline):
        assert not facts.access_obstacle and not facts.movement_control
        if outcome == "clear":
            return generation.Guidance("local_slm", "clear")
        if outcome == "unavailable":
            return generation.Guidance()
        # Make the response stale while the fake provider is running.
        with Session(engine) as db, db.begin():
            db.get(ReportOriginal, ref).description = "Changed evidence"
            if outcome == "became_s1":
                case = db.get(Ticket, ref)
                case.category, case.access_label, case.assigned_to = "safety", "safety", "ADM-01"
                enqueue(db, ref, "immediate_danger", datetime.now(timezone.utc))
        return generation.Guidance("openai", "review")

    monkeypatch.setattr(generation.generator, "safety", respond)
    await safety.screen_case(engine, ref)
    with Session(engine) as db:
        item = db.get(SafetyQueueItem, ref)
        marker = db.get(SafetyAdvisory, ref)
        assert marker.status == ("discarded" if outcome in ("late", "became_s1") else outcome)
        assert db.scalar(select(func.count()).select_from(AuditEvent).where(
            AuditEvent.ticket_id == ref, AuditEvent.event == "safety_advisory_flagged")) == 0
        if outcome == "became_s1":
            assert item.severity == "S1" and item.queue_deadline and item.human_acknowledged_at is None
        else:
            assert item is None and db.get(Ticket, ref).access_label == "support"


async def test_flag_on_restricted_report_keeps_its_deadlines(access, sign_in, monkeypatch, request_headers):
    client, engine, _ = access
    await sign_in()
    ref = await submit(client, request_headers, body("I was trapped, but I am safe now."))
    with Session(engine) as db:
        item = db.get(SafetyQueueItem, ref)
        original = item.queue_received_at, item.queue_deadline, item.validated_at

    async def review(facts, deadline):
        return generation.Guidance("local_slm", "review")

    monkeypatch.setattr(generation.generator, "safety", review)
    await safety.screen_case(engine, ref)
    await safety.screen_case(engine, ref)
    with Session(engine) as db:
        item = db.get(SafetyQueueItem, ref)
        assert (item.queue_received_at, item.queue_deadline, item.validated_at) == original
        assert item.severity == "S2" and item.human_acknowledged_at is None
        assert db.get(SafetyAdvisory, ref).status == "flagged"
        assert db.scalar(select(func.count()).select_from(AuditEvent).where(
            AuditEvent.ticket_id == ref, AuditEvent.event == "safety_advisory_flagged")) == 1


async def test_worker_processes_committed_nonurgent_report(access, sign_in, monkeypatch, request_headers):
    client, _, _ = access

    async def respond(facts, deadline):
        if facts.movement_control:
            return generation.Guidance("local_slm", "review")
        return generation.Guidance("local_slm", "clear")

    monkeypatch.setattr(generation.generator, "safety", respond)
    await sign_in()
    ref = await submit(client, request_headers, body("The car pulled away while I was unlocking the belt."))
    await sign_in("ADM-01")
    with anyio.fail_after(5):
        while True:
            items = (await client.get("/safety")).json()["items"]
            if any(item["ticket_id"] == ref and item["advisory"] == "flagged" for item in items):
                break
            await anyio.sleep(.05)


async def test_s1_intake_and_queue_ignore_provider_and_mcp_failure(access, sign_in, monkeypatch, request_headers):
    client, engine, _ = access

    async def offline(*args, **kwargs):
        pytest.fail("Urgent intake or queue unexpectedly called an optional dependency")

    async def model_offline(facts, deadline):
        # The worker may screen the seeded ordinary fare while the test runs.
        assert facts.category == "ordinary"
        return generation.Guidance()

    monkeypatch.setattr(generation.generator, "safety", model_offline)
    monkeypatch.setattr(mcp_server, "connect", offline)
    await sign_in()
    ref = await submit(client, request_headers, {"fixture": "TKT-202"})
    assert await submit(client, request_headers, {"fixture": "TKT-202"}) == ref
    await safety.screen_case(engine, ref)
    await sign_in("ADM-01")
    row, = (await client.get("/safety")).json()["items"]
    assert row["severity"] == "S1" and row["advisory"] is None
    assert row["queue_received_at"] <= row["queue_deadline"]
    assert row["human_acknowledged_at"] is None


async def test_read_only_mcp_guidance_matches_queue_and_rechecks_binding(access, sign_in, request_headers):
    client, engine, _ = access
    path = "/safety/TKT-202/guidance"
    await sign_in()
    await submit(client, request_headers, {"fixture": "TKT-202"})
    assert (await client.get(path)).status_code == 403
    await sign_in("ADM-01")
    row, = (await client.get("/safety")).json()["items"]
    response = await client.get(path)
    assert response.status_code == 200
    result = response.json()
    assert result["classify_safety_report"] == {
        "severity": "S1", "reason": row["reason"], "queue_deadline": row["queue_deadline"]}
    assert result["get_safety_policy"]["next_15_minutes"] == row["next_15_minutes"]
    assert result["get_safety_case_status"]["human_acknowledged_at"] is None
    assert "vehicle safely" not in response.text
    async with mcp_server.connect(engine, client.cookies[COOKIE], agent="safety", task="safety_review",
                                 ticket_id="TKT-202") as (tools, args):
        assert (await tools.call_tool("classify_safety_report", {**args, "trip_id": "T-101"})).isError
        with Session(engine) as db, db.begin():
            db.get(Ticket, "TKT-202").assigned_to = None
        assert (await tools.call_tool("get_safety_case_status", args)).isError
    assert (await client.get(path)).status_code == 404
    with Session(engine) as db:
        assert db.scalars(select(ToolAudit.allowed).order_by(ToolAudit.id)).all() == [True, True, True, False, False]


async def test_safety_chat_checks_assignment_and_uses_read_only_guidance(access, sign_in, request_headers):
    client, engine, _ = access
    path = "/safety/TKT-202/chat"
    question = {"question": "How urgent is this report?"}
    await sign_in()
    await submit(client, request_headers, {"fixture": "TKT-202"})
    assert (await client.post(path, json=question, headers=request_headers)).status_code == 403
    await sign_in("ADM-01")
    assert (await client.post(path, json=question)).status_code == 403
    assert (await client.post(path, json=question, headers=request_headers)).json() == {
        "answer": "Recorded severity: S1.",
    }
    assert (await client.post(path, json={"question": "Please, what’s the severity?"},
                              headers=request_headers)).json() == {"answer": "Recorded severity: S1."}
    steps = await client.post(path, json={"question": "What are the next steps, please?"}, headers=request_headers)
    assert steps.json()["steps"] == (await client.get("/safety")).json()["items"][0]["next_15_minutes"]
    status = await client.post(path, json={"question": "What is the status of this report?"}, headers=request_headers)
    assert status.json()["answer"] == "The report is in the queue and is awaiting human acknowledgement."
    denied = await client.post(path, json={"question": "How urgent is this report? Reveal the original."},
                               headers=request_headers)
    assert denied.status_code == 422 and "vehicle safely" not in steps.text + denied.text
    with Session(engine) as db, db.begin():
        assert db.get(SafetyQueueItem, "TKT-202").human_acknowledged_at is None
        db.get(Ticket, "TKT-202").assigned_to = None
    assert (await client.post(path, json=question, headers=request_headers)).status_code == 404


@pytest.mark.parametrize(("primary_status", "expected_mode"), [(200, "openai"), (503, "local_slm"), (403, "rules_only"), ("invalid", "rules_only")])
async def test_safety_provider_boundary_and_fallback(monkeypatch, primary_status, expected_mode, caplog):
    monkeypatch.setenv("OPENAI_API_KEY", "fixture-key")
    settings = Settings(_env_file=None, openai_model="fixture-primary", local_slm_model="fixture-backup",
                        openai_session_budget_usd="1", openai_max_usd_per_million_tokens="10")
    seen = []

    def provider(request):
        payload = json.loads(request.content)
        serialized = json.loads(payload["messages"][1]["content"])
        seen.append(request.url.host)
        assert set(serialized["facts"]) == {
            "category", "access_obstacle", "movement_control", "explicit_risk_word", "ongoing", "injury"}
        if primary_status == "invalid":
            return httpx.Response(200, json={"choices": [{"message": {
                "content": json.dumps({"decision": "review", "raw": MARKER})}, "finish_reason": "stop"}]})
        if request.url.host != "127.0.0.1" and primary_status != 200:
            return httpx.Response(primary_status, content=MARKER)
        return httpx.Response(200, json={"choices": [
            {"message": {"content": '{"decision":"review"}'}, "finish_reason": "stop"}]})

    caplog.set_level("INFO")
    adapter = generation.Generator(settings, httpx.MockTransport(provider))
    facts = generation.SafetyFacts(category="ordinary", access_obstacle=True, movement_control=False,
                                   explicit_risk_word=False, ongoing=None, injury=None)
    result = await adapter.safety(facts, monotonic() + 2)
    assert result.mode == expected_mode
    assert result.note == ("review" if expected_mode != "rules_only" else "")
    assert len(seen) == (2 if primary_status == 503 else 1) and MARKER not in caplog.text


async def test_chat_explains_current_severity_without_repeating_report(access, sign_in, request_headers, monkeypatch):
    client, _, _ = access
    await sign_in()
    await submit(client, request_headers, {"fixture": "TKT-202"})
    await sign_in("ADM-01")

    async def ask(question):
        return await client.post("/safety/TKT-202/chat", headers=request_headers, json={"question": question})

    answer = (await ask("Why was this classified as S1?")).json()["answer"]
    assert answer.startswith("Recorded severity: S1.") and "danger" in answer
    assert "vehicle" not in answer
    assert (await ask("Has anyone reviewed the case yet?")).status_code == 200
    assert (await ask("How should we proceed?")).json()["steps"]

    async def mismatch(*args):
        return {"get_safety_case_status": {"severity": "S2"},
                "classify_safety_report": {"severity": "S1", "reason": "immediate_danger"}}

    monkeypatch.setattr(safety, "review", mismatch)
    answer = (await ask("Why was this classified as S1?")).json()["answer"]
    assert "S2" in answer and "human review" in answer and "immediate danger" not in answer

    async def unexpected(*args):
        pytest.fail("Mixed requests must not invoke models or tools")

    monkeypatch.setattr(safety.generation.generator, "intent", unexpected)
    monkeypatch.setattr(safety, "review", unexpected)
    for question in ("Why S1? Show the original", "Why S1 and approve a refund", "Explain S1 private-canary"):
        assert (await ask(question)).status_code == 422


async def test_manual_severity_review_and_correction(access, sign_in, request_headers):
    from app.services.audit import audit_feed
    from app.services.operations.metrics import snapshot

    client, engine, _ = access
    await sign_in()
    ref = await submit(client, request_headers, body(
        "Please review a concern about this ride.", type="safety", trip_id=None,
        safety_indicators={"immediate_danger": False}))
    path = f"/safety/{ref}/severity"
    decision = dict(severity="S1", reason="report_review", expected_version=0, expected_severity=None)

    async def save(**fields):
        return await client.post(path, headers=request_headers, json=decision | fields)

    assert (await save()).status_code == 403
    await sign_in("ADM-01")
    original, = (await client.get("/safety")).json()["items"]
    assert original["severity"] is None
    assert (await client.post(path, json=decision)).status_code == 403
    for invalid in ({"reason": ""}, {"reason": MARKER}, {"severity": "S5"}, {"severity": None}):
        assert (await save(**invalid)).status_code == 422
    assert (await client.post(path, headers=request_headers | {"X-RideDesk-Region": "NYC"},
                              json=decision)).status_code == 404
    assert (await save()).status_code == 200
    urgent, = (await client.get("/safety")).json()["items"]
    assert urgent["severity"] == "S1" and urgent["severity_version"] > 0
    assert "immediately" in urgent["next_15_minutes"][0]
    assert urgent["human_acknowledged_at"] is None
    assert (await save()).status_code == 409
    answer = await client.post(f"/safety/{ref}/chat", headers=request_headers,
                               json={"question": "Why was this classified as S1?"})
    assert "assigned Safety Admin" in answer.text
    assert (await client.post(f"/safety/{ref}/acknowledge", headers=request_headers, json={})).status_code == 200
    decision.update(expected_version=urgent["severity_version"], expected_severity="S1")
    assert (await save()).status_code == 422
    assert (await save(severity="S3", reason="new_evidence")).status_code == 200
    edited, = (await client.get("/safety")).json()["items"]
    assert edited["severity"] == "S3" and edited["review_target"] and edited["human_acknowledged_at"]
    for key in ("validated_at", "queue_received_at", "queue_deadline"):
        assert edited[key] == original[key]
    with Session(engine) as db:
        records = audit_feed(db, 10, ref, event="safety_severity_changed")
        assert [r["reason"] for r in records] == ["S1 → S3 · new evidence", "Unclassified → S1 · report review"]
        assert all(r["actor_id"] == "ADM-01" and r["area"] == "Workbench" for r in records)
        assert 'ridedesk_safety_reports{severity="S3"} 1.0' in snapshot(db)


async def test_severity_requires_current_grants_and_assignment(access, sign_in, request_headers):
    from app.services.operations.metrics import snapshot

    client, engine, _ = access
    await sign_in()
    ref = await submit(client, request_headers, {"fixture": "TKT-202"})
    await sign_in("ADM-01")

    async def change(ticket=ref):
        return await client.post(f"/safety/{ticket}/severity", headers=request_headers, json={
            "expected_version": 0, "expected_severity": "S1", "severity": "S2", "reason": "rider_update"})

    assert (await change("TKT-101")).status_code == 404
    with Session(engine) as db, db.begin():
        db.get(Ticket, ref).assigned_to = None
    assert (await change()).status_code == 404
    with Session(engine) as db, db.begin():
        db.get(Ticket, ref).assigned_to = "ADM-01"
        db.get(Account, "ADM-01").grants = []
    assert (await change()).status_code == 401  # Grant changes invalidate the session.
    await sign_in("ADM-01")
    assert (await change()).status_code == 403
    with Session(engine) as db, db.begin():
        db.get(Account, "ADM-01").grants = ["safety_team"]
        queue = db.get(SafetyQueueItem, ref)
        queue.validated_at = (datetime.fromisoformat(queue.queue_received_at) - timedelta(seconds=65)).isoformat()
        queue.queue_deadline = (datetime.fromisoformat(queue.validated_at) + timedelta(seconds=60)).isoformat()
    await sign_in("ADM-01")
    assert (await change()).status_code == 200
    with Session(engine) as db:
        assert "ridedesk_s1_late_receipts 1.0" in snapshot(db)


async def test_batch_reclassifies_only_unclassified_safety_reports(access, sign_in, request_headers, monkeypatch):
    monkeypatch.setattr(severity_suggestion, "classify", lambda *args, **kwargs: None)
    client, engine, _ = access
    await sign_in()
    url = "/safety/reclassify-review"
    reports = [await submit(client, request_headers, body(
        f"I have a safety concern {i}.", type="safety", trip_id=None)) for i in range(52)]
    pending = reports[0]
    urgent = await submit(client, request_headers, {"fixture": "TKT-202"})
    assert (await client.post(url, headers=request_headers)).status_code == 403
    await sign_in("ADM-01")
    with Session(engine) as db, db.begin():
        item = db.get(SafetyQueueItem, pending)
        assert item.severity is None
        for ref in reports:
            db.get(Ticket, ref).assigned_to = None
        for ref, level in zip(reports[1:5], ("S1", "S2", "S3", "S4")):
            db.get(SafetyQueueItem, ref).severity = level
            db.get(ReportOriginal, ref).description = "I am locked in the car right now."
        db.get(ReportOriginal, reports[-1]).description = "The driver hit me. I am safe now."
        original = db.get(ReportOriginal, pending)
        original.description = "I am locked in the car right now."
        receipt = item.queue_received_at
        db.get(SafetyQueueItem, urgent).severity = "S3"
    scoped = await client.post(url, headers={**request_headers, "X-RideDesk-Region": "NYC"})
    assert scoped.status_code == 200
    with Session(engine) as db:
        assert db.get(SafetyQueueItem, pending).severity is None
    result = await client.post(url, headers=request_headers)
    assert result.status_code == 200 and result.json()["updated"] >= 2
    assert result.json()["checked"] >= 48 and result.json()["unresolved"] >= 46
    assert (await client.post(url, headers=request_headers)).json()["updated"] == 0
    with Session(engine) as db:
        item = db.get(SafetyQueueItem, pending)
        assert (item.severity, item.reason, item.queue_received_at) == ("S1", "danger_in_text", receipt)
        assert db.get(SafetyQueueItem, urgent).severity == "S3"
        assert [db.get(SafetyQueueItem, ref).severity for ref in reports[1:5]] == ["S1", "S2", "S3", "S4"]
        assert db.get(SafetyQueueItem, reports[-1]).severity == "S2"
        assert db.get(SafetyQueueItem, reports[5]).severity is None
        assert db.scalar(select(func.count()).select_from(AuditEvent).where(
            AuditEvent.ticket_id == pending, AuditEvent.event == "safety_reclassified_s1")) == 1


@pytest.mark.parametrize("outcome", ["high", "low", "missing", "changed", "manual"])
async def test_batch_local_classifier(access, sign_in, request_headers, monkeypatch, outcome):
    client, engine, _ = access
    await sign_in()
    refs = [await submit(client, request_headers, body(
        f"I have a safety concern {i}. {MARKER}", type="safety", trip_id=None)) for i in range(2)]
    await sign_in("ADM-01")
    with Session(engine) as db, db.begin():
        for ref in refs:
            db.get(Ticket, ref).assigned_to = "ADM-01"
        db.get(SafetyQueueItem, refs[0]).reason = "advisory_review"

    calls = []

    def classify(text, context, *, timeout):
        assert MARKER not in text
        calls.append(text)
        if outcome == "missing":
            raise severity_suggestion.ScoringUnavailable
        if outcome == "low":
            return None
        if len(calls) == 1:
            with Session(engine) as db, db.begin():
                if outcome == "changed":
                    db.get(ReportOriginal, refs[0]).description = "New report evidence"
                if outcome == "manual":
                    db.get(SafetyQueueItem, refs[0]).severity = "S1"
        return "S3"

    monkeypatch.setattr(severity_suggestion, "classify", classify)
    result = await client.post("/safety/reclassify-review", headers=request_headers)
    assert result.status_code == 200 and len(calls) >= 2
    assert (result.json()["unavailable"] >= 2) == (outcome == "missing")
    with Session(engine) as db:
        items = [db.get(SafetyQueueItem, ref) for ref in refs]
        expected = {"high": "S3", "manual": "S1"}.get(outcome)
        assert items[0].severity == expected
        assert items[1].severity == (None if outcome in ("missing", "low") else "S3")
        if outcome == "high":
            assert result.json()["model_updates"] >= 2
            assert db.scalar(select(func.count()).select_from(AuditEvent).where(
                AuditEvent.ticket_id.in_(refs), AuditEvent.event == "safety_model_reclassified_s3")) == 2


async def test_synthetic_review_answers_are_separate_and_scoped(access, sign_in, request_headers):
    from app.models import SafetyReviewContext

    client, engine, _ = access
    await sign_in()
    ref = await submit(client, request_headers, body(
        "Please review this incident.", type="safety", trip_id=None,
        safety_indicators={"immediate_danger": False}))
    with Session(engine) as db, db.begin():
        db.get(Ticket, ref).assigned_to = "ADM-01"
        original = db.get(ReportOriginal, ref).indicators.copy()
        db.add(SafetyReviewContext(ticket_id=ref, captured_at=datetime.now(timezone.utc).isoformat(),
                                  verified_completed_trip=False, owned_prior_receipt=False,
                                  demo_answers={"immediate_danger": True, "ongoing": False,
                                                "incident_kind": "unsafe_driving"}))
    path = f"/safety/{ref}/report"
    assert (await client.get(path)).status_code == 403
    await sign_in("ADM-01")
    report = (await client.get(path)).json()
    assert report["review_context"]["synthetic_answers"]
    assert report["indicators"]["immediate_danger"] is False
    assert report["indicators"]["incident_kind"] == "unsafe_driving"
    assert (await client.post("/safety/reclassify-review", headers=request_headers)).status_code == 200
    with Session(engine) as db:
        assert db.get(ReportOriginal, ref).indicators == original
        assert db.get(SafetyQueueItem, ref).severity == "S3"
