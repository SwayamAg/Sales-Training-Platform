# Canara HSBC Life — Sales Training Platform

AI-assisted training portal that turns insurance policy documents into training modules, tests and live-call practice for bancassurance sales teams.

![Learner dashboard](docs/screenshots/learner-dashboard.png)

| Admin: question review | Learner: live-call practice |
|---|---|
| ![Question bank](docs/screenshots/admin-question-bank.png) | ![Live call](docs/screenshots/learner-live-call.png) |

## Problem Statement

Insurance sales staff across several distribution channels (HSBC, Canara Bank, Direct, Agency) must learn each product before selling it. Building training content by hand from long policy brochures is slow, tests are hard to target at the right people, and there is little safe space to rehearse real customer conversations.

## Solution Overview

Trainers upload a policy brochure. The platform parses and indexes it, then LLM agents plan a video course, write and review each video's script, and draft question banks. Each script is rendered into a narrated MP4 (ElevenLabs voice) with a lip-synced 2D presenter. Trainers review and approve that content, compose tests, and assign them to a channel, a team or individual learners. Learners watch the videos, take proctored tests, and practise sales calls with an AI customer built from real lead profiles. Every test and call feeds back into executive and per-learner reports.

## Business Impact

- Cuts the time to turn a new product brochure into ready-to-use training content
- Puts tests and practice leads in front of exactly the learners who need them
- Gives learners a safe place to rehearse objection handling before real calls
- Shows managers where each channel and each learner is weak, down to individual questions

## Key Features

**Admin portal**
- **Create Content:** upload a PDF, generate a video/script module for a topic, or create questions (AI-generated or written by hand: MCQ, True/False, scenario)
- **Question review:** one-click approve / reject / quick edit, bulk actions and filters by status, channel and product
- **Test composer:** 4 steps (details → questions → audience and window → publish), with Auto-select 10/20 and per-test pass marks
- **Assignment:** send tests, videos, policies and practice leads to a channel, a team or specific learners
- **Reports:** executive AI summary (pass rates, channel comparison, most-failed questions) and a per-learner deep dive with proctoring audit and coaching

**Learner portal**
- Phased journey: videos → assessments → lead practice, with progress tracking
- Proctored tests (fullscreen, one warning, then auto-submit) with instant feedback
- Live-call roleplay by voice or typing, ending with a scorecard for product knowledge, persuasion and empathy

## System Architecture

```mermaid
flowchart LR
    A[Admin browser] --> GW[API gateway :8000<br/>microservices/gateway]
    L[Learner browser] --> GW
    GW -->|login, users, tokens| AUTH[core-auth-service :8001]
    GW -->|questions, tests| MCQ[mcq-gen-service :8003]
    GW -->|modules, renders, /generated| VID[video-gen-service :8004]
    GW -->|tests, attempts, proctoring| AE[assessment-engine :8005]
    GW -->|leads, live call, voice| RP[roleplay-service :8006]
    GW -->|reports, phases, leaderboard| AN[analytics-service :8007]
    AN --> AE
    AN --> RP
    RP --> RPDB[(roleplay.db)]
    AE --> AEDB[(assessment.db)]
    GW -->|everything else, frontend| MONO[Monolith :8010<br/>backend/]
    MCQ --> PDF[pdf-service :8002<br/>chunks]
    VID --> PDF
    GW --> PDF
    MONO --> DB[(SQLite<br/>training.db)]
    MCQ --> LLM[Ollama LLM]
    VID --> LLM
    VID --> ENG[vector-anim-engine<br/>Remotion, Node]
    VID --> TTS[ElevenLabs TTS<br/>or edge-tts]
    VID --> RH[Rhubarb Lip Sync]
    VID --> GEN[/OUTPUT/ MP4s and scripts/]
```

The platform is moving from one FastAPI app to services (plan and status in [TO-Debug.md](TO-Debug.md)). The browser talks only to the **gateway**, which serves the unchanged frontend: the question bank, video work, tests (papers, grading, proctoring), lead practice calls and reports go to their services; sign-in and tokens go to core-auth-service; everything else (users, teams, policies, content) still goes to the monolith. Questions and video scripts are generated from the uploaded document itself (hybrid search over its chunks, with page citations); when the LLM is unreachable they are built from the document's own facts instead, and the live call, reports and coaching use built-in fallbacks.

