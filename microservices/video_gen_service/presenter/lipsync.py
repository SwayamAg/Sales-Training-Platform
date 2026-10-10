"""Mouth cues from the narration audio, with Rhubarb Lip Sync (free, offline, MIT).

Rhubarb listens to the audio itself (the script text only helps it recognise words), so the mouth
follows what was actually spoken, not a guess from the text. It is not phoneme-perfect: expect
believable cartoon lip movement, not accuracy a lip-reader would accept.

Install: download the release zip for your OS from
https://github.com/DanielSWolf/rhubarb-lip-sync/releases and unzip it into <repo>/tools/ (found
automatically), or put rhubarb on PATH, or point VIDEO_RHUBARB_PATH at the executable."""
import json
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import List, Optional

from .rig import Cue

INSTALL_HINT = ("Download it from https://github.com/DanielSWolf/rhubarb-lip-sync/releases, unzip it into "
                "tools/ in the repo (or set VIDEO_RHUBARB_PATH), or turn the presenter off with VIDEO_PRESENTER=false")
RECOGNIZERS = ("pocketSphinx", "phonetic")


class LipSyncError(Exception):
    pass


def find_rhubarb(configured: str = "", tools_dir: Optional[Path] = None) -> Optional[Path]:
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


def mouth_cues(wav: Path, dialog: str, exe: Path, recognizer: str = "pocketSphinx", offset: float = 0.0,
               timeout: float = 300) -> List[Cue]:
    """Cues for one WAV file, shifted by `offset` seconds onto the video's timeline."""
    if recognizer not in RECOGNIZERS:
        raise LipSyncError(f"Unknown Rhubarb recognizer '{recognizer}' (use {' or '.join(RECOGNIZERS)})")
    with tempfile.TemporaryDirectory(prefix="rhubarb_") as tmp:
        dialog_file, out = Path(tmp) / "dialog.txt", Path(tmp) / "cues.json"
        dialog_file.write_text(dialog or "", encoding="utf-8")
        args = [str(exe), "-q", "-f", "json", "-r", recognizer, "-o", str(out), str(wav)]
        if dialog:
            args[1:1] = ["-d", str(dialog_file)]
        try:
            done = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
        except subprocess.TimeoutExpired:
            raise LipSyncError(f"Rhubarb took over {timeout:.0f} s on {wav.name}")
        if done.returncode != 0 or not out.is_file():
            raise LipSyncError(f"Rhubarb failed on {wav.name}: {(done.stderr or done.stdout).strip()[-400:]}")
        data = json.loads(out.read_text(encoding="utf-8"))
    return [Cue(round(c["start"] + offset, 3), round(c["end"] + offset, 3), c["value"]) for c in data.get("mouthCues", [])]


def version(exe: Path) -> str:
    try:
        done = subprocess.run([str(exe), "--version"], capture_output=True, text=True, timeout=20)
        return done.stdout.strip().replace("Rhubarb Lip Sync version ", "rhubarb ") or "rhubarb"
    except (OSError, subprocess.SubprocessError):
        return "rhubarb"
