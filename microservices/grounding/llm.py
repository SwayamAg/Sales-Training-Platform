"""Minimal Ollama client (local or cloud), same contract as backend/ai.py.

`cfg` is any settings object with llm_enabled, llm_timeout, ollama_mode, ollama_model,
local_ollama_endpoint, ollama_endpoint and ollama_api_key."""
import json
import re
from typing import Any, Optional

import httpx


class LLMUnavailable(Exception):
    pass


async def complete(cfg: Any, system: str, prompt: str, temperature: float = 0.3) -> str:
    """Model output text; raises LLMUnavailable when the model is off, unreachable or silent."""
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
                response = await client.post(cfg.local_ollama_endpoint, json={
                    "model": cfg.ollama_model, "stream": False, "messages": messages,
                    "options": {"temperature": temperature}})
                response.raise_for_status()
                text = response.json().get("message", {}).get("content", "")
    except (httpx.HTTPError, ValueError) as exc:
        raise LLMUnavailable(str(exc) or exc.__class__.__name__) from exc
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
