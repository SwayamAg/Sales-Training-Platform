"""The monolith's simple video renderer: draws one slide per scene with Pillow, narrates it
with TTS (edge, ElevenLabs or Windows voices) and joins the clips with moviepy.

The main video pipeline is video-gen-service; this one is kept for older assets.
"""
import json
import re
import subprocess
import textwrap
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from moviepy import AudioFileClip, ImageClip, concatenate_videoclips
import httpx
import asyncio
import logging
import time
from .config import get_settings

_ELEVENLABS_DISABLED = False

VOICE_ID_MAP = {
    "default": "21m00Tcm4TlvDq8ikWAM",   # Rachel — female, American, works on all plans
    "bella":   "OBniqvdbk1nBPJfwOJRw",   # Bella  — female, American
    "adam":    "pNInz6obpgDQGcFmaJgB",    # Adam   — male, American
    "indian":  "OBniqvdbk1nBPJfwOJRw",    # ElevenLabs Indian English alias fallback
    "elevenlabs-indian": "OBniqvdbk1nBPJfwOJRw",
    "elevenlabs-default": "21m00Tcm4TlvDq8ikWAM",
}

# Cache for voices fetched at runtime from your account
_fetched_voice_id: str | None = None

_WINDOWS_INDIAN_VOICE_HINTS = [
    "priya",
    "deepak",
    "ravi",
    "sapna",
    "aditi",
    "heera",
    "kalpana",
    "neural",
    "indian",
]


def _list_windows_voices() -> list[str]:
    """Return the names of the Windows speech voices installed on this machine."""
    command = (
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        "$s.GetInstalledVoices() | ForEach-Object { $_.VoiceInfo.Name }"
    )
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-Command", command],
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
        return [line.strip() for line in result.stdout.splitlines() if line.strip()]
    except Exception:
        return []


def _choose_windows_voice(preferred: str = "indian") -> str | None:
    """Pick an installed Windows voice, preferring an Indian English one when asked."""
    voices = _list_windows_voices()
    if not voices:
        return None
    normalized = [voice.lower() for voice in voices]
    if preferred == "indian":
        for hint in _WINDOWS_INDIAN_VOICE_HINTS:
            for voice, low in zip(voices, normalized):
                if hint in low:
                    return voice
    for voice, low in zip(voices, normalized):
        if preferred in low:
            return voice
    return voices[0]


def _resolve_voice_id(voice: str, api_key: str) -> str:
    """
    Return a voice ID that is guaranteed to exist on this account.
    1. If the requested voice key is in VOICE_ID_MAP, use it.
    2. Otherwise try to fetch the first available voice from the account via API.
    3. Fall back to Rachel (always exists on every ElevenLabs account).
    """
    global _fetched_voice_id

    # Known safe ID from the map
    if voice in VOICE_ID_MAP:
        return VOICE_ID_MAP[voice]

    # Treat the value as a raw voice ID if it looks like one (not a keyword)
    if len(voice) > 10 and " " not in voice:
        return voice

    # Try to auto-discover the first voice on the account (cached per process)
    if _fetched_voice_id:
        return _fetched_voice_id

    try:
        resp = httpx.get(
            "https://api.elevenlabs.io/v1/voices",
            headers={"xi-api-key": api_key},
            timeout=10,
        )
        resp.raise_for_status()
        voices = resp.json().get("voices", [])
        if voices:
            _fetched_voice_id = voices[0]["voice_id"]
            logging.getLogger(__name__).info(
                f"Auto-selected ElevenLabs voice: {voices[0]['name']} ({_fetched_voice_id})"
            )
            return _fetched_voice_id
    except Exception as e:
        logging.getLogger(__name__).warning(f"Could not fetch ElevenLabs voices: {e}")

    # Hard fallback — Rachel is the canonical default in ElevenLabs' own API docs
    return VOICE_ID_MAP["default"]


