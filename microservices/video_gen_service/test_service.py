"""video-gen-service verification suite.

Offline by default: narration uses the 'silent' engine and the LLM is disabled (or
replaced by a scripted fake). Rendering is real: worker processes, ffmpeg and the
job queue all run, against temporary storage only.

    python -m pytest microservices/video_gen_service/test_service.py
"""
import asyncio
import json
import os
import re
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

# keyword-only search: these suites test their own service, not pdf-service's embedding models
pdf_settings.embedding_model = pdf_settings.reranker_model = ""
from microservices.common.service_auth import internal_headers  # noqa: E402
from microservices.video_gen_service import main as video_main
from microservices.video_gen_service.config import settings
from microservices.video_gen_service.jobs import JobStore
from microservices.video_gen_service.media import probe_duration
from microservices.video_gen_service.tts import synthesize

BROCHURE = PROJECT_ROOT / "uploads" / "promise4future-product-brochure-1.pdf"


def _package(title="Grace period basics", scenes=2):
    """A simple video package with the given number of scenes."""
    return {"title": title, "voice": "indian", "scenes": [
        {"title": f"Scene {i}", "voiceover": f"Scene {i}. The grace period is 30 days for annual mode premiums. "
                                             "Explain it clearly to the customer."} for i in range(1, scenes + 1)]}


def _legacy_db(path: Path) -> Path:
    """Create a small monolith database with old video assets."""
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
    """Start video-gen-service and pdf-service on temporary storage, with a sample document uploaded."""
    tmp = tmp_path_factory.mktemp("video")
    settings.db_path = tmp / "video_service.db"
    settings.generated_dir = tmp / "generated"
    settings.generated_dir.mkdir()
    settings.legacy_db_path = _legacy_db(tmp / "training.db")
    settings.tts_engines = ["silent"]
    settings.elevenlabs = "off"  # never spend credits in tests, even with a key in .env
    settings.llm_enabled = False
    settings.scripts_dir = tmp / "scripts"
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
    """Poll a render job until it ends and return it; fail after timeout seconds."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        job = client.get(f"/jobs/{job_id}").json()
        if job["status"] in ("succeeded", "failed", "cancelled"):
            return job
        time.sleep(0.3)
    raise AssertionError(f"job {job_id} did not finish in {timeout}s: {job}")


def test_new_renders_go_to_output_and_older_ones_are_still_served(ctx, monkeypatch):
    """New renders go to OUTPUT/ and older ones in generated/ are still served."""
    output = ctx["tmp"] / "OUTPUT"
    monkeypatch.setattr(settings, "generated_dir", output)
    assert settings.media_dirs == [output, ctx["tmp"] / "generated"]
    (ctx["tmp"] / "generated" / "asset-5001-preview.mp4").write_bytes(b"old render")
    res = ctx["client"].get("/videos/asset-5001-preview.mp4")
    assert res.status_code == 200 and res.content == b"old render"
    output.mkdir(exist_ok=True)
    (output / "asset-5001-preview.mp4").write_bytes(b"new render")
    assert ctx["client"].get("/videos/asset-5001-preview.mp4").content == b"new render", "OUTPUT/ wins"
    assert ctx["client"].get("/videos/asset-5002-preview.mp4").status_code == 404


def test_health(ctx):
    """The health check reports ffmpeg, the worker and pdf-service as up."""
    data = ctx["client"].get("/health").json()
    assert data["ffmpeg_available"] and data["worker_running"] and data["pdf_service_reachable"]


def test_render_is_queued_not_blocking(ctx):
    """A render request returns at once and the job finishes in the background."""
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
    """Asset renders use the monolith's file name and are not queued twice."""
    client = ctx["client"]
    first = client.post("/videos/render", json={"package": _package(), "asset_id": 901}).json()
    second = client.post("/videos/render", json={"package": _package(), "asset_id": 901}).json()
    assert first["output_name"] == "asset-901-preview.mp4"
    assert second["job_id"] == first["job_id"] and second["reused_existing_job"]
    job = wait_for(client, first["job_id"])
    assert job["result"]["preview_video_url"] == "/generated/asset-901-preview.mp4"


