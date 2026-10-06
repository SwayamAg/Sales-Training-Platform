"""ffmpeg helpers: probe audio, make silence, encode still-image scenes, join them.

Encoding still slides straight with ffmpeg takes ~2.5 s for an 8-scene module, versus
~75 s for the monolith's MoviePy compose path."""
import re
import subprocess
from pathlib import Path
from typing import List

import imageio_ffmpeg


class MediaError(Exception):
    pass


def ffmpeg_exe() -> str:
    return imageio_ffmpeg.get_ffmpeg_exe()


def _run(args: List[str], timeout: float = 300) -> subprocess.CompletedProcess:
    result = subprocess.run([ffmpeg_exe(), "-y", "-loglevel", "error", *args],
                            capture_output=True, text=True, timeout=timeout)
    if result.returncode != 0:
        raise MediaError(result.stderr.strip()[-500:] or f"ffmpeg exited with {result.returncode}")
    return result


def probe_duration(path: Path) -> float:
    """Media duration in seconds (ffmpeg prints it when given only an input)."""
    result = subprocess.run([ffmpeg_exe(), "-i", str(path)], capture_output=True, text=True, timeout=60)
    match = re.search(r"Duration: (\d+):(\d+):(\d+(?:\.\d+)?)", result.stderr)
    if not match:
        raise MediaError(f"Could not read the duration of {path.name}")
    hours, minutes, seconds = match.groups()
    return int(hours) * 3600 + int(minutes) * 60 + float(seconds)


def silent_audio(path: Path, seconds: float) -> Path:
    _run(["-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono", "-t", f"{seconds:.2f}", "-c:a", "aac", str(path)])
    return path


def encode_scene(frame: Path, audio: Path, seconds: float, output: Path, fps: int) -> Path:
    """One slide held for `seconds` with its narration.

    The length is set explicitly: with a looped image, `-shortest` overshoots by
    tens of seconds at low frame rates."""
    _run(["-loop", "1", "-framerate", str(fps), "-i", str(frame), "-i", str(audio),
          "-t", f"{seconds:.2f}", "-c:v", "libx264", "-tune", "stillimage", "-preset", "veryfast",
          "-pix_fmt", "yuv420p", "-r", str(fps), "-c:a", "aac", "-ar", "24000", "-ac", "1", str(output)])
    return output


def concat(parts: List[Path], output: Path) -> Path:
    listing = output.with_suffix(".txt")
    listing.write_text("".join(f"file '{p.as_posix()}'\n" for p in parts), encoding="utf-8")
    _run(["-f", "concat", "-safe", "0", "-i", str(listing), "-c", "copy", "-movflags", "+faststart", str(output)])
    listing.unlink(missing_ok=True)
    return output
