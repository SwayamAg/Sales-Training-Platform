# Backend Architecture & Debugging Survey (TO-Debug)

> **Document Purpose**: Complete architectural survey, API audit, bug catalog, and microservices decomposition blueprint for the Canara HSBC Life Sales Training Platform backend.  
> **Status**: Survey complete; NO code changes applied yet per user request.

---

## Executive Summary

The current backend is a monolithic FastAPI application centered around a 1,701-line `backend/main.py` file, tightly coupled with SQLite (`training.db`), synchronous heavy compute tasks (MoviePy video rendering), and external AI/OCR dependencies (Ollama, Edge TTS, ElevenLabs, PyPDF, Tesseract).

The target architecture is to decouple the system into modular microservices:
1. **`pdf-service`**: Document ingestion, PDF parsing, OCR fallback, metadata extraction.
2. **`mcq-gen-service`**: AI & template question generation, question bank storage, moderation, rubric validation.
3. **`video-gen-service`**: Video script drafting, TTS narration audio synthesis, slide rendering, MoviePy preview video generation, async worker queues.
4. **`roleplay-service`**: Real-time sales customer persona dialogue, browser/edge TTS audio, live conversation scoring.
5. **`assessment-engine`**: Test composition, assignment scoping, proctoring violation tracking, automated grading.
6. **`analytics-service`**: Executive AI performance reporting, channel benchmarks, learner deep-dive auditing, coaching generation.
7. **`core-auth-service`**: JWT authentication, RBAC, user and team management, channel data segregation.

---

## 1. Domain-by-Domain Audit & Test Survey

### 1.1 PDF & Document Processing Service (`pdf-service`)

#### Endpoints & Functions
| Endpoint | Method | Purpose | Current File |
|---|---|---|---|
| `/api/documents/upload` | POST | Upload PDF/DOCX/TXT; extracts text & triggers auto-generation | `backend/main.py:241` |
| `/api/policies/{id}/pdf` | GET | Stream original PDF file for viewing/downloading | `backend/main.py:263` |
| `/api/policies/{id}/approve` | POST | Approve extracted policy | `backend/main.py:273` |
| `/api/policies/{id}` | PUT | Update policy title, summary, channel, target customers | `backend/main.py:287` |
| `/api/policies/{id}` | DELETE | Delete policy and related assets | `backend/main.py:315` |
| `extract_pdf_text` / `_ocr_pdf_text` | Internal | Read PDF pages via PyPDF; fallback to pdf2image + pytesseract | `backend/services.py:61` |

#### Test Survey Findings
- **Upload (deferred & auto-gen)**: `POST /api/documents/upload` succeeds (`200 OK`) and correctly stores files in `uploads/` with auto-incrementing suffixes.
- **Seeded PDF 404 Bug**: `GET /api/policies/4/pdf` fails with `404 Not Found` (`{"detail": "PDF not found on disk"}`).
  - **Root Cause**: The SQLite database contains rows in the `documents` table with absolute hardcoded local paths from previous developers' machines:
    - Document 4: `C:\Users\aditya\Downloads\canara hsbc\SALES TRAINING\uploads\product-brochure-1.pdf`
    - Document 5: `C:\Users\aditya\Downloads\SALES TRAINING\uploads\Promise4wealth-3.pdf`
    - Document 6: `C:\Users\Administrator\Desktop\Sales AI Assistance - Oct'26\SALES TRAINING (25 June)\uploads\promise4future-product-brochure-1.pdf`
- **OCR System Dependencies**:
  - `_ocr_pdf_text` relies on `pdf2image` (requires Poppler installed and in Windows PATH).
  - Relies on `pytesseract` (requires Tesseract OCR executable installed and configured).
  - If Poppler or Tesseract are missing on Windows, OCR fails silently and returns empty text.

#### Microservice Separation Plan (`pdf-service`)
- **Boundary**: Standalone service responsible for file ingestion, PDF text extraction, OCR, and document storage.
- **Contract**:
  - `POST /documents/parse` -> Accepts `multipart/form-data`, returns `{ document_id, extracted_text, metadata, page_count }`.
  - `GET /documents/{id}/file` -> Streams file from a unified S3/local object store using relative file hashes/IDs instead of host-dependent absolute paths.

---

### 1.2 MCQ & Question Generation Service (`mcq-gen-service`)

#### Endpoints & Functions
| Endpoint | Method | Purpose | Current File |
|---|---|---|---|
| `/api/questions/generate-batch` | POST | Generate batch of MCQs, True/False, Scenarios via AI | `backend/content_routes.py:202` |
| `/api/questions/generate` | POST | Generate single question (body requires a `prompt` field) | `backend/main.py:1633` |
| `/api/questions/add` | POST | Manually add a question (auto-approved) | `backend/main.py:1657` |
| `/api/questions/{qid}` | PUT | Edit a question | `backend/content_routes.py:249` |
| `/api/question-bank` | GET | List question bank | `backend/main.py:504` |
| `/api/question-bank/review` | POST | Approve/reject: `{"items": [{"qid", "review_status"}]}` | `backend/main.py:535` |
| `/api/question-bank/bulk-update` | POST | Bulk update (e.g. channel) | `backend/content_routes.py:268` |
| `/api/question-bank/delete-bulk` | POST | Bulk delete by `qid` | `backend/main.py:1313` |

