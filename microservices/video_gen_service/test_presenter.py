"""Narration + presenter pipeline: timing, the narration track, mouth shapes, gestures, the ElevenLabs
choice, the TTS cache and the final compose. Offline: ElevenLabs is replaced by a fake that writes
local audio, and Rhubarb tests are skipped unless it is installed in tools/.

    python -m pytest microservices/video_gen_service/test_presenter.py
"""
import json
import subprocess
import sys
import wave
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from microservices.video_gen_service import anim_adapter, elevenlabs, narration, renderer  # noqa: E402
from microservices.video_gen_service.media import compose, ffmpeg_exe, probe_duration, silent_audio  # noqa: E402
from microservices.video_gen_service.presenter import lipsync, rig  # noqa: E402

ASSETS = Path(__file__).resolve().parent / "presenter" / "assets" / "default"
RHUBARB = lipsync.find_rhubarb("", PROJECT_ROOT / "tools")


def _spec(durations=(4.0, 3.0), texts=("Hello there, welcome.", "Thank you for watching.")):
    """A small video.json with one narration segment per scene."""
    segments, scenes, t = [], [], 0.0
    for i, (d, text) in enumerate(zip(durations, texts), start=1):
        segments.append({"id": f"n{i}", "text": text, "start": t, "duration": d})
        scenes.append({"id": f"scene_{i:02d}", "duration": d, "elements": [
            {"id": "title", "type": "text", "text": "Hi", "position": "bottom_right"}], "animations": []})
        t += d
    return {"version": "1.0", "project": {"id": "demo", "title": "Demo", "width": 640, "height": 360, "fps": 10, "duration": t},
            "theme": {"name": "insurance_training"}, "assets": {}, "narration": {"segments": segments}, "scenes": scenes}


def _tone(path: Path, seconds: float) -> Path:
    """Write a sine-tone WAV of the given length."""
    subprocess.run([ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"sine=frequency=220:duration={seconds}",
                    "-ac", "1", "-ar", "44100", "-c:a", "pcm_s16le", str(path)], check=True)
    return path


def _options(tmp_path, **extra):
    """Render options for the tests, with an empty .env (no ElevenLabs key)."""
    env = tmp_path / ".env"
    env.write_text("", encoding="utf-8")
    return {"tts_engines": ["silent"], "tts_timeout": 10, "env_file": str(env), "elevenlabs": "auto",
            "elevenlabs_voice_id": "voice-x", "elevenlabs_model_id": "eleven_multilingual_v2",
            "narrator_voice": "indian", "tts_cache_dir": str(tmp_path / "cache"), **extra}


@pytest.fixture(autouse=True)
def no_key_in_environment(monkeypatch):
    """Remove any ElevenLabs key from the environment for each test."""
    for name in elevenlabs.KEY_NAMES:
        monkeypatch.delenv(name, raising=False)


# ── timing ──

def test_fit_timeline_lengthens_only_scenes_whose_speech_does_not_fit():
    """Only scenes whose speech is too long for them are lengthened."""
    spec = _spec((4.0, 3.0, 5.0), ("a", "b", "c"))
    fitted, retimed = narration.fit_timeline(spec, [2.0, 3.1, 0.0])
    segs = fitted["narration"]["segments"]
    assert retimed == ["n2"]
    assert [s["duration"] for s in segs] == [4.0, 4.0, 5.0], "0.25 + 3.1 + 0.35 = 3.7, rounded up to 4.0"
    assert [s["start"] for s in segs] == [0.0, 4.0, 8.0]
    assert [s["duration"] for s in fitted["scenes"]] == [4.0, 4.0, 5.0] and fitted["project"]["duration"] == 13.0
    assert spec["narration"]["segments"][1]["duration"] == 3.0, "the input spec is left alone"


def test_fit_timeline_needs_one_segment_per_scene():
    """Re-timing needs exactly one narration segment per scene."""
    spec = _spec()
    spec["scenes"].pop()
    with pytest.raises(ValueError, match="pair up"):
        narration.fit_timeline(spec, [1.0, 1.0])


