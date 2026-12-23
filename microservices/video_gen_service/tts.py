"""Narration for one scene, trying engines in order: edge -> sapi -> silent.

Unlike backend/video.py, the Windows speech fallback never splices the narration into
the PowerShell command line (where "$(...)" in the text would run as code): the text
is written to a file and the script reads it through environment variables."""
import asyncio
import os
import re
import subprocess
import tempfile
from pathlib import Path
from typing import List, Optional, Tuple

from .media import silent_audio

EDGE_VOICES = {
    "indian": "en-IN-NeerjaNeural",
    "indian_male": "en-IN-PrakashNeural",
    "default": "en-US-AriaNeural",
}
# Voice keys the monolith stores in packages
ALIASES = {"local_indian": "indian", "elevenlabs_indian": "indian", "elevenlabs-indian": "indian",
           "local_default": "default", "elevenlabs-default": "default", "bella": "default", "adam": "default"}
SAPI_HINTS = {"indian": "India|Heera|Ravi|Priya|Kalpana", "indian_male": "India|Ravi|Hemant"}
RAW_EDGE_VOICE = re.compile(r"^[a-z]{2}-[A-Z]{2}-[A-Za-z]+Neural$")

SAPI_SCRIPT = (
    "Add-Type -AssemblyName System.Speech; "
    "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; $s.Rate = -1; $s.Volume = 95; "
    "if ($env:TTS_VOICE_HINT) { "
    "$v = $s.GetInstalledVoices() | Where-Object { $_.VoiceInfo.Name -match $env:TTS_VOICE_HINT } | Select-Object -First 1; "
    "if ($v) { $s.SelectVoice($v.VoiceInfo.Name) } }; "
    "$s.SetOutputToWaveFile($env:TTS_OUT); "
    "$s.Speak([IO.File]::ReadAllText($env:TTS_TEXT, [Text.Encoding]::UTF8)); $s.Dispose()"
)


def voice_key(voice: str) -> str:
    """The voice name to use, mapping friendly names like 'indian' to real voices."""
    voice = (voice or "default").strip()
    return ALIASES.get(voice, voice)


def _edge(text: str, voice: str, out: Path, timeout: float) -> Optional[Path]:
    # FUTURE: edge-tts uses Microsoft Edge's free read-aloud service, which has no SLA and can change or
    # rate-limit without notice. For production use a paid API: Azure AI Speech (same voices, official),
    # or ElevenLabs, which elevenlabs.py already supports.
    """Speak text with Microsoft Edge's online voices. None on failure."""
    import edge_tts

    key = voice_key(voice)
    name = key if RAW_EDGE_VOICE.match(key) else EDGE_VOICES.get(key, EDGE_VOICES["default"])

    # A selector loop: on Windows the default proactor loop prints "Event loop is closed"
    # tracebacks when edge-tts connections are garbage-collected after the loop ends.
    loop = asyncio.SelectorEventLoop()
    try:
        loop.run_until_complete(asyncio.wait_for(edge_tts.Communicate(text, name).save(str(out)), timeout))
    finally:
        loop.close()
    return out if out.exists() and out.stat().st_size > 1000 else None


def _sapi(text: str, voice: str, out: Path, timeout: float) -> Optional[Path]:
    """Speak text with a Windows built-in voice. None on failure or on other systems."""
    if os.name != "nt":
        return None
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as handle:
        handle.write(text)
        text_file = handle.name
    try:
        env = {**os.environ, "TTS_TEXT": text_file, "TTS_OUT": str(out),
               "TTS_VOICE_HINT": SAPI_HINTS.get(voice_key(voice), "")}
        subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", SAPI_SCRIPT],
                       env=env, capture_output=True, timeout=timeout, check=False)
    finally:
        os.unlink(text_file)
    return out if out.exists() and out.stat().st_size > 1000 else None


def reading_seconds(text: str) -> float:
    """How long a narrator would take: about 2.5 words a second, never under 3 s."""
    return max(3.0, len(text.split()) / 2.5)


def synthesize(text: str, out_base: Path, voice: str, engines: List[str], timeout: float) -> Tuple[Path, str, List[str]]:
    """Return (audio file, engine that produced it, errors from engines that failed)."""
    text = re.sub(r"\s+", " ", text or "").strip()[:2500]
    errors: List[str] = []
    for engine in engines:
        try:
            if engine == "edge" and text:
                path = _edge(text, voice, out_base.with_suffix(".edge.mp3"), timeout)
            elif engine == "sapi" and text:
                path = _sapi(text, voice, out_base.with_suffix(".sapi.wav"), timeout)
            elif engine == "silent":
                return silent_audio(out_base.with_suffix(".silent.m4a"), reading_seconds(text)), "silent", errors
            else:
                continue
        except Exception as exc:  # any engine failure just moves on to the next engine
            errors.append(f"{engine}: {str(exc)[:200] or exc.__class__.__name__}")
            continue
        if path:
            return path, engine, errors
        errors.append(f"{engine}: produced no audio")
    # 'silent' was not in the configured list: still never fail the render over narration
    return silent_audio(out_base.with_suffix(".silent.m4a"), reading_seconds(text)), "silent", errors