#### Test Survey Findings
- **AI Dependency Failure (503)**:
  - When local Ollama (`http://127.0.0.1:11434`) is offline, `/api/questions/generate-batch` returns `503 Service Unavailable`:
    `{"detail": "The AI service is unavailable right now. You can still add questions manually."}`.
  - There is currently no template-based offline question generator fallback when LLM is down.
- **Unstructured Question Storage**:
  - Questions are not stored in a normalized SQL table (`questions`). Instead, they are packed inside the `body` column of `LearningAsset` rows where `asset_type == 'question_bank'` as a giant JSON array of 300+ dicts.
  - Question IDs are synthetic strings like `"52_0"`, `"52_1"`, tied to array index offsets.
  - Deleting or inserting questions can shift indices or cause stale references in assessments.
- **Manual Add**:
  - `POST /api/questions/add` succeeds (`200 OK`) and appends to the question bank asset.

#### Microservice Separation Plan (`mcq-gen-service`)
- **Boundary**: Dedicated service for question generation, question bank persistence, and moderation.
- **Database Schema**: Normalize into a dedicated `questions` table with columns: `id (UUID)`, `policy_id`, `topic`, `type (MCQ|TF|Scenario)`, `prompt`, `options (JSONB)`, `answer`, `rubric (JSONB)`, `status (Pending|Approved|Rejected)`, `channel`.
- **Contract**:
  - `POST /questions/generate` -> Generates questions via LLM with fallback rule-based templates.
  - `GET /questions` -> Filter by channel, status, product, difficulty with fast SQL pagination.
  - `PATCH /questions/{id}/status` -> Approve / Reject / Edit.

---

### 1.3 Video & Media Generation Service (`video-gen-service`)

#### Endpoints & Functions
| Endpoint | Method | Purpose | Current File |
|---|---|---|---|
| `/api/content/module` | POST | AI generates module script, talking points, and triggers render | `backend/content_routes.py:74` |
| `/api/assets/{id}/render-video` | POST | Re-render preview MP4 for a learning asset (runs inside the request) | `backend/main.py:371` |
| `/api/assets/{id}/approve` | POST | Approve an asset (video package) | `backend/main.py:338` |
| `/generated/{filename}` | GET | Static MP4 delivery | `backend/main.py` (static mount) |
| Video rendering | Internal | MoviePy slides + TTS audio + MP4 rendering | `backend/video.py` |

#### Test Survey Findings
- **Missing MP4 Files (404 on Video Stream)**:
  - Video assets in `learning_assets` have `preview_video_url: "/generated/asset-40-preview.mp4"`.
  - However, `asset-40-preview.mp4` did not exist on disk in `generated/`, so the learner video player was broken for that asset.
  - Note: `generated/` was emptied on 6 Oct 2026 for a fresh start, so **every** video asset still in the DB now points to a missing file until it is re-rendered or deleted.
- **Audio TTS Dependency**:
  - `render-video` returned `audio_status: "No TTS voice available"` during testing, so the preview rendered without narration and the API did not report this as an error.
- **Synchronous CPU Blocking**:
  - `render_preview_video` runs MoviePy and ffmpeg in the server request loop. Rendering a 6-chapter module takes 40–120 seconds and blocks the uvicorn event loop / CPU threads.
- **AI Module Script Generation (503)**:
  - `/api/content/module` fails with `503` when Ollama is offline.

#### Microservice Separation Plan (`video-gen-service`)
- **Boundary**: Separate asynchronous media generation microservice.
- **Architecture**:
  - API Gateway accepts render requests and places them onto a task queue (e.g., Celery, Redis Queue, or ARQ).
  - Worker processes handle TTS (Edge TTS / ElevenLabs) and MoviePy / FFmpeg video rendering without blocking API servers.
  - Render progress tracked via WebSockets or job status endpoint `GET /jobs/{job_id}`.

---

### 1.4 Assessment & Automated Grading Engine (`assessment-engine`)

#### Endpoints & Functions
| Endpoint | Method | Purpose | Current File |
|---|---|---|---|
| `/api/tests/compose` | POST | Compose and publish assessment (`qids` like `"52_0"`) | `backend/main.py:566` |
| `/api/assessments/{id}/window` | PUT | Update window / lock settings | `backend/main.py:419` |
| `/api/assessments/{id}/assign` | PUT | Target test to channel, team, or specific users | `backend/main.py:621` |
| `/api/assessments/{id}/questions` | GET | Questions for a learner | `backend/main.py:446` |
| `/api/assessments/submit` | POST | Submit answers, calculate score, evaluate rubric | `backend/main.py:635` |

