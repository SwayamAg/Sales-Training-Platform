"""Browser smoke test of the whole platform, the way a person uses it.

Starts every service plus the gateway on temporary copies of the data (training.db and
OUTPUT/ and generated/ are only read), then drives the real frontend in headless Chrome: logs in through
the login form as an admin and as a learner, and opens every page each of them has. Fails
on any JavaScript error, any server error (5xx) and any API call that reaches no route.

    python scripts/ui_smoke.py            # screenshots go to a temp folder (printed at the end)
    python scripts/ui_smoke.py --headed   # watch it

Needs: pip install playwright; Chrome or Edge installed (uses the system browser).
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import types
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

SERVICES = [
    ("microservices.core_auth_service.main:app", 8001), ("microservices.pdf_service.main:app", 8002), ("microservices.mcq_gen_service.main:app", 8003),
    ("microservices.video_gen_service.main:app", 8004), ("microservices.assessment_engine.main:app", 8005),
    ("microservices.roleplay_service.main:app", 8006), ("microservices.analytics_service.main:app", 8007),
    ("backend.main:app", 8010), ("microservices.gateway.main:app", 8000),
]
ADMIN_PAGES = ["dashboard", "upload", "videos", "questions", "tests", "leads", "reports", "users", "teams"]
LEARNER_PAGES = ["dashboard", "learning", "assessments", "leads", "insights", "roleplay"]
PASSWORD = "Smoke-Test-1"


def start_stack(tmp: Path) -> list:
    shutil.copy(ROOT / "training.db", tmp / "training.db")
    for media in ("OUTPUT", "generated"):  # new renders, and the older ones still served from generated/
        if (ROOT / media).exists():
            shutil.copytree(ROOT / media, tmp / media, ignore=shutil.ignore_patterns(".work", ".cache"))
    for d in ("OUTPUT", "generated", "uploads", "pdf", "pdfdata"):
        (tmp / d).mkdir(exist_ok=True)
    db = f"sqlite:///{(tmp / 'training.db').as_posix()}"
    env = {**os.environ, "TRAINING_DATABASE_URL": db, "TRAINING_UPLOAD_DIR": str(tmp / "uploads"),
           "TRAINING_GENERATED_DIR": str(tmp / "OUTPUT"), "UPLOAD_DIR": str(tmp / "pdf"), "DATA_DIR": str(tmp / "pdfdata"),
           "EMBEDDING_MODEL": "", "RERANKER_MODEL": "",  # keyword-only search: no 3 GB model load for a UI check
           "MCQ_DB_PATH": str(tmp / "mcq.db"), "MCQ_LEGACY_DB_PATH": str(tmp / "training.db"),
           "VIDEO_DB_PATH": str(tmp / "video.db"), "VIDEO_GENERATED_DIR": str(tmp / "OUTPUT"),
           "VIDEO_SCRIPTS_DIR": str(tmp / "OUTPUT" / "scripts"),
           "VIDEO_LEGACY_DB_PATH": str(tmp / "training.db"), "GATEWAY_DB_PATH": str(tmp / "gateway.db"),
           "ASSESSMENT_DATABASE_URL": f"sqlite:///{(tmp / 'assessment.db').as_posix()}",
           "ASSESSMENT_LEGACY_DB_PATH": str(tmp / "training.db"),
           "ROLEPLAY_DATABASE_URL": f"sqlite:///{(tmp / 'roleplay.db').as_posix()}",
           "ROLEPLAY_LEGACY_DB_PATH": str(tmp / "training.db"),
           "AUTH_DATABASE_URL": f"sqlite:///{(tmp / 'auth.db').as_posix()}",
           "AUTH_LEGACY_DB_PATH": str(tmp / "training.db"),
           "AUTH_SEED_CREDENTIALS_PATH": str(tmp / "seed_credentials.txt")}
    procs = []
    for app, port in SERVICES:
        log = open(tmp / f"{port}.log", "w")
        procs.append(subprocess.Popen([sys.executable, "-m", "uvicorn", app, "--host", "127.0.0.1", "--port", str(port)],
                                      cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT))
    deadline = time.time() + 60
    while time.time() < deadline:
        try:
            if httpx.get("http://127.0.0.1:8000/gateway/health", timeout=2).json()["status"] == "healthy":
                return procs
        except Exception:
            pass
        time.sleep(0.5)
    stop_stack(procs)
    raise SystemExit(f"Stack did not become healthy; logs in {tmp}")


def stop_stack(procs: list) -> None:
    for p in procs:
        p.terminate()
    for p in procs:
        try:
            p.wait(timeout=10)
        except subprocess.TimeoutExpired:
            p.kill()


def seed(tmp: Path) -> dict:
    """A known admin and learner, and a test assigned to the learner."""
    import sqlite3
    from microservices.core_auth_service import tokens  # signs with the same shared secret as the stack
    con = sqlite3.connect(tmp / "auth.db")
    admin_id, channel, version = con.execute(
        "SELECT id, channel, token_version FROM users WHERE role = 'admin' AND active = 1").fetchone()
    con.close()
    admin = types.SimpleNamespace(id=admin_id, role="admin", channel=channel, token_version=version)
    gw = httpx.Client(base_url="http://127.0.0.1:8000", timeout=120,
                      headers={"Authorization": "Bearer " + tokens.issue(admin)})
    users = {}
    for role in ("admin", "sales"):
        email = f"ui.{role}@example.com"
        res = gw.post("/api/users", json={"name": f"UI {role.title()}", "email": email, "password": PASSWORD,
                                          "role": role, "channel": "HSBC", "branch": "Smoke"})
        assert res.status_code == 200, res.text
        users[role] = {"email": email, "id": res.json()["id"]}
    for _ in range(60):  # the gateway imports the legacy question bank in the background
        bank = [q for a in gw.get("/api/bootstrap").json()["assets"] if a["asset_type"] == "question_bank"
                for q in json.loads(a["body"])]
        if bank:
            break
        time.sleep(1)
    mcqs = [q for q in bank if q.get("review_status") == "Approved" and q.get("type") == "MCQ" and q.get("options")][:3]
    users["test_id"] = None
    if not mcqs:  # a fresh install has no approved questions yet: the test pages are checked without a test
        print("[seed] no approved MCQs in this training.db: skipping the assigned-test checks")
        return users
    test = gw.post("/api/tests/compose", json={"title": "UI smoke test", "qids": [q["qid"] for q in mcqs],
                                               "assigned_users": [users["sales"]["id"]], "is_locked": 0}).json()
    users["test_id"] = test["id"]
    return users


CALL_LINES = [
    "Good afternoon, this is Rahul from Canara HSBC Life. Is this a good time to talk for two minutes?",
    "Thank you, I understand you are busy. May I ask who depends on your income and what you are saving for?",
    "That makes sense, and it is a real concern. This is a savings plan with life cover, and the minimum premium "
    "is Rs. 24,000 a year with a premium payment term of 7, 10 or 12 years.",
    "If something happens to you, your family receives the death benefit. You can also return the policy within the "
    "free-look period of 30 days. Shall I send the brochure on WhatsApp and call you on Saturday?",
]


def live_call(page, where, problems, shots) -> None:
    """The learner's practice call: End stays disabled until 100 words, then the grounded scorecard renders."""
    where["page"] = "learner:live-call"
    page.evaluate("startRandomRoleplay()")
    page.wait_for_selector("#rp-end-btn", timeout=30000)
    if not page.is_disabled("#rp-end-btn") or "0/100" not in page.inner_text("#rp-word-counter"):
        problems.append("[learner:live-call] End call is not locked at 0/100 words")
    for line in CALL_LINES:
        page.wait_for_selector("#rp-text-input:not([disabled])", timeout=180000)
        page.fill("#rp-text-input", line)
        page.click("#rp-send-btn")
    page.wait_for_selector("#rp-text-input:not([disabled])", timeout=180000)
    words = sum(len(line.split()) for line in CALL_LINES)
    if page.is_disabled("#rp-end-btn"):
        problems.append(f"[learner:live-call] End call still disabled after {words} words")
        return
    page.screenshot(path=str(shots / "learner-live-call.png"))
    page.click("#rp-end-btn")
    try:
        page.wait_for_selector(".sc-wrap", timeout=420000)
    except Exception:
        problems.append("[learner:live-call] the scorecard did not render")
        return
    text = page.inner_text("#main-content")
    for needed in ("Persuasion", "Empathy", "Domain knowledge"):
        if needed not in text:
            problems.append(f"[learner:live-call] scorecard has no {needed}")
    page.screenshot(path=str(shots / "learner-scorecard.png"), full_page=True)


