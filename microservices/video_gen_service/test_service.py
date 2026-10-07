"""video-gen-service verification suite.

Offline by default: narration uses the 'silent' engine and the LLM is disabled (or
replaced by a scripted fake). Rendering is real: worker processes, ffmpeg and the
job queue all run, against temporary storage only.

    python -m pytest microservices/video_gen_service/test_service.py
"""
import json
import os
import sqlite3
import sys
import time
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from microservices.grounding import llm as grounding_llm
from microservices.pdf_service import storage as pdf_storage
from microservices.pdf_service.config import settings as pdf_settings
from microservices.pdf_service.main import app as pdf_app
from microservices.common.service_auth import internal_headers  # noqa: E402
from microservices.video_gen_service import main as video_main
from microservices.video_gen_service.config import settings
from microservices.video_gen_service.jobs import JobStore
from microservices.video_gen_service.media import probe_duration
from microservices.video_gen_service.tts import synthesize

BROCHURE = PROJECT_ROOT / "uploads" / "promise4future-product-brochure-1.pdf"


def _package(title="Grace period basics", scenes=2):
    return {"title": title, "voice": "indian", "scenes": [
        {"title": f"Scene {i}", "voiceover": f"Scene {i}. The grace period is 30 days for annual mode premiums. "
                                             "Explain it clearly to the customer."} for i in range(1, scenes + 1)]}


def _legacy_db(path: Path) -> Path:
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE learning_assets (id INTEGER PRIMARY KEY, asset_type TEXT, body TEXT)")
    conn.executemany("INSERT INTO learning_assets VALUES (?, 'video_package', ?)", [
        (40, json.dumps(_package("Legacy module", 1))),        # missing MP4 -> re-rendered
        (42, json.dumps({"title": "Broken", "scenes": []})),    # no scenes -> invalid
        (44, json.dumps(_package("Already rendered", 1))),      # MP4 present -> skipped
    ])
    conn.commit()
    conn.close()
    return path