#### Test Survey Findings
- **Composition & Evaluation Works**:
  - `POST /api/tests/compose` succeeds (`200 OK`).
  - `POST /api/assessments/submit` correctly grades MCQs, True/False, calculates earned marks and pass/fail status (`200 OK`).
- **SECURITY FLAW - User ID Spoofing** (also listed in `TODO.md`):
  - `POST /api/assessments/submit` takes `user_id` in the JSON body and never compares it to the caller's token.
  - **Seen during testing**: with Aarav's token (user 1), the server returned `200` for a submission whose body said `user_id: 7`. (No user 7 exists, so this showed the body id is not checked; we did not test submitting as another real learner.)
  - **Fix**: use `request.state.user_id` (set by the auth middleware) and ignore `user_id` in the body.
- **Hardcoded 70% Pass Mark Relic**:
  - In some reporting calculations, a default fallback of 70% was assumed if `pass_percent` was null.

---

### 1.5 Roleplay & Customer Simulation Engine (`roleplay-service`)

#### Endpoints & Functions
| Endpoint | Method | Purpose | Current File |
|---|---|---|---|
| `/api/leads/{id}/chat` | POST | Process dialogue turn with AI customer persona | `backend/main.py:1089` |
| `/api/leads/{id}/evaluate` | POST | Evaluate completed call; generate tri-metric scorecard | `backend/main.py:1155` |
| Offline persona + scoring | Internal | Rule-based fallback when the LLM is down | `backend/roleplay.py` |

#### Test Survey Findings
- **Payload Schema Requirement**:
  - `/api/leads/{id}/chat` requires `{"message_history": [{"role": "user", "content": "..."}]}` (`RoleplayChatRequest`).
  - `/api/leads/{id}/evaluate` requires `{"user_id": int, "message_history": [...]}` (`RoleplayEvaluateRequest`).
- **Resilient Fallback Mode**:
  - Both chat and evaluation successfully fall back to `backend/roleplay.py` when Ollama is offline (`{"source": "offline"}`).
- **User Spoofing in Evaluation**:
  - Like assessment submit, `/api/leads/{id}/evaluate` accepts `user_id` from the request body without checking if it matches the caller's token.

---

### 1.6 Reports & Analytics Service (`analytics-service`)

#### Endpoints & Functions
| Endpoint | Method | Purpose | Current File |
|---|---|---|---|
| `/api/reports/executive` | GET | Aggregated pass rates, channel comparison, top failed questions | `backend/report_routes.py:55` |
| `/api/reports/executive/ai-summary` | POST | Generate 5-7 bullet executive AI summary | `backend/report_routes.py:169` |
| `/api/reports/learner/{user_id}` | GET | Detailed learner audit, proctoring violations, topic accuracy | `backend/report_routes.py:183` |
| `/api/reports/learner/{user_id}/coaching` | POST | AI coaching recommendations | `backend/report_routes.py:292` |

#### Test Survey Findings
- **Executive Report**: `GET /api/reports/executive` succeeds (`200 OK`) and returns totals, channel breakdowns, and failed question analytics.
- **Executive AI Summary**: `POST /api/reports/executive/ai-summary` succeeds (`200 OK`) with fallback text when AI is offline.
- **Learner Deep Dive**: `GET /api/reports/learner/{id}` succeeds (`200 OK`) when supplied with a valid user ID (e.g. `1` for Aarav).
- **Learner Coaching**: `POST /api/reports/learner/{id}/coaching` succeeds (`200 OK`) with offline heuristic tips.

---

### 1.7 Auth, Identity & Administration (`core-auth-service`)

#### Endpoints & Functions
| Endpoint | Method | Purpose | Current File |
|---|---|---|---|
| `/api/auth/login` | POST | Sign in with email + password, returns bearer token | `backend/main.py:111` |
| `/api/bootstrap` | GET | Complete initial state for frontend single-page app | `backend/main.py:127` |
| `/api/users` | GET/POST | List / create users (admin only) | `backend/main.py:182`, `187` |
| `/api/users/{id}` | PUT | Update user details or reset password | `backend/main.py:201` |
| `/api/admin/teams` | GET/POST | List / create teams | `backend/ext_routes.py:14`, `18` |
| Auth middleware | Internal | Token check on every `/api` route; sales users limited to `SALES_ROUTES` | `backend/auth.py:90` |

#### Test Survey Findings
- **Role isolation works**: unauthenticated `/api/bootstrap` returns 401; a learner calling `POST /api/admin/teams` gets 403. All non-learner routes (including `POST /api/users`) are admin-only via the middleware.
- **Password Hashing Security**:
  - Passwords use unsalted SHA-256 (per `TODO.md`). Needs bcrypt or Argon2.
