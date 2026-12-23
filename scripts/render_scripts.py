"""Render video.json files to MP4s: the animation engine draws them, then each is narrated (ElevenLabs
when a key is set, else the free voices) with the lip-synced presenter in the bottom-right corner.

Each m{m}-v{v}.video.json gets, next to it, m{m}-v{v}.mp4 and the engine project it was drawn
from (m{m}-v{v}.anim.json). Videos that already have an MP4 are skipped unless --force.

    python scripts/render_scripts.py uploads/video_scripts/<pdf>/<document>/<course>
    python scripts/render_scripts.py Sample_video.json --out OUTPUT/sample-presenter.mp4
    python scripts/render_scripts.py <folder> --force --silent    # captions only, as before
"""
import argparse
import json
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def load_spec(path: Path) -> dict:
    """A video.json, also when it is wrapped in a Markdown code fence (as the samples are)."""
    text = path.read_text(encoding="utf-8").strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1].rsplit("```", 1)[0]
    return json.loads(text)


def main() -> int:
    """Render one video.json, or a folder of them, into MP4s."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("path", type=Path, help="a folder of *.video.json, or one video.json file")
    parser.add_argument("--out", type=Path, help="output MP4 (one file only)")
    parser.add_argument("--force", action="store_true", help="render again even if the MP4 exists")
    parser.add_argument("--silent", action="store_true", help="no narration or presenter (captions only)")
    parser.add_argument("--no-presenter", action="store_true", help="narration, but no presenter")
    parser.add_argument("--debug", action="store_true", help="keep the work folder (audio, cues, engine output)")
    args = parser.parse_args()

    from microservices.video_gen_service import anim_adapter
    from microservices.video_gen_service.config import settings
    from microservices.video_gen_service.renderer import render_options, render_script

    if not anim_adapter.available():
        print(f"The engine is not ready at {anim_adapter.engine_dir()}: run `npm install` there.")
        return 1
    specs = [args.path] if args.path.is_file() else sorted(args.path.glob("*.video.json"))
    if not specs:
        print(f"No *.video.json in {args.path}")
        return 1
    if args.out and len(specs) > 1:
        print("--out works with one video.json only")
        return 1
    options = render_options(settings)
    options["narrate"] = not args.silent
    options["presenter"] = not (args.silent or args.no_presenter)
    failed = 0
    for spec in specs:
        stem = spec.name.split(".")[0]
        out = (args.out or spec.with_name(f"{stem}.mp4")).resolve()
        if out.exists() and not args.force:
            print(f"  {stem}: already rendered ({out})")
            continue
        work = settings.generated_dir / ".work" / f"cli-{stem}-{int(time.time())}"
        started = time.monotonic()
        try:
            result = render_script({"video_spec": load_spec(spec)}, out, work, options,
                                   lambda p: print(f"    {p['stage']} {p['scenes_done']}/{p['scenes_total']}", flush=True))
            shutil.copyfile(work / "project.json", out.with_name(f"{stem}.anim.json"))
            narration = result.get("narration", {})
            print(f"  {stem}: {out} ({result['size_bytes'] // 1024} KB, {result['duration_seconds']} s) in "
                  f"{time.monotonic() - started:.0f} s | voice: {narration.get('engine', 'none')} {narration.get('voice', '')} | "
                  f"{result['audio_status']}", flush=True)
            if narration.get("retimed_segments"):
                print(f"    lengthened to fit the speech: {', '.join(narration['retimed_segments'])}")
        except Exception as exc:  # report and go on to the next video
            failed += 1
            print(f"  {stem}: FAILED - {exc.__class__.__name__}: {exc}", flush=True)
        finally:
            if args.debug:
                print(f"    work folder kept: {work}")
            else:
                shutil.rmtree(work, ignore_errors=True)
    print(f"Done: {len(specs) - failed} of {len(specs)} rendered")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