def test_cancel_only_queued_jobs(ctx):
    """Jobs can be stopped while queued or running, not after they end."""
    client = ctx["client"]
    running = client.post("/videos/render", json={"package": _package(scenes=4)}).json()
    queued = client.post("/videos/render", json={"package": _package(scenes=1)}).json()
    assert client.post(f"/jobs/{queued['job_id']}/cancel").json()["status"] == "cancelled"
    done = wait_for(client, running["job_id"])
    assert client.post(f"/jobs/{done['id']}/cancel").status_code == 409
    assert client.get(f"/jobs/{queued['job_id']}").json()["status"] == "cancelled"


def test_bad_requests(ctx):
    """Bad render requests are refused."""
    client = ctx["client"]
    assert client.post("/videos/render", json={"package": {"title": "x", "scenes": []}}).status_code == 422
    assert client.post("/videos/render", json={"package": _package(), "output_name": "../escape.mp4"}).status_code == 422
    assert client.get("/videos/..%2Ftraining.db").status_code == 404
    assert client.get("/videos/never-made.mp4").status_code == 404
    assert client.get("/jobs/nope").status_code == 404


def test_interrupted_jobs_are_requeued(ctx):
    """Jobs cut off by a shutdown are queued again."""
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
    """A template script is built from the document and can be rendered."""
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
    """A topic the document does not cover is refused."""
    res = ctx["client"].post("/scripts/generate", json={"document_id": ctx["doc"], "topic": "zebra crossings", "engine": "template"})
    assert res.status_code == 422


def test_scripts_are_written_by_the_model_unless_template_is_asked_for(ctx):
    """auto and llm both need the model (no silent template fallback); 'template' builds offline on request."""
    client = ctx["client"]
    body = {"document_id": ctx["doc"], "topic": "grace period"}
    assert client.post("/scripts/generate", json={**body, "engine": "llm"}).status_code == 503
    assert client.post("/scripts/generate", json=body).status_code == 503
    offline = client.post("/scripts/generate", json={**body, "engine": "template"}).json()
    assert offline["engine_used"] == "template" and offline["module"]["talking_points"]


def _with_fake_model(reply: dict):
    """Replace the model with one that returns the given reply."""
    async def fake(cfg, system, prompt, temperature=0.3):
        """Fake model call that returns the reply as JSON."""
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
    """A model-written script with figures not in the document is caught."""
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
        rejected = client.post("/scripts/generate", json=body)
    finally:
        grounding_llm.complete, settings.llm_enabled = original, False
    assert ok["engine_used"] == "llm" and ok["module"]["objections"]
    assert rejected.status_code == 422 and "not in the document" in rejected.json()["detail"]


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
            results[reason] = client.post("/scripts/generate", json=body)
    finally:
        grounding_llm.complete, settings.llm_enabled = original, False
    assert accepted["engine_used"] == "llm", accepted["warnings"]
    for reason, result in results.items():  # rejected drafts are refused, never replaced by template text
        assert result.status_code == 422, (reason, result.text)
        assert reason in result.json()["detail"], (reason, result.json()["detail"])


def test_legacy_rerender_restores_missing_videos(ctx):
    """Old videos whose MP4 is missing can be rendered again."""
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
    """When every voice fails, narration falls back to silence."""
    audio, engine, errors = synthesize("A short narration line for the scene.", ctx["tmp"] / "fallback",
                                       "indian", ["no-such-engine"], 10)
    assert engine == "silent" and probe_duration(audio) >= 3


@pytest.mark.skipif(os.name != "nt", reason="Windows speech only")
def test_windows_speech_does_not_execute_narration(ctx):
    """Narration text is never run as a PowerShell command."""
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


# ── Script engine: course plan -> video.json + audio.json (Video_Gen.md, "Current scope") ──
from microservices.video_gen_service import agent_llm  # noqa: E402
from microservices.video_gen_service.contracts import AudioScript, VideoSpec, load_sample  # noqa: E402
from microservices.video_gen_service.numbers import speak, values_in  # noqa: E402
from microservices.video_gen_service.scriptwriter import build_outputs  # noqa: E402
from microservices.video_gen_service.validator import validate  # noqa: E402

SAMPLE_VIDEO = PROJECT_ROOT / "Sample_video.json"
SAMPLE_AUDIO = PROJECT_ROOT / "Sample_audio.json"


@pytest.fixture
def fakes():
    """Fake agent models for one test; removed afterwards so other tests run offline."""
    installed = []

    def use(role, fn):
        """Install a fake model for a role and remember to remove it."""
        agent_llm.use_fake(role, fn)
        installed.append(role)
    yield use
    for role in installed:
        agent_llm.use_fake(role, None)


