# Canara HSBC Life — Sales Training Platform

AI-assisted training portal that turns insurance policy documents into training modules, tests and live-call practice for bancassurance sales teams.

![Learner dashboard](docs/screenshots/learner-dashboard.png)

| Admin: question review | Learner: live-call practice |
|---|---|
| ![Question bank](docs/screenshots/admin-question-bank.png) | ![Live call](docs/screenshots/learner-live-call.png) |

## Problem Statement

Insurance sales staff across several distribution channels (HSBC, Canara Bank, Direct, Agency) must learn each product before selling it. Building training content by hand from long policy brochures is slow, tests are hard to target at the right people, and there is little safe space to rehearse real customer conversations.

## Solution Overview

Trainers upload a policy brochure. The platform extracts the product details and uses an LLM to draft video scripts, study notes and question banks. Trainers review and approve that content, compose tests, and assign them to a channel, a team or individual learners. Learners watch the videos, take proctored tests, and practise sales calls with an AI customer built from real lead profiles. Every test and call feeds back into executive and per-learner reports.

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
    A[Admin browser] --> F[Static SPA<br/>frontend/]
    L[Learner browser] --> F
    F -->|Bearer token| API[FastAPI<br/>backend/]
    API --> AUTH[Auth & role checks]
    API --> DB[(SQLite<br/>training.db)]
    API --> LLM[Ollama LLM<br/>local or cloud]
    API --> PDF[PDF + OCR<br/>ingestion]
    API --> VID[MoviePy + TTS<br/>video previews]
    VID --> GEN[/generated/ media/]
```

The backend also serves the frontend, so a single server is enough. When the LLM is unreachable, the live call, reports and coaching switch to built-in fallbacks instead of failing.

## Tech Stack

| Layer | Technology |
|---|---|
| Frontend | HTML, CSS, vanilla JavaScript (single-page app) |
| Backend | Python, FastAPI, Uvicorn, Pydantic |
| Database | SQLite via SQLAlchemy |
| AI | Ollama (local or cloud endpoint) |
| Documents | pypdf, pdf2image + pytesseract (OCR fallback) |
| Media | MoviePy, Pillow, edge-tts / ElevenLabs, browser speech APIs |

## Workflow

1. Admin uploads a policy PDF; the backend extracts its text and product details.
2. AI drafts training modules (script, talking points, notes) and a question bank.
3. Admin reviews and approves videos and questions.
4. Admin composes a test and assigns it to a channel, team or learners.
5. Learners watch the videos, then take the proctored test.
6. Learners practise calls with AI customers built from assigned leads.
7. Scores roll up into the executive and learner reports.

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
├── backend/               # FastAPI package
│   ├── main.py            # app entry point and core routes
│   ├── auth.py            # tokens and role-based access
│   ├── content_routes.py  # AI modules, question generation and editing
│   ├── report_routes.py   # executive and learner reports
│   ├── roleplay.py        # offline customer persona and call scoring
│   ├── ext_routes.py      # teams, lead upload, assignment
│   ├── services.py        # ingestion, grading, seeding, shared helpers
│   ├── video.py           # video package and preview rendering
│   └── requirements.txt
├── docs/screenshots/      # images used in this README
├── Navigate.md            # user guide for admins and learners
├── TODO.md                # what is done, known bugs, next steps
├── pass.txt               # login credentials (local only, git-ignored)
├── uploads/  generated/   # uploaded PDFs and rendered media (git-ignored)
└── training.db            # SQLite database (git-ignored)
```

## Quick Start

```bash
python -m pip install -r backend/requirements.txt
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000 and sign in with an account from **`pass.txt`** (kept out of git; ask the project owner for it). On Windows you can also run `run.bat`.

Optional settings go in a `.env` file at the project root, using the `TRAINING_` prefix:

| Variable | Purpose |
|---|---|
| `TRAINING_OLLAMA_MODE` | `local` or `cloud` |
| `TRAINING_OLLAMA_MODEL` | model name, e.g. `llama3.2` |
| `TRAINING_LOCAL_OLLAMA_ENDPOINT` / `TRAINING_OLLAMA_ENDPOINT` | LLM endpoints |
| `TRAINING_OLLAMA_API_KEY` | key for the cloud endpoint |
| `TRAINING_ELEVENLABS_API_KEY` | optional narration voice |
| `TRAINING_AUTH_SECRET` | token signing key (auto-generated into `.auth_secret` if unset) |

To host the frontend separately, run `frontend\serve.bat` and open http://127.0.0.1:5500. It calls the API on port 8000; change `frontend/config.js` if yours differs.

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
- SQLite and a single process: not built for many concurrent users.
- AI features need a reachable Ollama endpoint. Without one, content generation is unavailable (the call, reports and coaching use fallbacks).
- Video rendering runs on the server and is slow for long modules.
- Known open bugs and data clean-up are tracked in [TODO.md](TODO.md).

## Future Improvements

- Salted password hashing (bcrypt/argon2) and expiring tokens
- PostgreSQL and background job queue for video rendering
- Live microphone waveform during calls
- Automated test suite in the repo (API + browser)
- Docker image for one-command setup

## Author

**Swayam Agarwal** — [GitHub @SwayamAg](https://github.com/SwayamAg)

## License

No license file is included. All rights reserved by the project owner; internal use only.
