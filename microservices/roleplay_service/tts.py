"""The AI customer's voice for the live call, returned as a data URI like before.

The default engine is PiVo-1.4M, which runs locally on the CPU (pivo_voice.py). When PiVo cannot
speak a line, or ROLEPLAY_TTS_ENGINE=edge, edge-tts speaks it instead. The voice name is checked
and the text length capped (one customer line), which the monolith did not."""
import asyncio
import base64
import logging
import re
from typing import Optional

import edge_tts

from .pivo_voice import PiVoUnavailable, speak_wav, VOICE as PIVO

log = logging.getLogger(__name__)
VOICE = re.compile(r"^[a-z]{2}-[A-Z]{2}-[A-Za-z]+Neural$")
DEFAULT_VOICE = "en-IN-NeerjaNeural"


def voice_name(voice: Optional[str]) -> str:
    return voice if voice and VOICE.match(voice) else DEFAULT_VOICE


MALE_VOICES = ("Prabhat",)


def is_female(name: str) -> bool:
    return not any(m in name for m in MALE_VOICES)


def warm_up() -> None:
    """Download and load PiVo in the background so the first call does not wait for it."""
    import threading

    def load():
        try:
            with PIVO.lock:
                PIVO.load()
            log.info("PiVo voice ready")
        except PiVoUnavailable as exc:
            log.warning("PiVo unavailable, edge-tts will speak: %s", exc)
    threading.Thread(target=load, name="pivo-warm-up", daemon=True).start()


async def speak(text: str, voice: Optional[str], timeout: float, engine: str = "pivo") -> Optional[str]:
    """data URI (PiVo WAV or edge-tts MP3), or None so the browser falls back to its own voice."""
    name = voice_name(voice)
    if engine == "pivo":
        try:
            # PiVo takes about a second a line; a longer wait means it is still loading, so do not hold the call
            return await asyncio.wait_for(asyncio.to_thread(speak_wav, text, is_female(name)), min(timeout, 10.0))
        except (PiVoUnavailable, asyncio.TimeoutError) as exc:
            log.info("PiVo did not speak this line (%s); using edge-tts", exc or "timeout")
        except Exception as exc:  # never let the voice break the call
            log.warning("PiVo failed: %s; using edge-tts", exc)
    return await speak_edge(text, name, timeout)


async def speak_edge(text: str, name: str, timeout: float) -> Optional[str]:
    rate = "+15%" if "Prabhat" in name else "+5%"  # the male voice tends to drag
    chunks = []
    try:
        async def collect():
            async for chunk in edge_tts.Communicate(" ".join(text.split()), name, rate=rate).stream():
                if chunk["type"] == "audio":
                    chunks.append(chunk["data"])
        await asyncio.wait_for(collect(), timeout)
    except Exception as exc:  # network, throttling, timeout: the browser voice takes over
        log.warning("edge-tts failed: %s", exc)
        return None
    audio = b"".join(chunks)
    return f"data:audio/mp3;base64,{base64.b64encode(audio).decode()}" if audio else None
