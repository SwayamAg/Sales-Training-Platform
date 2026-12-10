# Canara HSBC Life — Sales Training Platform

AI-assisted training platform that turns an insurance policy brochure into a narrated video course, a reviewed question bank, proctored tests and AI live-call practice for bancassurance sales teams. Built with FastAPI microservices, LLM agents (Ollama / OpenAI / Anthropic), hybrid RAG search, ElevenLabs narration and Remotion video rendering.

![Demo](Demo.gif)

*Demo GIF coming soon.*

![Learner dashboard](docs/screenshots/learner-dashboard.png)

| Admin: question review | Learner: live-call practice |
|---|---|
| ![Question bank](docs/screenshots/admin-question-bank.png) | ![Live call](docs/screenshots/learner-live-call.png) |

## Problem Statement

Insurance sales staff across several distribution channels (HSBC, Canara Bank, Direct, Agency) must learn each product before selling it. Building training content by hand from long policy brochures is slow, tests are hard to target at the right people, and there is little safe space to rehearse real customer conversations.

## Solution Overview

Trainers upload a policy brochure. The platform parses and indexes it, then LLM agents plan a video course, write and review each video's script, and draft question banks. Each script is rendered into a narrated MP4 (ElevenLabs voice) with a lip-synced 2D presenter. Trainers review and approve that content, compose tests, and assign them to a channel, a team or individual learners. Learners watch the videos, take proctored tests, and practise sales calls with an AI customer built from real lead profiles. Every test and call feeds back into executive and per-learner reports.

## Business Impact

- **Brochure to training in one flow:** one uploaded PDF produces the video course, the question bank and the tests, instead of each being written by hand
- **Grounded content:** questions and scripts come from the document itself, with page citations, and every video script is checked against it for up to 3 review rounds
- **Right people, right test:** tests, videos and practice leads go to a channel, a team or named learners
- **Safe rehearsal:** learners practise objection handling with an AI customer and get a scorecard before real calls
- **Visible gaps:** managers see pass rates by channel and the most-failed questions, down to each learner

## Key Features

**Admin portal**
- **Dashboard:** where each learner is in the journey, team skill averages, most-missed topics, hardest questions, and a clickable row per channel with its learners, products and tests
- **Create Content:** upload a PDF, DOCX or TXT, then generate an animated video course, questions (MCQ, true/false, scenario) or both from it
- **Question Validation:** approve, reject or edit each question, bulk actions, and filters by status, channel, product and type
- **Test composer:** 4 steps (details → questions → audience and window → review and publish), with per-test pass marks
- **Assignment:** send tests, videos, policies and leads to a channel, a sales campaign or specific learners
- **Lead assignment rules:** leads are segmented by annual income; rules hand new and unassigned leads to a channel, a campaign or named learners, balanced by how many leads each holds
- **Reports:** executive AI summary (pass rates, channel comparison, most-failed questions) and a per-learner deep dive with proctoring audit and coaching

**Learner portal**
- Journey with progress tracking: videos → pass a test → My Leads
- Proctored tests (full screen, one warning, then auto-submit) with instant feedback and videos to revise
- Roleplay with AI customers by voice or typing, ending with a report on empathy, persuasion and product knowledge
- My Leads (opens after passing a test): real assigned leads, AI guidance for each, and a rehearsal call with an AI customer playing that lead
- My Insights: a training report with test history, personalised coaching and every roleplay's scores

## System Architecture

```mermaid
flowchart LR
    U[Admin / Learner browser] --> UI[v2 UI :8011]
    UI --> GW[API gateway :8000]
    GW --> AUTH[Auth service<br/>users, teams, login]
    GW --> PDF[PDF service<br/>parse, OCR, hybrid search]
    GW --> MCQ[Question service]
    GW --> VID[Video service<br/>planner, writer, reviewer]
    GW --> AE[Assessment engine<br/>tests, proctoring]
    GW --> RP[Roleplay service<br/>leads, rules, AI customer calls]
    GW --> AN[Analytics service<br/>reports, coaching]
    GW --> CORE[Monolith<br/>policies, content, scenario roleplay]
    MCQ & VID --> LLM[LLM: Ollama / OpenAI / Anthropic]
    VID --> MP4[Narrated MP4<br/>ElevenLabs + Remotion + lip-sync]
```

The platform is partway through moving from one FastAPI app to services. The browser opens the **v2 UI** on :8011, which passes every API and media call to the **gateway** on :8000 (the gateway still serves the old frontend at :8000 as a fallback). The gateway routes them: the question bank, video work, tests (papers, grading, proctoring), leads and their calls, and reports go to their services; sign-in, users, teams and channels go to core-auth-service; everything else (policies, documents, learning assets, scenario roleplay) still goes to the monolith. Every file and route is explained in [backend.md](backend.md). Questions and video scripts are generated from the uploaded document itself (hybrid search over its chunks, with page citations); when the LLM is unreachable they are built from the document's own facts instead, and the live call, reports and coaching use built-in fallbacks.

