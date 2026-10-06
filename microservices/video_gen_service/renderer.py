"""Turns a video package (title + scenes with voiceovers) into an MP4. Runs in a worker process."""
import os
import shutil
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Callable, Dict

from .frames import draw_frame
from .jobs import JobStore
from .media import concat, encode_scene, probe_duration
from .tts import synthesize

SCENE_PADDING = 0.4  # seconds of slide after the narration ends
TTS_CONCURRENCY = 4  # modest, so the free edge-tts endpoint does not throttle us


def audio_status(narrated: int, total: int) -> str:
    """Monolith-compatible wording, plus an explicit partial state (BUG-05: no more silent 'success')."""
    if narrated == total:
        return "Narration Ready"
    if narrated == 0:
        return "No TTS voice"
    return f"Partial Narration ({narrated}/{total} scenes)"


def render_package(package: Dict[str, Any], output: Path, work_dir: Path, options: Dict[str, Any],
                   progress: Callable[[Dict[str, Any]], None] = lambda p: None) -> Dict[str, Any]:
    scenes = package.get("scenes") or []
    if not scenes:
        raise ValueError("The video package has no scenes")
    title = package.get("title") or "Training Video"
    voice = package.get("voice") or "default"
    work_dir.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()

    total = len(scenes)
    # Narration is the slow, network-bound part (~2-4 s a scene with edge-tts), so it runs concurrently
    progress({"stage": "narrating", "scenes_done": 0, "scenes_total": total})
    narrations = {}
    with ThreadPoolExecutor(max_workers=TTS_CONCURRENCY) as pool:
        futures = {pool.submit(synthesize, scene.get("voiceover", ""), work_dir / f"scene-{i}", voice,
                               options["tts_engines"], options["tts_timeout"]): i
                   for i, scene in enumerate(scenes, start=1)}
        for done, future in enumerate(as_completed(futures), start=1):
            narrations[futures[future]] = future.result()
            progress({"stage": "narrating", "scenes_done": done, "scenes_total": total})

    progress({"stage": "encoding", "scenes_done": 0, "scenes_total": total})
    parts, scene_report = [], []
    for index, scene in enumerate(scenes, start=1):
        frame = draw_frame(work_dir / f"scene-{index}.png", title, scene, index, total)
        audio, engine, errors = narrations[index]
        seconds = max(3.0, probe_duration(audio) + SCENE_PADDING)
        parts.append(encode_scene(frame, audio, seconds, work_dir / f"part-{index}.mp4", options["fps"]))
        scene_report.append({"index": index, "title": scene.get("title", ""), "tts_engine": engine,
                             "seconds": round(seconds, 2), "tts_errors": errors})
        progress({"stage": "encoding", "scenes_done": index, "scenes_total": total})

    progress({"stage": "joining", "scenes_done": total, "scenes_total": total})
    joined = concat(parts, work_dir / "joined.mp4")
    output.parent.mkdir(parents=True, exist_ok=True)
    os.replace(joined, output)  # atomic: the player never sees a half-written file

    narrated = sum(1 for s in scene_report if s["tts_engine"] != "silent")
    duration = round(sum(s["seconds"] for s in scene_report), 2)
    return {
        "video_file": output.name,
        "preview_video_url": f"/generated/{output.name}",
        "duration_seconds": duration,
        "estimated_minutes": max(1, round(duration / 60)),
        "size_bytes": output.stat().st_size,
        "narrated_scenes": narrated,
        "scenes_total": total,
        "audio_status": audio_status(narrated, total),
        "render_status": "Preview Ready",
        "render_seconds": round(time.monotonic() - started, 1),
        "scenes": scene_report,
    }


def run_render_job(job_id: str, db_path: str, generated_dir: str, options: Dict[str, Any]) -> str:
    """Worker-process entry point: render one claimed job and record the outcome. Returns the final status."""
    store = JobStore(Path(db_path))
    job = store.get(job_id)
    work_dir = Path(generated_dir) / ".work" / job_id
    try:
        result = render_package(job["payload"], Path(generated_dir) / job["output_name"], work_dir, options,
                                lambda p: store.set_progress(job_id, p))
        store.set_progress(job_id, {"stage": "done", "scenes_done": result["scenes_total"], "scenes_total": result["scenes_total"]})
        store.finish(job_id, "succeeded", result=result)
        return "succeeded"
    except Exception as exc:
        store.finish(job_id, "failed", error=f"{exc.__class__.__name__}: {str(exc)[:1000]}")
        return "failed"
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)