## Tech Stack

| Layer | Technology |
|---|---|
| Frontend | HTML, CSS, vanilla JavaScript (single-page app) |
| Backend | Python 3.10+, FastAPI, Uvicorn, Pydantic / pydantic-settings, httpx; an API gateway in front of 7 services and the monolith |
| Database | SQLite (one file per service; SQLAlchemy in the monolith) |
| AI agents | Ollama (local `qwen2.5:7b` or cloud), or any OpenAI-compatible or Anthropic model per role (planner, script writer, reviewer) |
| Documents | pypdf, pdfplumber (tables), pdf2image + pytesseract (OCR); hybrid search: BM25 + Qwen3-Embedding-0.6B, reranked by bge-reranker-v2-m3 (sentence-transformers, torch) |
| Video | vector-anim-engine (Remotion 4, Node/TypeScript) draws each script's `video.json`; ffmpeg (imageio-ffmpeg) composes |
| Narration | ElevenLabs text-to-speech when a key is set; free fallback edge-tts, then Windows SAPI |
| Presenter | 2D sprite avatar drawn with Pillow, lip-synced by Rhubarb Lip Sync 1.14 (offline CLI) |
| Call practice | browser speech APIs, edge-tts voice |

## Workflow

1. Admin uploads a policy PDF. pdf-service parses it (text, tables, OCR) into section-aware chunks and a hybrid search index.
2. The video engine's agents plan a course (modules, videos, keywords), write each video's `video.json` + `audio.json`, check them against the document and review them (up to 3 rounds). mcq-gen-service drafts a question bank the same way.
3. Each finished script is rendered: speech per scene (ElevenLabs, cached), the animation engine draws the scenes, Rhubarb turns the speech into mouth shapes, and ffmpeg lays the presenter over the bottom-right corner with the narration ("Preview Ready").
4. Admin reviews and approves videos and questions.
5. Admin composes a test and assigns it to a channel, team or learners.
6. Learners watch the videos, then take the proctored test.
7. Learners practise calls with AI customers built from assigned leads.
8. Scores roll up into the executive and learner reports.

The video pipeline in detail, with its review loop and settings: [Video_Gen.md](Video_Gen.md).

## Project Structure

```text
.
├── frontend/              # single-page app, served by the backend at /
│   ├── app.js             # core: auth, layout, learner journey, live call, leads
│   ├── admin-content.js   # Create Content hub
│   ├── question-bank.js   # question review and approval
│   ├── test-composer.js   # test management, composer, assignment
│   ├── reports.js         # overview, executive report, learner deep dive
│   ├── config.js          # BACKEND_URL when the frontend is hosted separately
│   └── serve.bat          # serve the frontend alone on :5500
├── microservices/
│   ├── gateway/           # API gateway on :8000 (routing, legacy JSON shapes, upload auto-generation, video courses)
│   ├── core_auth_service/ # sign-in, users and tokens (:8001)
│   ├── pdf_service/       # parsing, OCR, tables, chunks and hybrid search (:8002)
│   ├── mcq_gen_service/   # grounded question generation and the question bank (:8003)
│   ├── video_gen_service/ # course planner, script writer, reviewer, validator; render queue (:8004)
│   │   ├── narration.py   #   speech per scene (ElevenLabs / edge-tts), cache, timeline fit
│   │   └── presenter/     #   2D presenter: sprite artwork, rig, Rhubarb lip-sync
│   ├── assessment_engine/ # tests, papers, grading and proctoring (:8005)
│   ├── roleplay_service/  # leads, live practice call, scorecards, call voice (:8006)
│   ├── analytics_service/ # reports, coaching, phases, leaderboard (:8007)
│   ├── common/            # monolith client and caller identity shared by the services
│   └── grounding/         # fact extraction, passage ranking, LLM client shared by the services
├── backend/               # FastAPI monolith (:8010 behind the gateway)
│   ├── main.py            # app entry point and core routes
│   ├── auth.py            # tokens and role-based access
│   ├── content_routes.py  # AI modules, question generation and editing
│   ├── ext_routes.py      # teams, lead upload, assignment
│   ├── services.py        # ingestion, grading, seeding, shared helpers
│   ├── video.py           # video package and preview rendering
│   └── requirements.txt
├── vector-anim-engine/    # Remotion animation engine that draws video.json (Node; run npm install inside)
├── scripts/               # CLI tools: render_scripts.py, reindex_pdf_documents.py, ui_smoke.py and more
├── tools/                 # local binaries such as Rhubarb Lip Sync (git-ignored)
├── docs/screenshots/      # images used in this README
├── Navigate.md            # user guide for admins and learners
├── Video_Gen.md           # the video engine: plan, pipeline, settings and status
├── TO-Debug.md            # what is left: owner actions, open items, test commands
├── pass.txt               # login credentials (local only, git-ignored)
├── uploads/               # uploaded PDFs (git-ignored)
├── OUTPUT/                # everything newly generated: MP4s, scripts, TTS cache (git-ignored; served at /generated/)
├── generated/             # older renders, still served at /generated/ (git-ignored)
└── training.db            # SQLite database (git-ignored)
```

