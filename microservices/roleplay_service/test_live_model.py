"""Live check of the practice-call customer against the real model (BUG-16).

The old backend/tests/test_roleplay.py passed with the model off, because the monolith's
ai_service quietly substitutes canned text. This drives roleplay-service's own reply path
(what calls use today) and fails if the reply is the offline fallback, so it can only pass
on real model output. It calls the configured model, so it runs only when asked:

    set RUN_LIVE_LLM_TESTS=1 && python -m pytest microservices/roleplay_service/test_live_model.py

Without that, or when the model is unreachable, it is reported as skipped, never as passed.
"""
import asyncio
import os
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from microservices.grounding import llm  # noqa: E402
from microservices.roleplay_service.calls import customer_reply  # noqa: E402
from microservices.roleplay_service.config import settings  # noqa: E402
from microservices.roleplay_service.models import Lead  # noqa: E402

pytestmark = pytest.mark.skipif(os.environ.get("RUN_LIVE_LLM_TESTS") != "1",
                                reason="calls the configured model; set RUN_LIVE_LLM_TESTS=1 to run")

LEAD = Lead(id=1, name="Rajesh", age=45, annual_income=2500000, cibil_score=780, location="Mumbai",
            occupation="Married, two kids (10 and 14)", vehicle_profile="Honda City", profile_tag="Business",
            intent="Child education")
CALL = [
    "Hello Mr. Rajesh, I am calling from Canara HSBC Life Insurance. Am I speaking to the right person?",
    "I am calling about planning for your children's future. Who depends on your income today?",
    "Since your income is around 25 lakhs, a term plan of 2 crores would cost about 15,000 rupees a year. Does that sound reasonable?",
]


def _model_reachable() -> bool:
    """True when the configured AI model answers."""
    try:
        asyncio.run(llm.complete(settings, "Reply with exactly OK.", "Health check"))
        return True
    except llm.LLMUnavailable:
        return False


def test_customer_replies_come_from_the_model_and_follow_the_persona_rules():
    """With a real model, the customer replies come from it and stay in character."""
    if not _model_reachable():
        pytest.skip(f"model {settings.ollama_model} ({settings.ollama_mode}) is unreachable")
    history = []
    for line in CALL:
        history.append({"role": "agent", "content": line})
        reply, source = asyncio.run(customer_reply(LEAD, history))
        assert source == "ai", "the offline fallback answered, not the model"
        assert reply and not reply.lower().startswith("rajesh:")
        assert not re.match(r"\s*(agent|sales ?agent|advisor)\s*:", reply, re.I), f"spoke as the agent: {reply!r}"
        assert not re.search(r"[ऀ-ॿ]", reply), "Devanagari breaks text-to-speech (rule 8)"
        assert len(reply.split()) <= 80, f"a monologue, not a phone reply: {reply!r}"
        history.append({"role": "customer", "content": reply})
