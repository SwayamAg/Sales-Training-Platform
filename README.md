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
- **Safe rehearsal:** learners practise objection handling with an AI customer and get a grounded scorecard before real calls: every product claim is checked against the policy brochure, with the page cited
- **Leads follow performance:** practice leads are handed out automatically from each learner's test and call results, so strong persuaders get cold leads and empathetic learners get family-protection leads
- **A clear path:** roleplays run Beginner → Intermediate → Advanced, and trainers can assign any of them with a due date
- **Visible gaps:** managers see pass rates by channel and the most-failed questions, down to each learner

## Key Features

**Admin portal**
- **Dashboard:** where each learner is in the journey, team skill averages, most-missed topics, hardest questions, and a clickable row per channel with its learners, products and tests
- **Create Content:** upload a PDF, DOCX or TXT, then generate an animated video course, questions (MCQ, true/false, scenario) or both from it
- **Question Validation:** approve, reject or edit each question, filters by status, channel, product and type, and bulk actions: "Select all N" then "Approve all N" / "Reject all N"
- **Test composer:** 4 steps (details → questions → audience and window → review and publish), with per-test pass marks. The Next button stays in view on every step (also in the summary card), questions are picked with one "Questions from" channel filter, and the audience is chosen separately in step 3
- **Assignment:** send tests, videos, policies and leads to a channel, a sales campaign or specific learners
- **Lead assignment rules:** leads are segmented by assessed income (annual income + 10% GST turnover + 20% vehicle value − 15% loans; Rural HNI from ₹20 L), uploaded from a CSV template whose headers are the database column names; rules hand new and unassigned leads to a channel, a campaign or named learners, balanced by how many leads each holds. Rules run first, as overrides
- **Performance Matching (Leads page):** previews each learner's skill profile (product knowledge, judgement, persuasion, empathy out of 10), tier, compliance status and the leads they would get, then assigns them with "Assign Now". It also runs on its own after every graded test, every scored call and every lead upload ([details](#performance-based-lead-assignment))
- **Roleplay page:** every learner's progress through each scenario (To do, Not passed, Passed, Locked), current level, and an "Assign Roleplay" drawer to send scenarios to a channel, a sales campaign, chosen staff or everyone, with an optional due date
- **Reports:** executive AI summary (pass rates, channel comparison, most-failed questions) team skill averages filtered by channel and sales campaign, and a per-learner deep dive with proctoring audit and a Personalized Recommendation written about the learner by name (third person, for the trainer)