## Quick Start

```bash
python -m pip install -r backend/requirements.txt
cd vector-anim-engine/vector-anim-engine && npm install && cd ../..   # the animation engine (needs Node.js)
```

For narrated videos with the presenter, unzip **Rhubarb Lip Sync** (`Rhubarb-Lip-Sync-1.14.0-Windows.zip` or `-Linux.zip` from https://github.com/DanielSWolf/rhubarb-lip-sync/releases) into `tools/`. See [presenter/README.md](microservices/video_gen_service/presenter/README.md).

On Windows run **`run.bat`**: it starts the seven services and the monolith in their own windows and the gateway in the current one. Open http://127.0.0.1:8000 and sign in with an account from **`pass.txt`** (kept out of git; ask the project owner for it). `dev.bat` does the same with auto-reload.

To start them by hand, run each in its own terminal:

```bash
python -m uvicorn microservices.core_auth_service.main:app --port 8001
python -m uvicorn microservices.pdf_service.main:app --port 8002
python -m uvicorn microservices.mcq_gen_service.main:app --port 8003
python -m uvicorn microservices.video_gen_service.main:app --port 8004
python -m uvicorn microservices.assessment_engine.main:app --port 8005
python -m uvicorn microservices.roleplay_service.main:app --port 8006
python -m uvicorn microservices.analytics_service.main:app --port 8007
python -m uvicorn backend.main:app --port 8010
python -m uvicorn microservices.gateway.main:app --port 8000
```

On first start the services copy their data out of `training.db` once (question banks into mcq-gen-service, tests and attempts into assessment-engine, leads and calls into roleplay-service); `training.db` itself is only read for that. A brand-new install gets its first passwords in the git-ignored `seed_credentials.txt`. Gateway health: http://127.0.0.1:8000/gateway/health.

Optional settings go in a `.env` file at the project root. Shared ones use the `TRAINING_` prefix; video-gen-service also reads `VIDEO_*` (all of them are in `microservices/video_gen_service/config.py`):

| Variable | Purpose |
|---|---|
| `TRAINING_OLLAMA_MODE` | `local` or `cloud` |
| `TRAINING_OLLAMA_MODEL` | model name, e.g. `llama3.2` |
| `TRAINING_LOCAL_OLLAMA_ENDPOINT` / `TRAINING_OLLAMA_ENDPOINT` | LLM endpoints |
| `TRAINING_OLLAMA_API_KEY` | key for the cloud endpoint |
| `TRAINING_ELEVENLABS_API_KEY` | narration voice. When set, ElevenLabs is the only voice (re-read on every render); when not, the free edge-tts voices narrate |
| `VIDEO_ELEVENLABS_VOICE_ID` | ElevenLabs voice (empty: a female voice from the account is picked) |
| `VIDEO_PRESENTER` / `VIDEO_NARRATE_SCRIPTS` | `false` turns the presenter or the narration off |
| `VIDEO_{PLANNER,SCRIPT,REVIEWER}_{PROVIDER,MODEL,API_KEY}` | the model for each video agent role |
| `TRAINING_AUTH_SECRET` | token signing key (auto-generated into `.auth_secret` if unset) |

To host the frontend separately, run `frontend\serve.bat` and open http://127.0.0.1:5500. It calls the API on port 8000; change `frontend/config.js` if yours differs.

## Tests

```bash
python -m pytest backend/tests                                   # monolith regression suite (on a copy of training.db)
python -m pytest microservices/gateway/test_gateway.py           # whole stack through the gateway, in-process
python -m pytest microservices/core_auth_service/test_service.py
python -m pytest microservices/pdf_service/test_service.py
python -m pytest microservices/mcq_gen_service/test_service.py
python -m pytest microservices/video_gen_service/test_service.py
python -m pytest microservices/video_gen_service/test_presenter.py   # narration, lip-sync, presenter, compose
python -m pytest microservices/assessment_engine/test_service.py
python -m pytest microservices/roleplay_service/test_service.py
python -m pytest microservices/analytics_service/test_service.py
```

All run offline on temporary storage, never modify `training.db` and never call ElevenLabs. `test_gateway.py` also checks that every API call in `frontend/*.js` still reaches a working handler.

Browser check of the real UI (starts the whole stack on copies of the data, logs in as an admin and a learner, opens every page):

```bash
python scripts/ui_smoke.py
```

Run the files one per command: the backend reads its settings once per process.

Render one script to a narrated MP4 with the presenter, without starting any server:

```bash
python scripts/render_scripts.py Sample_video.json --out OUTPUT/sample-presenter.mp4 --force
```

## API Overview

All routes are under `/api`. Interactive docs are at http://127.0.0.1:8000/docs.

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/auth/login` | Sign in, returns a bearer token |
| GET | `/bootstrap` | Everything the UI needs after sign-in |
| POST | `/documents/upload` | Upload a policy PDF |
| POST | `/content/module` | AI-generate a training module |
| POST | `/questions/generate-batch` | AI-generate questions for review |
| POST | `/question-bank/review` | Approve or reject questions |
| POST | `/tests/compose` | Publish a test to an audience |
| PUT | `/assessments/{id}/assign` | Reassign an existing test |
| POST | `/assessments/submit` | Learner submits a test |
| POST | `/admin/leads/bulk-assign` | Give practice leads to learners |
| POST | `/leads/{id}/chat` · `/leads/{id}/evaluate` | Live-call turn and scorecard |
| GET | `/reports/executive` · `/reports/learner/{id}` | Reports |

## Example

A learner submits a 2-question test with a 50% pass mark:

```http
POST /api/assessments/submit
{ "user_id": 6, "assessment_id": 12, "answers": { "0": "18", "1": "False" }, "duration_seconds": 95 }
```

```json
{ "score_percent": 50.0, "status": "Pass", "pass_percent": 50,
  "questions_correct": 1,
  "wrong_questions": [{ "prompt": "The grace period is 30 days.", "expected": "True", "answer": "False" }] }
```

## Security & Limitations

**Security**
- Every API call needs a signed token; learners can reach only learner routes (others return 403).
- Secrets come from `.env` / `.auth_secret`, both git-ignored. Login credentials live only in `pass.txt`.
- Uploads are restricted to PDF, DOCX and TXT.

**Limitations**
- Tokens never expire, and passwords use unsalted SHA-256. Fine for a local demo, not for production.
- SQLite everywhere (one file per service): not built for many concurrent users.
- Without a reachable Ollama endpoint, questions and modules are built from the document's facts (no AI wording); a document with no usable facts is refused rather than padded.
- Video rendering runs in a background worker, about 1 minute for a 45 s video (engine draw, lip-sync and compose). Narration needs internet (ElevenLabs or edge-tts), else Windows voices, else the video is silent and says so.
- The presenter's artwork is an original placeholder; lip-sync is believable cartoon movement, not phoneme-perfect.
- Known open bugs and data clean-up are tracked in [TO-Debug.md](TO-Debug.md).

## Future Improvements

- Salted password hashing (bcrypt/argon2) and expiring tokens
- Move the service-owned tables out of training.db, then extract auth behind the gateway
- PostgreSQL + pgvector, and Redis for the render queue
- A video generation API for scene footage, and narration and video review gates (see [Video_Gen.md](Video_Gen.md))
- Live microphone waveform during calls
- Browser (UI) tests on top of the API suites
- Docker image for one-command setup

## Author

**Swayam Agarwal** — [GitHub @SwayamAg](https://github.com/SwayamAg)

## License

No license file is included. All rights reserved by the project owner; internal use only.
