"""Narration for a script render: one speech clip per narration segment, fitted to the video's timeline.

Engine choice is made per job: when an ElevenLabs key is set (checked on every run) ElevenLabs is the
only voice; with no key the free engines (edge-tts, then Windows SAPI, then silence) narrate instead.
If ElevenLabs refuses partway (credits used up, key revoked), the whole video is narrated again with
the free engines, so a video never mixes two voices and never fails for want of credits.

Clips are cached by a hash of the text, engine, voice and settings, so re-rendering an unchanged
video spends no ElevenLabs credits. A scene is lengthened (never cut, never sped up) when its
speech runs longer than the script planned; the speech always starts LEAD seconds into its scene."""
import copy
import hashlib
import json
import math
import re
import shutil
import wave
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from . import elevenlabs
from .media import to_wav
from .tts import synthesize

SAMPLE_RATE = 44100
LEAD = 0.25  # speech starts this long into its scene, after the scene fades in
TAIL = 0.35  # at least this much pause after a segment's speech
STEP = 0.5  # lengthened scenes are rounded up to this


@dataclass
class Narration:
    """The narration of a video: the re-timed script, one audio track and the per-scene clips."""
    spec: Dict[str, Any]  # the video.json, re-timed to the speech
    track: Path  # one WAV covering the whole video
    clips: List[Dict[str, Any]]  # per segment: id, text, wav, engine, seconds, start, slot, cached
    engine: str  # elevenlabs | free
    voice: str
    retimed: List[str] = field(default_factory=list)  # ids of segments made longer
    fallback: str = ""  # why ElevenLabs was set aside for the free voice ('' when it was not)


def _clean(text: str) -> str:
    """Collapse whitespace and trim the text."""
    return re.sub(r"\s+", " ", text or "").strip()


