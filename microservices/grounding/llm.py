"""Minimal Ollama client (local or cloud), same contract as backend/ai.py.

`cfg` is any settings object with llm_enabled, llm_timeout, ollama_mode, ollama_model,
local_ollama_endpoint, ollama_endpoint and ollama_api_key."""
import json
import re
from typing import Any, Optional

import httpx


class LLMUnavailable(Exception):
    """Raised when the AI model is switched off or cannot be reached."""
    pass


async def complete(cfg: Any, system: str, prompt: str, temperature: float = 0.3, json_mode: bool = False,
                   num_ctx: int = 0, json_schema: Optional[dict] = None) -> str:
    """Model output text; raises LLMUnavailable when the model is off, unreachable or silent.

    Local Ollama only: json_mode asks for a JSON answer (Ollama's format=json), and num_ctx sets the
    context window. Ollama's default is only a few thousand tokens and it silently drops the start of
    a longer prompt, so callers that send whole documents must raise it. json_schema (local only)
    constrains the answer to that JSON schema (Ollama structured outputs), so a small model cannot
    leave out a required field. An answer cut off at the context limit raises LLMUnavailable."""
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
                if json_schema:
                    body["format"] = json_schema
                elif json_mode:
                    body["format"] = "json"
                response = await client.post(cfg.local_ollama_endpoint, json=body) #SAM
                response.raise_for_status()
                data = response.json()
                text = data.get("message", {}).get("content", "")
                if data.get("done_reason") == "length":
                    # The prompt and answer filled the context window: the answer stops mid-way (invalid JSON)
                    raise LLMUnavailable(f"The answer was cut off at the {num_ctx or 'default'}-token context limit "
                                         f"(prompt {data.get('prompt_eval_count')} + answer {data.get('eval_count')} tokens)")
    except httpx.ReadTimeout as exc:
        raise LLMUnavailable(f"Local Ollama timed out after {cfg.llm_timeout:g}s") from exc
    except (httpx.HTTPError, ValueError) as exc:
        err_msg = str(exc).strip() or exc.__class__.__name__
        raise LLMUnavailable(err_msg) from exc
    if not text.strip():
        raise LLMUnavailable("The model returned an empty response")
    return text


def parse_json(text: str) -> Optional[Any]:
    """Find and parse the first JSON object or array in text (trailing commas allowed). None if there is none."""
    match = re.search(r"(\{.*\}|\[.*\])", text or "", re.DOTALL)
    if not match:
        return None
    try:
        return json.loads(re.sub(r",\s*([\]}])", r"\1", match.group(1)), strict=False)  # tolerate trailing commas
    except ValueError:
        return None