def wait_course(client, course_id, timeout=120):
    """Poll a course until it ends and return it; fail after timeout seconds."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        course = client.get(f"/courses/{course_id}").json()
        if course["status"] in ("done", "failed", "planned"):
            return course
        time.sleep(0.2)
    raise AssertionError(f"course {course_id} did not finish: {course['status']}")


def _scene(narration, elements, animations=(), purpose="explain", cues=(), duration=None, illustrative=False):
    """A script scene for the tests."""
    return {"purpose": purpose, "narration": narration, "elements": list(elements), "animations": list(animations),
            "visual_cues": list(cues), "duration": duration, "illustrative": illustrative}


def _valid_pair():
    """A valid video.json and audio.json pair, with notes."""
    scenes = [
        _scene("A family depends on one income.", [{"id": "family", "type": "illustration", "asset": "family_01", "position": "center"}],
               [{"target": "family", "action": "fadeIn", "start": 0, "duration": 0.8}], cues=["family"]),
        _scene("Suppose the annual income is ₹10,00,000 for this example family.",
               [{"id": "income", "type": "metric", "value": 1000000, "prefix": "₹", "label": "Annual Income", "position": "center"}],
               [{"target": "income", "action": "counter", "start": 0.5, "duration": 2, "from": 0, "to": 1000000}], cues=["income"]),
    ]
    return build_outputs("demo_m1_v1", "Demo", scenes)


@pytest.mark.skipif(not (SAMPLE_VIDEO.exists() and SAMPLE_AUDIO.exists()), reason="sample files not present")
def test_samples_fit_the_contracts_and_their_disagreements_are_caught():
    """The sample scripts fit the contracts, and their mismatches are caught."""
    video, audio = load_sample(SAMPLE_VIDEO), load_sample(SAMPLE_AUDIO)  # both are wrapped in a ```json fence
    VideoSpec.model_validate(video)
    AudioScript.model_validate(audio)
    found = validate(video, audio)
    text_mismatch = {i["where"].split("/")[1] for i in found if "text differs" in i["problem"]}
    assert text_mismatch == {"n2", "n3", "n4", "n5", "n6"}
    assert any(i["rule"] == "pace" and i["where"] == "audio.n2" and i["severity"] == "major" for i in found)
    assert any(i["rule"] == "sync" and "visual cues" in i["problem"] for i in found)


def test_spoken_numbers_round_trip():
    """Numbers, rupees and percentages are spelled out for speech."""
    assert speak("Pay ₹10,29,080 or 8% for 18 years.") == \
        "Pay ten lakh twenty-nine thousand and eighty rupees or eight percent for eighteen years."
    assert speak("For the financial year 2024-25, at 65, in 1999.") == "For the financial year 2024-25, at sixty-five, in 1999."
    assert values_in("eighty lakh rupees and one crore") == {8000000.0, 10000000.0}
    assert values_in(speak("Rs. 10,29,080")) == {1029080.0}


def test_built_files_are_valid_and_in_sync():
    """Built script files are valid and match each other."""
    video, audio, notes = _valid_pair()
    # a two-scene demo is shorter than a real video (30 s); nothing else may be wrong
    assert [i["rule"] for i in validate(video, audio) if i["severity"] != "minor"] == ["duration"]
    assert video["narration"]["segments"][1]["start"] == video["scenes"][0]["duration"]
    assert [s["text"] for s in video["narration"]["segments"]] == [s["text"] for s in audio["narration"]["segments"]]
    assert "ten lakh rupees" in audio["narration"]["segments"][1]["text"]
    assert video["assets"] == {"family": "family_01"} and video["scenes"][0]["elements"][0]["asset"] == "family"
    assert audio["narration"]["total_estimated_duration"] == video["project"]["duration"] == audio["lesson"]["target_duration"]


@pytest.mark.parametrize("break_it, rule", [
    (lambda v, a: v["narration"]["segments"][1].update(start=99), "timeline"),
    (lambda v, a: v["scenes"][0]["animations"][0].update(start=v["scenes"][0]["duration"]), "animation"),
    (lambda v, a: v["assets"].update(family="unicorn_01"), "catalogue"),
    (lambda v, a: v["scenes"][1]["animations"][0].update(to=5), "numbers"),
    (lambda v, a: a["narration"]["segments"][1].update(text="Suppose the income is fifty lakh rupees."), "sync"),
    (lambda v, a: a["narration"]["segments"][0].update(text=" ".join(["word"] * 40)), "pace"),
    (lambda v, a: v["scenes"][0]["elements"][0].update(colour="red"), "schema"),
])
def test_validator_rules(break_it, rule):
    """Each broken script is caught by the expected validator rule."""
    video, audio, _ = _valid_pair()
    break_it(video, audio)
    assert any(i["rule"] == rule for i in validate(video, audio)), rule


def test_offline_course_writes_valid_scripts(ctx):
    """A course built without the model writes valid scripts."""
    client = ctx["client"]
    res = client.post("/courses", json={"document_id": ctx["doc"], "policy_id": 6, "policy_title": "Promise4Future",
                                        "engine": "template", "max_videos": 4})
    assert res.status_code == 202, res.text
    course = wait_course(client, res.json()["course_id"])
    assert course["status"] == "done" and course["engine"] == "template", course
    assert 1 <= len(course["videos"]) <= 4
    usable = [v for v in course["videos"] if v["status"] in ("succeeded", "needs_review")]
    assert usable
    for v in usable:
        files = client.get(f"/scripts/{v['video_id']}").json()
        assert not [i for i in validate(files["video_json"], files["audio_json"]) if i["severity"] == "blocker"]
        assert 30 <= files["video_json"]["project"]["duration"] <= 120
        assert files["review"][-1]["judge"].startswith("not run")  # no reviewer model offline
    first = usable[0]
    m, n = first["module_index"], first["video_index"]
    assert (settings.scripts_dir / "6" / course["id"] / f"m{m}-v{n}.video.json").is_file()
    assert f"_m{m}_v{n}" in client.get(first["video_json_url"]).json()["project"]["id"]
    assert client.get(f"/scripts?policy_id=6").json()[0]["course_id"] == course["id"]
    assert client.get("/contracts/video-spec").json()["title"] == "VideoSpec"
    assert "family_01" in client.get("/contracts/catalogue").json()["assets"]
    assert client.get("/health").json()["agents"]["planner"].startswith("ollama")


def _fake_planner(calls):
    """A fake planner model that records prompts and returns a fixed plan."""
    async def plan(system, prompt):
        """Return the plan, or a re-planned module when asked."""
        calls.append(prompt)
        if "Re-plan only the module" in prompt:
            return json.dumps({"title": "x", "modules": [{"title": "If premiums stop", "videos": [
                {"title": "Revival", "keywords": ["Revival", "Policy Revival"], "key_points": ["A lapsed policy can be revived."],
                 "target_seconds": 40}]}]})
        return json.dumps({"title": "Promise4Future course", "summary": "s", "modules": [
            {"title": "Benefits", "objective": "o", "videos": [
                {"title": "Policy loans", "keywords": ["Policy Loan", "Surrender Value", "Moon Landing"],
                 "key_points": ["Loans are available."], "target_seconds": 45}]},
            {"title": "If premiums stop", "objective": "o", "videos": [
                {"title": "Paid-up", "keywords": ["Paid-up", "Premium Payment Term"], "key_points": ["p"], "target_seconds": 40}]}]})
    return plan


def _fake_writer(calls, invent_first=True):
    """A fake writer model; it can invent a figure on the first draft."""
    async def write(system, prompt):
        """Write scenes for the asked keywords, inventing a figure if told to."""
        calls.append(prompt)
        keywords = re.search(r"Keywords to teach: (.*)", prompt).group(1).split(", ")
        figure = "₹99,99,999" if invent_first and "<feedback>" not in prompt else "a loan"
        scenes = [{"purpose": "intro", "narration": f"This video explains {keywords[0]} for our customers.", "duration": 5,
                   "elements": [{"id": "title", "type": "text", "text": keywords[0], "position": "top_center", "style": "heading"},
                                {"id": "shield", "type": "illustration", "asset": "shield_01", "position": "center"}],
                   "animations": [{"target": "title", "action": "fadeIn", "start": 0, "duration": 0.5}],
                   "visual_cues": ["title", "shield"]}]
        for i, kw in enumerate(keywords, start=1):
            scenes.append({"purpose": f"explain_{i}", "duration": 8,
                           "narration": f"{kw} matters when you explain the plan, and the customer can ask about {figure} at any time.",
                           "elements": [{"id": f"kw{i}", "type": "text", "text": kw, "position": "center"}],
                           "animations": [{"target": f"kw{i}", "action": "fadeIn", "start": 0.5, "duration": 0.5}],
                           "visual_cues": [f"kw{i}"]})
        scenes.append({"purpose": "recap", "duration": 8, "narration": "Remember " + " and ".join(keywords) +
                       " when you speak to the customer, and always quote the brochure exactly as it is written.",
                       "elements": [{"id": "money", "type": "illustration", "asset": "money_01", "position": "center"}],
                       "animations": [], "visual_cues": ["money"]})
        return json.dumps({"scenes": scenes})
    return write


def _fake_reviewer(course_issue_for=None):
    """A fake reviewer model, optionally raising a course-level issue once."""
    state = {"course_calls": 0}

    async def review(system, prompt):
        """Review a video or the whole course."""
        if "Check the course as a whole" in prompt:
            state["course_calls"] += 1
            if course_issue_for and state["course_calls"] == 1:
                return json.dumps({"issues": [{"severity": "major", "module_index": course_issue_for,
                                               "problem": "repeats the first module", "fix_hint": "cover revival instead"}]})
            return json.dumps({"issues": []})
        return json.dumps({"scores": {k: 5 for k in ("accuracy", "clarity", "engagement", "visual_fit", "polish")}, "issues": []})
    return review


def test_reviewer_sends_an_invented_figure_back_to_the_writer(ctx, fakes):
    """A script with an invented figure is sent back to the writer and fixed."""
    client = ctx["client"]
    planner_calls, writer_calls = [], []
    fakes("planner", _fake_planner(planner_calls))
    fakes("script", _fake_writer(writer_calls))
    fakes("reviewer", _fake_reviewer())
    course = wait_course(client, client.post("/courses", json={"document_id": ctx["doc"], "engine": "llm"}).json()["course_id"])
    assert course["status"] == "done" and course["engine"] == "llm", course
    assert "Moon Landing" not in json.dumps(course["plan"]), "a keyword not in the document is dropped"
    assert any("Moon Landing" in w for w in course["warnings"])
    planned = sum(len(m["videos"]) for m in course["plan"]["modules"])
    assert planned >= 2 and [v["status"] for v in course["videos"]] == ["succeeded"] * planned
    script = client.get(f"/scripts/{course['videos'][0]['video_id']}").json()
    rounds = script["review"]
    assert len(rounds) == 2 and not rounds[0]["passed"] and rounds[1]["passed"]
    assert any(i["rule"] == "grounding" and i["severity"] == "blocker" for i in rounds[0]["issues"])
    assert rounds[0]["retrigger"]["from_stage"] == "script"
    assert rounds[1]["judge"] == "fake" and rounds[1]["scores"]["accuracy"] == 5
    assert any("<feedback>" in p and "figures not in the document" in p for p in writer_calls)
    assert "99,99,999" not in json.dumps(script["video_json"]) and "ninety-nine lakh" not in json.dumps(script["audio_json"])


def _chunks(*sizes, section=None):
    """Fake document chunks of the given sizes."""
    return [{"chunk_id": f"c{i}", "page_number": 1, "content": " ".join(["word"] * n), "token_count": n,
             "section_path": [section or f"S{i // 2}"]} for i, n in enumerate(sizes)]


def test_the_plan_teaches_every_part_of_the_document():
    """The course plan covers every part of the document."""
    from microservices.video_gen_service import planner
    chunks = _chunks(300, 50, 400, 10, 250, 350, 60, 300)
    # the model cites only some chunks, one twice; the rest still get a module
    modules = planner.assign_chunks([{"title": "Module 1: Basics", "objective": "o", "source_chunk_ids": ["c0", "c2"]},
                                     {"title": "Rules", "objective": "o", "source_chunk_ids": ["c2", "c5", "nope"]}], chunks)
    assert [m["title"] for m in modules] == ["Basics", "Rules"]
    owned = [c["chunk_id"] for m in modules for c in m["chunks"]]
    assert sorted(owned) == sorted(c["chunk_id"] for c in chunks) and len(owned) == len(set(owned))
    budget = planner.video_budget(modules, 5)
    assert sum(budget) <= 5 and all(b >= 1 for b in budget)
    for module, n in zip(modules, budget):
        groups = planner.split_for_videos(module["chunks"], n)
        assert 1 <= len(groups) <= n and [c for g in groups for c in g] == module["chunks"]
    # the whole document reaches the planner, each chunk trimmed to its share
    digest = planner.document_digest({}, _chunks(*[2000] * 10), 6000)
    assert all(f"[c{i}]" in digest for i in range(10)) and len(digest) < 9000


def test_each_model_call_gets_room_for_its_answer():
    """Each model call's context is big enough for the prompt and its answer."""
    from microservices.video_gen_service.config import settings as s
    small = agent_llm.context_for("reviewer", "sys", "short prompt")
    big = agent_llm.context_for("script", "sys", "x" * 15000)
    assert small == s.ollama_num_ctx
    assert big >= 15000 // 3 + s.script_answer_tokens and big % 2048 == 0
    assert agent_llm.context_for("script", "sys", "x" * 10**6) == s.ollama_max_ctx