- **Non-expiring Tokens**:
  - Tokens are HMAC-signed `"<user_id>:<role>"` strings (not JWTs) with no expiry, so they stay valid until the secret changes or the user is deactivated.
- **Data Leakage in Bootstrap**:
  - `GET /api/bootstrap` returns all users, all attempts, and all leads to learners as well as admins.

---

## 2. Admin Workflow & Context Grounding Pipeline (Current vs. Target RAG)

### 2.1 The End-to-End Admin Workflow

The platform's admin journey consists of nine sequential phases:

```
[1. Upload PDF] ──> [2. Extract Policy] ──> [3. Auto-Gen Assets] ──> [4. Manual AI Creation]
                                                                              │
[8. Reports]    <── [7. Assign Leads]   <── [6. Compose Test]   <── [5. Review & Approve]
```

1. **Upload Document** (`POST /api/documents/upload`):
   - Admin uploads PDF, DOCX, or TXT and selects channel(s) (HSBC, Canara, Direct, Agency) and product type.
   - File saved to `uploads/`. PyPDF extracts text up to page 30; OCR fallback triggers if < 300 chars.
   - Text stored in `documents.extracted_text`.
2. **Policy Metadata Extraction** (`ingest_policy_pdf` in `backend/services.py:118`):
   - First 12,000 characters sent to LLM to extract title, summary, target customer, and suitability rules.
   - If LLM is offline, deterministic regex fallback creates policy entity marked `Needs Review`.
3. **Background Auto-Generation** (`generate_assets_for_policy` in `backend/services.py:309`):
   - When "Upload & Generate Now" is checked, the system generates:
     - Curriculum chapters & video packages (`LearningAsset` with `asset_type="video_package"`).
     - Narration trainer scripts (`LearningAsset` with `asset_type="trainer_script"`).
     - Channel question banks (`LearningAsset` with `asset_type="question_bank"`).
     - Preview MP4 rendering via MoviePy + TTS (Edge-TTS / ElevenLabs).
4. **On-Demand Content Creation** (`backend/content_routes.py`):
   - **Video/Script Module** (`POST /api/content/module`): Admin specifies a topic. LLM drafts script, talking points, objections, and summary notes.
   - **AI Question Batch** (`POST /api/questions/generate-batch`): Admin specifies count (1-30), difficulty, and types (MCQ, True/False, Scenario).
   - **Manual Questions** (`POST /api/questions/add`): Hand-written questions saved directly as `Approved`.
5. **Review and Moderation (Question Bank & Videos)**:
   - **Question Bank** (`POST /api/question-bank/review`): Inline/bulk Approve, Reject, Edit, Change Channel.
   - **Training Videos** (`POST /api/assets/{id}/render-video`): Preview playback, approve, delete, or re-render.
6. **Test Composition** (`POST /api/tests/compose`):
   - 4-step wizard: Details (pass mark, time limit) -> Question selection (only Approved questions or auto-select 10/20) -> Audience & Window -> Review & Publish.
7. **Assignment & Scheduling**:
   - Tests, videos, and policies assigned to channels, teams, or specific learners.
8. **Lead Assignment**:
   - Customer practice profiles assigned to learners for live-call training.
9. **Analytics, Auditing & Coaching**:
   - Executive AI summary of channel performance and failure rates (`/api/reports/executive`).
   - Learner Deep Dive with proctoring audit log and AI coaching tips (`/api/reports/learner/{id}`).

---

### 2.2 Critical Context Grounding Deficiencies in Current Monolith

During deep code inspection, major discrepancies were identified between how the platform claims to ground training on uploaded documents vs. how it actually executes:

| Workflow Step | What the Code Actually Passes to LLM | Reality & Grounding Defect |
|---|---|---|
| **Product Metadata** | `text[:12000]` | Only reads the first ~2-3 pages. Ignores product tables, riders, exclusions, surrender values. |
| **Curriculum Modules** | **NOTHING** (`build_curriculum_modules`) | **Completely hardcoded**. Always returns the exact same 6 Promise2Protect Term Insurance chapters (Life Secure, Return of Premium, Spouse Cover) even for a ULIP, Retirement, or Health policy! |
| **Question Bank Auto-Gen** | **NOTHING from PDF** (`build_questions_for_module`) | The LLM only receives the hardcoded module key points. The source PDF is never passed. |
| **Trainer Scripts** | `source_text[:6000]` | Only receives the first 6,000 characters. Everything past page 2 is omitted. |
| **On-Demand Modules** | `policy.summary` + `text[:6000]` | Cut off after ~1,000 words. |
| **On-Demand Questions** | `policy.summary` + `text[:8000]` | Cut off after ~1,500 words. |

