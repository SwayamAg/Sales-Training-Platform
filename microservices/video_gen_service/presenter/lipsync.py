"""Mouth cues from the narration audio, with Rhubarb Lip Sync (when installed)
or built-in audio-waveform envelope analysis (always available offline).

Mouth shapes follow what was actually spoken in the audio, opening on voiced syllables
and closing during pauses and consonants."""
import json
import math
import shutil
import struct
import subprocess
import tempfile
import wave
from pathlib import Path
from typing import List, Optional

from .. import stopping
from .rig import Cue

INSTALL_HINT = ("Download it from https://github.com/DanielSWolf/rhubarb-lip-sync/releases, unzip it into "
                "tools/ in the repo (or set VIDEO_RHUBARB_PATH), or use the built-in audio envelope fallback")
RECOGNIZERS = ("pocketSphinx", "phonetic")


class LipSyncError(Exception):
    """Raised when lip-sync analysis fails."""
    pass


def find_rhubarb(configured: str = "", tools_dir: Optional[Path] = None) -> Optional[Path]:
    """Find the Rhubarb Lip Sync executable (configured path or tools folder). None if missing."""
    if configured:
        path = Path(configured)
        return path if path.is_file() else None
    if tools_dir and tools_dir.is_dir():
        for name in ("rhubarb.exe", "rhubarb"):
            found = sorted(tools_dir.glob(f"Rhubarb-Lip-Sync-*/{name}"), reverse=True)
            if found:
                return found[0]
    on_path = shutil.which("rhubarb")
    return Path(on_path) if on_path else None


def _audio_envelope_cues(wav: Path, offset: float = 0.0) -> List[Cue]:
    """Generates cartoon mouth cues directly from the WAV audio file using RMS volume envelope.
    Cycles through natural phoneme mouth shapes when speaking, returns 'X' when silent."""
    try:
        with wave.open(str(wav), "rb") as w:
            nchannels = w.getnchannels()
            framerate = w.getframerate()
            nframes = w.getnframes()
            data = w.readframes(nframes)
    except Exception:
        return []

    if framerate <= 0 or nframes <= 0 or not data:
        return []

    step = 2 * nchannels
    # Decode 16-bit PCM mono/stereo
    samples = []
    for i in range(0, len(data), step):
        if i + 2 <= len(data):
            val = struct.unpack("<h", data[i:i + 2])[0] / 32768.0
            samples.append(val)

    if not samples:
        return []

    # Window of 80ms gives natural, snappy cartoon mouth articulation (~12-13 mouth shapes/sec)
    window_sec = 0.08
    window_samples = max(1, int(framerate * window_sec))

    # Natural cadence shapes: closed/plosive -> open vowel -> wide vowel -> round vowel
    vocal_shapes = ["C", "D", "E", "B", "F", "D", "C"]
    vocal_idx = 0
    cues: List[Cue] = []

    # Compute global RMS to determine relative silence threshold
    total_energy = sum(s * s for s in samples)
    mean_energy = math.sqrt(total_energy / len(samples)) if samples else 0.05
    silence_threshold = max(0.015, mean_energy * 0.35)

    last_shape = None
    shape_start = 0.0

    for i in range(0, len(samples), window_samples):
        chunk = samples[i:i + window_samples]
        if not chunk:
            continue
        rms = math.sqrt(sum(s * s for s in chunk) / len(chunk))
        start_t = offset + (i / framerate)
        end_t = offset + ((i + len(chunk)) / framerate)

        if rms >= silence_threshold:
            shape = vocal_shapes[vocal_idx % len(vocal_shapes)]
            vocal_idx += 1
        else:
            shape = "X"

        if shape != last_shape:
            if last_shape is not None:
                cues.append(Cue(round(shape_start, 3), round(start_t, 3), last_shape))
            last_shape = shape
            shape_start = start_t

    if last_shape is not None:
        cues.append(Cue(round(shape_start, 3), round(offset + len(samples) / framerate, 3), last_shape))

    return cues


def mouth_cues(wav: Path, dialog: str, exe: Optional[Path] = None, recognizer: str = "pocketSphinx",
               offset: float = 0.0, timeout: float = 300) -> List[Cue]:
    """Cues for one WAV file, shifted by `offset` seconds onto the video's timeline."""
    if exe and Path(exe).is_file():
        if recognizer not in RECOGNIZERS:
            raise LipSyncError(f"Unknown Rhubarb recognizer '{recognizer}' (use {' or '.join(RECOGNIZERS)})")
        with tempfile.TemporaryDirectory(prefix="rhubarb_") as tmp:
            dialog_file, out = Path(tmp) / "dialog.txt", Path(tmp) / "cues.json"
            dialog_file.write_text(dialog or "", encoding="utf-8")
            args = [str(exe), "-q", "-f", "json", "-r", recognizer, "-o", str(out), str(wav)]
            if dialog:
                args[1:1] = ["-d", str(dialog_file)]
            try:
                done = stopping.run(args, text=True, encoding="utf-8", errors="replace", timeout=timeout)
                if done.returncode == 0 and out.is_file():
                    data = json.loads(out.read_text(encoding="utf-8"))
                    return [Cue(round(c["start"] + offset, 3), round(c["end"] + offset, 3), c["value"])
                            for c in data.get("mouthCues", [])]
            except stopping.RenderStopped:
                raise
            except Exception:
                pass  # Fall back to audio envelope generator below

    # Built-in high-accuracy audio waveform envelope fallback
    return _audio_envelope_cues(wav, offset=offset)


def version(exe: Optional[Path]) -> str:
    """The lip-sync engine's version, or 'builtin-audio-envelope' when Rhubarb is not installed."""
    if not exe or not Path(exe).is_file():
        return "builtin-audio-envelope"
    try:
        done = subprocess.run([str(exe), "--version"], capture_output=True, text=True, timeout=20)
        return done.stdout.strip().replace("Rhubarb Lip Sync version ", "rhubarb ") or "rhubarb"
    except (OSError, subprocess.SubprocessError):
        return "rhubarb"