def test_narration_read_straight_from_the_brochure_is_sent_back():
    """Narration copied word for word from the brochure is sent back for rewriting."""
    from microservices.video_gen_service.reviewer import auto_checks
    source = ("Your policy will acquire a Paid-up status if at least two full years premiums have been paid "
              "and subsequent premiums are not paid within the grace period.")
    copied = [_scene(source, [{"id": "t", "type": "text", "text": "Paid-up", "position": "top_center"}])]
    coached = [_scene("Here's the simple version. Once your client has paid two full years, missing later premiums "
                      "doesn't end the policy. It becomes Paid-up, with reduced benefits.",
                      [{"id": "t", "type": "text", "text": "Paid-up", "position": "top_center"}])]
    for scenes, flagged in ((copied, True), (coached, False)):
        video, audio, _ = build_outputs("demo_m1_v1", "Demo", scenes)
        found = auto_checks(video, audio, ["Paid-up"], source)
        assert any(i["rule"] == "voice" for i in found) == flagged


def test_an_unresolved_blocker_fails_only_that_video(ctx, fakes):
    """A video that never passes review fails alone; the rest of the course carries on."""
    client = ctx["client"]
    fakes("planner", _fake_planner([]))

    async def always_invents(system, prompt):
        """A writer that always invents a figure."""
        return (await _fake_writer([], invent_first=True)(system, prompt.replace("<feedback>", "")))
    fakes("script", always_invents)
    fakes("reviewer", _fake_reviewer())
    course = wait_course(client, client.post("/courses", json={"document_id": ctx["doc"], "engine": "llm"}).json()["course_id"])
    assert course["status"] == "failed" and all(v["status"] == "failed" for v in course["videos"])
    video = course["videos"][0]
    assert video["attempts"] == settings.review_rounds and "figures not in the document" in video["error"]
    assert client.get(f"/scripts/{video['video_id']}/video.json").status_code == 404


