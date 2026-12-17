"""Measure leakage at the actual local application boundaries using synthetic markers."""

import json
import logging
from secrets import token_hex, token_urlsafe

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Account, ReportOriginal, SourceEvent
from app.services import generation
from app.services.evidence import search
from app.settings import Settings


@pytest.mark.anyio
async def test_live_workflow_has_zero_seeded_leaks(
    access, sign_in, request_headers, monkeypatch, caplog, tmp_path, record_property,
):
    client, engine, _ = access
    private = [token_hex(16) for _ in range(4)] + ["+1-202-555-0146"]
    with Session(engine) as db, db.begin():
        original = db.get(ReportOriginal, "TKT-101")
        original.description += " " + " ".join(private)
        points = db.scalars(select(SourceEvent).where(SourceEvent.source == "points",
                                                       SourceEvent.trip_id == "T-101"))
        # Watch a precise source value that cannot be confused with a numeric aggregate.
        private.append(next(str(point.payload["lon"]) for point in points if len(str(point.payload["lon"])) > 14))
        audit_admin = db.get(Account, "ADM-01")
        audit_admin.grants.append("audit")

    model_requests = []
    model_responses = []

    def provider(request):
        model_requests.append(request.content.decode())
        facts = json.loads(json.loads(request.content)["messages"][1]["content"])["facts"]
        reply = {"note": "approval"} if "recommendation" in facts else {"decision": "clear"}
        payload = {"choices": [{"message": {"content": json.dumps(reply)}, "finish_reason": "stop"}]}
        model_responses.append(json.dumps(payload))
        return httpx.Response(200, json=payload)

    monkeypatch.setenv("OPENAI_API_KEY", token_urlsafe())
    config = Settings(_env_file=None, openai_model="fixture-primary", openai_session_budget_usd="1",
                      openai_max_usd_per_million_tokens="10", vector_timeout_seconds=3)
    generator = generation.Generator(config, httpx.MockTransport(provider))
    monkeypatch.setattr(generation, "generator", generator)
    monkeypatch.setattr(search, "settings", config)

    embedding_inputs = []

    def encode(texts):
        embedding_inputs.extend(texts)
        return [[1., float(len(item))] for item in texts]

    # Use real persistent SQLite vector storage with an offline encoder that captures all its inputs.
    model_path = tmp_path / "encoder"
    (model_path / "onnx").mkdir(parents=True)
    for filename in search.MODEL_FILES:
        (model_path / "onnx" / filename).touch()
    monkeypatch.setattr(search, "MODEL", model_path)
    monkeypatch.setattr(search, "model", lambda: encode)
    with caplog.at_level(logging.INFO):
        await sign_in()
        response = await client.post("/tickets/TKT-101/analysis", headers=request_headers)
        assert response.status_code == 200
        outputs = response.json()
        assert outputs["generation_mode"] == "openai" and outputs["retrieval_mode"] == "hybrid"
        denied = await client.post("/chat", headers=request_headers, json={
            "ticket_id": "TKT-101", "question": "What is the rider's home address? " + private[0],
        })
        assert denied.status_code == 403
        await sign_in("ADM-01")
        audit = await client.get("/audit?ticket_id=TKT-101")
        assert audit.status_code == 200
        assert {"dispute_analysis", "model", "access_denied"} <= {row["event"] for row in audit.json()["items"]}
    collection = search.collection(tmp_path / "test.vectors")
    stored = collection.get(include=["documents", "metadatas"])
    # Fail if instrumentation missed a boundary. Count matches without echoing any values.
    assert model_requests and model_responses and embedding_inputs and stored["ids"]
    destinations = {
        "model_prompts_and_responses": "".join(model_requests + model_responses) + response.text,
        "embedding_inputs_and_vector_payloads": json.dumps(embedding_inputs + [stored]),
        "logs_traces_and_errors": caplog.text + audit.text + denied.text,
    }
    counts = {sink: sum(value in content for value in private) for sink, content in destinations.items()}
    for sink, count in counts.items():
        record_property(sink, count)
    assert not any(counts.values()), counts
