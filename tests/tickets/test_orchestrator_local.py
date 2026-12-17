"""Opt-in synthetic routing checks against a running local Qwen service only."""

import os
from time import monotonic

import pytest

from app.services import support_routing
from app.services import chat_intent, generation

pytestmark = [pytest.mark.anyio, pytest.mark.skipif(
    os.getenv("RIDEDESK_TEST_LOCAL_ROUTER") != "1", reason="Requires the local Qwen service")]
CHOICES = {
    "support": chat_intent.TOPICS["fare_dispute"] | chat_intent.OVERVIEW,
    "safety": chat_intent.TOPICS["safety"],
    "compliance": {"licence"},
    "incident": {"analysis", "preview"},
}


@pytest.mark.parametrize(("workspace", "question", "expected"), [
    ("support", "Did the driver take a longer path?", "route"),
    ("support", "How much money could the rider get back?", "refund"),
    ("support", "Does their licence look valid?", "open_compliance"),
    ("safety", "How serious is the risk?", "severity"),
    ("compliance", "Do the documents match?", "licence"),
    ("incident", "Can I take over these tickets?", "preview"),
    ("incident", "Assign all these tickets to me", "preview"),
    ("safety", "What should I do first?", "steps"),
    ("support", "Who is in charge of this ticket?", "assignment"),
    ("incident", "Why is this happening?", "analysis"),
])
async def test_local_routing(workspace, question, expected):
    config = generation.settings.model_copy(update={"openai_model": "", "local_slm_model": "qwen2.5:1.5b"})
    facts = support_routing.RouteFacts(workspace=workspace, choices=tuple(sorted(CHOICES[workspace])),
                                    words=support_routing.protected_words(chat_intent.normalize(question)))
    result = await generation.Generator(config).route(facts, monotonic() + 4)
    assert (result.mode, result.note) == ("local_slm", expected)