## Tech Stack

| Layer | Technology |
|---|---|
| Frontend | HTML, CSS, vanilla JavaScript: the v2 UI (ES modules, hash router) and the older single-page app |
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
7. Learners practise roleplays with AI customers. After passing a test they open My Leads, read the AI guidance for each real lead and rehearse the call.
8. Scores roll up into the executive and learner reports.

The video pipeline in detail, with its review loop and settings: [Video_Gen.md](Video_Gen.md).

## Project Structure

```text
.
├── frontend-v2/           # the default UI, on :8011 (serve.py passes /api and media to the gateway)
│   ├── serve.py / serve.bat  # serve the v2 UI alone: python frontend-v2/serve.py
│   ├── js/                # app.js (router), core.js, learner/ and admin/ pages
│   └── css/v2.css
├── frontend/              # old single-page app, served by the gateway at :8000 (fallback)
│   ├── app.js             # core: auth, layout, learner journey, live call, leads
│   ├── admin-content.js   # Create Content hub
│   ├── question-bank.js   # question review and approval
│   ├── test-composer.js   # test management, composer, assignment
│   ├── reports.js         # overview, executive report, learner deep dive
│   ├── config.js          # BACKEND_URL when the frontend is hosted separately
│   └── serve.bat          # serve the frontend alone on :5500
├── microservices/
│   ├── gateway/           # API gateway on :8000, also serving the old UI (routing, legacy JSON shapes, upload auto-generation, video courses)
│   ├── core_auth_service/ # sign-in, users and tokens (:8001)
│   ├── pdf_service/       # parsing, OCR, tables, chunks and hybrid search (:8002)
│   ├── mcq_gen_service/   # grounded question generation and the question bank (:8003)
│   ├── video_gen_service/ # course planner, script writer, reviewer, validator; render queue (:8004)
│   │   ├── narration.py   #   speech per scene (ElevenLabs / edge-tts), cache, timeline fit
│   │   └── presenter/     #   2D presenter: sprite artwork, rig, Rhubarb lip-sync
│   ├── assessment_engine/ # tests, papers, grading and proctoring (:8005)
│   ├── roleplay_service/  # leads, assignment rules, live practice call, scorecards, call voice (:8006)
│   ├── analytics_service/ # reports, coaching, phases, leaderboard (:8007)
│   ├── common/            # monolith client and caller identity shared by the services
│   └── grounding/         # fact extraction, passage ranking, LLM client shared by the services
├── backend/               # FastAPI monolith (:8010 behind the gateway)
│   ├── main.py            # app entry point and core routes
│   ├── auth.py            # access control: trusts the gateway's identity headers
│   ├── content_routes.py  # AI modules, question generation and editing
│   ├── ext_routes.py      # assigning assets and policies to an audience
│   ├── roleplay_routes.py # scenario roleplay (the Roleplay page)
│   ├── services.py        # ingestion, asset generation, shared helpers
│   ├── video.py           # video package and preview rendering
│   └── requirements.txt
├── vector-anim-engine/    # Remotion animation engine that draws video.json (Node; run npm install inside)
├── scripts/               # CLI tools: render_scripts.py, reindex_pdf_documents.py, ui_smoke.py and more
├── tools/                 # local binaries such as Rhubarb Lip Sync (git-ignored)
├── docs/setup.md          # install, run, settings and tests
├── docs/screenshots/      # images used in this README
├── Navigate.md            # user guide for admins and learners
├── backend.md             # every backend file and its role, plus the API
├── Video_Gen.md           # the video engine: plan, pipeline, settings and status
├── start.py / start.bat   # one-command launcher: starts every service and the v2 UI, opens :8011, Ctrl+C stops all
├── run.bat / dev.bat      # Windows: each service and the v2 UI in its own window (dev.bat adds auto-reload)
├── run.sh                 # the same for macOS / Linux
├── run_v2.bat / run_v2.sh # start only the v2 UI on :8011 (when the backend is already running)
├── pass.txt               # login credentials (local only, git-ignored)
├── uploads/               # uploaded PDFs (git-ignored)
├── OUTPUT/                # everything newly generated: MP4s, scripts, TTS cache (git-ignored; served at /generated/)
├── generated/             # older renders, still served at /generated/ (git-ignored)
└── training.db            # SQLite database (git-ignored)
```

## Quick Start

```bash
python -m pip install -r backend/requirements.txt
cd vector-anim-engine/vector-anim-engine && npm install && cd ../..   # animation engine (Node.js)
python start.py                                                     # starts every service and the v2 UI, opens :8011
```

