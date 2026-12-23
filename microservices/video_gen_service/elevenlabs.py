"""ElevenLabs text-to-speech (https://elevenlabs.io/docs/api-reference/text-to-speech/convert-with-timestamps).

The key is read fresh for every render job (environment first, then the repo's .env), so adding or
rotating it needs no restart. It is sent only in the xi-api-key header and never logged."""
import base64
import json
import os
import time
from pathlib import Path
from typing import Any, Dict, Optional

import httpx

API = "https://api.elevenlabs.io/v1" #SAM
KEY_NAMES = ("VIDEO_ELEVENLABS_API_KEY", "TRAINING_ELEVENLABS_API_KEY")
RETRY_STATUSES = {429, 500, 502, 503, 504}


class ElevenLabsError(Exception):
    """Raised when ElevenLabs refuses or fails a request."""
    pass


def current_key(env_file: Path) -> str:
    """The ElevenLabs API key from the environment or the .env file, read fresh each time ('' if none)."""
    for name in KEY_NAMES:
        if os.environ.get(name, "").strip():
            return os.environ[name].strip()
    if env_file.is_file():
        from dotenv import dotenv_values

        values = dotenv_values(env_file)
        for name in KEY_NAMES:
            if (values.get(name) or "").strip():
                return values[name].strip()
    return ""


def _explain(response: httpx.Response) -> str:
    """A readable message from a failed ElevenLabs response."""
    try:
        detail = response.json().get("detail")
    except (ValueError, AttributeError):
        detail = None
    if isinstance(detail, dict):
        detail = detail.get("message") or detail.get("status")
    text = str(detail or response.text or "")[:300]
    if response.status_code == 401:
        return f"ElevenLabs rejected the API key or it lacks a permission ({text})"
    if response.status_code == 429:
        return f"ElevenLabs rate limit or quota reached ({text})"
    return f"ElevenLabs returned HTTP {response.status_code} ({text})"


def _request(method: str, url: str, key: str, timeout: float, attempts: int = 3, **kwargs) -> httpx.Response:
    """Send a request to ElevenLabs, retrying network errors and rate limits; raises ElevenLabsError on failure."""
    last = ""
    for attempt in range(attempts):
        try:
            response = httpx.request(method, url, headers={"xi-api-key": key}, timeout=timeout, **kwargs)
        except httpx.HTTPError as exc:
            last = f"ElevenLabs could not be reached: {exc.__class__.__name__}"
        else:
            if response.status_code < 400:
                return response
            last = _explain(response)
            if response.status_code not in RETRY_STATUSES:
                break
            retry_after = response.headers.get("retry-after", "")
            if retry_after.isdigit():
                time.sleep(min(30, int(retry_after)))
                continue
        if attempt < attempts - 1:
            time.sleep(2 ** attempt)
    raise ElevenLabsError(last)


def pick_voice(key: str, timeout: float = 20) -> Dict[str, str]:
    """A voice from the account when none is configured: a female Indian-accent voice if there is one,
    else any female voice, else the first. (The default presenter is a woman.)"""
    voices = _request("GET", f"{API}/voices", key, timeout).json().get("voices") or []
    if not voices:
        raise ElevenLabsError("The ElevenLabs account has no voices; set VIDEO_ELEVENLABS_VOICE_ID")

    def rank(v):
        """Sort key that puts premade female Indian-accent voices first."""
        labels = {k: str(val).lower() for k, val in (v.get("labels") or {}).items()}
        return (labels.get("gender") != "female", "indian" not in labels.get("accent", ""), v.get("category") != "premade")
    best = sorted(voices, key=rank)[0]
    return {"voice_id": best["voice_id"], "name": best.get("name", "")}


def synthesize(text: str, out_mp3: Path, key: str, voice_id: str, model_id: str,
               voice_settings: Optional[Dict[str, Any]] = None, timeout: float = 60) -> Dict[str, Any]:
    """Write the speech to `out_mp3`; return ElevenLabs' character alignment (start/end per character)."""
    body: Dict[str, Any] = {"text": text, "model_id": model_id}
    if voice_settings:
        body["voice_settings"] = voice_settings
    response = _request("POST", f"{API}/text-to-speech/{voice_id}/with-timestamps", key, timeout,
                        params={"output_format": "mp3_44100_128"}, json=body)
    data = response.json()
    audio = base64.b64decode(data.get("audio_base64") or "")
    if len(audio) < 1000:
        raise ElevenLabsError("ElevenLabs returned no audio")
    out_mp3.write_bytes(audio)
    alignment = data.get("alignment") or {}
    out_mp3.with_suffix(".alignment.json").write_text(json.dumps(alignment), encoding="utf-8")
    return alignment