#### Additional Grounding Gaps:
1. **No Chunking or Vector Search**: Extracted text is dumped into a single raw SQL string column (`documents.extracted_text`). There is no sentence/paragraph chunking, no embedding model, and no vector indexing.
2. **Missing Source Traceability / Citations**: Questions have no link to the source document page or passage where the answer was found, making compliance verification impossible.
3. **Junk Fallback Question Pollution**: In `build_questions_for_module` (`services.py:628`), if the LLM call fails, the fallback creates placeholder questions with prompt `"Which of the following best describes the objective..."` and options `["Option A is correct", "Option B is incorrect", "Option C is incorrect", "Option D is incorrect"]`. This contaminated the database with 24 dummy questions.

---

### 2.3 Target RAG & Ingestion Blueprint for the New Microservices

To fix grounding when migrating to microservices (`pdf-service` + `mcq-gen-service`), the following architecture must be implemented:

```
[Brochure PDF] 
     │
     ▼
[pdf-service] ──> Structured Text Extraction (PyPDF + OCR)
     │        ──> Layout & Table Parsing
     │        ──> Semantic Chunking (500 tokens + 50 overlap) + Page Metadata
     │        ──> Vector Embeddings (all-MiniLM-L6-v2 / BGE-small) -> Vector Store
     │        ──> Dynamic Section Extraction (TOC & Chapter Headings)
     ▼
[mcq-gen-service]
     │──> Dynamic Curriculum Generation (derived from extracted policy TOC, NOT hardcoded)
     │──> RAG-Powered Question Generation:
     │     - Query relevant chunks per topic
     │     - Prompt LLM with retrieved passage + strict schema
     │     - Return questions with source_chunk_id, page_number, and passage citation
     └──> Deterministic Offline Fallback:
           - Rule-based template extraction directly from key-value tables (e.g. entry age, grace period, payout options)
           - NEVER generate "Option A is correct" dummy placeholders
```

---

## 3. Sales Person (Learner) Journey, Architecture & Gaps

### 3.1 The 3-Phase Learner Journey

The sales learner experience is structured into a progressive three-phase learning pathway:

```
[Phase 1: Watch Videos] ──> [Phase 2: Assessments] ──> [Phase 3: Lead Practice / Roleplay]
   (Channel-scoped)           (Proctored Tests)             (Live Customer Simulation)
```

#### Phase 1: Video Learning
- **Channel Segregation**: Learners only see videos for policies matching their assigned distribution channel (HSBC, Canara, Direct, Agency) via `channel_policy_ids`.
- **Playback & Progress Tracking**:
  - Clicking a video opens the preview player (`/generated/asset-{id}-preview.mp4`).
  - When a video completes, the client calls `POST /api/progress` (`progress_type="video_watched"`), creating a record in `user_progress`.
- **Phase Completion Rule**: Phase 1 is marked 100% complete only when every available approved video for the learner's channel is watched.

#### Phase 2: Proctored Assessments
- **Lifecycle & Access States**: Each assessment displays one of six statuses:
  - `Available to Start`: Window open, test unlocked.
  - `In Progress`: Started but unsubmitted attempt in progress.
  - `Completed: Pass / Fail`: Best score recorded; retakes permitted.
  - `Locked`: Locked by administrator (`is_locked=1`).
  - `Upcoming`: Current time before `active_window_start`.
  - `Closed`: Current time past `active_window_end`.
- **Anti-Cheat & Proctoring Engine**:
  - Test launches in browser fullscreen mode; right-click, text selection, and clipboard copy are disabled.
  - Losing focus, switching tabs, or exiting fullscreen triggers a prominent warning modal and increments `cheat_count` via `POST /api/users/{id}/violation`.
  - A **second violation auto-submits** the test immediately.
- **Grading & Remediation**:
  - `POST /api/assessments/submit` scores MCQs (exact match) and Scenarios (keyword rubric match).
  - Calculates earned marks, pass/fail status against `pass_percent`, and returns personalized video recommendations based on failed questions.
- **Phase Completion Rule**: Phase 2 is complete when the learner passes at least one assessment.

#### Phase 3: Lead Practice & Roleplay Simulation
- **Assigned Leads Pool**: Learners view leads assigned to them by trainers (`leads.assigned_to_id == user.id`), showing category (Ultra HNI, Affluent, Mass Market), financial signals (annual income, credit score, vehicle, EPFO status), and inferred protection needs.
- **Interactive Dialogue Turn** (`POST /api/leads/{id}/chat`):
  - Learners can type responses or speak using browser speech recognition.
  - Backend synthesizes customer responses using lead profile parameters (e.g. 45-year-old busy Mumbai business owner).
  - Falls back to rule-based dialogue in `backend/roleplay.py` if Ollama is unreachable.