def _digest(parts: Dict[str, Any]) -> str:
    """A short stable hash of the parts, used as a cache key."""
    return hashlib.sha256(json.dumps(parts, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:32]


def wav_seconds(path: Path) -> float:
    """The length of a WAV file in seconds."""
    with wave.open(str(path), "rb") as w:
        return w.getnframes() / float(w.getframerate())


def _eleven_clip(text: str, key: str, voice_id: str, options: Dict[str, Any], cache: Path) -> tuple:
    """Speak text with ElevenLabs, using the cache when the same clip was made before.

    Returns (path, engine, cached).
    """
    model = options.get("elevenlabs_model_id", "eleven_multilingual_v2")
    voice_settings = options.get("elevenlabs_voice_settings") or None
    cached = cache / f"{_digest({'engine': 'elevenlabs', 'voice': voice_id, 'model': model, 'settings': voice_settings, 'text': text})}.mp3"
    if cached.is_file() and cached.stat().st_size > 1000:
        return cached, "elevenlabs", True
    partial = cached.with_suffix(".part.mp3")
    elevenlabs.synthesize(text, partial, key, voice_id, model, voice_settings, timeout=options.get("tts_timeout", 60))
    partial.replace(cached)
    alignment = partial.with_suffix(".alignment.json")
    if alignment.is_file():
        alignment.replace(cached.with_suffix(".alignment.json"))
    return cached, "elevenlabs", False


def _free_clip(text: str, index: int, options: Dict[str, Any], work: Path, cache: Path) -> tuple:
    """Speak text with the free voices (edge, then Windows, then silence), using the cache.

    Returns (path, engine, cached).
    """
    engines, voice = list(options.get("tts_engines") or ["silent"]), options.get("narrator_voice", "indian")
    digest = _digest({"engine": "free", "engines": engines, "voice": voice, "text": text})
    meta = cache / f"{digest}.json"
    if meta.is_file():
        info = json.loads(meta.read_text(encoding="utf-8"))
        clip = cache / info["file"]
        if clip.is_file():
            return clip, info["engine"], True
    audio, engine, _errors = synthesize(text, work / f"seg-{index}", voice, engines, options.get("tts_timeout", 45))
    if engine == "silent":  # cheap to make again, and a later run may reach a real voice
        return audio, engine, False
    kept = cache / f"{digest}{audio.suffix}"
    shutil.copyfile(audio, kept)
    meta.write_text(json.dumps({"file": kept.name, "engine": engine}), encoding="utf-8")
    return kept, engine, False


def fit_timeline(spec: Dict[str, Any], seconds: List[float]) -> tuple:
    """The spec with every segment (and its scene) at least LEAD + speech + TAIL long, laid end to end."""
    out = copy.deepcopy(spec)
    segments, scenes = out["narration"]["segments"], out["scenes"]
    if len(segments) != len(scenes):
        raise ValueError(f"{len(segments)} narration segments for {len(scenes)} scenes: they must pair up")
    t, retimed = 0.0, []
    for seg, scene, speech in zip(segments, scenes, seconds):
        slot = float(seg["duration"])
        need = LEAD + speech + TAIL
        if need > slot + 1e-6:
            slot = math.ceil(need / STEP) * STEP
            retimed.append(seg["id"])
        seg["start"], seg["duration"], scene["duration"] = round(t, 3), slot, slot
        t += slot
    out["project"]["duration"] = round(t, 3)
    return out, retimed


def build_track(clips: List[Dict[str, Any]], total: float, out: Path) -> Path:
    """One mono WAV: silence, with each clip placed at its segment's start + LEAD."""
    frames = int(round(total * SAMPLE_RATE))
    pcm = bytearray(frames * 2)
    for clip in clips:
        with wave.open(str(clip["wav"]), "rb") as w:
            data = w.readframes(w.getnframes())
        at = int(round((clip["start"] + LEAD) * SAMPLE_RATE)) * 2
        end = min(len(pcm), int(round((clip["start"] + clip["slot"]) * SAMPLE_RATE)) * 2)
        data = data[: max(0, end - at)]
        pcm[at: at + len(data)] = data
    with wave.open(str(out), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SAMPLE_RATE)
        w.writeframes(bytes(pcm))
    return out


def narrate(spec: Dict[str, Any], work_dir: Path, options: Dict[str, Any], #SAM
            progress: Callable[[Dict[str, Any]], None] = lambda p: None) -> Narration:
    """Speak every scene and build one narration track, re-timing the scenes to the speech.

    ElevenLabs is used when a key and enough credits are available; otherwise the free voices.
    """
    segments = spec["narration"]["segments"]
    total = len(segments)
    cache = Path(options["tts_cache_dir"])
    cache.mkdir(parents=True, exist_ok=True)
    work_dir.mkdir(parents=True, exist_ok=True)

    key = elevenlabs.current_key(Path(options["env_file"])) if options.get("elevenlabs", "auto") != "off" else ""
    if key:
        voice_id = options.get("elevenlabs_voice_id") or ""
        voice = voice_id
        if not voice_id:
            picked = elevenlabs.pick_voice(key)
            voice_id, voice = picked["voice_id"], f"{picked['name']} ({picked['voice_id']})"
        make: Callable[[int, str], tuple] = lambda i, text: _eleven_clip(text, key, voice_id, options, cache)
        engine, workers = "elevenlabs", 2  # the free and starter plans allow 2-3 requests at once
    else:
        voice = options.get("narrator_voice", "indian")
        make = lambda i, text: _free_clip(text, i, options, work_dir, cache)  # noqa: E731
        engine, workers = "free", 4

    texts = [_clean(s.get("text", "")) for s in segments]

    def speak_all(make_clip, n_workers) -> List[Optional[tuple]]:
        """Make every scene's clip in parallel, reporting progress; returns the clips in scene order."""
        progress({"stage": "narrating", "scenes_done": 0, "scenes_total": total})
        out: List[Optional[tuple]] = [None] * total
        with ThreadPoolExecutor(max_workers=n_workers) as pool:
            futures = {pool.submit(make_clip, i, text): i for i, text in enumerate(texts) if text}
            for done, (future, i) in enumerate(futures.items(), start=1):
                out[i] = future.result()
                progress({"stage": "narrating", "scenes_done": done, "scenes_total": total})
        return out

    fallback = ""
    try:
        results = speak_all(make, workers)
    except elevenlabs.ElevenLabsError as exc:
        if engine != "elevenlabs":
            raise
        # One voice per video: start again with the free voice for every scene (clips already made stay cached)
        fallback = f"ElevenLabs was not used: {exc}"
        voice, engine = options.get("narrator_voice", "indian"), "free"
        results = speak_all(lambda i, text: _free_clip(text, i, options, work_dir, cache), 4)

    clips = []
    for i, (seg, text) in enumerate(zip(segments, texts)):
        if results[i] is None:
            clips.append({"id": seg["id"], "text": text, "wav": None, "engine": "none", "seconds": 0.0, "cached": False})
            continue
        source, used, cached = results[i]
        wav = to_wav(source, work_dir / f"seg-{i}.wav", SAMPLE_RATE)
        clips.append({"id": seg["id"], "text": text, "wav": wav, "engine": used, "seconds": round(wav_seconds(wav), 3),
                      "cached": cached})

    fitted, retimed = fit_timeline(spec, [c["seconds"] for c in clips])
    for clip, seg in zip(clips, fitted["narration"]["segments"]):
        clip["start"], clip["slot"] = seg["start"], seg["duration"]
    track = build_track([c for c in clips if c["wav"]], fitted["project"]["duration"], work_dir / "narration.wav")
    return Narration(spec=fitted, track=track, clips=clips, engine=engine, voice=voice, retimed=retimed,
                     fallback=fallback)