Sign in at **http://127.0.0.1:8011** (the v2 UI) with an account from `pass.txt` (git-ignored; ask the project owner). The old UI at http://127.0.0.1:8000 is the fallback if the v2 UI is not running. If the backend is already running and only the UI is down, `run_v2.bat` (Windows) or `./run_v2.sh` (macOS / Linux) starts the v2 UI alone. Tests: `python -m pytest backend/tests` plus one suite per service; `python scripts/ui_smoke.py` checks the old UI (:8000) in a browser.

Manual start, Rhubarb Lip Sync for the presenter, `.env` settings and every test command: [docs/setup.md](docs/setup.md).

## API Overview

All routes are under `/api`, on the gateway at :8000 (the v2 UI on :8011 passes them through). Interactive docs are at http://127.0.0.1:8000/docs.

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
| POST | `/admin/leads/bulk-assign` | Give leads to learners |
| GET, POST · PUT, DELETE | `/admin/leads/rules` · `/admin/leads/rules/{id}` | Lead assignment rules |
| POST | `/admin/leads/rules/apply` | Hand out unassigned leads by the rules (`dry_run` to preview) |
| POST | `/leads/{id}/chat` · `/leads/{id}/evaluate` | Live-call turn and scorecard |
| GET | `/reports/executive` · `/reports/learner/{id}` | Reports |

The full list, grouped by area: [backend.md](backend.md#api-summary).

## Example

A learner submits a 2-question test with a 50% pass mark:

```http
POST /api/assessments/submit
{ "assessment_id": 12, "answers": { "0": "18", "1": "False" }, "duration_seconds": 95 }
```

```json
{ "score_percent": 50.0, "status": "Pass", "pass_percent": 50,
  "questions_correct": 1,
  "wrong_questions": [{ "prompt": "The grace period is 30 days.", "expected": "True", "answer": "False" }] }
```

## Security & Limitations

**Security**
- Every API call needs a signed token: HS256 JWTs that expire after 12 hours and can be revoked. Learners can reach only learner routes and their own data (others return 403).
- Passwords are hashed with salted scrypt; logins are rate-limited per IP and per email.
- Services behind the gateway accept only its verified identity headers plus a service token, never a user id from a request body.
- Secrets come from `.env` / `.auth_secret`, both git-ignored. Login credentials live only in `pass.txt`.
- Uploads are restricted to PDF, DOCX and TXT.

**Limitations**
- SQLite everywhere (one file per service): not built for many concurrent users.
- Without a reachable Ollama endpoint, questions and modules are built from the document's facts (no AI wording); a document with no usable facts is refused rather than padded.
- Video rendering runs in a background worker, about 1 minute for a 45 s video (engine draw, lip-sync and compose). Narration needs internet (ElevenLabs or edge-tts), else Windows voices, else the video is silent and says so.
- The presenter's artwork is an original placeholder; lip-sync is believable cartoon movement, not phoneme-perfect.

## Future Improvements

- Extract the rest of the monolith (policies, documents, learning assets, scenario roleplay) into services, then drop the copied tables from training.db (`scripts/drop_legacy_tables.py`)
- PostgreSQL + pgvector, and Redis for the render queue
- A video generation API for scene footage, and narration and video review gates (see [Video_Gen.md](Video_Gen.md))
- Live microphone waveform during calls
- Docker image for one-command setup

## Documentation

| Document | What it explains |
|---|---|
| [README.md](README.md) | This overview: the problem, features, architecture, tech stack, quick start and the main API routes |
| [Navigate.md](Navigate.md) | User guide for admins and sales learners in the v2 UI: every page, button and step |
| [docs/setup.md](docs/setup.md) | Installing, starting the platform (all launchers, including `run_v2`), `.env` settings and every test command |
| [backend.md](backend.md) | How the backend is built: the gateway, each service and the monolith, what every code file does, where data lives, and the full API |
| [Video_Gen.md](Video_Gen.md) | The video engine: course planning, script writing and review, the `video.json` / `audio.json` contracts, rendering, narration and its settings |
| [microservices/video_gen_service/presenter/README.md](microservices/video_gen_service/presenter/README.md) | The lip-synced presenter: its artwork layers, Rhubarb Lip Sync and how to replace the character |
| [vector-anim-engine/vector-anim-engine/README.md](vector-anim-engine/vector-anim-engine/README.md) | The Remotion animation engine that draws each video's scenes |

## Author

**Swayam Agarwal**

- LinkedIn: [linkedin.com/in/swayam-agarwal](https://www.linkedin.com/in/swayam-agarwal/)
- GitHub: [@SwayamAg](https://github.com/SwayamAg)
- Email: [swayamagarwal19@gmail.com](mailto:swayamagarwal19@gmail.com)

## License

No license file is included. All rights reserved by the project owner; internal use only.