- **Call Conclusion & Scorecard** (`POST /api/leads/{id}/evaluate`):
  - On ending the call, the backend computes a tri-metric evaluation:
    - **Product Knowledge (0–100%)**: Accuracy in explaining benefits, riders, and exclusions.
    - **Persuasion (0–100%)**: Objection handling, value proposition, and closing capability.
    - **Empathy (0–100%)**: Needs discovery, rapport building, and active listening.
  - Stores record in `attempts` (`attempt_type="lead_roleplay"`) and updates the learner's overall skill averages.

#### Learner Dashboard & My Insights
- Displays Phase Progress Banner, **My Tests** card, and calendar of upcoming deadlines.
- **My Insights** displays the skill triad (radar/gauge), recent test attempt breakdowns, and progress trends over time.

---

### 3.2 Learner-Facing Vulnerabilities & Technical Gaps

| Area | Issue / Vulnerability | Impact on Salesperson | Location |
|---|---|---|---|
| **Phase 1 Videos** | Generated MP4 files missing from `generated/` directory | Video player displays broken media or 404 error, blocking Phase 1 completion. | `frontend/app.js`, `generated/` |
| **Data Privacy** | `GET /api/bootstrap` returns entire platform user list, all leads, and other learners' attempt history | Massive data leak: learners can inspect other employees' test scores, proctoring violations, and customer leads. | `backend/main.py:127` |
| **Identity Spoofing** | `POST /api/assessments/submit` and `POST /api/leads/{id}/evaluate` take `user_id` from body | Any learner can submit a test attempt or roleplay call on behalf of another learner by altering the request payload. | `backend/main.py:635`, `1155` |
| **Grading Semantics** | Scenario answers graded purely on keyword presence in rubric (`score_answers` in `services.py`) | Learners can game scenario questions by keyword stuffing without constructing meaningful sentences. | `backend/services.py:658` |
| **Voice / TTS** | Mic input relies entirely on browser Web Speech API; audio playback depends on server Edge TTS | In non-Chrome browsers or on poor connections, voice roleplay fails, forcing learners to type manually. | `frontend/app.js:2800` |

---

## 4. Database Architecture, Anti-Patterns & Microservices Normalization Plan

### 4.1 Current SQLite Schema Audit (`training.db`)

The current monolith relies on 10 tables managed via SQLAlchemy in `backend/models.py`:

```
               ┌──────────┐ 1     * ┌───────────────┐
               │ policies ├─────────┤learning_assets│
               └────┬─────┘         └───────────────┘
                    │ 1
                    │ *
┌─────────┐ 1    * ┌┴────────────┐ 1    * ┌──────────┐
│  users  ├────────┤ assessments ├────────┤ attempts │
└───┬─────┘        └─────────────┘        └──────────┘
    │ 1
    │ *
┌───┴─────────┐
│    leads    │
└─────────────┘
```

| Table Name | Key Columns | Primary Purpose | Architectural Flaws & Anti-Patterns |
|---|---|---|---|
| `users` | `id`, `name`, `email`, `role`, `channel`, `password_hash`, `product_knowledge_score`, `persuasion_score`, `empathy_score`, `cheat_count` | User credentials, roles, and aggregate skill scores | Passwords stored with unsalted SHA-256. Aggregate skill scores are denormalized and can drift from `attempts`. |
| `teams` | `id`, `name`, `channel`, `description` | Sales teams for bulk assignment | Simple entity; fine. |
| `team_members` | `user_id`, `team_id` | Many-to-many user-team mapping | Standard junction table. |
| `sales_channels` | `id`, `name` | Distribution channels (HSBC, Canara, etc.) | Redundant; channels are mostly hardcoded strings across tables. |
| `policies` | `id`, `title`, `product_type`, `category`, `channel`, `summary`, `target_customer`, `suitability_rules`, `source_document_id`, `approval_status`, `assigned_to_users` | Insurance product profiles | JSON fields (`target_customer`, `suitability_rules`, `assigned_to_users`) stored as unparsed `Text` strings. |
| `documents` | `id`, `filename`, `path`, `extracted_text`, `status` | Source document files and extracted text | `path` stores absolute foreign machine paths (`C:\Users\aditya\...`). `extracted_text` stores entire document in a single unindexed text column with no chunking or page offsets. |
| `learning_assets` | `id`, `policy_id`, `chapter`, `title`, `asset_type`, `body`, `ai_notes`, `status`, `assigned_to_users` | Polymorphic container for videos, scripts, and question banks | **Major Anti-Pattern**: Reused for totally different entities (`video_package`, `trainer_script`, `question_bank`). Questions stored inside `body` as a giant JSON array of 300+ items with fragile synthetic string IDs (`"52_0"`). |
| `assessments` | `id`, `policy_id`, `title`, `channel`, `pass_percent`, `duration_minutes`, `questions_json`, `is_locked`, `active_window_start`, `active_window_end`, `assigned_to_users` | Tests and quizzes | Questions stored as a raw JSON string (`questions_json`), duplicating question bank data. |
| `attempts` | `id`, `user_id`, `assessment_id`, `attempt_type`, `score_percent`, `product_knowledge_score`, `persuasion_score`, `empathy_score`, `answers_json`, `ai_feedback`, `proctor_warnings`, `duration_seconds` | Learner assessment & roleplay submissions | Polymorphic table handling both written assessments and roleplay calls. Answers and feedback stored as unvalidated JSON text. |
| `leads` | `id`, `name`, `annual_income`, `cibil_score`, `category`, `family_profile`, `vehicle_profile`, `assigned_to_id`, `ai_guidance` | Practice customer leads for roleplay | Financial values stored as unformatted integers. AI strategy stored as unstructured text. |
| `user_progress` | `id`, `user_id`, `asset_id`, `progress_type` | Tracks completed videos | Simple event log. |
| `test_progress` | `id`, `user_id`, `assessment_id`, `status`, `best_score` | Learner test attempt summary | Partially duplicates aggregate data from `attempts`. |