def build_video_package(policy_title: str, summary: str, target_customer: str, script: str, module: dict | None = None, voice: str = "default", channel: str = "HSBC") -> dict:
    """Build a video package (title, scenes with narration and palette) for a curriculum module."""
    module = module or {}
    module_title = module.get("title") or f"{policy_title} Overview"
    key_points = module.get("key_points") or []
    sales_talk = module.get("sales_talk") or "Explain the product only after need analysis, affordability check, and suitability confirmation."
    compliance = module.get("compliance") or "Avoid guarantees or promises beyond the brochure. Explain exclusions, conditions, and customer choice clearly."
    palette = module.get("palette") or {"bg": "#071a33", "accent": "#005ea8"}
    scenes = [
        {
            "title": "What this module covers",
            "visual": "Trainer introduces the module with a clean product-learning map.",
            "voiceover": f"In this lesson, we will learn {module_title} for {policy_title}. The goal is to help sales staff explain the policy accurately and sell only when suitable.",
        },
        {
            "title": "Policy concept",
            "visual": "Simple product card with plan type, purpose, and customer need.",
            "voiceover": module.get("explanation") or summary[:520],
        },
        {
            "title": "Key brochure points",
            "visual": "Bullet list extracted from the brochure, highlighted for sales training.",
            "voiceover": "Important points: " + "; ".join(key_points[:5]),
        },
        {
            "title": "Best target customer",
            "visual": "Customer segment map with life stage, income need, and protection gap.",
            "voiceover": module.get("target_customer") or f"This product is best suited for: {target_customer}",
        },
        {
            "title": "Sales conversation",
            "visual": "Advisor asking discovery questions before making a recommendation.",
            "voiceover": sales_talk,
        },
        {
            "title": "Objection handling",
            "visual": "Common customer objections and compliant response structure.",
            "voiceover": module.get("objection_handling") or "If the customer asks why they need this plan, connect the answer to family protection, debt obligations, life stage, and affordability.",
        },
        {
            "title": "Compliance guardrails",
            "visual": "Disclosure checklist for terms, conditions, voluntary purchase, exclusions, and benefits.",
            "voiceover": compliance,
        },
        {
            "title": "Knowledge check",
            "visual": "Trainer asks the learner to apply the concept to a customer profile.",
            "voiceover": module.get("knowledge_check") or "Before moving ahead, ask: which customer need does this feature solve, and what must be disclosed before recommendation?",
        },
    ]
    for scene in scenes:
        scene["palette"] = palette
    return {
        "format": "training_video_package_v1",
        "title": f"{policy_title}: {module_title}",
        "module_title": module_title,
        "learning_objective": module.get("objective", ""),
        "chapter_summary": module.get("chapter_summary", ""),
        "estimated_minutes": module.get("estimated_minutes", 4),
        "policy_title": policy_title,
        "duration_seconds": len(scenes) * 5,
        "scenes": scenes,
        "full_script": script,
        "voice": voice,
        "channel": channel,
        "production_notes": [
            "This preview MP4 is generated locally with MoviePy for trainer review.",
            "For human-avatar or studio-grade video, connect Synthesia, HeyGen, D-ID, Runway, or an internal video rendering service.",
            "Final publishing should require compliance approval before learners can access it.",
        ],
    }


def render_preview_video(asset_id: int, package: dict) -> tuple[str, bool, float]:
    """Render a package into an MP4.

    Returns the output path, whether any scene has narration, and the total length in seconds.
    """
    settings = get_settings()
    frame_dir = settings.generated_dir / f"asset-{asset_id}-frames"
    frame_dir.mkdir(parents=True, exist_ok=True)
    clips = []
    audio_count = 0
    for index, scene in enumerate(package.get("scenes", []), start=1):
        frame = frame_dir / f"scene-{index}.png"
        _draw_frame(frame, package.get("title", "Training Video"), scene, index)
        audio_path = _tts_scene(asset_id, index, scene.get("voiceover", ""), frame_dir, package.get("voice", "default"))
        if audio_path:
            audio = AudioFileClip(str(audio_path))
            audio_count += 1
            clips.append(ImageClip(str(frame)).with_duration(max(5, audio.duration + 0.4)).with_audio(audio))
        else:
            clips.append(ImageClip(str(frame)).with_duration(8))
    output = settings.generated_dir / f"asset-{asset_id}-preview.mp4"
    total_duration = sum(c.duration for c in clips) if clips else 0
    if clips:
        video = concatenate_videoclips(clips, method="compose")
        video.write_videofile(str(output), fps=8, codec="libx264", audio_codec="aac", preset="ultrafast", logger=None)
    return str(output), audio_count > 0, total_duration


def package_from_body(body: str) -> dict:
    """Parse an asset's JSON body as a video package; plain text becomes a one-scene draft."""
    try:
        return json.loads(body)
    except json.JSONDecodeError:
        return {"title": "Training Video", "scenes": [{"title": "Draft", "visual": "Trainer review", "voiceover": body[:500]}]}