def test_the_track_places_each_clip_at_its_scene_start_plus_the_lead(tmp_path):
    """Each clip starts at its scene's start plus the lead-in."""
    a, b = _tone(tmp_path / "a.wav", 1.0), _tone(tmp_path / "b.wav", 0.5)
    track = narration.build_track([{"wav": a, "start": 0.0, "slot": 2.0}, {"wav": b, "start": 2.0, "slot": 1.5}],
                                  3.5, tmp_path / "track.wav")
    with wave.open(str(track)) as w:
        rate, data = w.getframerate(), w.readframes(w.getnframes())
        assert w.getnframes() == int(3.5 * rate)
    loud = [i for i in range(0, len(data) // 2, rate // 100) if abs(int.from_bytes(data[2 * i: 2 * i + 2], "little", signed=True)) > 500]
    first, last = loud[0] / rate, loud[-1] / rate
    assert abs(first - narration.LEAD) < 0.03 and abs(last - (2.0 + narration.LEAD + 0.5)) < 0.05


def test_aligned_transitions_start_every_scene_where_video_json_puts_it():
    """Transitions are aligned so every scene starts where video.json says."""
    spec = _spec((4.0, 3.0, 2.0), ("a", "b", "c"))
    plain = anim_adapter.to_engine_project(spec)
    aligned = anim_adapter.to_engine_project(spec, align_transitions=True, keep_clear="bottom_right")
    assert [s["duration"] for s in plain["scenes"]] == [4.0, 3.0, 2.0]
    assert [s["duration"] for s in aligned["scenes"]] == [4.4, 3.4, 2.0]
    # the engine starts scene k at sum(previous durations - fade): with the padding that is sum(video.json durations)
    starts, t = [], 0.0
    for s in aligned["scenes"]:
        starts.append(round(t, 3))
        t += s["duration"] - (s.get("transition") or {}).get("duration", 0)
    assert starts == [0.0, 4.0, 7.0]
    title = [e for e in aligned["scenes"][0]["elements"] if e["id"] == "title"][0]
    assert title["position"] == "center_right", "the presenter's corner is kept clear"


# ── presenter ──

def test_gestures_greet_explain_emphasise_and_close():
    """The presenter greets, explains, emphasises and closes at the right scenes."""
    segs = [{"id": "n1", "start": 0, "duration": 4}, {"id": "n2", "start": 4, "duration": 4},
            {"id": "n3", "start": 8, "duration": 4}, {"id": "n4", "start": 12, "duration": 4, "animation": "idle"},
            {"id": "n5", "start": 16, "duration": 4}]
    gestures = rig.plan_gestures(segs, emphasis_ids=["n3"])
    assert [g.kind for g in gestures] == ["greeting", "explaining", "emphasis", "closing"]
    assert gestures[0].start == 0.3 and gestures[-1].start + gestures[-1].seconds <= 20 - 0.4 + 1e-6
    assert all(g.start + g.seconds <= s["start"] + s["duration"] for g, s in zip(gestures[:3], segs))


def test_frames_follow_the_cues_and_are_the_same_on_every_render():
    """Frames follow the mouth cues and are identical on every render."""
    presenter = rig.Presenter(ASSETS, 200)
    assert presenter.size[0] == 200 and presenter.size[1] == 220
    cues = [rig.Cue(0.0, 0.5, "X"), rig.Cue(0.5, 1.0, "D")]
    one = [f.tobytes() for f in rig.frames(presenter, 1.0, 10, cues, [], seed="s")]
    two = [f.tobytes() for f in rig.frames(presenter, 1.0, 10, cues, [], seed="s")]
    assert len(one) == 10 and one == two
    rest = presenter.frame(0.0, "X", "open", None)
    open_wide = presenter.frame(0.0, "D", "open", None)
    assert rest.tobytes() != open_wide.tobytes()
    assert rest.getpixel((0, 0))[3] == 0, "transparent around the presenter"


def test_mouth_map_falls_back_to_rest_for_missing_sprites(tmp_path):
    """A mouth shape with no image falls back to the resting mouth."""
    for f in ASSETS.iterdir():
        (tmp_path / f.name).write_bytes(f.read_bytes())
    manifest = json.loads((tmp_path / "presenter.json").read_text())
    manifest["mouths"] = {k: v for k, v in manifest["mouths"].items() if k in "ABCX"}
    manifest["mouth_map"] = {"D": "C", "E": "C"}
    (tmp_path / "presenter.json").write_text(json.dumps(manifest))
    presenter = rig.Presenter(tmp_path, 120)
    assert presenter.mouth_for("D") == "C" and presenter.mouth_for("H") == "X" and presenter.mouth_for("A") == "A"


# ── narration engine choice and cache ──

def test_the_key_is_read_on_every_run_from_env_then_dotenv(tmp_path, monkeypatch):
    """The ElevenLabs key is read fresh each run, from the environment then .env."""
    env = tmp_path / ".env"
    assert elevenlabs.current_key(env) == ""
    env.write_text("TRAINING_ELEVENLABS_API_KEY=from-file\n", encoding="utf-8")
    assert elevenlabs.current_key(env) == "from-file"
    monkeypatch.setenv("VIDEO_ELEVENLABS_API_KEY", "from-env")
    assert elevenlabs.current_key(env) == "from-env"


def _fake_eleven(calls, fail=False):
    """A fake ElevenLabs synthesize that records calls and can fail."""
    def synthesize(text, out_mp3, key, voice_id, model_id, voice_settings=None, timeout=60):
        """Record the call, then fail or write a tone in place of speech."""
        calls.append((text, key, voice_id))
        if fail:
            raise elevenlabs.ElevenLabsError("ElevenLabs rate limit or quota reached (quota_exceeded)")
        silent_audio(out_mp3.with_suffix(".m4a"), 1.2).replace(out_mp3)
        return {}
    return synthesize


def test_with_a_key_elevenlabs_is_the_only_voice_and_its_clips_are_cached(tmp_path, monkeypatch):
    """With a key, ElevenLabs voices every scene and its clips are cached."""
    calls = []
    monkeypatch.setattr(elevenlabs, "synthesize", _fake_eleven(calls))
    options = _options(tmp_path)
    Path(options["env_file"]).write_text("VIDEO_ELEVENLABS_API_KEY=k-123\n", encoding="utf-8")
    first = narration.narrate(_spec(), tmp_path / "w1", options)
    assert first.engine == "elevenlabs" and [c["engine"] for c in first.clips] == ["elevenlabs", "elevenlabs"]
    assert [c["cached"] for c in first.clips] == [False, False] and {c[1:] for c in calls} == {("k-123", "voice-x")}
    again = narration.narrate(_spec(), tmp_path / "w2", options)
    assert len(calls) == 2 and [c["cached"] for c in again.clips] == [True, True], "no second request for the same text"
    assert abs(probe_duration(again.track) - again.spec["project"]["duration"]) < 0.05


def test_an_elevenlabs_failure_narrates_the_whole_video_with_the_free_voice(tmp_path, monkeypatch):
    # Out of credits partway: the video is not failed, and it does not mix voices either
    """If ElevenLabs fails partway, the whole video uses the free voice instead."""
    monkeypatch.setattr(elevenlabs, "synthesize", _fake_eleven([], fail=True))
    options = _options(tmp_path)
    Path(options["env_file"]).write_text("VIDEO_ELEVENLABS_API_KEY=k-123\n", encoding="utf-8")
    result = narration.narrate(_spec(), tmp_path / "w", options)
    assert result.engine == "free" and [c["engine"] for c in result.clips] == ["silent", "silent"]
    assert "quota" in result.fallback


def test_without_a_key_the_free_engines_narrate(tmp_path, monkeypatch):
    """Without a key, the free voices narrate and ElevenLabs is never called."""
    monkeypatch.setattr(elevenlabs, "synthesize", lambda *a, **k: pytest.fail("ElevenLabs must not be called"))
    result = narration.narrate(_spec(), tmp_path / "w", _options(tmp_path))
    assert result.engine == "free" and [c["engine"] for c in result.clips] == ["silent", "silent"]
    assert narration.narrate(_spec(), tmp_path / "w", _options(tmp_path, elevenlabs="off")).engine == "free"


def test_elevenlabs_errors_are_explained(monkeypatch):
    """ElevenLabs errors are turned into readable messages."""
    import httpx

    def reply(status, body):
        """A fake ElevenLabs response with this status and body."""
        return lambda *a, **k: httpx.Response(status, json=body, request=httpx.Request("POST", "https://x"))
    monkeypatch.setattr(httpx, "request", reply(401, {"detail": {"status": "invalid_api_key", "message": "Invalid API key"}}))
    with pytest.raises(elevenlabs.ElevenLabsError, match="rejected the API key.*Invalid API key"):
        elevenlabs._request("GET", "https://x", "k", 5)
    monkeypatch.setattr(httpx, "request", reply(422, {"detail": "bad voice"}))
    with pytest.raises(elevenlabs.ElevenLabsError, match="HTTP 422"):
        elevenlabs._request("GET", "https://x", "k", 5)


# ── compose and lip-sync ──

def test_compose_overlays_the_presenter_and_adds_the_narration(tmp_path):
    """The final video has the presenter overlaid and the narration track."""
    video = tmp_path / "v.mp4"
    subprocess.run([ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=black:s=640x360:r=10:d=3",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(video)], check=True)
    audio = _tone(tmp_path / "a.wav", 2.0)
    presenter = rig.Presenter(ASSETS, 160)
    frames = rig.frames(presenter, 2.0, 10, [rig.Cue(0.2, 1.8, "C")], [], seed="t")
    out = compose(video, audio, 2.0, tmp_path / "out.mp4", 10, frames, presenter.size, (640 - 160 - 10, 360 - presenter.size[1]))
    streams = subprocess.run([ffmpeg_exe(), "-i", str(out)], capture_output=True, text=True).stderr
    assert "Video: h264" in streams and "Audio: aac" in streams
    assert abs(probe_duration(out) - 2.0) < 0.15
    still = tmp_path / "still.png"
    subprocess.run([ffmpeg_exe(), "-y", "-loglevel", "error", "-ss", "1", "-i", str(out), "-frames:v", "1", str(still)], check=True)
    from PIL import Image
    image = Image.open(still).convert("RGB")
    assert sum(image.getpixel((560, 300))) > 150, "the presenter is drawn in the bottom-right corner"
    assert sum(image.getpixel((40, 40))) < 30, "the rest of the video is untouched"


def test_a_missing_rhubarb_fails_before_the_slow_render(tmp_path, monkeypatch):
    """A missing Rhubarb fails the job before the slow engine render starts."""
    monkeypatch.setattr(anim_adapter, "render", lambda *a, **k: pytest.fail("the engine must not run"))
    options = {**_options(tmp_path), "narrate": True, "presenter": True, "rhubarb_path": str(tmp_path / "nope.exe"),
               "presenter_dir": str(ASSETS), "tools_dir": str(tmp_path)}
    with pytest.raises(RuntimeError, match="Rhubarb Lip Sync is not installed.*rhubarb-lip-sync/releases"):
        renderer.render_script({"video_spec": _spec()}, tmp_path / "o.mp4", tmp_path / "w", options)


@pytest.mark.skipif(not RHUBARB, reason="Rhubarb Lip Sync is not installed (tools/)")
def test_rhubarb_cues_cover_the_clip_and_are_shifted_onto_the_timeline(tmp_path):
    """Rhubarb's mouth cues cover the clip and are moved to its place in the video."""
    clip = _tone(tmp_path / "a.wav", 1.5)
    cues = lipsync.mouth_cues(clip, "Hello there.", RHUBARB, offset=10.0)
    assert cues and cues[0].start == 10.0 and abs(cues[-1].end - 11.5) < 0.1
    assert all(c.shape in "ABCDEFGHX" for c in cues)
    with pytest.raises(lipsync.LipSyncError, match="recognizer"):
        lipsync.mouth_cues(clip, "", RHUBARB, recognizer="whisper")
