"""LLM Provider abstraction layer.

Separates application and roleplay logic from underlying LLM backends.
Enforces strict sequential inference, bounded timeouts, local-only Ollama execution
for 8GB Mac constraints, and structured JSON parsing with repair fallbacks.
"""
import abc
import asyncio
import json
import logging
import re
from typing import Any, Optional
import httpx

from .config import get_settings

logger = logging.getLogger("llm_provider")


class LLMError(Exception):
    """Base exception for LLM provider errors."""
    pass


class LLMConnectionError(LLMError):
    """Raised when the LLM provider service cannot be reached."""
    pass


class LLMResponseError(LLMError):
    """Raised when the LLM generates an invalid or unparseable response."""
    pass


class BaseLLMProvider(abc.ABC):
    """Abstract interface for LLM providers."""

    @property
    @abc.abstractmethod
    def provider_name(self) -> str:
        """Name of the provider (e.g. 'ollama', 'cloud')."""
        pass

    @property
    @abc.abstractmethod
    def active_model(self) -> str:
        """Model identifier currently in use."""
        pass

    @abc.abstractmethod
    async def generate_chat(
        self,
        messages: list[dict[str, str]],
        max_tokens: int = 384,
        temperature: float = 0.35,
        stop: Optional[list[str]] = None,
    ) -> str:
        """Generate conversational text response from a list of role/content message dicts."""
        pass

    @abc.abstractmethod
    async def generate_json(
        self,
        messages: list[dict[str, str]],
        max_tokens: int = 768,
        temperature: float = 0.1,
        schema_hint: Optional[str] = None,
    ) -> dict[str, Any]:
        """Generate structured JSON response, validated and parsed."""
        pass

    @abc.abstractmethod
    async def health_check(self) -> dict[str, Any]:
        """Check provider reachability and loaded model health."""
        pass


