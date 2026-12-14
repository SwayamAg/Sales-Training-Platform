"""Minimal Ollama client (local or cloud), same contract as backend/ai.py.

`cfg` is any settings object with llm_enabled, llm_timeout, ollama_mode, ollama_model,
local_ollama_endpoint, ollama_endpoint and ollama_api_key."""
import json
import re
from typing import Any, Optional

import httpx


class LLMUnavailable(Exception):
    pass


async def complete(cfg: Any, system: str, prompt: str, temperature: float = 0.3, json_mode: bool = False,
                   num_ctx: int = 0) -> str:
    """Model output text; raises LLMUnavailable when the model is off, unreachable or silent.

    Local Ollama only: json_mode asks for a JSON answer (Ollama's format=json), and num_ctx sets the
    context window. Ollama's default is only a few thousand tokens and it silently drops the start of
    a longer prompt, so callers that send whole documents must raise it."""
    if not cfg.llm_enabled:
        raise LLMUnavailable("LLM disabled by configuration")
    messages = [{"role": "system", "content": system}, {"role": "user", "content": prompt}]
    try:
        async with httpx.AsyncClient(timeout=cfg.llm_timeout) as client:
            if cfg.ollama_mode == "cloud":
                headers = {"Authorization": f"Bearer {cfg.ollama_api_key}"} if cfg.ollama_api_key else {}
                response = await client.post(cfg.ollama_endpoint, headers=headers, json={
                    "model": cfg.ollama_model, "messages": messages, "temperature": temperature})
                response.raise_for_status()
                text = response.json().get("choices", [{}])[0].get("message", {}).get("content", "")
            else:
                options = {"temperature": temperature, **({"num_ctx": num_ctx} if num_ctx else {})}
                body = {"model": cfg.ollama_model, "stream": False, "think": False, "messages": messages, "options": options}
                if json_mode:
                    # FUTURE: Ollama also accepts a JSON schema as "format" (structured outputs). Passing the
                    # pydantic schema (e.g. PlanVideo) would stop small models returning malformed plans,
                    # which the planner now has to drop one by one.
                    body["format"] = "json"
                response = await client.post(cfg.local_ollama_endpoint, json=body)
                response.raise_for_status()
                text = response.json().get("message", {}).get("content", "")
    except httpx.ReadTimeout as exc:
        raise LLMUnavailable(f"Local Ollama timed out after {cfg.llm_timeout:g}s") from exc
    except (httpx.HTTPError, ValueError) as exc:
        err_msg = str(exc).strip() or exc.__class__.__name__
        raise LLMUnavailable(err_msg) from exc
    if not text.strip():
        raise LLMUnavailable("The model returned an empty response")
    return text


def parse_json(text: str) -> Optional[Any]:
    match = re.search(r"(\{.*\}|\[.*\])", text or "", re.DOTALL)
    if not match:
        return None
    try:
        return json.loads(re.sub(r",\s*([\]}])", r"\1", match.group(1)), strict=False)  # tolerate trailing commas
    except ValueError:
        return None
