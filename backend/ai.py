import json
from typing import Any
import httpx
from .config import get_settings


class AIService:
    def __init__(self) -> None:
        self.settings = get_settings()

    async def complete_json(self, system: str, prompt: str, fallback: dict[str, Any]) -> dict[str, Any]:
        text = await self.complete(system, f"{prompt}\n\nReturn valid JSON only.")
        parsed = _parse_json(text)
        return fallback if parsed is None else parsed

    async def try_complete(self, system: str, prompt: str) -> str | None:
        """Model output, or None when the model is unreachable or answers empty.

        Unlike complete(), this never substitutes canned text, so callers can
        apply a fallback that fits their own context."""
        try:
            if self.settings.ollama_mode == "cloud":
                text = await self._cloud_chat(system, prompt)
            else:
                text = await self._local_chat(system, prompt)
        except Exception:
            return None
        return text.strip() or None

    async def try_complete_json(self, system: str, prompt: str) -> Any | None:
        text = await self.try_complete(system, f"{prompt}\n\nReturn valid JSON only.")
        return _parse_json(text) if text else None

    async def complete(self, system: str, prompt: str) -> str:
        try:
            if self.settings.ollama_mode == "cloud":
                return await self._cloud_chat(system, prompt)
            return await self._local_chat(system, prompt)
        except Exception as exc:
            if self.settings.allow_ai_fallback:
                return self._fallback(system, prompt, str(exc))
            raise

    async def _cloud_chat(self, system: str, prompt: str) -> str:
        headers = {"Content-Type": "application/json"}
        if self.settings.ollama_api_key:
            headers["Authorization"] = f"Bearer {self.settings.ollama_api_key}"
        async with httpx.AsyncClient(timeout=90) as client:
            response = await client.post(
                self.settings.ollama_endpoint,
                headers=headers,
                json={
                    "model": self.settings.ollama_model,
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": prompt},
                    ],
                    "temperature": 0.35,
                },
            )
            response.raise_for_status()
            payload = response.json()
            return payload.get("choices", [{}])[0].get("message", {}).get("content", "")

    async def _local_chat(self, system: str, prompt: str) -> str:
        from .llm_provider import get_llm_provider
        provider = get_llm_provider()
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        return await provider.generate_chat(messages, max_tokens=512, temperature=0.35)

    async def status(self) -> dict[str, Any]:
        from .llm_provider import get_llm_provider
        provider = get_llm_provider()
        check = await provider.health_check()
        return {
            "provider": f"Ollama ({self.settings.ollama_mode})",
            "mode": self.settings.ollama_mode,
            "model": self.settings.ollama_model,
            "configured": True,
            "live": check.get("ok", False),
            "message": "Ollama is connected." if check.get("ok") else check.get("error", "Ollama unreachable"),
        }

    def _fallback(self, _system: str, prompt: str, reason: str) -> str:
        lower = prompt.lower()
        prefix = f"[Ollama fallback: {reason}] "
        if "what is insurance" in lower or "what is a policy" in lower:
            return (
                prefix
                + "Insurance is a risk-transfer arrangement: a customer pays a premium so the insurer provides financial protection when a covered event happens. "
                "A policy is the legal contract that records the plan benefits, premium, policy term, exclusions, conditions, nominee details, and claim rules. "
                "For sales training, always explain the policy in customer language and confirm suitability before recommendation."
            )
        if "weak" in lower or "feedback" in lower:
            return (
                prefix
                + "Focus on suitability-first selling: quantify family dependency, match product to risk appetite, "
                "explain charges/exclusions, and confirm customer understanding before closing."
            )
        return (
            prefix
            + "Use a compliant needs-analysis flow: understand life stage, income, dependents, goals, affordability, "
            "risk appetite, and only then recommend term, savings, or ULIP based on suitability."
        )


def _parse_json(text: str) -> Any | None:
    import re
    match = re.search(r"(\{.*\}|\[.*\])", text or "", re.DOTALL)
    if not match:
        return None
    try:
        json_str = re.sub(r',\s*([\]}])', r'\1', match.group(1))  # tolerate trailing commas
        return json.loads(json_str, strict=False)
    except Exception:
        return None


ai_service = AIService()
