"""Turns a video package (title + scenes with voiceovers) into an MP4. Runs in a worker process."""
import os
import shutil
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Callable, Dict

from .frames import draw_frame
from . import stopping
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
    """Render a simple video package (slides with narration) into an MP4 and return what was made."""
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


def render_options(settings) -> Dict[str, Any]:
    """The plain-dict settings a render needs (it runs in another process). Paths are strings."""
    return {
        "tts_engines": list(settings.tts_engines), "tts_timeout": settings.tts_timeout, "fps": settings.fps,
        "anim_engine_dir": str(settings.anim_engine_dir),
        "narrate": settings.narrate_scripts, "env_file": str(settings.project_root / ".env"),
        "elevenlabs": settings.elevenlabs, "elevenlabs_voice_id": settings.elevenlabs_voice_id,
        "elevenlabs_model_id": settings.elevenlabs_model_id, "narrator_voice": settings.narrator_voice,
        "tts_cache_dir": str(Path(settings.generated_dir) / ".cache" / "tts"),
        "presenter": settings.presenter, "presenter_dir": str(settings.presenter_dir),
        "captions": settings.captions, "caption_font_size": settings.caption_font_size,
        "presenter_width_percent": settings.presenter_width_percent,
        "presenter_margin_right_percent": settings.presenter_margin_right_percent,
        "presenter_margin_bottom_percent": settings.presenter_margin_bottom_percent,
        "rhubarb_path": settings.rhubarb_path, "rhubarb_recognizer": settings.rhubarb_recognizer,
        "tools_dir": str(settings.project_root / "tools"),
    }


def _lip_sync(clips, options, exe: Path) -> list:
    """Rhubarb on every spoken clip (a few at a time), as one list of cues on the video's timeline."""
    from .narration import LEAD
    from .presenter.lipsync import mouth_cues

    spoken = [c for c in clips if c["wav"] and c["engine"] not in ("silent", "none")]
    with ThreadPoolExecutor(max_workers=3) as pool:
        parts = list(pool.map(lambda c: mouth_cues(c["wav"], c["text"], exe, options.get("rhubarb_recognizer", "pocketSphinx"),
                                                   offset=c["start"] + LEAD), spoken))
    return sorted((cue for part in parts for cue in part), key=lambda cue: cue.start)


def _write_captions(spec: Dict[str, Any], narrated, work_dir: Path, options: Dict[str, Any], with_presenter: bool):
    """(captions.ass path, summary) for the video, or None when there is nothing to caption. With a voice the
    captions follow each spoken clip; without one they follow the planned narration segments."""
    from . import captions
    from .config import settings

    project = spec["project"]
    width, height = int(project["width"]), int(project["height"])
    if narrated is not None:
        from .narration import LEAD

        clips, lead = narrated.clips, LEAD
    else:
        clips = [{"text": s.get("text", ""), "start": s.get("start", 0),
                  "seconds": max(0.0, float(s.get("duration") or 0) - 0.3)} for s in spec["narration"]["segments"]]
        lead = 0.0
    font = round(float(options.get("caption_font_size") or settings.caption_font_size) * height / 1080)
    clear = 0
    if with_presenter:  # keep the box out of the presenter's corner
        share = float(options.get("presenter_width_percent", 18)) + float(options.get("presenter_margin_right_percent", 2))
        clear = round(width * share / 100) + round(width * 0.01)
    cue_list = captions.cues(clips, lead, captions.line_chars_for(width, font, clear))
    if not cue_list:
        return None
    path = captions.write_ass(cue_list, work_dir / "captions.ass", width, height, font, clear)
    return path, {"cues": len(cue_list), "font_size": font}