def run_browser(users: dict, shots: Path, headed: bool) -> list:
    from playwright.sync_api import sync_playwright
    problems = []
    with sync_playwright() as pw:
        browser = None
        for channel in ("chrome", "msedge"):
            try:
                browser = pw.chromium.launch(channel=channel, headless=not headed)
                break
            except Exception:
                continue
        if browser is None:
            browser = pw.chromium.launch(headless=not headed)
        page = browser.new_context(viewport={"width": 1400, "height": 900}).new_page()
        where = {"page": "login"}
        page.on("pageerror", lambda e: problems.append(f"[{where['page']}] JS error: {e}"))
        page.on("console", lambda m: m.type == "error" and "Failed to load resource" not in m.text
                and problems.append(f"[{where['page']}] console error: {m.text[:200]}"))

        def on_response(r):
            if "/api/" not in r.url and "/generated/" not in r.url:
                return
            if r.status >= 500:
                problems.append(f"[{where['page']}] {r.status} {r.request.method} {r.url}")
            elif r.status in (404, 405):
                try:
                    detail = r.json().get("detail")
                except Exception:
                    detail = None
                if r.status == 405 or detail == "Not Found":
                    problems.append(f"[{where['page']}] no route: {r.status} {r.request.method} {r.url}")
        page.on("response", on_response)

        def login(email):
            page.evaluate("localStorage.clear()")
            page.goto("http://127.0.0.1:8000/")
            page.fill("#login-email", email)
            page.fill("#login-password", PASSWORD)
            page.click("#login-btn")
            page.wait_for_selector(".sidebar", timeout=30000)
            page.wait_for_load_state("networkidle")

        def visit(role, section, render):
            where["page"] = f"{role}:{section}"
            page.evaluate(f"{render}('{section}')")
            page.wait_for_load_state("networkidle")
            page.wait_for_timeout(600)
            text = page.inner_text("#main-content")
            if not text.strip():
                problems.append(f"[{where['page']}] page rendered empty")
            page.screenshot(path=str(shots / f"{role}-{section}.png"))
            return text

        page.goto("http://127.0.0.1:8000/")
        login(users["admin"]["email"])
        for section in ADMIN_PAGES:
            text = visit("admin", section, "renderAdmin")
            if section == "questions" and "Question" not in text:
                problems.append("[admin:questions] the question bank did not render")

        login(users["sales"]["email"])
        for section in LEARNER_PAGES:
            text = visit("learner", section, "renderSales")
            if section == "assessments" and users["test_id"] and "UI smoke test" not in text:
                problems.append("[learner:assessments] the assigned test is not listed")
        # the learner's paper, as the test page loads it
        if users["test_id"]:
            where["page"] = "learner:paper"
            paper = page.evaluate(f"api('/assessments/{users['test_id']}/questions?user_id={users['sales']['id']}')")
            if not paper.get("questions") or any("answer" in q for q in paper["questions"]):
                problems.append("[learner:paper] paper missing, or it contains answers")
        live_call(page, where, problems, shots)
        browser.close()
    return problems


def main() -> int:
    headed = "--headed" in sys.argv
    tmp = Path(tempfile.mkdtemp(prefix="ui_smoke_"))
    shots = tmp / "screenshots"
    shots.mkdir()
    procs = start_stack(tmp)
    try:
        users = seed(tmp)
        problems = run_browser(users, shots, headed)
    finally:
        stop_stack(procs)
    print(f"Screenshots: {shots}")
    print(f"Pages checked: {len(ADMIN_PAGES)} admin, {len(LEARNER_PAGES)} learner"
          f"{', a test paper' if users['test_id'] else ' (no test paper: no approved questions)'}, and a live practice call")
    if problems:
        print("PROBLEMS:\n  " + "\n  ".join(problems))
        return 1
    print("UI smoke test passed: no JavaScript errors, no server errors, no missing routes.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