async def generate_elevenlabs_audio(text: str, voice: str = "indian", output_path: str = None) -> str:
    """Generate audio using ElevenLabs API for Indian voice training."""
    global _ELEVENLABS_DISABLED
    settings = get_settings()
    logger = logging.getLogger(__name__)

    if not settings.elevenlabs_api_key:
        logger.info("ElevenLabs API key not configured.")
        return None
    if _ELEVENLABS_DISABLED:
        logger.info("ElevenLabs disabled due to earlier auth failure.")
        return None

    output_path = output_path or str(settings.generated_dir / f"audio_{abs(hash(text))}.mp3")
    output = Path(output_path)
    voice_id = _resolve_voice_id(voice, settings.elevenlabs_api_key)

    attempts = 3
    for attempt in range(1, attempts + 1):
        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}",
                    headers={
                        "xi-api-key": settings.elevenlabs_api_key,
                        "Content-Type": "application/json",
                        "Accept": "audio/mpeg",
                    },
                    json={
                        "text": text[:3000],
                        "model_id": "eleven_monolingual_v1",
                        "voice_settings": {"stability": 0.5, "similarity_boost": 0.75},
                    },
                    timeout=30,
                )
                if response.status_code in (401, 403):
                    logger.error(
                        f"ElevenLabs API unauthorized (status {response.status_code}). "
                        "Check your TRAINING_ELEVENLABS_API_KEY and voice ID. Disabling for this session."
                    )
                    _ELEVENLABS_DISABLED = True
                    return None
                response.raise_for_status()
                output.parent.mkdir(parents=True, exist_ok=True)
                with open(output, "wb") as f:
                    f.write(response.content)
                if output.exists() and output.stat().st_size > 1000:
                    return str(output)
                logger.warning("ElevenLabs returned an unexpectedly small audio file.")
                return None
        except Exception as e:
            logger.warning(f"ElevenLabs attempt {attempt} failed: {e}")
            if attempt < attempts:
                await asyncio.sleep(attempt * 1.0)
            else:
                logger.error("ElevenLabs TTS unavailable after retries")
    return None


def _draw_frame(path: Path, title: str, scene: dict, index: int) -> None:
    """Draw one 1280x720 slide for a scene and save it to path."""
    palette = scene.get("palette", {})
    bg = palette.get("bg", "#071a33")
    accent = palette.get("accent", "#005ea8")
    image = Image.new("RGB", (1280, 720), bg)
    draw = ImageDraw.Draw(image)
    title_font = _font(44)
    heading_font = _font(36)
    body_font = _font(26)
    small_font = _font(22)

    # Header card
    draw.rounded_rectangle((64, 54, 1216, 666), radius=34, fill="#ffffff")
    draw.rectangle((64, 54, 1216, 180), fill=accent)
    draw.text((98, 90), "Key Points", font=small_font, fill="#ffe7a3")
    draw.text((98, 118), _fit_title(title, 56), font=title_font, fill="#ffffff")

    # Scene title
    scene_title = _fit_title(scene.get("title", "Training moment"), 60)
    draw.text((98, 210), scene_title, font=heading_font, fill="#101828")

    # Key pointers from voiceover - just bullets, no numbering
    y = 280
    for point in _make_pointers(scene.get("voiceover", "")):
        wrapped = textwrap.wrap(point, width=68)[:2]
        draw.text((108, y), "•", font=body_font, fill=accent)
        for line in wrapped:
            draw.text((142, y), line, font=body_font, fill="#344054")
            y += 34
        y += 8
        if y > 600:
            break
    # Footer branding bar
    draw.rectangle((64, 640, 1216, 666), fill=accent)
    draw.text((98, 646), "Canara HSBC Life Insurance — Sales Training", font=small_font, fill="#ffffff")
    image.save(path)


def _font(size: int):
    """Return a TrueType font of the given size, or Pillow's default font if none is installed."""
    for name in ["arial.ttf", "segoeui.ttf", "calibri.ttf"]:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def _clean(text: str) -> str:
    """Collapse whitespace and trim the text."""
    return re.sub(r"\s+", " ", str(text)).strip()


def _fit_title(text: str, limit: int) -> str:
    """Shorten text to the limit, ending with ... if it was cut."""
    text = _clean(text)
    return text if len(text) <= limit else f"{text[:limit - 1]}..."


def _make_pointers(text: str) -> list[str]:
    """Split text into up to 5 bullet points for a slide."""
    clean = _clean(text)
    sentences = re.split(r"(?<=[.;:])\s+", clean)
    points = [s.strip(" ;.").strip() for s in sentences if len(s.strip()) > 18]
    if len(points) < 2:
        clauses = re.split(r"(?<=[,;])\s+", clean)
        points = [c.strip() for c in clauses if len(c.strip()) > 18]
    return points[:5]