@pytest.fixture(scope="module")
def ctx(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("video")
    settings.db_path = tmp / "video_service.db"
    settings.generated_dir = tmp / "generated"
    settings.generated_dir.mkdir()
    settings.legacy_db_path = _legacy_db(tmp / "training.db")
    settings.tts_engines = ["silent"]
    settings.llm_enabled = False
    (settings.generated_dir / "asset-44-preview.mp4").write_bytes(b"existing")

    pdf_settings.upload_dir = tmp / "uploads"
    pdf_settings.upload_dir.mkdir()
    pdf_storage.DB_FILE = tmp / "pdf_service.db"
    pdf_storage.init_db()
    video_main.pdf_transport = httpx.ASGITransport(app=pdf_app)
    upload = TestClient(pdf_app, headers=internal_headers()).post("/documents/upload", files={
        "file": (BROCHURE.name, BROCHURE.read_bytes(), "application/pdf")})
    assert upload.status_code == 201, upload.text

    with TestClient(video_main.app, headers=internal_headers()) as client:
        yield {"client": client, "tmp": tmp, "doc": upload.json()["document_id"]}
    video_main.pdf_transport = None


def wait_for(client, job_id, timeout=120):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        job = client.get(f"/jobs/{job_id}").json()
        if job["status"] in ("succeeded", "failed", "cancelled"):
            return job
        time.sleep(0.3)
    raise AssertionError(f"job {job_id} did not finish in {timeout}s: {job}")


def test_health(ctx):
    data = ctx["client"].get("/health").json()
    assert data["ffmpeg_available"] and data["worker_running"] and data["pdf_service_reachable"]


def test_render_is_queued_not_blocking(ctx):
    client = ctx["client"]
    started = time.monotonic()
    res = client.post("/videos/render", json={"package": _package(scenes=3)})
    assert res.status_code == 202, res.text
    assert time.monotonic() - started < 2, "render request must return before the video is made"
    accepted = res.json()

    started = time.monotonic()
    assert client.get("/health").status_code == 200
    assert time.monotonic() - started < 2, "the API must stay responsive while a render runs"

    job = wait_for(client, accepted["job_id"])
    assert job["status"] == "succeeded", job["error"]
    result = job["result"]
    assert result["scenes_total"] == 3 and result["narrated_scenes"] == 0
    assert result["audio_status"] == "No TTS voice"  # BUG-05: silence is reported, not hidden
    assert all(s["tts_engine"] == "silent" for s in result["scenes"])
    video = settings.generated_dir / result["video_file"]
    assert abs(probe_duration(video) - result["duration_seconds"]) < 1.5
    assert not (settings.generated_dir / ".work" / job["id"]).exists(), "work files are cleaned up"

    streamed = client.get(accepted["video_url"])
    assert streamed.status_code == 200 and streamed.headers["content-type"] == "video/mp4"
    assert len(streamed.content) == video.stat().st_size


def test_asset_renders_use_the_monoliths_url_and_are_not_duplicated(ctx):
    client = ctx["client"]
    first = client.post("/videos/render", json={"package": _package(), "asset_id": 901}).json()
    second = client.post("/videos/render", json={"package": _package(), "asset_id": 901}).json()
    assert first["output_name"] == "asset-901-preview.mp4"
    assert second["job_id"] == first["job_id"] and second["reused_existing_job"]
    job = wait_for(client, first["job_id"])
    assert job["result"]["preview_video_url"] == "/generated/asset-901-preview.mp4"


def test_cancel_only_queued_jobs(ctx):
    client = ctx["client"]
    running = client.post("/videos/render", json={"package": _package(scenes=4)}).json()
    queued = client.post("/videos/render", json={"package": _package(scenes=1)}).json()
    assert client.post(f"/jobs/{queued['job_id']}/cancel").json()["status"] == "cancelled"
    done = wait_for(client, running["job_id"])
    assert client.post(f"/jobs/{done['id']}/cancel").status_code == 409
    assert client.get(f"/jobs/{queued['job_id']}").json()["status"] == "cancelled"


def test_bad_requests(ctx):
    client = ctx["client"]
    assert client.post("/videos/render", json={"package": {"title": "x", "scenes": []}}).status_code == 422
    assert client.post("/videos/render", json={"package": _package(), "output_name": "../escape.mp4"}).status_code == 422
    assert client.get("/videos/..%2Ftraining.db").status_code == 404
    assert client.get("/videos/never-made.mp4").status_code == 404
    assert client.get("/jobs/nope").status_code == 404


def test_interrupted_jobs_are_requeued(ctx):
    store = JobStore(ctx["tmp"] / "requeue.db")
    store.init()
    job = store.create(_package(), None, None)
    assert store.claim_next()["id"] == job["id"]
    assert store.requeue_interrupted() == 1 and store.get(job["id"])["status"] == "queued"
    for _ in range(3):  # a job that keeps killing the worker is eventually given up
        store.claim_next()
        store.requeue_interrupted()
    assert store.get(job["id"])["status"] == "failed"


def test_template_script_is_grounded(ctx):
    res = ctx["client"].post("/scripts/generate", json={
        "document_id": ctx["doc"], "topic": "grace period", "engine": "template", "render": True, "asset_id": 902})
    assert res.status_code == 200, res.text
    data = res.json()
    module = data["module"]
    assert data["engine_used"] == "template" and module["title"] == "Grace Period"
    assert any("15 days" in p for p in module["talking_points"])
    assert module["sources"] and all(s["page_number"] for s in module["sources"])
    assert module["objections"] == []  # never invented offline
    assert "## Sources" in data["trainer_script"]
    assert data["package"]["format"] == "training_video_package_v1" and len(data["package"]["scenes"]) >= 3
    job = wait_for(ctx["client"], data["render"]["job_id"])
    assert job["status"] == "succeeded" and job["output_name"] == "asset-902-preview.mp4"


def test_unknown_topic_is_refused(ctx):
    res = ctx["client"].post("/scripts/generate", json={"document_id": ctx["doc"], "topic": "zebra crossings", "engine": "template"})
    assert res.status_code == 422


def test_llm_engine_reports_outage_and_auto_falls_back(ctx):
    client = ctx["client"]
    assert client.post("/scripts/generate", json={"document_id": ctx["doc"], "topic": "grace period", "engine": "llm"}).status_code == 503
    auto = client.post("/scripts/generate", json={"document_id": ctx["doc"], "topic": "grace period"}).json()
    assert auto["engine_used"] == "template" and auto["warnings"]


def _with_fake_model(reply: dict):
    async def fake(cfg, system, prompt, temperature=0.3):
        return json.dumps(reply)
    original, settings.llm_enabled = grounding_llm.complete, True
    grounding_llm.complete = fake
    return original


def _brochure_on(ctx, word: str, words: int = 140) -> str:
    """Narration made of the brochure's own text about a topic: what a faithful draft looks like."""
    chunks = TestClient(pdf_app, headers=internal_headers()).get(f"/documents/{ctx['doc']}/chunks",
                                                                 params={"limit": 500}).json()
    text = " ".join(c["content"] for c in chunks if word in c["content"].lower())
    start = text.lower().index(word)
    return " ".join(text[start:].split()[:words])


def test_llm_script_is_checked_for_invented_figures(ctx):
    client = ctx["client"]
    body = {"document_id": ctx["doc"], "topic": "grace period"}
    grounded = {"title": "Grace Period", "objective": "Explain the grace period.",
                "script": _brochure_on(ctx, "grace period"),
                "talking_points": ["15 days for monthly mode", "30 days for all other modes"],
                "key_takeaways": ["Cover continues during the grace period"], "summary_notes": "Pay within the grace period.",
                "objections": [{"objection": "What if I miss a payment?", "rebuttal": "You have a grace period."}],
                "compliance": "Disclose the lapse rules.", "sources": ["P1"]}
    original = _with_fake_model(grounded)
    try:
        ok = client.post("/scripts/generate", json=body).json()
        invented = _with_fake_model({**grounded, "script": grounded["script"] + " The grace period is 45 days and the bonus is Rs. 99,999."})
        fallback = client.post("/scripts/generate", json=body).json()
    finally:
        grounding_llm.complete, settings.llm_enabled = original, False
    assert ok["engine_used"] == "llm" and ok["module"]["objections"]
    assert fallback["engine_used"] == "template"
    assert any("not in the document" in w for w in fallback["warnings"])


def test_llm_script_must_be_a_grounded_module_on_the_topic(ctx):
    """BUG-31: a small model's drafts were accepted while off-topic, vague or about "the script" itself."""
    client = ctx["client"]
    body = {"document_id": ctx["doc"], "topic": "grace period"}
    good = _brochure_on(ctx, "grace period")
    base = {"title": "Grace Period", "objective": "Explain the grace period.", "talking_points": [], "key_takeaways": [],
            "summary_notes": "", "objections": [], "compliance": "", "sources": ["P1"]}
    vague = ("The grace period is a time when the policyholder feels a sense of comfort and security. It is designed to "
             "give peace of mind against unexpected worries, so that families can relax and plan happily for tomorrow. ") * 4
    cases = {
        "too short": "The grace period lets you pay late without losing cover.",
        "not about": _brochure_on(ctx, "suicide"),
        "describes the script": good + " The script includes a detailed explanation of the key points to remember.",
        "sentences are supported": vague,
    }
    original = _with_fake_model({**base, "script": good})
    try:
        accepted = client.post("/scripts/generate", json=body).json()
        results = {}
        for reason, script in cases.items():
            _with_fake_model({**base, "script": script})
            results[reason] = client.post("/scripts/generate", json=body).json()
    finally:
        grounding_llm.complete, settings.llm_enabled = original, False
    assert accepted["engine_used"] == "llm", accepted["warnings"]
    for reason, result in results.items():
        assert result["engine_used"] == "template", reason
        assert any(reason in w for w in result["warnings"]), (reason, result["warnings"])


def test_legacy_rerender_restores_missing_videos(ctx):
    client = ctx["client"]
    dry = client.post("/admin/rerender-legacy", json={"dry_run": True}).json()
    assert [q["asset_id"] for q in dry["queued"]] == [40] and dry["skipped_existing"] == [44] and dry["invalid"] == [42]
    real = client.post("/admin/rerender-legacy", json={}).json()
    job = wait_for(client, real["queued"][0]["job_id"])
    assert job["status"] == "succeeded"
    assert (settings.generated_dir / "asset-40-preview.mp4").is_file()
    again = client.post("/admin/rerender-legacy", json={}).json()
    assert again["queued"] == [] and 40 in again["skipped_existing"]


def test_tts_falls_back_to_silence_and_never_fails(ctx):
    audio, engine, errors = synthesize("A short narration line for the scene.", ctx["tmp"] / "fallback",
                                       "indian", ["no-such-engine"], 10)
    assert engine == "silent" and probe_duration(audio) >= 3


@pytest.mark.skipif(os.name != "nt", reason="Windows speech only")
def test_windows_speech_does_not_execute_narration(ctx):
    marker = ctx["tmp"] / "pwned.txt"
    text = f'Grace period is 30 days. "$(New-Item -ItemType File -Path \'{marker}\')" end.'
    audio, engine, _ = synthesize(text, ctx["tmp"] / "sapi", "indian", ["sapi", "silent"], 60)
    assert not marker.exists()
    assert engine in ("sapi", "silent")


def test_only_the_gateway_may_call(ctx):
    """SEC-13: this service used to answer anyone on the machine, with CORS open to every origin."""
    bare = TestClient(video_main.app)
    assert bare.get("/health").status_code == 200
    assert bare.get("/jobs").status_code == 401
    assert bare.get("/jobs", headers={"X-Internal-Token": "guess"}).status_code == 401
    assert "access-control-allow-origin" not in bare.get("/health", headers={"Origin": "https://evil.example"}).headers
