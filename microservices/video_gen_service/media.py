"""ffmpeg helpers: probe audio, make silence, encode still-image scenes, join them, and compose a
rendered video with its narration and the presenter overlay.

Encoding still slides straight with ffmpeg takes ~2.5 s for an 8-scene module, versus
~75 s for the monolith's MoviePy compose path."""
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Iterable, List, Optional, Tuple

import imageio_ffmpeg

from . import stopping


class MediaError(Exception):
    """Raised when ffmpeg fails."""
    pass


def ffmpeg_exe() -> str:
    """Path to the ffmpeg executable bundled with imageio-ffmpeg."""
    return imageio_ffmpeg.get_ffmpeg_exe()


def _run(args: List[str], timeout: float = 300) -> subprocess.CompletedProcess:
    """Run ffmpeg (stoppable by an admin) and raise MediaError if it fails."""
    result = stopping.run([ffmpeg_exe(), "-y", "-loglevel", "error", *args], text=True, timeout=timeout)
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
    """Write seconds of silence to an AAC file."""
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


def to_wav(source: Path, output: Path, rate: int = 44100) -> Path:
    """Mono 16-bit PCM, the one format Rhubarb and the narration track both take."""
    _run(["-i", str(source), "-ac", "1", "-ar", str(rate), "-c:a", "pcm_s16le", str(output)])
    return output


def compose(video: Path, audio: Path, seconds: float, output: Path, fps: int, #SAM
            overlay: Optional[Iterable] = None, overlay_size: Tuple[int, int] = (0, 0),
            at: Tuple[int, int] = (0, 0), timeout: float = 1800, captions: Optional[Path] = None) -> Path:
    """The video with `audio` as its soundtrack, cut to `seconds`, and, when given, a transparent
    overlay streamed in as RGBA frames (PIL images) drawn at `at` and an ASS captions file burned in
    on top. H.264 + AAC, so it plays anywhere.

    The overlay frames go straight into ffmpeg's stdin: nothing is written per frame to disk."""
    video, audio, output = Path(video).resolve(), Path(audio).resolve(), Path(output).resolve()
    # ffmpeg runs in the captions' folder so the filter names the file without a Windows drive colon,
    # which the filter syntax would read as an option separator
    subs = f"ass={Path(captions).name}" if captions else ""
    args = [ffmpeg_exe(), "-y", "-loglevel", "error", "-i", str(video)]
    if overlay is not None:
        w, h = overlay_size
        chain = f"[0:v][1:v]overlay=x={at[0]}:y={at[1]}:eof_action=pass" + (f",{subs}" if subs else "") + "[v]"
        args += ["-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{w}x{h}", "-framerate", str(fps), "-i", "-",
                 "-i", str(audio), "-filter_complex", chain, "-map", "[v]", "-map", "2:a"]
    elif subs:
        args += ["-i", str(audio), "-filter_complex", f"[0:v]{subs}[v]", "-map", "[v]", "-map", "1:a"]
    else:
        args += ["-i", str(audio), "-map", "0:v", "-map", "1:a"]
    args += ["-t", f"{seconds:.3f}", "-r", str(fps), "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
             "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(output)]
    with tempfile.TemporaryFile() as errors:  # a file, so a chatty ffmpeg can never block on a full pipe
        proc = subprocess.Popen(args, stdin=subprocess.PIPE if overlay is not None else subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL, stderr=errors,
                                cwd=str(Path(captions).resolve().parent) if captions else None)
        try:
            if overlay is not None:
                try:
                    for n, frame in enumerate(overlay):
                        if n % 30 == 0:
                            stopping.checkpoint()  # the admin's Stop button
                        proc.stdin.write(frame.tobytes())
                except (BrokenPipeError, OSError):
                    pass  # ffmpeg stopped early; its exit code and message say why
                finally:
                    proc.stdin.close()
            stopping.wait(proc, timeout=timeout)
        except BaseException:
            stopping.kill_tree(proc)
            raise
        if proc.returncode != 0:
            errors.seek(0)
            message = errors.read().decode("utf-8", "replace").strip()[-500:]
            raise MediaError(message or f"ffmpeg exited with {proc.returncode}")
    return output


def burn_captions(video: Path, captions: Path, output: Path, timeout: float = 1800) -> Path:
    """The video with an ASS captions file burned in (for a render with no narration track)."""
    video, captions, output = Path(video).resolve(), Path(captions).resolve(), Path(output).resolve()
    result = stopping.run([ffmpeg_exe(), "-y", "-loglevel", "error", "-i", str(video), "-vf", f"ass={captions.name}",
                           "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
                           "-c:a", "copy", "-movflags", "+faststart", str(output)],
                          text=True, timeout=timeout, cwd=str(captions.parent))
    if result.returncode != 0:
        raise MediaError(result.stderr.strip()[-500:] or f"ffmpeg exited with {result.returncode}")
    return output


def concat(parts: List[Path], output: Path) -> Path:
    """Join video files without re-encoding them."""
    listing = output.with_suffix(".txt")
    listing.write_text("".join(f"file '{p.as_posix()}'\n" for p in parts), encoding="utf-8")
    _run(["-f", "concat", "-safe", "0", "-i", str(listing), "-c", "copy", "-movflags", "+faststart", str(output)])
    listing.unlink(missing_ok=True)
    return output