class OllamaProvider(BaseLLMProvider):
    """Local-first Ollama provider.
    
    Optimized for Apple Silicon with unified memory:
    - Enforces a sequential asyncio.Lock so customer chat and evaluation never run concurrently.
    - Sets conservative context lengths (num_ctx: 4096).
    - Uses native format: 'json' with JSON extraction/repair fallbacks.
    - Never falls back to cloud providers.
    """

    def __init__(self, base_url: Optional[str] = None, model: Optional[str] = None) -> None:
        """Set the Ollama server and model; calls run one at a time to protect memory."""
        settings = get_settings()
        self._base_url = (base_url or settings.ollama_base_url).rstrip("/")
        self._model = model or settings.ollama_model
        # Global sequential execution lock to protect 8GB unified memory
        self._execution_lock = asyncio.Lock()
        self._timeout = httpx.Timeout(90.0, connect=10.0)

    @property
    def provider_name(self) -> str:
        """The provider's name, 'ollama'."""
        return "ollama"

    @property
    def active_model(self) -> str:
        """The Ollama model in use."""
        return self._model

    async def _send_chat_request(self, payload: dict[str, Any], retries: int = 2) -> dict[str, Any]:
        #SAM
        """Send chat request under the sequential execution lock with bounded retries."""
        async with self._execution_lock:
            endpoint = f"{self._base_url}/api/chat" #SAM
            last_err = None
            for attempt in range(retries + 1):
                try:
                    async with httpx.AsyncClient(timeout=self._timeout) as client:
                        response = await client.post(endpoint, json=payload)
                        if response.status_code == 404:
                            raise LLMConnectionError(
                                f"Ollama model '{self._model}' not found on server {self._base_url}. "
                                f"Please verify with 'ollama ls'."
                            )
                        response.raise_for_status()
                        return response.json()
                except httpx.ConnectError as exc:
                    last_err = LLMConnectionError(
                        f"Cannot connect to Ollama at {self._base_url}. "
                        f"Ensure Ollama is running ('ollama serve'). Error: {exc}"
                    )
                except httpx.TimeoutException as exc:
                    last_err = LLMConnectionError(
                        f"Ollama request timed out after {self._timeout.read}s. Model may be overloaded. Error: {exc}"
                    )
                except httpx.HTTPStatusError as exc:
                    last_err = LLMResponseError(f"Ollama HTTP error {exc.response.status_code}: {exc.response.text}")
                except LLMError:
                    raise
                except Exception as exc:
                    last_err = LLMError(f"Unexpected error communicating with Ollama: {exc}")

                if attempt < retries:
                    await asyncio.sleep(1.0 * (attempt + 1))

            if last_err:
                raise last_err
            raise LLMError("Failed to obtain response from Ollama")

    async def generate_chat(
        self,
        messages: list[dict[str, str]],
        max_tokens: int = 500,
        temperature: float = 0.4,
        stop: Optional[list[str]] = None,
    ) -> str:
        #SAM
        """Send a chat to Ollama and return the reply text."""
        payload: dict[str, Any] = {
            "model": self._model,
            "stream": False,
            "think": False,  # thinking models (gemma4, qwen3) otherwise spend most of the budget on hidden reasoning
            "messages": messages,
            "options": {
                "temperature": temperature,
                "num_predict": max_tokens,
                "num_ctx": 4096,
            },
        }
        if stop:
            payload["options"]["stop"] = stop

        data = await self._send_chat_request(payload)
        message = data.get("message", {})
        content = message.get("content", "").strip()

        # If content is empty but thinking was returned, check if thinking has content
        if not content and message.get("thinking"):
            thinking_text = message.get("thinking", "").strip()
            # If thinking contains a direct answer without chain of thought prefix
            cleaned_think = re.sub(r"^Thinking Process:.*?(?=\n\n|\Z)", "", thinking_text, flags=re.DOTALL).strip()
            if cleaned_think and len(cleaned_think) > 5:
                content = cleaned_think

        # If model prefix like 'Customer:' leaked into content, clean it
        content = re.sub(r"^(Customer|Persona|Agent):\s*", "", content, flags=re.IGNORECASE).strip()
        return content

    async def generate_json(
        self,
        messages: list[dict[str, str]],
        max_tokens: int = 1500,
        temperature: float = 0.1,
        schema_hint: Optional[str] = None,
    ) -> dict[str, Any]:
        """Structured JSON generation with retry and robust extraction."""
        payload: dict[str, Any] = {
            "model": self._model,
            "stream": False,
            "think": False,
            "format": "json",
            "messages": messages,
            "options": {
                "temperature": temperature,
                "num_predict": max_tokens,
                "num_ctx": 4096,
            },
        }
        #SAM
        # Try up to 2 attempts if JSON parsing fails
        for attempt in range(2):
            data = await self._send_chat_request(payload)
            message = data.get("message", {})
            content = message.get("content", "").strip()

            parsed = parse_and_repair_json(content)
            if isinstance(parsed, dict) and parsed:
                return parsed

            # If content was empty or unparseable, check thinking text
            thinking = message.get("thinking", "")
            if thinking:
                parsed_thinking = parse_and_repair_json(thinking)
                if isinstance(parsed_thinking, dict) and parsed_thinking:
                    return parsed_thinking

            # If failed on first attempt, retry with a direct schema prompt
            if attempt == 0:
                payload["messages"] = list(messages) + [
                    {"role": "user", "content": "Your previous response was missing or invalid JSON. Output ONLY a raw valid JSON object starting with { and ending with }."}
                ]

        raise LLMResponseError(f"Model failed to produce valid JSON. Raw content: {content[:200]}")

    async def health_check(self) -> dict[str, Any]:
        """Check that Ollama answers and has the configured model installed."""
        endpoint = f"{self._base_url}/api/tags"
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(5.0)) as client:
                res = await client.get(endpoint)
                if res.status_code == 200:
                    models = [m.get("name") for m in res.json().get("models", [])]
                    model_available = any(self._model in m or m in self._model for m in models)
                    return {
                        "ok": True,
                        "provider": "ollama",
                        "base_url": self._base_url,
                        "model": self._model,
                        "model_loaded": model_available,
                        "available_models": models,
                    }
                return {"ok": False, "provider": "ollama", "error": f"HTTP {res.status_code}"}
        except Exception as exc:
            return {"ok": False, "provider": "ollama", "error": str(exc)}


