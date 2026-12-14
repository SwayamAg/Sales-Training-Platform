# Backend guide

This guide explains how the backend of the Canara HSBC Life Sales Training Platform is built, and what each code file does. It is for developers who are new to the codebase. Setup and test commands are in [docs/setup.md](docs/setup.md). The video engine has its own guide in [Video_Gen.md](Video_Gen.md).

## How the pieces fit

The backend is a FastAPI monolith (`backend/`) partway through being split into services (`microservices/`). The browser never talks to a service directly:

```text
Browser
  └─ v2 UI on :8011  (frontend-v2/serve.py: serves the page, forwards /api, /generated, /uploads, /static)
       └─ API gateway on :8000  (also serves the old UI as a fallback)
            ├─ core-auth-service   :8001  users, teams, channels, login and tokens
            ├─ pdf-service         :8002  parsing, chunks, hybrid search
            ├─ mcq-gen-service     :8003  question generation and the question bank
            ├─ video-gen-service   :8004  course plans, video scripts, render queue
            ├─ assessment-engine   :8005  tests, papers, grading, proctoring
            ├─ roleplay-service    :8006  leads, assignment rules, the live practice call, its voice
            ├─ analytics-service   :8007  reports, coaching, phases, leaderboard
            └─ monolith            :8010  policies, documents, learning assets, scenario roleplay
```

`python start.py` starts all of them and the v2 UI; `run_v2.bat` / `run_v2.sh` start the v2 UI alone.

These rules hold across every service:

