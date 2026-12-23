"""One LLM per agent role (planner, script, reviewer), each behind the same small interface.

Providers:
  ollama     - the shared local/cloud Ollama settings (grounding.llm), the default
  openai     - any OpenAI-compatible /chat/completions endpoint (OpenAI, Gemini's compatible endpoint, ...)
  anthropic  - the official Anthropic SDK (Claude); the model defaults to claude-opus-5-5

Tests install fakes with `use_fake(role, fn)`; nothing here is called on import."""
from types import SimpleNamespace
from typing import Any, Awaitable, Callable, Dict, Optional

import httpx

from ..grounding import llm as ollama
from ..grounding.llm import LLMUnavailable, parse_json
from .config import settings

ROLES = ("planner", "script", "reviewer")
ANTHROPIC_DEFAULT_MODEL = "claude-opus-5-5"
OPENAI_DEFAULT_ENDPOINT = "https://api.openai.com/v1/chat/completions"

Fake = Callable[[str, str], Awaitable[str]]
_fakes: Dict[str, Fake] = {}


def use_fake(role: str, fn: Optional[Fake]) -> None:
    """Tests: answer `role`'s prompts with fn(system, prompt) instead of a real model (None removes it)."""
    if fn is None:
        _fakes.pop(role, None)
    else:
        _fakes[role] = fn


def _cfg(role: str) -> SimpleNamespace:
    """The provider, model, endpoint and key configured for an agent role (planner, writer, reviewer, ...)."""
    return SimpleNamespace(provider=getattr(settings, f"{role}_provider") or "ollama",
                           model=getattr(settings, f"{role}_model"),
                           endpoint=getattr(settings, f"{role}_endpoint"),
                           api_key=getattr(settings, f"{role}_api_key"))


def describe(role: str) -> str:
    """A short 'provider:model' label for a role, for logs and course records."""
    if role in _fakes:
        return "fake"
    c = _cfg(role)
    model = c.model or (settings.ollama_model if c.provider == "ollama" else ANTHROPIC_DEFAULT_MODEL if c.provider == "anthropic" else "")
    return f"{c.provider}:{model}"


def available(role: str) -> bool:
    """Whether the role can call a model at all (it may still fail at run time)."""
    if role in _fakes:
        return True
    return settings.llm_enabled


