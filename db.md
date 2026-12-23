# Database reference: every table and column

One line for every column in the platform's 8 SQLite databases, checked against the live files.
For how the databases fit together (on-screen words vs table names, ids shared between services, renames,
naming problems still open) read [docs/database.md](docs/database.md). Where each file lives and how to move
it: [Where the files are](#where-the-files-are).

Conventions used everywhere:

- `id` is the row's own key. A column named `<thing>_id` points at another row (`user_id` → a user).
- `user_ids` is a JSON list of learner ids, e.g. `[3, 7]`.
- `*_at` columns are times in UTC. `*_json` columns, and the newer service columns noted below, hold JSON text.
- Money is whole rupees. Scores are percentages (0–100) unless noted.
- Ids that come from another service: `user_id`, `trainer_id`, `team_id` come from `auth.db`; `policy_id`
  and `asset_id` from `training.db`; `document_id` from `pdf_service.db` (a hex string such as `172b02988f02`).

| Database | Owner (port) | Tables |
|---|---|---|
| [training.db](#trainingdb-monolith-8010) | monolith (8010) | policies, uploaded_files, learning_assets, user_progress, roleplay_* (5) |
| [auth.db](#authdb-core-auth-service-8001) | core-auth-service (8001) | users, teams, team_members, sales_channels, service_meta |
| [pdf_service.db](#pdf_servicedb-pdf-service-8002) | pdf-service (8002) | documents, chunks, chunk_vectors, document_structures |
| [mcq_service.db](#mcq_servicedb-mcq-gen-service-8003) | mcq-gen-service (8003) | questions |
| [video_service.db](#video_servicedb-video-gen-service-8004) | video-gen-service (8004) | courses, video_scripts, render_jobs |
| [assessment.db](#assessmentdb-assessment-engine-8005) | assessment-engine (8005) | assessments, attempts, proctor_events, service_meta |
| [roleplay.db](#roleplaydb-roleplay-service-8006) | roleplay-service (8006) | leads, lead_calls, assignment_rules, policy_documents, service_meta |
| [gateway.db](#gatewaydb-gateway-8000) | gateway (8000) | policy_documents, render_writebacks, generation_runs |

---

## Where the files are

Paths are from the project root. Each file is created on the service's first start, and every `*.db` is git-ignored.

| Database | Path | Owner (port) | Main tables | Move it with (`.env`) |
|---|---|---|---|---|
| `training.db` | `training.db` | monolith (8010) | policies, uploaded_files, learning_assets, user_progress, roleplay_scenarios / sessions / messages / evaluations / assignments | `TRAINING_DATABASE_URL` |
| `auth.db` | `microservices/core_auth_service/data/auth.db` | core-auth-service (8001) | users, teams, team_members, sales_channels | `AUTH_DATABASE_URL` |
| `pdf_service.db` | `microservices/pdf_service/data/pdf_service.db` | pdf-service (8002) | documents, chunks, chunk_vectors, document_structures | `DATA_DIR` (the folder) |
| `mcq_service.db` | `microservices/mcq_gen_service/data/mcq_service.db` | mcq-gen-service (8003) | questions | `MCQ_DB_PATH` |
| `video_service.db` | `microservices/video_gen_service/data/video_service.db` | video-gen-service (8004) | courses, video_scripts, render_jobs | `VIDEO_DB_PATH` |
| `assessment.db` | `microservices/assessment_engine/data/assessment.db` | assessment-engine (8005) | assessments, attempts, proctor_events | `ASSESSMENT_DATABASE_URL` |
| `roleplay.db` | `microservices/roleplay_service/data/roleplay.db` | roleplay-service (8006) | leads, lead_calls, assignment_rules | `ROLEPLAY_DATABASE_URL` |
| `gateway.db` | `microservices/gateway/data/gateway.db` | gateway (8000) | policy_documents, render_writebacks, generation_runs | `GATEWAY_DB_PATH` |

Things that look like databases but are not in use:

- **`training.db` also holds old copies** of `leads`, `attempts`, `assessments` and `test_progress` from before the split. Each service copies its rows out once, on its first start (`microservices/common/legacy.py`), and from then on uses only its own database. training.db is opened read-only for this and left as it is.
- **`gateway.db` in the project root** is an empty, unused file left from an early run. The gateway's database is the one under `microservices/gateway/data/`.
- **`backups/cleanup-20261014-111527/`** holds copies of the databases from the October clean-up, under the same relative paths.

Files: uploads in `uploads/`; rendered videos, scripts and the voice cache in `OUTPUT/` and `generated/`.

---

## training.db (monolith, 8010)

Path: `training.db`. Products, their content, and scenario roleplay. It also holds
[old copies of tables](#old-tables-left-in-trainingdb) that other services have since taken over.

### policies: a product ("Product" on screen)

| Column | Meaning |
|---|---|
| `id` | Product id (`policy_id` everywhere else) |
| `title` | Product name, e.g. Promise 4Future |
| `product_type` | Kind of product read from the brochure, e.g. Term Insurance |
| `category` | Training category, e.g. Product Training |
| `channel` | Channels that sell it, comma-separated (`HSBC, Canara`) |
| `target_customer` | Who the product suits, as read from the brochure |
| `summary` | Short description of the product |
| `suitability_rules` | JSON list of conditions and cautions from the brochure (e.g. bonuses are not guaranteed) |
| `file_id` | The uploaded brochure (`uploaded_files.id`); the API still calls it `document_id` |
| `approval_status` | Needs Review or Approved |
| `created_at` | When the product was added |
| `user_ids` | Learners it was assigned to directly with the Assign button |
| `is_archived` | 1 = hidden from learners |

### uploaded_files: an uploaded brochure file

| Column | Meaning |
|---|---|
| `id` | File id (`policies.file_id`) |
| `filename` | Original file name |
| `path` | Where the file is stored on disk (under `uploads/`) |
| `extracted_text` | All text read from the file |
| `status` | Processing state, e.g. Processed |
| `created_at` | Upload time |

### learning_assets: one piece of training content

| Column | Meaning |
|---|---|
| `id` | Asset id (`asset_id` in other tables) |
| `policy_id` | Product it belongs to |
| `chapter` | Where it sits in the course, e.g. "Chapter 1: Product Overview · Video 3: …" |
| `title` | Asset title |
| `asset_type` | `video_package`, `question_bank` or `trainer_script` |
| `body` | The content itself as JSON: a video's script, scenes, render status and MP4 link; a question bank; a script. Remedial videos have `"video_type": "remedial"` here |
| `status` | Needs Review, Approved or Active; learners see only Approved videos |
| `created_at` | When it was generated |
| `ai_notes` | JSON notes from generation (key features, source pages) |
| `user_ids` | Learners it was assigned to directly |

### user_progress: something a learner finished

| Column | Meaning |
|---|---|
| `id` | Row id |
| `user_id` | The learner |
| `asset_id` | The content finished |
| `progress_type` | What happened; today always `video_watched` |
| `created_at` | When |

### roleplay_scenarios: a scripted practice customer

| Column | Meaning |
|---|---|
| `id` | Scenario id |
| `title` | Scenario name |
| `category` | Product area practised, e.g. Term Life, Retirement & Protection |
| `difficulty` | Beginner, Intermediate or Advanced |
| `customer_name` / `customer_age` / `customer_occupation` / `customer_location` | Who the AI customer is |
| `annual_income` | Customer's yearly income (₹) |
| `gst_value` | Customer's yearly GST turnover (₹), for business owners |
| `vehicle_value` | Value of the customer's vehicles (₹) |
| `liabilities` | Outstanding loans (₹) |
| `existing_coverage` | Insurance the customer already has |
| `financial_goals` | What the customer wants (children's education, retirement, …) |
| `concerns` | What worries the customer |
| `objections_json` | JSON list of objections the customer raises |
| `learning_objectives_json` | JSON list of what the learner should practise |
| `initial_message` | The customer's opening line |
| `created_at` | When it was added |

### roleplay_sessions: one practice conversation

| Column | Meaning |
|---|---|
| `id` | Session id |
| `user_id` | The learner |
| `scenario_id` | The customer practised with |
| `status` | `in_progress` or `completed` |
| `duration_seconds` | How long it lasted |
| `turn_count` | Number of messages exchanged |
| `created_at` / `ended_at` | Start and end |

### roleplay_messages: one turn in a session

| Column | Meaning |
|---|---|
| `id` | Message id |
| `session_id` | The conversation |
| `role` | `trainee` (the learner) or `customer` (the AI) |
| `content` | What was said |
| `order_index` | Position in the conversation (0, 1, 2, …) |
| `created_at` | When it was said |

### roleplay_evaluations: the score for a finished session

| Column | Meaning |
|---|---|
| `id` | Evaluation id |
| `session_id` | The conversation scored |
| `user_id` | The learner |
| `overall_score` | Overall score (0–100) |
| `empathy_score` / `persuasion_score` / `product_knowledge_score` | The three skill scores |
| `empathy_breakdown_json` / `persuasion_breakdown_json` / `product_breakdown_json` | JSON: how each skill score was reached |
| `strengths_json` / `improvements_json` | JSON lists: what went well and what to work on |
| `missed_opportunities_json` | JSON list of moments the learner could have used |
| `verified_claims_json` | Product claims the learner made that the brochure supports |
| `incorrect_claims_json` | Claims the brochure contradicts |
| `unverified_claims_json` | Claims the brochure neither supports nor contradicts |
| `critical_misinformation_flag` | 1 = the learner said something seriously wrong about the product |
| `suggested_responses_json` | JSON: better lines the learner could have said |
| `coach_feedback` | Written feedback for the learner |
| `scorecard_json` | The full scorecard as shown on screen |
| `created_at` | When it was scored |

### roleplay_assignments: a scenario a trainer assigned

| Column | Meaning |
|---|---|
| `id` | Assignment id |
| `scenario_id` | The scenario to practise |
| `user_id` | The learner |
| `trainer_id` | The admin who assigned it |
| `due_date` | Optional deadline ("Due by" on screen) |
| `created_at` | When assigned |

---

## auth.db (core-auth-service, 8001)

Path: `microservices/core_auth_service/data/auth.db`. People, sales campaigns and channels.

### users: a person who signs in

| Column | Meaning |
|---|---|
| `id` | User id (`user_id` / `trainer_id` everywhere) |
| `name` | Full name |
| `email` | Sign-in email |
| `enrollment_id` | Employee id, e.g. EMP1001 |
| `password_hash` | Hashed password (the password itself is never stored) |
| `role` | `sales` (learner) or `admin` |
| `branch` | Branch, e.g. HSBC Delhi |
| `channel` | Channel the person sells through (HSBC, Canara, Agency, …) |
| `active` | 0 = deactivated, cannot sign in |
| `product_knowledge_score` / `persuasion_score` / `empathy_score` | Running skill averages, kept here so reports load fast |
| `cheat_count` | Proctoring violations so far |
| `created_at` | When the account was made |
| `token_version` | Raise it to sign the person out everywhere |

### teams: a sales campaign ("Sales Campaign" on screen)

| Column | Meaning |
|---|---|
| `id` | Campaign id (`team_id` elsewhere) |
| `name` | Campaign name |
| `channel` | Channels it covers, comma-separated |
| `description` | Free-text description |
| `created_at` | When it was made |

### team_members: who is in which campaign

| Column | Meaning |
|---|---|
| `user_id` | The learner |
| `team_id` | The campaign |

### sales_channels: the channel list

| Column | Meaning |
|---|---|
| `id` | Channel id |
| `name` | Channel name (HSBC, Canara, …) |
| `created_at` | When it was added |

### service_meta: internal flags (also in assessment.db and roleplay.db)

| Column | Meaning |
|---|---|
| `key` | Flag name, e.g. `legacy_import_v1` |
| `value` | Flag value, e.g. when the one-time copy from training.db ran |

---

## pdf_service.db (pdf-service, 8002)

Path: `microservices/pdf_service/data/pdf_service.db`. Uploaded PDFs, read and indexed for search and citations.

### documents: an uploaded PDF

| Column | Meaning |
|---|---|
| `document_id` | Document id, a hex string (`document_id` everywhere else) |
| `filename` | Original file name |
| `relative_path` | Where the file is, relative to the uploads folder |
| `file_size_bytes` | File size |
| `page_count` | Number of pages |
| `total_characters` | Length of the extracted text |
| `status` | Reading state, e.g. `ready` |
| `title` / `product_type` / `category` / `channel` / `summary` / `target_customer` / `suitability_rules` | What was read from the brochure (copied into `policies` when a product is made from it) |
| `sections` | JSON list of the section headings |
| `chunk_count` | Number of chunks it was split into |
| `created_at` | Upload time |
| `index_status` | Search-index state, e.g. `ready` |
| `index_model` | Embedding model used, e.g. Qwen/Qwen3-Embedding-0.6B |
| `index_error` | Why indexing failed, if it did |

### chunks: a piece of a document, for search and citations

| Column | Meaning |
|---|---|
| `chunk_id` | Chunk id |
| `document_id` | The document |
| `chunk_index` | Position in the document (0, 1, 2, …) |
| `page_number` | Page it came from |
| `section_heading` | Heading it sits under |
| `section_path` | JSON list of headings from the top down to this chunk |
| `content` | The text |
| `token_count` | Length in tokens |
| `kind` | `text` or `table` |

### chunk_vectors: the search embedding of each chunk

| Column | Meaning |
|---|---|
| `chunk_id` | The chunk |
| `document_id` | Its document |
| `model` | Embedding model |
| `dim` | Vector length (1024) |
| `vector` | The embedding, as raw bytes |

### document_structures: the whole document as JSON

| Column | Meaning |
|---|---|
| `document_id` | The document |
| `body` | JSON: pages, outline, tables and images |

---

## mcq_service.db (mcq-gen-service, 8003)

Path: `microservices/mcq_gen_service/data/mcq_service.db`.

### questions: the question bank

| Column | Meaning |
|---|---|
| `id` | Question id (hex string) |
| `legacy_qid` | Id in the old monolith question bank (e.g. `52_10`), for imported questions |
| `document_id` | The brochure it was written from |
| `policy_id` | The product |
| `policy_title` | Product name, copied for display |
| `channel` | One channel, or `All` (generating for several channels makes one copy each) |
| `topic` | What it tests, e.g. Free-look Period |
| `question_type` | `MCQ`, `TrueFalse`, `Short Answer` or `Scenario` |
| `prompt` | The question text |
| `options` | JSON list of choices (MCQ and True/False) |
| `answer` | The correct choice, or the expected answer for written questions |
| `correct_index` | Position of the correct choice in `options` (from 0) |
| `rubric` | JSON list of key words a written answer is graded against |
| `ideal_answer` | A model answer for written questions |
| `explanation` | Why the answer is right, shown after the test |
| `difficulty` | Easy, Medium or Hard |
| `marks` | Marks the question is worth |
| `status` | Needs Review when generated, Approved once an admin approves it |
| `source` | Who wrote it: `llm`, `template` (offline) or `legacy` (imported) |
| `source_chunk_id` | Brochure chunk it came from |
| `page_number` | Brochure page it came from |
| `citation_text` | The brochure passage it is based on |
| `fingerprint` | Hash of the question, used to catch duplicates |
| `created_by` | Admin who generated or added it |
| `created_at` / `updated_at` | Created and last edited |

---

## video_service.db (video-gen-service, 8004)

Path: `microservices/video_gen_service/data/video_service.db`. Course plans, video scripts and the render queue.

### courses: one video-course generation request

| Column | Meaning |
|---|---|
| `id` | Course id (hex string) |
| `document_id` | Brochure it was planned from |
| `policy_id` | The product |
| `title` | Course title |
| `status` | `planning`, `scripting`, `done` or `failed` |
| `engine` | Who planned it: `llm` or `template` (offline) |
| `request` | JSON: what was asked (topic, instructions, channels, voice) |
| `plan` | JSON: the planned modules and videos |
| `review` | JSON: results of the whole-course check |
| `warnings` | JSON list of problems found and fixed while planning |
| `error` | Why it failed, if it did; `Stopped by an admin` for a stopped render |
| `replans` | How many times the plan was redone after the course check |
| `created_at` / `updated_at` | Started and last changed |

### video_scripts: one planned video

| Column | Meaning |
|---|---|
| `id` | `<course>-m<module>-v<video>`, e.g. `0cd9b901ddbe-m1-v1` |
| `course_id` | The course |
| `module_index` / `video_index` | Its module, and its place in the module |
| `title` | Video title |
| `video_type` | `regular`, or `remedial` (shown only after a failed test) |
| `remedial_topic` | The weak spot a remedial video fixes |
| `status` | `pending`, `running`, `succeeded`, `needs_review` (best attempt kept despite reviewer issues) or `failed` |
| `plan_entry` | JSON: this video's entry in the plan (keywords, key points, length) |
| `engine` | Who wrote it: `llm` or `template` |
| `video_json` | The scene-by-scene script the renderer draws |
| `audio_json` | The narration script, one segment per scene |
| `review` | JSON: the reviewer's findings for each writing round |
| `notes` | JSON list of notes (fallbacks used, repairs made) |
| `attempts` | Writing rounds used (up to 3) |
| `error` | Why it failed, if it did |
| `created_at` / `updated_at` | Created and last changed |

### render_jobs: the render queue

| Column | Meaning |
|---|---|
| `id` | Job id (hex string) |
| `kind` | Job kind, `render` |
| `status` | `queued`, `running`, `succeeded`, `failed` or `cancelled` (an admin pressed Stop render) |
| `asset_id` | The `learning_assets` video the MP4 is for |
| `output_name` | MP4 file name, e.g. `asset-54-preview.mp4` (in `OUTPUT/`) |
| `payload` | JSON: the script to draw |
| `progress` | JSON: current stage and scenes done, e.g. `{"stage": "narrating", "scenes_done": 3}` |
| `result` | JSON: the finished file, length, captions and voice used |
| `error` | Why it failed, if it did |
| `attempts` | Times started; a job cut off by a restart is retried, up to 3 |
| `created_at` / `started_at` / `finished_at` | Queued, started and finished |

---

## assessment.db (assessment-engine, 8005)

Path: `microservices/assessment_engine/data/assessment.db`. Tests, test attempts and proctoring.

### assessments: a test

| Column | Meaning |
|---|---|
| `id` | Test id (`assessment_id` elsewhere) |
| `policy_id` | The product it tests |
| `title` | Test name |
| `test_type` | Always `test` |
| `test_number` | Its number shown to learners (Test 1, Test 2, …) |
| `phase` | Learner-journey step it belongs to: 2 = tests (1 is videos, 3 is lead practice) |
| `channel` | Who it is for: a channel, `All`, or `Global` (only its assigned learners) |
| `max_marks` | Total marks |
| `pass_percent` | Score needed to pass (default 70) |
| `duration_minutes` | Time limit |
| `questions_json` | Copy of the questions, taken when the test was made |
| `path_position` | Its place in the product's test sequence; passing one unlocks the next |
| `is_locked` | 1 = locked by an admin, nobody can sit it |
| `active_window_start` / `active_window_end` | It can be taken only between these times (UTC) |
| `status` | Review status; Approved when made (an admin can change it) |
| `user_ids` | Learners it is assigned to |
| `created_at` | When it was made |

### attempts: one test taken by a learner

| Column | Meaning |
|---|---|
| `id` | Attempt id |
| `user_id` | The learner |
| `assessment_id` | The test |
| `attempt_type` | `assessment` |
| `score_percent` | Score (0–100) |
| `product_knowledge_score` / `persuasion_score` / `empathy_score` | Skill scores, where the attempt has them |
| `max_marks` / `earned_marks` | Marks available and marks earned |
| `answers_json` | JSON: each answer given and how it was marked |
| `ai_feedback` | Written feedback on the answers |
| `proctor_warnings` | Warnings during the test (tab switch, fullscreen exit, …) |
| `duration_seconds` | Time taken |
| `created_at` | When it was submitted |

### proctor_events: proctoring log

| Column | Meaning |
|---|---|
| `id` | Event id |
| `user_id` | The learner |
| `assessment_id` | The test |
| `event_type` | `paper_issued`, `tab_switch`, `window_blur`, `fullscreen_exit` or `submitted` |
| `details` | JSON details, e.g. `{"score_percent": 20.0}` on submit |
| `occurred_at` | When it happened |

`service_meta`: same as in [auth.db](#service_meta-internal-flags-also-in-assessmentdb-and-roleplaydb).

---

## roleplay.db (roleplay-service, 8006)

Path: `microservices/roleplay_service/data/roleplay.db`. Leads, practice calls on them, and the rules that hand them out.

### leads: a customer to practise calling

| Column | Meaning |
|---|---|
| `id` | Lead id (`lead_id` elsewhere) |
| `name` | Customer name |
| `masked_phone` | Phone number with digits hidden |
| `age` | Customer age |
| `cibil_score` | Credit score (300–900) |
| `annual_income` | Yearly income (₹) |
| `gst_value` | Yearly GST turnover (₹), for business owners |
| `vehicle_value` | Value of vehicles owned (₹) |
| `liabilities` | Outstanding loans (₹) |
| `location` | City or area, e.g. Mumbai, Rural Village |
| `profile_tag` | Short profile, e.g. Auto Loan Active (shown as "Profile") |
| `wealth_segment` | Ultra HNI, Urban HNI, Urban HNI Salaries, Rural HNI, Affluent, Emerging Affluent or Mass Market, from the assessed income: income + 10% of GST turnover + 20% of vehicle value − 15% of liabilities |
| `occupation` | e.g. Business Owner, Salaried Professional, Farmer |
| `intent` | What the customer showed interest in, e.g. Loan protection |
| `vehicle_profile` | Vehicle owned, e.g. SUV |
| `asset_signal` | Other assets known about the customer (often Unknown) |
| `lead_source` | Where the lead came from, e.g. Bank branch referral |
| `digital_signal` | Online behaviour known about the customer (often Unknown) |
| `confidence_level` | How reliable the lead data is: High, Medium or Low |
| `inferred_need` | The need guessed from the signals |
| `epfo_status` | Provident-fund record (Active shows salaried work) |
| `gst_registration` | Yes if the business is GST-registered |
| `vahan_no` | Vehicle registration number |
| `tier` | Low, Medium or High (from the CIBIL score in the demo data) |
| `user_id` | Learner it is assigned to; empty = unassigned |
| `ai_guidance` | Saved AI sales guidance for this lead |
| `policy_id` | Product suggested for this lead |
| `assignment_reason` | Why it went to this learner (the rule that matched) |

### lead_calls: a scored practice call on a lead

Ids start at 1,000,000,000 so they never clash with test attempts; the API lists the two together.

| Column | Meaning |
|---|---|
| `id` | Call id |
| `user_id` | The learner |
| `lead_id` | The lead called (the API also returns it as `assessment_id`) |
| `attempt_type` | `lead_roleplay` |
| `score_percent` | Overall call score (0–100) |
| `product_knowledge_score` / `persuasion_score` / `empathy_score` | The three skill scores |
| `max_marks` / `earned_marks` | Kept from the shared attempt shape |
| `answers_json` | The call transcript, as JSON turns (`agent` / `customer`) |
| `ai_feedback` | The scorecard's written feedback |
| `proctor_warnings` | Kept from the shared attempt shape (always 0 for calls) |
| `duration_seconds` | Call length |
| `created_at` | When the call ended |

### assignment_rules: rules that hand out unassigned leads

Rules are tried in order. The first active rule whose segments match a lead decides, and the lead goes
to that rule's learner holding the fewest leads.

| Column | Meaning |
|---|---|
| `id` | Rule id |
| `name` | Rule name |
| `position` | Order the rules are tried in (lowest first) |
| `active` | Off = skipped |
| `wealth_segments` | JSON list of segments the rule takes, e.g. `["Rural HNI"]` |
| `channel` | Audience option 1: every learner in this channel |
| `team_id` | Audience option 2: every learner in this sales campaign |
| `user_ids` | Audience option 3: these learners (a rule has one audience) |
| `max_per_learner` | Most leads one learner can hold from this rule; 0 = no limit |
| `created_at` | When it was made |

### policy_documents: which brochure a product uses

| Column | Meaning |
|---|---|
| `policy_id` | The product |
| `document_id` | Its pdf-service document, used to check product claims made during calls |
| `title` | Product name |

`service_meta`: same as in [auth.db](#service_meta-internal-flags-also-in-assessmentdb-and-roleplaydb).

---

## gateway.db (gateway, 8000)

Path: `microservices/gateway/data/gateway.db` (the empty `gateway.db` in the project root is unused).

### policy_documents: product → pdf-service document

| Column | Meaning |
|---|---|
| `policy_id` | The product |
| `document_id` | Its pdf-service document |
| `linked_at` | When the link was made |

### render_writebacks: finished renders to copy back

| Column | Meaning |
|---|---|
| `job_id` | The video-service render job |
| `asset_id` | The `learning_assets` video to update |
| `synced` | 1 = the result (MP4 link or error) has been written into the video |
| `created_at` | When the render was queued |

### generation_runs: the latest generation run of each product

| Column | Meaning |
|---|---|
| `policy_id` | The product (one row each) |
| `status` | `queued`, `running`, `done` or `failed` |
| `detail` | JSON progress: modules, videos, questions |
| `updated_at` | Last change |

---

## Old tables left in training.db

Before the split into services these tables lived in the monolith. Each service copied their rows
once, on its first start, and from then on uses only its own database. Their columns mean the same as in
the live tables; only the names below differ.

| Old table in training.db | Live table | Columns that differ |
|---|---|---|
| `users` | auth.db `users` | `team_ids` (list of campaign ids, replaced by `team_members`); no `token_version` |
| `teams`, `team_members`, `sales_channels` | auth.db, same names | none |
| `assessments` | assessment.db `assessments` | `order` (now `path_position`), `assigned_to_users` (now `user_ids`) |
| `attempts` | assessment.db `attempts`; old roleplay rows went to roleplay.db `lead_calls` | none (`assessment_id` holds the lead id for lead calls) |
| `test_progress` | none (worked out from attempts now) | `test_number`, `status`, `best_score`, `last_attempt_date`: a learner's state and best score on one test |
| `leads` | roleplay.db `leads` | `category` (now `wealth_segment`), `segment` (now `profile_tag`), `family_profile` (now `occupation`), `assigned_to_id` (now `user_id`); no wealth or assignment columns |