def test_a_worse_later_round_does_not_replace_a_better_script(ctx, fakes):
    """A worse rewrite never replaces a better earlier script."""
    client = ctx["client"]
    fakes("planner", _fake_planner([]))

    async def clean_then_invents(system, prompt):  # round 1 is grounded; the rewrites invent a figure
        """A writer whose first draft is clean and whose rewrites invent a figure."""
        rewrite = "<feedback>" in prompt
        return await _fake_writer([], invent_first=True)(system, prompt.replace("<feedback>", "") if rewrite else prompt + "<feedback>")
    fakes("script", clean_then_invents)

    async def never_quite_happy(system, prompt):
        """A reviewer that always asks for one more rewrite."""
        if "Check the course as a whole" in prompt:
            return json.dumps({"issues": []})
        return json.dumps({"scores": {k: 5 for k in ("accuracy", "clarity", "engagement", "visual_fit", "polish")},
                           "issues": [{"severity": "major", "stage": "script", "scene_id": "scene_01",
                                       "problem": "the opening could be warmer", "fix_hint": "greet the viewer"}]})
    fakes("reviewer", never_quite_happy)
    course = wait_course(client, client.post("/courses", json={"document_id": ctx["doc"], "engine": "llm"}).json()["course_id"])
    video = course["videos"][0]
    assert video["status"] == "needs_review" and video["attempts"] == settings.review_rounds, video
    script = client.get(f"/scripts/{video['video_id']}").json()
    assert any("figures not in the document" in i["problem"] for i in script["review"][-1]["issues"]), "the last round was worse"
    assert "99,99,999" not in json.dumps(script["video_json"]), "round 1's grounded script is the one kept"
    assert any("review round 1" in n for n in script["notes"])


