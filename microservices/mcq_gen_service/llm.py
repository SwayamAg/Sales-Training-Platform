"""This service's LLM calls, configured from settings (see microservices/grounding/llm.py)."""
from typing import Any, Optional

from ..grounding import llm as grounding_llm
from ..grounding.llm import LLMUnavailable, parse_json  # noqa: F401  (re-exported)
from .config import settings


async def complete(system: str, prompt: str) -> str:
    """Model output text; raises LLMUnavailable when the model is off, unreachable or silent."""
    return await grounding_llm.complete(settings, system, prompt, num_ctx=settings.llm_num_ctx)


async def complete_json(system: str, prompt: str) -> Optional[Any]:
    """Parsed JSON from the model, or None when it answered with something unparseable."""
    return parse_json(await complete(system, f"{prompt}\n\nReturn valid JSON only."))