def context_for(role: str, system: str, prompt: str) -> int:
    """The Ollama context window for one call: the prompt (about 3 characters a token for this mix of
    English, figures and JSON) plus room for the role's answer, rounded up to 2k, between the configured
    floor (ollama_num_ctx; planner_num_ctx for the planner) and ollama_max_ctx."""
    floor = settings.planner_num_ctx if role == "planner" else settings.ollama_num_ctx
    needed = (len(system) + len(prompt)) // 3 + getattr(settings, f"{role}_answer_tokens", 4000)
    needed = -(-needed // 2048) * 2048
    return max(floor, min(settings.ollama_max_ctx, needed))


async def complete(role: str, system: str, prompt: str, json_mode: bool = False,
                   json_schema: Optional[Dict[str, Any]] = None) -> str:
    """Ask the model configured for a role and return its answer.

    Tests can install a fake per role. Raises LLMUnavailable when the model is off or fails.
    """
    if role in _fakes:
        return await _fakes[role](system, prompt)
    if not settings.llm_enabled:
        raise LLMUnavailable("LLM disabled by configuration")
    c = _cfg(role)
    if c.provider == "anthropic":
        return await _anthropic(c, system, prompt)
    if c.provider == "openai":
        return await _openai(c, system, prompt)
    if c.provider != "ollama":
        raise LLMUnavailable(f"Unknown LLM provider '{c.provider}' for the {role} agent")
    cfg = SimpleNamespace(llm_enabled=True, llm_timeout=settings.llm_timeout,
                          ollama_mode=settings.ollama_mode, ollama_model=c.model or settings.ollama_model,
                          local_ollama_endpoint=c.endpoint or settings.local_ollama_endpoint,
                          ollama_endpoint=c.endpoint or settings.ollama_endpoint,
                          ollama_api_key=c.api_key or settings.ollama_api_key)
    return await ollama.complete(cfg, system, prompt, temperature=0.3, json_mode=json_mode,
                                 num_ctx=context_for(role, system, prompt), json_schema=json_schema)

#SAM
async def complete_json(role: str, system: str, prompt: str, schema: Optional[Dict[str, Any]] = None) -> Any:
    """The model's answer parsed as JSON; LLMUnavailable if it isn't JSON. With a local Ollama model,
    `schema` constrains the answer to that JSON schema; other providers get it only through the prompt."""
    text = await complete(role, system, prompt + "\n\nReturn valid JSON only, with no text before or after it.",
                          json_mode=True, json_schema=schema)
    data = parse_json(text)
    if data is None:
        raise LLMUnavailable(f"The {role} model did not return JSON")
    return data


async def _openai(c: SimpleNamespace, system: str, prompt: str) -> str:
    """Call an OpenAI-compatible chat endpoint and return the reply."""
    if not c.model:
        raise LLMUnavailable("Set a model for the OpenAI-compatible provider")
    headers = {"Authorization": f"Bearer {c.api_key}"} if c.api_key else {}
    try:
        async with httpx.AsyncClient(timeout=settings.llm_timeout) as client:
            response = await client.post(c.endpoint or OPENAI_DEFAULT_ENDPOINT, headers=headers, json={
                "model": c.model, "temperature": 0.3, "response_format": {"type": "json_object"},
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]})
            response.raise_for_status()
            text = response.json()["choices"][0]["message"]["content"] or ""
    except (httpx.HTTPError, KeyError, IndexError, ValueError) as exc:
        raise LLMUnavailable(str(exc) or exc.__class__.__name__) from exc
    if not text.strip():
        raise LLMUnavailable("The model returned an empty response")
    return text


async def _anthropic(c: SimpleNamespace, system: str, prompt: str) -> str:
    """Call the Anthropic API with the official SDK and return the reply."""
    try:
        import anthropic
    except ImportError as exc:
        raise LLMUnavailable("The 'anthropic' package is not installed") from exc
    # No key configured: the SDK resolves ANTHROPIC_API_KEY / an `ant auth login` profile itself
    client = anthropic.AsyncAnthropic(api_key=c.api_key or None, timeout=settings.llm_timeout)
    try:
        # Streaming, because course plans and scripts are long outputs. On a safety decline the
        # server re-runs the request on Anthropic's recommended fallback model ("default").
        async with client.beta.messages.stream(
                model=c.model or ANTHROPIC_DEFAULT_MODEL, max_tokens=settings.llm_max_tokens, system=system,
                messages=[{"role": "user", "content": prompt}], output_config={"effort": settings.llm_effort},
                betas=["server-side-fallback-2026-07-01"], fallbacks="default") as stream:
            message = await stream.get_final_message()
    except anthropic.APIStatusError as exc:
        raise LLMUnavailable(f"Anthropic API error {exc.status_code}: {exc.message}") from exc
    except anthropic.APIConnectionError as exc:
        raise LLMUnavailable(f"Anthropic API unreachable: {exc}") from exc
    except (anthropic.AnthropicError, TypeError) as exc:  # e.g. no API key or login profile configured
        raise LLMUnavailable(f"Anthropic client error: {str(exc)[:300]}") from exc
    finally:
        await client.close()
    if message.stop_reason == "refusal":
        raise LLMUnavailable("The model declined the request")
    if message.stop_reason == "max_tokens":
        raise LLMUnavailable("The model's answer was cut off (raise VIDEO_LLM_MAX_TOKENS)")
    text = "".join(block.text for block in message.content if block.type == "text")
    if not text.strip():
        raise LLMUnavailable("The model returned no text")
    return text
