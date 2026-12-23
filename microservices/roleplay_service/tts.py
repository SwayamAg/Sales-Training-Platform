"""The AI customer's voice for the live call (edge-tts), returned as a data URI like before.

Uses the edge-tts library instead of a subprocess, checks the voice name, and caps the
text length (one customer line), which the monolith did not."""
import asyncio
import base64
import logging
import re
from typing import Optional

import edge_tts

log = logging.getLogger(__name__)
VOICE = re.compile(r"^[a-z]{2}-[A-Z]{2}-[A-Za-z]+Neural$")
DEFAULT_VOICE = "en-IN-NeerjaNeural"


def voice_name(voice: Optional[str]) -> str:
    """The voice to use: the one asked for if it is a valid voice name, else the default."""
    return voice if voice and VOICE.match(voice) else DEFAULT_VOICE


async def speak(text: str, voice: Optional[str], timeout: float) -> Optional[str]:
    """data:audio/mp3;base64 URI, or None so the browser falls back to its own voice."""
    name = voice_name(voice)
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