**Learner portal**
- Journey with progress tracking: videos → pass a test → My Leads
- Journey shows "No videos released yet" when there are none, instead of marking the videos as watched
- Proctored tests (full screen, one warning, then auto-submit) with instant feedback, videos to revise, and empathy / persuasion / language scores read only from the learner's own scenario answers ([details](#scenario-answer-skill-scores))
- **Roleplay path:** scenarios grouped Level 1 Beginner → Level 2 Intermediate → Level 3 Advanced. Each card leads with the customer's name, then the scenario. Locked levels open once every roleplay below is passed; trainer assignments show "Assigned by your trainer" or "Overdue", with the deadline in red as "Due by <date>"
- **Live call** with an AI customer by voice or typing. Calls need 100 words from the learner: ending earlier shows "x/100 minimum words completed" with **Resume roleplay** or **End roleplay assessment** (ended early, the call is not scored)
- **Grounded scorecard** after each call: persuasion, empathy and domain knowledge out of 10 with quotes from the call, product claims marked supported / contradicted / unsupported against the brochure (with page), compliance flags, score caps and coaching for any aspect below 6 ([details](#grounded-call-scorecard))
- My Leads (opens after passing a test): leads matched to the learner's skills, each with the reason it was given, a tier panel (Starter, Silver, Gold, Platinum) showing their skill profile, plus AI guidance and a rehearsal call for each lead
- My Insights: a training report with test history, a Personalized Recommendation (button "Get Personalized Recommendation", written to the learner as "you") and every roleplay's scores

## How Scoring and Assignment Work

### Grounded call scorecard

Every roleplay call (Roleplay scenarios and My Leads rehearsals) is scored by roleplay-service:

- **100-word minimum:** under 100 learner words the call cannot be scored. The UI offers to resume or end it, and the server refuses to score it (400).
- **Three aspects out of 10:** persuasion, empathy and domain knowledge, each with a reason and quotes of what the learner said.
- **Claims checked against the brochure:** every product fact the learner states is looked up in the policy brochure (pdf-service hybrid search) and marked supported, contradicted or unsupported, with the product and page.
- **Compliance:** statements are checked against `microservices/grounding/irdai_rules.json` (marked for admin review) and flagged by severity (high, medium, low). A contradicted claim or a high flag caps the score.
- **Coaching** for any aspect below 6. When the model runs out of time, persuasion and empathy fall back to rule-based checks and the scorecard says so.

### Roleplay path

- Every learner has every scenario on their path; trainers can also assign one with a due date.
- A level opens when **every** roleplay at the level below is passed: overall **60/100 or more with no high-severity compliance flag**, in any one call.
- Starting a locked scenario is refused by the server (403), not only hidden in the UI.

### Performance-based lead assignment

A learner's skill profile comes from the latest attempt at each test and their last 3 scored calls:

| Skill (out of 10) | Built from |
|---|---|
| Product knowledge | 40% MCQ + 20% true/false + 40% call domain knowledge |
| Judgement | scenario questions |
| Persuasion, empathy | 75% calls + 25% scenario-answer soft-skill scores |

Strong is 7 or more, weak is under 5. A missing part is left out, not counted as zero.

- **Gate:** a passed assessment, a scored call, and no compliance **Hold** (a high flag on the latest call). Any flag in the last 3 calls is a **Warning**.
- **Tiers:** Starter (5 open leads), Silver (10, average ≥ 5.5), Gold (15, average ≥ 7, no weak skill, clean compliance), Platinum (20, average ≥ 8, product knowledge and judgement ≥ 8, clean). The tier also decides which income segments a learner may get.
- **Lead fit:** leads are typed cold, family, numbers, complex or warm. Strong persuasion is matched to cold leads, strong empathy to family leads, product knowledge to numbers, judgement to complex. A learner weak in a lead's only type is steered away from it; customers over 60 need clean compliance and empathy of 6 or more.
- **Hand-out:** round-robin, fewest open leads first, up to the tier cap. Each lead stores why it was given, and the learner sees that reason.
- My Leads stays closed until an assessment is passed.

### Scenario-answer skill scores

Empathy, persuasion and language on a test come only from the learner's written answers to scenario questions:

- MCQ and true/false answers are not used.
- A blank or token answer (under 5 words, or "idk", "na", "no idea") scores 0 and is never sent to the model; the question text alone is never rated.
- Each skill is averaged over **all** scenario questions, so a skipped question lowers it, and the feedback says how many were skipped.
- Model scores are clamped to 0–100; an unusable reply gives no skill scores rather than a guess.

### Personalized Recommendation

The same AI recommendation is written two ways: about the learner by name for trainers (Reports), and to the learner as "you" (My Insights). A learner can only generate their own.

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
| AI agents | Ollama: runs locally with `gemma4:e2b-it-qat` (Gemma 4 E2B, 4-bit quantisation-aware trained, about 4 GB) set in `.env` as `TRAINING_OLLAMA_MODEL` / `OLLAMA_MODEL`, with thinking turned off; or Ollama cloud, any OpenAI-compatible or Anthropic model per role (planner, script writer, reviewer) |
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
| GET | `/admin/leads/template` | The lead CSV template (headers are the `leads` column names) |
| GET, POST · PUT, DELETE | `/admin/leads/rules` · `/admin/leads/rules/{id}` | Lead assignment rules |
| POST | `/admin/leads/rules/apply` | Hand out unassigned leads by the rules (`dry_run` to preview) |
| POST | `/leads/{id}/chat` · `/leads/{id}/evaluate` | Live-call turn and grounded scorecard |
| GET · POST | `/admin/leads/performance` · `/admin/leads/performance/apply` | Preview and run performance-based lead assignment |
| GET | `/leads/my-profile` | The learner's skill profile, tier and blockers |
| POST | `/roleplay/sessions` · `/roleplay/sessions/{id}/end` · `/roleplay/sessions/{id}/abandon` | Start (level-locked), score, or end a scenario call without scoring |
| GET | `/roleplay/my-path` · `/roleplay/progress` | A learner's roleplay path; every learner's (admin) |
| GET, POST · DELETE | `/roleplay/assignments` · `/roleplay/assignments/{id}` | Trainer roleplay assignments with due dates |
| POST | `/reports/learner/{id}/coaching` | Personalized Recommendation: third person for trainers, "you" for the learner |
| GET | `/reports/team-skills` | Team skill averages, filtered by `channel` and `team_id` (sales campaign) |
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
- Admin review screen for `irdai_rules.json`, the compliance rules used by the scorecard
- Docker image for one-command setup
- More specific notes sit in the code as `FUTURE:` comments (better APIs, queues, renames); list them with `grep -rn "FUTURE:" backend microservices frontend-v2/js`

## Documentation

| Document | What it explains |
|---|---|
| [PROJECT_BREAKDOWN.md](PROJECT_BREAKDOWN.md) | The whole project in one read: insurance concepts, every pipeline, lead criteria, scoring rules, every page, and known limits |
| [README.md](README.md) | This overview: the problem, features, architecture, tech stack, quick start and the main API routes |
| [Navigate.md](Navigate.md) | User guide for admins and sales learners in the v2 UI: every page, button and step |
| [docs/setup.md](docs/setup.md) | Installing, starting the platform (all launchers, including `run_v2`), `.env` settings and every test command |
| [backend.md](backend.md) | How the backend is built: the gateway, each service and the monolith, what every code file does, where data lives, and the full API |
| [docs/database.md](docs/database.md) | Every database and table, what each column means, ids shared between services, and naming problems still to fix |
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