def _tts_scene(asset_id: int, index: int, text: str, frame_dir: Path, voice: str = "local_default") -> Path | None:
    """Narrate a scene's text to an MP3, trying the configured voices in turn. Returns None if all fail."""
    if not text or len(text.strip()) < 5:
        return None

    output = frame_dir / f"scene-{index}-voice.mp3"
    clean_text = _clean(text)[:1000]
    settings = get_settings()
    logger = logging.getLogger(__name__)

    # Removed ElevenLabs entirely

    # Try Edge TTS (High quality, free Indian voice)
    try:
        mp3_output = frame_dir / f"scene-{index}-voice-edge.mp3"
        edge_voice = "en-IN-NeerjaNeural" if voice in ("local_indian", "elevenlabs_indian", "elevenlabs-indian", "indian") else "en-US-AriaNeural"
        result = subprocess.run(
            ["edge-tts", "--voice", edge_voice, "--text", clean_text, "--write-media", str(mp3_output)],
            capture_output=True,
            timeout=30,
            check=False
        )
        if result.returncode == 0 and mp3_output.exists() and mp3_output.stat().st_size > 1000:
            logger.info(f"Successfully used edge-tts with voice {edge_voice}")
            return mp3_output
        else:
            logger.warning(f"edge-tts failed or returned small file: {result.stderr}")
    except Exception as exc:
        logger.warning(f"edge-tts exception: {exc}")

    # Local TTS fallbacks — use .wav for these since pyttsx3/Windows Speech produce WAV
    wav_output = frame_dir / f"scene-{index}-voice.wav"

    co_initialized = False
    try:
        import pythoncom
        pythoncom.CoInitialize()
        co_initialized = True
    except Exception:
        pass

    try:
        import pyttsx3
        engine = pyttsx3.init()
        engine.setProperty("rate", 140)
        engine.setProperty("volume", 0.95)
        if voice in ("local_indian", "elevenlabs_indian", "elevenlabs-indian", "indian"):
            _configure_pyttsx3_indian_voice(engine)
        engine.save_to_file(clean_text, str(wav_output))
        engine.runAndWait()
        if co_initialized:
            pythoncom.CoUninitialize()
            co_initialized = False
        if wav_output.exists() and wav_output.stat().st_size > 200:
            return wav_output
    except Exception as exc:
        logger.warning(f"pyttsx3 fallback failed: {exc}")
        if co_initialized:
            try:
                pythoncom.CoUninitialize()
            except Exception:
                pass

    try:
        return _windows_tts(clean_text, wav_output, voice=voice)
    except Exception as exc:
        logger.warning(f"Windows TTS fallback failed: {exc}")
        return None


def _configure_pyttsx3_indian_voice(engine):
    """Switch a pyttsx3 engine to an Indian English voice if one is installed. True on success."""
    try:
        voices = engine.getProperty("voices")
        for voice in voices:
            lower_name = voice.name.lower()
            if any(hint in lower_name for hint in _WINDOWS_INDIAN_VOICE_HINTS):
                engine.setProperty("voice", voice.id)
                return True
    except Exception:
        pass
    return False

def make_video():
    """Unused placeholder."""
    pass
def _windows_tts(text: str, output: Path, voice: str = "local_default") -> Path | None:
    """Narrate text with a Windows speech voice via PowerShell. Returns the output path, or None on failure."""
    selected = None
    if voice in ("local_indian", "indian", "elevenlabs_indian", "elevenlabs-indian"):
        selected = _choose_windows_voice("indian")
    elif voice.startswith("local_"):
        selected = _choose_windows_voice("")

    # The narration must never be spliced into the command: PowerShell runs "$(...)"
    # inside double-quoted strings. Text, output path and voice go in via a file and env vars.
    import os
    import tempfile
    command = (
        "Add-Type -AssemblyName System.Speech; "
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        "$s.Rate = -2; $s.Volume = 90; "
        "$s.SetOutputToWaveFile($env:TTS_OUT); "
        "if ($env:TTS_VOICE) { $s.SelectVoice($env:TTS_VOICE) }; "
        "$s.Speak([IO.File]::ReadAllText($env:TTS_TEXT, [Text.Encoding]::UTF8)); $s.Dispose()"
    )
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as handle:
        handle.write(text)
        text_file = handle.name
    try:
        env = {**os.environ, "TTS_TEXT": text_file, "TTS_OUT": str(output), "TTS_VOICE": selected or ""}
        subprocess.run(
            ["powershell", "-NoProfile", "-Command", command],
            check=False,
            capture_output=True,
            timeout=30,
            text=True,
            env=env,
        )
        if output.exists() and output.stat().st_size > 200:
            return output
    except (subprocess.TimeoutExpired, Exception):
        pass
    finally:
        os.unlink(text_file)
    return None