def test_a_metric_the_narration_does_not_say_is_left_out():
    """A figure shown on screen but not spoken is left out."""
    scenes = [_scene("Your sum assured protects the family.",
                     [{"id": "family", "type": "illustration", "asset": "family_01", "position": "center"},
                      {"id": "money", "type": "metric", "value": 1050000, "prefix": "₹", "label": "Cover", "position": "right"}],
                     [{"target": "money", "action": "counter", "start": 0, "duration": 1, "from": 0, "to": 1050000}])]
    video, _, notes = build_outputs("demo_m1_v1", "Demo", scenes)
    assert [e["id"] for e in video["scenes"][0]["elements"]] == ["family"]
    assert video["scenes"][0]["animations"] == []
    assert any("narration does not say" in n for n in notes)


def test_keywords_match_despite_spacing_and_repeated_scenes_are_flagged():
    """Keywords match despite spacing, and repeated scenes are flagged."""
    from microservices.video_gen_service.reviewer import auto_checks
    line = "Promise4Future protects the family with steady savings."
    scenes = [_scene(line, [{"id": "family", "type": "illustration", "asset": "family_01", "position": "center"}]),
              _scene(line, [{"id": "shield", "type": "illustration", "asset": "shield_01", "position": "center"}])]
    video, audio, _ = build_outputs("demo_m1_v1", "Demo", scenes)
    found = auto_checks(video, audio, ["Promise 4Future"], line)
    assert not [i for i in found if i["rule"] == "coverage" and "never said" in i["problem"]]
    assert any(i["where"].startswith("scene_02") and "repeats the narration of scene_01" in i["problem"] for i in found)