def render_script(payload: Dict[str, Any], output: Path, work_dir: Path, options: Dict[str, Any],
                  progress: Callable[[Dict[str, Any]], None] = lambda p: None) -> Dict[str, Any]:
    """A script's video.json drawn by the vector animation engine, then narrated (ElevenLabs when a key
    is set, else the free voices) with a lip-synced presenter in the bottom-right corner.

    Order: speech first, so the scenes can be lengthened to fit it; then the engine draws the
    re-timed video; Rhubarb turns the speech into mouth shapes; one ffmpeg pass lays the presenter
    over the video and adds the narration."""
    from . import anim_adapter
    from .config import settings
    from .media import compose

    if options.get("anim_engine_dir"):
        settings.anim_engine_dir = Path(options["anim_engine_dir"])
    spec = payload["video_spec"]
    total = len(spec.get("scenes") or [])
    started = time.monotonic()
    work_dir.mkdir(parents=True, exist_ok=True)
    narrated = None
    rhubarb = None
    with_presenter = bool(options.get("narrate")) and bool(options.get("presenter"))
    if with_presenter:  # checked before the slow parts, so a missing tool fails fast
        from .presenter.lipsync import INSTALL_HINT, find_rhubarb

        rhubarb = find_rhubarb(options.get("rhubarb_path", ""), Path(options.get("tools_dir", "")))
        if options.get("rhubarb_path") and not rhubarb:
            raise RuntimeError(f"Rhubarb Lip Sync is not installed: {INSTALL_HINT}")
        if not (Path(options["presenter_dir"]) / "presenter.json").is_file():
            raise RuntimeError(f"No presenter artwork at {options['presenter_dir']} (presenter.json is missing)")
    if options.get("narrate"):
        from .narration import narrate

        narrated = narrate(spec, work_dir, options, progress)
        spec = narrated.spec

    progress({"stage": "rendering", "scenes_done": 0, "scenes_total": total})
    # Captions are burned in by ffmpeg after the engine draws the scenes (captions.py): large, a line or two at
    # a time, timed to the voice. The engine's own caption box (the whole narration in one small block, which
    # pushed the scene's bottom callout around) is used only when burned-in captions are switched off.
    burn = bool(options.get("captions", settings.captions))
    drawn = anim_adapter.render(spec, work_dir / "render.mp4", keep_project=work_dir / "project.json",
                                align_transitions=narrated is not None,
                                keep_clear="bottom_right" if with_presenter else "",
                                captions=narrated is None and not burn, lift_bottom=burn)
    result: Dict[str, Any] = {"renderer": "vector-anim-engine"}
    final = drawn
    subs = _write_captions(spec, narrated, work_dir, options, with_presenter) if burn else None
    if subs:
        result["captions"] = subs[1]
        subs = subs[0]
    if narrated:
        project = spec["project"]
        fps, seconds = int(project.get("fps") or 30), float(project["duration"])
        overlay, size, at = None, (0, 0), (0, 0)
        if with_presenter:
            from .presenter import lipsync, rig

            progress({"stage": "lip-sync", "scenes_done": 0, "scenes_total": total})
            cues = _lip_sync(narrated.clips, options, rhubarb)
            width = int(round(project["width"] * options["presenter_width_percent"] / 100 / 2)) * 2
            presenter = rig.Presenter(Path(options["presenter_dir"]), width)
            size = presenter.size
            at = (int(project["width"] - size[0] - project["width"] * options["presenter_margin_right_percent"] / 100),
                  int(project["height"] - size[1] - project["height"] * options["presenter_margin_bottom_percent"] / 100))
            emphasis = [seg["id"] for seg, scene in zip(spec["narration"]["segments"], spec["scenes"])
                        if any(e.get("type") == "metric" for e in scene.get("elements", []))]
            gestures = rig.plan_gestures(spec["narration"]["segments"], emphasis)
            overlay = rig.frames(presenter, seconds, fps, cues, gestures, seed=str(project.get("id", "")))
            result["presenter"] = {"artwork": presenter.manifest.get("name", ""), "size": list(size), "position": list(at),
                                   "lipsync": lipsync.version(rhubarb), "recognizer": options.get("rhubarb_recognizer"),
                                   "mouth_cues": len(cues), "gestures": [g.kind for g in gestures]}
        progress({"stage": "composing", "scenes_done": total, "scenes_total": total})
        final = compose(drawn, narrated.track, seconds, work_dir / "final.mp4", fps, overlay, size, at, captions=subs)
        result["narration"] = {
            "engine": narrated.engine, "voice": narrated.voice, "retimed_segments": narrated.retimed,
            **({"fallback": narrated.fallback} if narrated.fallback else {}),
            "segments": [{k: c.get(k) for k in ("id", "engine", "seconds", "start", "slot", "cached")} for c in narrated.clips]}

    elif subs:
        from .media import burn_captions

        progress({"stage": "composing", "scenes_done": total, "scenes_total": total})
        final = burn_captions(drawn, subs, work_dir / "final.mp4")

    output.parent.mkdir(parents=True, exist_ok=True)
    os.replace(final, output)  # atomic: the player never sees a half-written file
    duration = round(probe_duration(output), 2)
    spoken = sum(1 for c in narrated.clips if c["engine"] not in ("silent", "none")) if narrated else 0
    return {
        "video_file": output.name,
        "preview_video_url": f"/generated/{output.name}",
        "duration_seconds": duration,
        "estimated_minutes": max(1, round(duration / 60)),
        "size_bytes": output.stat().st_size,
        "narrated_scenes": spoken,
        "scenes_total": total,
        "audio_status": audio_status(spoken, total) if narrated else "No narration (captions on screen)",
        "render_status": "Preview Ready",
        "render_seconds": round(time.monotonic() - started, 1),
        **result,
    }


def run_render_job(job_id: str, db_path: str, generated_dir: str, options: Dict[str, Any]) -> str: 
    #SAM
    """Worker-process entry point: render one claimed job and record the outcome. Returns the final status."""
    store = JobStore(Path(db_path))
    job = store.get(job_id)
    work_dir = Path(generated_dir) / ".work" / job_id
    if (job["payload"] or {}).get("narrator_voice"):  # the voice the admin picked for this video
        options = {**options, "narrator_voice": job["payload"]["narrator_voice"]}
    # The admin's Stop button marks the job 'cancelled'; every stage and every external tool checks for it
    stopping.install(stopping.throttled(lambda: store.status(job_id) == "cancelled"))

    def progress(p: Dict[str, Any]) -> None:
        """Save progress, stopping here if an admin pressed Stop."""
        stopping.checkpoint()
        store.set_progress(job_id, p)

    try:
        stopping.checkpoint()  # stopped while it waited for this worker
        draw = render_script if "video_spec" in job["payload"] else render_package
        result = draw(job["payload"], Path(generated_dir) / job["output_name"], work_dir, options, progress)
        store.set_progress(job_id, {"stage": "done", "scenes_done": result["scenes_total"], "scenes_total": result["scenes_total"]})
        store.finish(job_id, "succeeded", result=result)
        return "succeeded"
    except stopping.RenderStopped:
        store.set_progress(job_id, {**(store.get(job_id) or {}).get("progress", {}), "stage": "stopped"})
        return "cancelled"  # the job row already says so (JobStore.stop)
    except Exception as exc:
        if stopping.stopped():  # a tool killed by the stop can surface as any error
            return "cancelled"
        store.finish(job_id, "failed", error=f"{exc.__class__.__name__}: {str(exc)[:1000]}")
        return "failed"
    finally:
        stopping.install(None)
        shutil.rmtree(work_dir, ignore_errors=True)