---

### 4.2 Database Partitioning & Normalization Plan for Microservices

When breaking the monolith into microservices, the database will migrate from a single SQLite file (`training.db`) to **PostgreSQL with `pgvector`**, partitioned by service domain:

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                            TARGET POSTGRESQL ARCHITECTURE                       │
├─────────────────┬─────────────────┬──────────────────┬──────────────────────────┤
│ Service         │ Dedicated Schema│ Tables           │ Key Enhancements         │
├─────────────────┼─────────────────┼──────────────────┼──────────────────────────┤
│ core-auth       │ auth_schema     │ users, teams,    │ bcrypt/Argon2 password   │
│                 │                 │ team_members,    │ hashing, JWT session     │
│                 │                 │ channels         │ revocation, RBAC roles   │
├─────────────────┼─────────────────┼──────────────────┼──────────────────────────┤
│ pdf-service     │ document_schema │ documents,       │ pgvector embeddings      │
│                 │                 │ document_chunks  │ (1536/384 dim), page no, │
│                 │                 │                  │ content hash, S3 URI     │
├─────────────────┼─────────────────┼──────────────────┼──────────────────────────┤
│ mcq-gen-service │ question_schema │ questions,       │ Normalized SQL table:    │
│                 │                 │ question_reviews │ UUID primary key, JSONB  │
│                 │                 │                  │ options, rubric, topic   │
├─────────────────┼─────────────────┼──────────────────┼──────────────────────────┤
│ assessment-     │ assessment_     │ assessments,     │ Relational question      │
│ engine          │ schema          │ test_questions,  │ mapping, secure attempt  │
│                 │                 │ attempts,        │ logging, audit trail     │
│                 │                 │ proctor_logs     │                          │
├─────────────────┼─────────────────┼──────────────────┼──────────────────────────┤
│ roleplay-       │ roleplay_schema │ leads,           │ Conversation history     │
│ service         │                 │ lead_assignments,│ transcripts, tri-metric  │
│                 │                 │ call_sessions,   │ scorecards               │
│                 │                 │ scorecards       │                          │
├─────────────────┼─────────────────┼──────────────────┼──────────────────────────┤
│ analytics-      │ analytics_schema│ learner_metrics, │ Materialized views for   │
│ service         │                 │ channel_metrics, │ instant executive and    │
│                 │                 │ coaching_logs    │ deep-dive reports        │
└─────────────────┴─────────────────┴──────────────────┴──────────────────────────┘
```

#### Key Database Schema Improvements:
1. **Normalized `questions` Table**:
   - Replaces the fragile JSON blob inside `LearningAsset.body`.
   - Schema: `id (UUID)`, `policy_id (FK)`, `channel`, `topic`, `type (MCQ|TF|Scenario)`, `prompt (Text)`, `options (JSONB)`, `answer (Text)`, `rubric (JSONB)`, `marks (Int)`, `difficulty`, `status (Pending|Approved|Rejected)`, `source_chunk_id (FK to document_chunks)`.
2. **Chunked & Vectorized `document_chunks` Table**:
   - Stores 500-token semantic chunks extracted by `pdf-service`.
   - Schema: `id (UUID)`, `document_id (FK)`, `page_number (Int)`, `chunk_index (Int)`, `content (Text)`, `embedding (vector(384))`, `section_heading (Text)`.
3. **Decoupled `attempts` into `test_attempts` and `roleplay_sessions`**:
   - Eliminates polymorphic column confusion between written assessments and live roleplay phone calls.

---

## 5. Master Bug & Vulnerability Register

| ID | Domain | Severity | Bug / Vulnerability Description | Location |
|---|---|---|---|---|
| **BUG-01** | PDF | **HIGH** | Stored document paths in `training.db` point to directories on other developers' machines (`C:\Users\aditya\...`), so viewing those policy PDFs returns 404. | `backend/main.py:263`, `training.db` |
| **BUG-02** | Assessment / Sec | **HIGH** | `POST /api/assessments/submit` and `/api/leads/{id}/evaluate` trust `user_id` from the request body instead of the token. | `backend/main.py:635`, `1155` |
| **BUG-03** | Video | **HIGH** | Video assets in the DB point to MP4s that are not in `generated/` (all of them since the 6 Oct clean-up). | `learning_assets.body`, `generated/` |
| **BUG-04** | Video | **MEDIUM** | Re-render runs MoviePy inside the request, tying up a server worker for the whole render. | `backend/main.py:371`, `backend/video.py` |
| **BUG-05** | Video / TTS | **MEDIUM** | When no TTS voice is available, the render still succeeds (silent video); the status is only in `audio_status`. | `backend/video.py` |
| **BUG-06** | MCQ / Video | **HIGH** | `/api/questions/generate-batch` and `/api/content/module` return 503 when Ollama is offline; there is no offline fallback. | `backend/content_routes.py:202`, `74` |
| **BUG-07** | MCQ | **MEDIUM** | Questions are stored as one JSON array inside `LearningAsset.body`, with index-based ids (`"52_0"`). | `learning_assets`, `backend/services.py` |
| **BUG-08** | Auth | **MEDIUM** | Unsalted SHA-256 passwords; tokens never expire. | `backend/auth.py` |
| **BUG-09** | Auth | **MEDIUM** | `/api/bootstrap` sends all users, leads and attempts to learners (per `TODO.md`; not re-tested). | `backend/main.py:127` |
| **BUG-10** | PDF | **LOW** | OCR fallback needs Poppler and Tesseract on PATH; without them it silently returns no text. | `backend/services.py:70` |

---

## 6. Microservices Architecture Decomposition Blueprint

```
                      ┌────────────────────────────────────────┐
                      │          API Gateway / Reverse Proxy   │
                      │          (FastAPI / Nginx / Traefik)   │
                      └───────────────────┬────────────────────┘
                                          │
    ┌───────────────┬─────────────────────┼─────────────────────┬─────────────────┐
    │               │                     │                     │                 │