def test_a_reviewer_judging_its_own_model_cannot_fail_a_video(monkeypatch):
    """A reviewer using the writer's own model cannot fail a video on its own."""
    from microservices.video_gen_service import reviewer
    video_json, audio_json, _ = _valid_pair()

    async def harsh(*_):
        """A reviewer that raises a blocker for everything."""
        return {"scores": {}, "issues": [{"severity": "blocker", "rule": "judge", "where": "scene_01", "problem": "nitpick",
                                          "fix_hint": "", "stage": "script"}]}
    monkeypatch.setattr(reviewer, "judge", harsh)
    monkeypatch.setattr(agent_llm, "describe", lambda role: "ollama:same-model")
    verdict = asyncio.run(reviewer.review_script({"keywords": ["family"]}, video_json, audio_json, [],
                                                 "A family depends on one income. Annual income ₹10,00,000.", 1))
    judged = [i for i in verdict["issues"] if i["rule"] == "judge"]
    assert judged and all(i["severity"] == "major" for i in judged) and "same model" in verdict["judge"]


def test_plan_only_then_script(ctx, fakes):
    """A course can be planned first and scripted later."""
    client = ctx["client"]
    fakes("planner", _fake_planner([]))
    fakes("script", _fake_writer([], invent_first=False))
    fakes("reviewer", _fake_reviewer())
    course_id = client.post("/courses", json={"document_id": ctx["doc"], "engine": "llm", "plan_only": True}).json()["course_id"]
    course = wait_course(client, course_id)
    assert course["status"] == "planned" and all(v["status"] == "pending" for v in course["videos"])
    assert client.post(f"/courses/{course_id}/scripts").status_code == 202
    assert wait_course(client, course_id)["status"] == "done"
    assert client.post(f"/courses/{course_id}/scripts").status_code == 409


def test_course_check_replans_a_module_once(ctx, fakes):
    """The course check re-plans a weak module once."""
    client = ctx["client"]
    planner_calls = []
    fakes("planner", _fake_planner(planner_calls))
    fakes("script", _fake_writer([], invent_first=False))
    fakes("reviewer", _fake_reviewer(course_issue_for=2))
    course = wait_course(client, client.post("/courses", json={"document_id": ctx["doc"], "engine": "llm"}).json()["course_id"])
    assert course["status"] == "done" and course["replans"] == 1
    assert course["review"]["replanned_modules"] == [2] and course["review"]["passed"]
    assert any("Re-plan only the module" in p for p in planner_calls)
    assert [v["title"] for v in course["videos"] if v["module_index"] == 2] == ["Revival"]