class CloudLLMProvider(BaseLLMProvider):
    """Extension point for future cloud providers (Gemini, Groq).
    
    Explicitly disabled in MVP to maintain strictly local-first guarantees.
    """

    def __init__(self, cloud_name: str = "cloud") -> None:
        """Remember the provider's name."""
        self._name = cloud_name

    @property
    def provider_name(self) -> str:
        """The provider's name."""
        return self._name

    @property
    def active_model(self) -> str:
        """Always 'none': cloud models are switched off."""
        return "none"

    async def generate_chat(
        self,
        messages: list[dict[str, str]],
        max_tokens: int = 384,
        temperature: float = 0.35,
        stop: Optional[list[str]] = None,
    ) -> str:
        """Always fails: cloud inference is switched off in this local-first build."""
        raise LLMError(
            f"Cloud provider '{self._name}' is disabled in local-first mode. "
            "MVP runs strictly on local Ollama."
        )

    async def generate_json(
        self,
        messages: list[dict[str, str]],
        max_tokens: int = 768,
        temperature: float = 0.1,
        schema_hint: Optional[str] = None,
    ) -> dict[str, Any]:
        """Always fails: cloud inference is switched off in this local-first build."""
        raise LLMError(
            f"Cloud provider '{self._name}' is disabled in local-first mode. "
            "MVP runs strictly on local Ollama."
        )

    async def health_check(self) -> dict[str, Any]:
        """Report that cloud inference is switched off."""
        return {
            "ok": False,
            "provider": self._name,
            "error": "Cloud inference is disabled in this local-first build.",
        }


def parse_and_repair_json(text: str) -> Optional[dict[str, Any]]:
    """Robustly parse JSON, stripping markdown code fences and repairing minor or truncated syntax."""
    if not text:
        return None
    # Strip markdown code blocks
    cleaned = re.sub(r"^```(?:json)?\s*", "", text.strip(), flags=re.MULTILINE)
    cleaned = re.sub(r"\s*```$", "", cleaned.strip(), flags=re.MULTILINE).strip()

    # Direct parse
    try:
        data = json.loads(cleaned)
        if isinstance(data, dict):
            return data
    except Exception:
        pass

    # Find outermost curly braces or beginning of JSON
    match = re.search(r"(\{.*)", cleaned, re.DOTALL)
    if not match:
        return None

    raw_json = match.group(1).strip()

    # Try standard cleanup first
    for cand in [raw_json, re.sub(r",\s*([\]}])", r"\1", raw_json)]:
        try:
            d = json.loads(cand, strict=False)
            if isinstance(d, dict):
                return d
        except Exception:
            pass

    # Repair truncated JSON: trim dangling keys/commas and close unclosed quotes/brackets/braces
    try:
        s_trimmed = re.sub(r",\s*\"?[^\"{}:,]*\"?\s*:\s*\"?[^\"{}:,]*$", "", raw_json)
        s_trimmed = re.sub(r",\s*$", "", s_trimmed)
        quotes = s_trimmed.count("\"") - s_trimmed.count("\\\"")
        if quotes % 2 != 0:
            s_trimmed += "\""
        s_trimmed = re.sub(r",\s*$", "", s_trimmed)

        open_curly = s_trimmed.count("{") - s_trimmed.count("}")
        open_square = s_trimmed.count("[") - s_trimmed.count("]")
        cand = s_trimmed + ("]" * max(0, open_square)) + ("}" * max(0, open_curly))
        cand = re.sub(r",\s*([\]}])", r"\1", cand)

        d = json.loads(cand, strict=False)
        if isinstance(d, dict):
            return d
    except Exception:
        pass

    return None


_active_provider: Optional[BaseLLMProvider] = None


def get_llm_provider() -> BaseLLMProvider:
    """Singleton factory for active LLM provider."""
    global _active_provider
    if _active_provider is None:
        settings = get_settings()
        provider_type = (settings.llm_provider or "ollama").lower()
        if provider_type == "ollama":
            _active_provider = OllamaProvider(
                base_url=settings.ollama_base_url,
                model=settings.ollama_model,
            )
        else:
            _active_provider = CloudLLMProvider(cloud_name=provider_type)
    return _active_provider