┌───▼────────┐ ┌────▼───────────┐ ┌───────▼──────────┐ ┌────────▼───────┐ ┌───────▼────────┐
│  core-auth │ │   pdf-service  │ │  mcq-gen-service │ │video-gen-worker│ │roleplay-service│
│  service   │ │ (Ingest & OCR) │ │  (Q-Bank & AI)   │ │(MoviePy + TTS) │ │(Chat & Scoring)│
└────────────┘ └────────────────┘ └──────────────────┘ └────────────────┘ └────────────────┘
```

### Proposed Services Specification

1. **`core-auth-service` (Port 8001)**
   - Manages Users, Roles, Channels, Teams, JWT validation (bcrypt + expiring tokens).
   - Serves role-scoped bootstrap data.

2. **`pdf-service` (Port 8002)**
   - Handles file uploads (`.pdf`, `.docx`, `.txt`), text extraction (PyPDF), and OCR (Tesseract / Poppler).
   - Generates deterministic policy structure and extracts product intelligence.
   - Manages PDF files using relative storage paths.

3. **`mcq-gen-service` (Port 8003)**
   - Normalized SQL table for questions.
   - LLM generation + rule-based offline template generator fallback.
   - Question moderation, channel assignment, and bulk approval.

4. **`video-gen-service` (Port 8004 + Celery/ARQ Worker)**
   - Accepts module drafting requests and renders preview MP4 videos asynchronously.
   - Isolated TTS engine (Edge-TTS / ElevenLabs) with proper fallback silence / placeholder audio.
   - Exposes job status polling endpoint `/jobs/{id}`.

5. **`assessment-engine` (Port 8005)**
   - Composes tests from approved questions.
   - Secure submission grading strictly bound to authenticated token claims.
   - Proctoring audit log tracking.

6. **`roleplay-service` (Port 8006)**
   - Manages customer simulation personas and dialogue turns.
   - Dual-engine: Ollama LLM mode with seamless fallback to offline scripted customer.
   - Evaluates conversations for Knowledge, Persuasion, and Empathy.

7. **`analytics-service` (Port 8007)**
   - Aggregates learner scores, channel benchmarks, and pass rates.
   - Produces executive summaries and one-on-one learner coaching.

---

## 7. Next Steps & Implementation Roadmap

When you are ready to begin implementation, we can execute the migration step by step:
1. **Fix Security & Path Bugs First**: Take the learner id from the token on assessment submit / call evaluate, and resolve the hardcoded PDF paths in `training.db`.
2. **Implement Service Extraction**: Carve out each standalone microservice starting with `pdf-service`, followed by `mcq-gen-service` and `video-gen-service`.
