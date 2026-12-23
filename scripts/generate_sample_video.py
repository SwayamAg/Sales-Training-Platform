"""Runs the full video generation pipeline on Sample_video.json:
- TTS narration synthesis (Edge-TTS / Windows SAPI)
- Vector animation rendering via Remotion
- Presenter avatar overlay with audio-driven mouth lip sync, breathing, blinking, and arm gestures
- Final composition to output/Sample_video_test.mp4
"""
import json
import os
import sys
import time
from pathlib import Path

# Setup paths
REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "microservices"))

# Ensure nodejs is in PATH
NODE_PATH = r"C:\Program Files\nodejs"
if os.path.isdir(NODE_PATH) and NODE_PATH not in os.environ.get("PATH", ""):
    os.environ["PATH"] = f"{NODE_PATH};{os.environ.get('PATH', '')}"

from video_gen_service.config import settings
from video_gen_service.renderer import render_options, render_script


def main():
    """Render Sample_video.json into an MP4 with the video service's renderer."""
    sample_file = REPO_ROOT / "Sample_video.json"
    if not sample_file.is_file():
        print(f"Error: {sample_file} not found")
        sys.exit(1)

    print(f"Loading {sample_file}...")
    with open(sample_file, "r", encoding="utf-8") as f:
        video_spec = json.load(f)

    # Output paths
    output_mp4 = REPO_ROOT / "vector-anim-engine" / "vector-anim-engine" / "output" / "Sample_video_test.mp4"
    work_dir = REPO_ROOT / "vector-anim-engine" / "vector-anim-engine" / "output" / ".work"
    output_mp4.parent.mkdir(parents=True, exist_ok=True)
    work_dir.mkdir(parents=True, exist_ok=True)

    # Configure options
    options = render_options(settings)
    options["narrate"] = True
    options["presenter"] = True
    options["tts_engines"] = ["edge", "sapi", "silent"]
    options["narrator_voice"] = "indian"
    options["presenter_width_percent"] = 20.0
    options["presenter_margin_right_percent"] = 2.0
    options["presenter_margin_bottom_percent"] = 0.0

    print("Pipeline Configuration:")
    print(f"  - Narrate: {options['narrate']}")
    print(f"  - Presenter: {options['presenter']}")
    print(f"  - TTS Engines: {options['tts_engines']}")
    print(f"  - Output Target: {output_mp4}")
    print("\nStarting video render pipeline...")

    def on_progress(p):
        """Print the render's progress."""
        stage = p.get("stage", "working")
        done = p.get("scenes_done", 0)
        total = p.get("scenes_total", 0)
        print(f"  [Progress] Stage: {stage:<12} Scenes: {done}/{total}")

    started = time.monotonic()
    result = render_script(
        payload={"video_spec": video_spec},
        output=output_mp4,
        work_dir=work_dir,
        options=options,
        progress=on_progress,
    )

    elapsed = round(time.monotonic() - started, 1)
    print("\nRender Complete!")
    print(f"  - Video File: {result.get('video_file')}")
    print(f"  - Duration: {result.get('duration_seconds')}s")
    print(f"  - Audio Status: {result.get('audio_status')}")
    print(f"  - Presenter: {result.get('presenter')}")
    print(f"  - Total Elapsed: {elapsed}s")


if __name__ == "__main__":
    main()