- **Only the gateway checks logins.** It asks core-auth-service to verify the token, then calls a service with the caller's identity in `X-User-ID`, `X-User-Role` and `X-User-Channel` headers. Services never take a user id from a request body.
- **Service-to-service calls carry a service token** derived from the shared auth secret (`TRAINING_AUTH_SECRET` or `.auth_secret`). Internal routes (`/internal/...` and the monolith's `/api/internal/...`) accept nothing else.
- **Each service owns its own SQLite database**, under its `data/` folder. On first start, a service copies its tables out of the monolith's `training.db` once (`common/legacy.py`). After that it never writes to `training.db`.
- **Other services' data is read through their APIs, never their tables.** For example, analytics-service reads attempts from assessment-engine's `/export/...` routes.
- **Everything works without the LLM.** Generation, the AI customer, scorecards and coaching all have offline fallbacks built from the document or the lead's profile.
- **Request and response shapes match the monolith's**, so the frontend did not have to change when a domain moved to a service. The gateway translates where needed.

## API gateway: `microservices/gateway/`

This is the single entry point on :8000. It verifies the caller, sends each route to the service that owns it, and fills in what the frontend expects. Anything not yet extracted goes to the monolith unchanged.

| File | Role |
|---|---|
| `main.py` | Builds the app: CORS, the routers below, `/gateway/health` (pings every upstream), serves the old frontend at `/` and media at `/generated/`, and falls back to `proxy.py` for everything else. |
| `config.py` | Settings (`GATEWAY_*`): port, each upstream's URL, timeouts, the auth secret, identity cache time. |
| `context.py` | Process-wide state (upstream clients, link store), set up when the app starts. |
| `upstreams.py` | One HTTP client per service. Turns upstream errors into clear messages (`detail_of`). |
| `identity.py` | Verifies the bearer token with core-auth-service and caches the answer briefly. Provides `identify`, `require_admin` and the `X-User-*` headers for downstream calls. |
| `proxy.py` | Streaming reverse proxy to the monolith for every route not handled here. |
| `auth.py` | Login, users, teams and channels: relays to core-auth-service. |
| `bootstrap.py` | `GET /api/bootstrap`: the frontend's start-up data, assembled from every owner (monolith, auth, assessment, roleplay, mcq-gen). |
| `questions.py` | Question bank routes, served by mcq-gen-service in the monolith's JSON shapes. It also fills question banks into bootstrap. |
| `assessments.py` | Test routes, served by assessment-engine. When a test is composed, the gateway adds snapshots of its questions from mcq-gen-service. |
| `roleplay.py` | Leads, assignment rules, the live call and its voice (roleplay-service). Also handles policy changes, telling the other services to clear stale guidance and retire tests. |
| `analytics.py` | Reports, coaching, phases, progress and leaderboard (analytics-service). |
| `uploads.py` | Document upload with grounded auto-generation: the monolith stores the policy, then video scripts and questions are generated from the document itself. |
| `documents.py` | Links a monolith policy to its document in pdf-service, uploading the file the first time it is needed. |
| `courses.py` | Video courses for a policy: asks video-gen-service to plan and script a course, then stores each finished script as a learning asset. |
| `videos.py` | Video render routes (video-gen-service). Copies each finished render's result back into the monolith's asset (`sync_renders`). |
| `links.py` | The gateway's own small database (`data/gateway.db`): policy-to-document links (`policy_documents`), render results waiting to be written back (`render_writebacks`), and the state of each generation run (`generation_runs`). |

## core-auth-service: `microservices/core_auth_service/` (:8001)

This service owns who people are. Only `POST /auth/login` is open; every other route needs the service token.

| File | Role |
|---|---|
| `main.py` | Login, token check (`/auth/verify`), user, team and channel management, and internal routes. For example, `/internal/users/resolve` turns "a channel / a team / these ids" into active learner ids for assignments. |
| `models.py` | Tables: users (with `token_version` for revoking tokens), teams, team membership, sales channels. |
| `tokens.py` | Login tokens: HS256 JWTs that expire and can be revoked by raising the user's `token_version`. |
| `passwords.py` | Salted scrypt password hashing. Old monolith hashes are upgraded the next time that user logs in. |
| `ratelimit.py` | Login throttling, per client IP and per email (in memory). |
| `seed.py` | First users and channels for a brand-new install. Their random passwords go to the git-ignored `seed_credentials.txt`. |
| `config.py` | Settings: port, database, token lifetime, rate limits, auth secret. |

## pdf-service: `microservices/pdf_service/` (:8002)

This service turns an uploaded brochure into searchable text that everything else is grounded on. Only other services call it, using the service token.

| File | Role |
|---|---|
| `main.py` | Routes: upload a document; list, get or delete documents; get the file, chunks, structure (outline, tables) and images; search; re-index. |
| `extractor.py` | Text extraction: PDF pages (with OCR for scanned pages), DOCX, outline, tables (as Markdown), images, title and metadata. Repairs broken characters. |
| `chunker.py` | Section-aware chunking. A new heading starts a new chunk, long sections split with a small overlap, and a chunk never spans two pages, so citations keep a page number. |
| `ingest.py` | Parses a stored file into pages, outline, tables, images, metadata and chunks. |
| `retriever.py` | Hybrid search: BM25 keywords plus dense embeddings, merged by reciprocal-rank fusion, then reranked by a cross-encoder. Uses keyword search alone when no embedding model is available. |
| `storage.py` | The service's database and files. Document ids are content hashes, so uploading the same file twice is harmless. |
| `schemas.py` | Response and request models. |
| `config.py` | Settings: storage paths, chunk sizes, embedding and reranker models. |

## mcq-gen-service: `microservices/mcq_gen_service/` (:8003)

This service holds the question bank and writes new questions grounded in the document.

| File | Role |
|---|---|
| `main.py` | Routes: topics of a document, generate questions, and list, create, edit, review, bulk-update and delete questions. Also a one-time legacy import. |
| `generator.py` | Grounded generation: retrieves chunks from pdf-service, asks the LLM, and keeps the chunk, page and sentence each question came from. Without the LLM, it builds questions from the document's own facts. |
| `questions.py` | Question rules shared by manual entry, edits, AI output and the import (types, options, answers, validation). |
| `storage.py` | One row per question, replacing the monolith's JSON lists inside learning assets. |
| `legacy_import.py` | Imports the monolith's question banks and keeps the old ids (such as `"52_0"`) so existing tests still find their questions. |
| `retrieval.py`, `llm.py` | This service's handles on pdf-service and the LLM, configured from its settings. |
| `schemas.py`, `config.py` | Request and response models; settings. |

## video-gen-service: `microservices/video_gen_service/` (:8004)

This service plans video courses from a document, writes and reviews each video's script, and renders narrated MP4s with a lip-synced presenter. The full pipeline is described in [Video_Gen.md](Video_Gen.md).

| File | Role |
|---|---|
| `main.py` | App, start-up, health. Routes to queue a render, list, get and cancel jobs, serve finished videos, write a module script, and re-render old videos whose MP4 is missing. |
| `course_routes.py` | Script-engine routes: create a course, write its scripts, regenerate one video, read the `video.json` / `audio.json` contracts. |
| `course_engine.py` | Runs the engine for one course: plan, write each video, ground and validate it, review it, then check the whole course and re-plan a module if needed. |
| `course_store.py` | Courses and their video scripts in the service's database. |
| `planner.py` | Step 1: plans modules, then videos, then keywords, with a target length per video. Uses the planner model, or works offline from the document's own structure. |
| `scriptwriter.py` | Step 2: writes one video as a scene plan and turns it into `video.json` (what is drawn) and `audio.json` (what is said). |
| `validator.py` | Step 3b: checks a script pair against the contracts, the renderer's catalogue and timing rules. Reports each problem in a form the script agent can fix. |
| `reviewer.py` | Step 7: the reviewer agent's gates, first for each video's script and then for the whole course. |
| `contracts.py` | Typed models of `video.json` and `audio.json`. |
| `agent_llm.py` | One LLM per agent role (planner, script, reviewer), each set separately: Ollama, any OpenAI-compatible API, or Anthropic. |
| `scripts.py` | Older single-module script writer, grounded in the document with an offline fallback. It replaced the monolith's `/api/content/module`. |
| `numbers.py` | Numbers as an Indian English narrator says them ("ten lakh rupees"), and back again. |
| `jobs.py` | Render job queue stored in SQLite, so jobs survive a restart. |
| `worker.py` | Runs queued render jobs in a process pool, away from the API. |
| `renderer.py` | Turns a video package (title plus scenes with voice-over) into an MP4, inside a worker. |
| `anim_adapter.py` | Converts `video.json` for the Remotion animation engine (`vector-anim-engine/`, Node.js) and runs it. |
| `frames.py` | Slide images for each scene. |
| `media.py` | ffmpeg helpers: probe audio, make silence, encode and join scenes, add narration and the presenter overlay. |
| `narration.py` | One speech clip per narration segment, fitted to the video's timeline. Uses ElevenLabs when a key is set, otherwise the free voices. Clips are cached. |
| `elevenlabs.py` | ElevenLabs text-to-speech with timestamps. The key is re-read for every render. |
| `tts.py` | Free narration voices in order: edge-tts, then Windows speech, then silence. |
| `legacy.py` | Re-renders the monolith's video assets whose MP4 is missing. |
| `presenter/lipsync.py` | Mouth shapes from the narration audio, using Rhubarb Lip Sync when installed and a built-in waveform analysis otherwise. |
| `presenter/rig.py` | Draws the presenter frame by frame: idle sway, breathing, blinks, mouth shapes and gestures. |
| `presenter/make_assets.py` | Draws the default presenter's sprite layers (the PNGs are committed, so renders never need this). |
| `catalogue.json` | Visual elements the renderer can draw, with the keywords that pick them. |
| `schemas.py`, `config.py` | Request and response models; settings (`VIDEO_*`), including the model for each agent role. |

## assessment-engine: `microservices/assessment_engine/` (:8005)

This service runs tests from composition to grading.

| File | Role |
|---|---|
| `main.py` | Routes: compose, assign, schedule, approve and delete tests; build a learner's paper; submit an attempt; record and list proctoring events; export tests, attempts and scores for other services. |
| `grading.py` | Builds papers (including the per-learner subset of dynamic tests) and grades them. Written answers are scored against their keywords. |
| `feedback.py` | Soft-skill feedback on written answers. Falls back to a plain score summary without the LLM. |
| `models.py` | Tables: tests, test attempts, the proctoring log. |
| `monolith.py` | What the engine needs from others: users and teams (core-auth-service) and learning assets (monolith). |
| `schemas.py`, `config.py` | Request bodies in the monolith's shapes; settings. |

## roleplay-service: `microservices/roleplay_service/` (:8006)

This service holds the lead pool, hands leads out, runs the live practice call with an AI customer, and scores it. Learners can only open leads assigned to them.

| File | Role |
|---|---|
| `main.py` | Routes: a learner's leads; assign by hand; CSV upload, which also runs the active assignment rules; assignment rules (list, add, edit, delete, reorder, preview, apply); per-lead sales guidance; the call's next customer line; the scorecard; the customer's voice; exports for analytics. |
| `leads.py` | CSV import (bad rows are skipped and reported, not fatal), wealth segment from the assessed income (income + 10% GST + 20% vehicle value − 15% liabilities; Rural HNI from ₹20 L), and `plan_assignment`. A rule matches a lead by its segment. For each unassigned lead, the first active rule that matches decides, and the lead goes to that rule's learner holding the fewest leads, up to the rule's limit. |
| `calls.py` | The live call: the AI customer's next line, the scorecard (empathy, persuasion, product knowledge), and sales guidance for each lead using only real policy names. |
| `offline.py` | Offline customer replies and scorecards built from the lead's profile, for when the LLM is down. |
| `tts.py` | The customer's voice: edge-tts (Neerja or Prabhat), returned as a data URI. Checks the voice name and caps the text at one line. |
| `models.py` | Tables: leads, call attempts, assignment rules. At start-up it imports legacy rows once, adds demo leads to an empty install, and corrects stored segments. |
| `monolith.py` | Users and teams (core-auth-service) and policy titles (monolith). |
| `schemas.py`, `config.py` | Request bodies (assignment, rules, chat, scoring, voice); settings (`ROLEPLAY_*`). |

## analytics-service: `microservices/analytics_service/` (:8007)

This service computes reports from the other services' exports on each request, and keeps no copies of their data.

| File | Role |
|---|---|
| `main.py` | Routes: executive report and its AI summary, a learner's report and coaching, leaderboard, a learner's phases and progress, and refreshing skill averages. |
| `reports.py` | The calculations: totals, skills, channels, hardest questions, weak topics, phases. These are pure functions over the exported records. |
| `sources.py` | Fetches those records from assessment-engine, roleplay-service and core-auth-service, passing on the caller's identity so learners only ever read their own data. |
| `config.py` | Settings. |

## Shared code

**`microservices/common/`**, used by every service:

| File | Role |
|---|---|
| `identity.py` | Reads the caller from the `X-User-*` headers; `caller` and `admin` dependencies. |
| `service_auth.py` | The service token check for services the browser never calls (pdf, mcq-gen, video-gen). |
| `monolith.py` | Client for internal routes (the monolith's `/api/internal`, core-auth-service's `/internal`), signed with the service token. |
| `auth_client.py` | core-auth-service's internal routes: users, resolving an assignment to learner ids, skill averages, violation counts. |
| `skills.py` | Asks analytics-service to refresh a learner's skill averages after a test or call. |
| `legacy.py` | The one-time copy of a service's tables out of `training.db`. It is safe to run again. |

**`microservices/grounding/`**, used by the generation services:

| File | Role |
|---|---|
| `facts.py` | Pulls quantitative facts (days, years, %, rupees) out of chunks, with their page. These feed the offline generators. |
| `retrieval.py` | pdf-service client and keyword ranking of chunks. |
| `llm.py` | A small Ollama client (local or cloud). |

**`microservices/testkit.py`** has test helpers: running an in-process app from async code, temporary databases, and test users.

## The monolith: `backend/` (:8010)

The monolith still owns policies, documents, learning assets (videos, question-bank shells), progress and the scenario roleplay. It sits behind the gateway. Users, tests, leads and reports have moved out to the services above.

| File | Role |
|---|---|
| `main.py` | App and core routes: health, AI status, documents, policy PDFs, policies (approve, archive, edit, delete), learning assets (approve, delete, render), AI chat and asset generation, progress, study notes, questions, bootstrap. |
| `internal_routes.py` | `/api/internal/...` for the gateway and services: read policies and their files, store what video-gen-service produces, list attempts and a learner's learning data. |
| `auth.py` | Access control: trusts only the gateway's identity headers plus the service token, and works out the signing secret. |
| `auth_client.py` | Calls to core-auth-service for users and teams. |
| `content_routes.py` | Admin content creation: AI video and script modules, and question bank authoring. |
| `ext_routes.py` | Assigning learning assets and policies to channels, teams or learners. |
| `roleplay_routes.py` | `/api/roleplay/...`: scenario roleplay (the Roleplay page): scenarios, sessions, messages, end-of-session report. |
| `roleplay_engine.py` | Scenario personas (with objections revealed gradually), the customer's replies, and step-by-step evaluation, all with offline fallbacks. |
| `rag.py` | Local retrieval for scenario roleplay: pypdf text, local embeddings and a FAISS index. Used to fact-check what the trainee says. |
| `llm_provider.py` | LLM layer for the roleplay engine: one call at a time, bounded timeouts, structured JSON output. |
| `ai.py` | `AIService`: Ollama (local or cloud) with JSON parsing and a clear fallback note. |
| `services.py` | Shared helpers: PDF/DOCX extraction with OCR, policy ingestion, asset placeholders and background generation, module scripts, question building, keyword rubrics, column upgrades for older databases. |
| `video.py` | The monolith's older video packages and preview MP4s (slides with narration). |
| `models.py` | Tables: policies, documents, learning assets, progress, roleplay scenarios, sessions, messages, evaluations. |
| `schemas.py` | Request models for the monolith's routes. |
| `database.py`, `config.py` | SQLAlchemy engine and session for `training.db`; settings (`TRAINING_*`). |
| `requirements.txt` | Python packages for the whole backend. |

## Launchers, scripts and tests

| File | Role |
|---|---|
| `start.py` / `start.bat` | Starts every service, the gateway and the v2 UI, then opens :8011. Falls back to the old UI on :8000 if the v2 UI cannot start, and restarts the gateway or UI if they stop. Ctrl+C stops all. |
| `run.bat`, `dev.bat`, `run.sh` | The same, each service in its own window (`dev.bat` adds auto-reload). |
| `run_v2.bat`, `run_v2.sh` | Start only the v2 UI on :8011, for when the backend is already running. They warn if the gateway on :8000 is not answering. |
| `frontend-v2/serve.py` | Serves the v2 UI on :8011 and forwards API and media calls to the gateway, so the backend needs no CORS change. |
| `scripts/render_scripts.py` | Renders `video.json` files to narrated MP4s with the presenter. |
| `scripts/generate_sample_video.py` | Runs the full video pipeline on the sample script. |
| `scripts/reindex_pdf_documents.py` | Re-parses stored documents and builds their search index. |
| `scripts/drop_legacy_tables.py` | Drops tables `training.db` no longer owns, once the services hold the data. |
| `scripts/ui_smoke.py` | Browser smoke test of the old UI against temporary copies of the data. |
| `backend/tests/`, `microservices/*/test_*.py` | One suite per service plus the monolith's regression suites. They run offline on temporary copies; see [docs/setup.md](docs/setup.md#tests). |

## Where data lives

| Store | Owner | Holds |
|---|---|---|
| `training.db` | monolith | Policies, documents, learning assets, progress, scenario roleplay. Read once by the services for their first copy. |
| `microservices/core_auth_service/data/` | core-auth-service | Users, teams, channels |
| `microservices/pdf_service/data/` | pdf-service | Documents, chunks, embeddings, images |
| `microservices/mcq_gen_service/data/` | mcq-gen-service | Question bank |
| `microservices/video_gen_service/data/` | video-gen-service | Courses, scripts, render jobs |
| `microservices/assessment_engine/data/` | assessment-engine | Tests, attempts, proctoring log |
| `microservices/roleplay_service/data/roleplay.db` | roleplay-service | Leads, call attempts, assignment rules |
| `microservices/gateway/data/gateway.db` | gateway | Policy-to-document links, pending render results, auto-generation status |
| `uploads/`, `OUTPUT/`, `generated/` | monolith, video-gen | Uploaded files; rendered MP4s, scripts and voice cache (served at `/generated/`) |

**Column naming.** A column that points at another record is named `<entity>_id`: `user_id` (the learner), `trainer_id` (the admin who assigned it), `team_id` (the sales campaign), `policy_id`, `scenario_id`. A list of learner ids is `user_ids`. Older names are renamed at start-up:

| Table | Old name | New name |
|---|---|---|
| `leads` (roleplay-service) | `assigned_to_id` | `user_id` |
| `roleplay_assignments` (monolith) | `assigned_by` | `trainer_id` |
| `policies` (monolith) | `source_document_id` | `document_id` |
| `policies`, `learning_assets` (monolith) | `assigned_to_users` | `user_ids` |
| `leads` (roleplay-service) | `category` / `segment` / `family_profile` | `wealth_segment` / `profile_tag` / `occupation` |
| `attempts` (roleplay-service) | table `attempts`, `assessment_id` | table `lead_calls`, `lead_id` |
| `assignment_rules` (roleplay-service) | `categories` | `wealth_segments` |
| `assessments` (assessment-engine) | `order` | `path_position` |
| monolith | table `documents`, `policies.document_id` | table `uploaded_files`, `policies.file_id` |
| video-gen-service / gateway / pdf-service | tables `jobs` / `render_jobs`, `auto_runs` / `structures` | `render_jobs` / `render_writebacks`, `generation_runs` / `document_structures` |
| `assessments` (assessment-engine) | `assigned_to_users` | `user_ids` |

The API still returns each old name next to the new one, and `/api/content/module` and `/api/questions/generate-batch` still accept `source_document_id`, so the old UI on :8000 keeps working. Sheets follow the same names: the lead CSV template (`GET /api/admin/leads/template`) has the `leads` column names as its headers.

**Lead wealth fields.** `leads` has `annual_income`, `gst_value` (yearly GST turnover), `vehicle_value` and `liabilities` (loans), all in rupees. The segment comes from the assessed income: income + 10% GST + 20% vehicle − 15% liabilities. The Rural HNI line is ₹20 L.

## API summary

All routes are under `/api` on the gateway (:8000); the v2 UI on :8011 forwards them. Send `Authorization: Bearer <token>` from `/auth/login`. Interactive docs are at http://127.0.0.1:8000/docs. In the tables below, "admin" means the route is for admins only.

**Sign-in, people and start-up**

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/auth/login` | Sign in; returns a bearer token |
| GET | `/bootstrap` | Everything the UI needs after sign-in |
| GET, POST · PUT, DELETE | `/users` · `/users/{id}` | List, add, edit, remove users (admin) |
| POST | `/users/{id}/activate` | Reactivate a user (admin) |
| GET, POST · DELETE | `/admin/teams` · `/admin/teams/{id}` | Sales campaigns (teams) (admin) |
| PUT | `/admin/teams/{id}/members` | Set a team's members (admin) |
| GET · POST, DELETE | `/policies/channels` · `/channels`, `/channels/{name}` | Sales channels |

**Documents, policies and content**

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/documents/upload` | Upload a brochure; optionally generates videos and questions from it |
| GET | `/admin/auto-generation/{policy_id}` | Progress of that generation |
| GET | `/documents` · `/documents/{id}` | Uploaded documents |
| GET | `/policies/{id}/pdf` | A policy's file |
| PUT, DELETE | `/policies/{id}` | Edit or delete a policy (admin) |
| POST | `/policies/{id}/approve` | Approve a policy (admin) |
| PUT | `/admin/policies/{id}/archive` · `/admin/policies/{id}/assign` | Archive a policy, or assign it to an audience (admin) |
| POST | `/admin/policies/{id}/regenerate-modules` | Plan and script the video course again (admin) |
| POST | `/content/module` | Write a video/script module for a topic (admin) |
| POST | `/assets/{id}/render-video` | Render a video to MP4 (admin) |
| POST | `/assets/{id}/approve` · `/assets/approve-bulk` | Approve learning assets (admin) |
| DELETE | `/assets/{id}` | Delete a learning asset (admin) |
| POST | `/admin/assets/assign` | Assign videos and other assets to an audience (admin) |
| POST | `/progress` | Record a learner's video progress |
| POST | `/learning/study-notes` | Study notes for a policy |
| POST | `/ai/chat` · GET `/ai/status` | General AI chat; is the LLM reachable |

**Question bank**

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/question-bank` · `/questions` | The bank, and questions for test composition |
| POST | `/questions/generate-batch` · `/questions/generate` | Generate grounded questions (admin) |
| POST | `/questions/add` · PUT `/questions/{qid}` | Add or edit a question (admin) |
| POST | `/question-bank/review` · `/questions/review` | Approve or reject questions (admin) |
| POST | `/question-bank/bulk-update` · `/question-bank/delete-bulk` | Bulk edit or delete (admin) |

**Tests and proctoring**

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/tests/compose` | Build a test from bank questions (admin) |
| PUT | `/assessments/{id}/assign` · `/assessments/{id}/window` | Who takes it, and when (admin) |
| POST | `/assessments/{id}/approve` · `/assessments/approve-bulk` | Publish tests (admin) |
| DELETE | `/assessments/{id}` | Delete a test (admin) |
| GET | `/assessments/{id}/questions` | A learner's paper |
| POST | `/assessments/submit` | Submit answers; returns the graded result |
| POST | `/users/{id}/violation` | Record a proctoring violation |
| GET | `/admin/proctor-events` | Proctoring log (admin) |

**Leads and the live call**

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/leads/practice` | A learner's assigned leads |
| POST | `/leads/assign` · `/admin/leads/bulk-assign` | Give leads to one learner, or to a channel, a team or staff (admin) |
| POST | `/admin/leads/bulk-upload` | Upload a CSV of leads; they are segmented, then the active rules hand them out (admin) |
| GET | `/admin/leads/template` | The lead CSV template: column names and one example row (admin) |
| GET, POST · PUT, DELETE | `/admin/leads/rules` · `/admin/leads/rules/{id}` | Lead assignment rules (admin) |
| POST | `/admin/leads/rules/order` | Set the order rules are tried in (admin) |
| POST | `/admin/leads/rules/apply` | Hand out unassigned leads by the rules (`dry_run` to preview) (admin) |
| GET | `/leads/{id}/guidance` | AI sales guidance for a lead |
| POST | `/leads/{id}/chat` · `/leads/{id}/evaluate` | Live-call turn and scorecard |
| POST | `/tts` | The customer's line as speech (edge-tts) |
| GET, POST | `/roleplay/scenarios`, `/roleplay/sessions`, `/roleplay/sessions/{id}/message`, `/roleplay/sessions/{id}/end`, `/roleplay/sessions/{id}/report` | Scenario roleplay on the Roleplay page |

**Reports and progress**

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/reports/executive` | Executive report: totals, skills, channels, tests, weak topics (admin) |
| GET | `/reports/team-skills?channel=&team_id=` | Team skill averages for a channel and/or a sales campaign (admin) |
| POST | `/reports/executive/ai-summary` | Written summary of that report (admin) |
| GET | `/reports/learner/{id}` | One learner's report (admin) |
| POST | `/reports/learner/{id}/coaching` | Coaching plan for a learner (admin) |
| GET | `/reports/leaderboard` | Leaderboard |
| GET | `/users/{id}/phases` · `/users/{id}/progress` | A learner's journey phases and progress |
| GET | `/gateway/health` | Health of the gateway and every service (outside `/api`) |