# ── Rendering scripts with the vector animation engine (the renderer for now) ──
from microservices.video_gen_service import anim_adapter  # noqa: E402
from microservices.video_gen_service.presenter.lipsync import find_rhubarb  # noqa: E402


@pytest.mark.skipif(not SAMPLE_VIDEO.exists(), reason="sample file not present")
def test_video_json_converts_to_the_engine_format():
    """video.json converts to the animation engine's format."""
    project = anim_adapter.to_engine_project(load_sample(SAMPLE_VIDEO))
    scenes = {s["id"]: s for s in project["scenes"]}
    assert project["project"]["duration"] == 45 and len(project["scenes"]) == 6
    assert set(project["assets"]) <= set(anim_adapter.ENGINE_ASSETS) and project["assets"]["family_01"]["version"] == "1.0"
    s1 = {e["id"]: e for e in scenes["scene_01"]["elements"]}
    assert s1["family"]["asset"] == "family_01" and s1["title"]["style"] == "title"
    assert s1["caption"]["text"].startswith("Imagine a family") and s1["caption"]["position"] == "bottom_center"
    s2 = scenes["scene_02"]
    assert {e["position"] for e in s2["elements"] if e["id"] == "family"} == {"center_left"}
    assert "expenses" not in {e["id"] for e in s2["elements"]}, "the engine draws no 'group'"
    assert not [a for a in s2["animations"] if a["target"] == "expenses"]
    for scene in project["scenes"]:
        assert all(a["start"] + a["duration"] <= scene["duration"] + 1e-6 for a in scene["animations"])


def test_render_script_rejects_a_broken_spec(ctx):
    """A broken video.json is refused before rendering."""
    video, _, _ = _valid_pair()
    video["scenes"][0]["animations"][0]["target"] = "nobody"
    res = ctx["client"].post("/videos/render-script", json={"video_spec": video})
    assert res.status_code == 422 and "nobody" in res.json()["detail"]


@pytest.mark.skipif(not anim_adapter.available(), reason="vector-anim-engine is not installed (npm install)")
@pytest.mark.skipif(not find_rhubarb("", PROJECT_ROOT / "tools"), reason="Rhubarb Lip Sync is not installed (tools/)")
def test_a_script_renders_to_an_mp4_with_the_engine(ctx):
    """A valid script renders to an MP4 with the engine."""
    video, _, _ = _valid_pair()
    res = ctx["client"].post("/videos/render-script", json={"video_spec": video, "asset_id": 777})
    assert res.status_code == 202, res.text
    assert res.json()["output_name"] == "asset-777-preview.mp4"
    job = wait_for(ctx["client"], res.json()["job_id"], timeout=300)
    assert job["status"] == "succeeded", job["error"]
    result = job["result"]
    assert result["renderer"] == "vector-anim-engine" and result["render_status"] == "Preview Ready"
    narration = result["narration"]
    assert narration["engine"] == "free" and [c["id"] for c in narration["segments"]] == ["n1", "n2"]
    planned = sum(c["slot"] for c in narration["segments"])  # the script's plan, lengthened to fit the speech
    assert planned >= video["project"]["duration"] and abs(result["duration_seconds"] - planned) < 0.1
    assert result["presenter"]["gestures"] == ["greeting", "closing"] and result["presenter"]["position"][0] > 1400
    assert (settings.generated_dir / "asset-777-preview.mp4").stat().st_size > 10_000


def test_models_only_an_unusable_model_fails_the_video_without_template_text(ctx, fakes):
    """In models-only mode, an unusable model reply fails the video instead of using template text."""
    client = ctx["client"]
    fakes("planner", _fake_planner([]))
    answers = []

    async def not_json(system, prompt):
        """A model reply that is chat, not JSON."""
        answers.append(prompt)
        return "Sure! Here is a lovely script about policy loans."
    fakes("script", not_json)
    from microservices.video_gen_service.schemas import CourseRequest
    assert CourseRequest(document_id=ctx["doc"]).engine == "auto", "auto is the default: models first, then offline"
    course = wait_course(client, client.post("/courses", json={"document_id": ctx["doc"], "engine": "llm"}).json()["course_id"])
    assert course["request"]["engine"] == "llm"
    video = course["videos"][0]
    assert video["status"] == "failed" and video["attempts"] == settings.review_rounds
    assert "no usable script" in video["error"] and video["video_json_url"] is None
    assert any("could not be used as a script" in p for p in answers), "the retry tells the model what went wrong"
