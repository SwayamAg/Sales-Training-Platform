# Database guide

The platform has **8 SQLite databases**, one per service. No database can read another's tables. Services
link records by storing each other's ids (for example `policy_id`) and asking each other over HTTP.

## Words the UI and the database use differently

Read this first. Several things have one name on screen and another in the code.

| On screen | In the database and API | Notes |
|---|---|---|
| Product | `policies`, `policy_id` | One brochure and its videos, tests and leads |
| Sales campaign | `teams`, `team_id` | A group of learners; members are in `team_members` |
| Channel | `sales_channels.name`, `channel` columns | Tables store the channel **name**, not its id |
| Learner / Sales user | `users` with `role = 'sales'` | Admins and trainers have `role = 'admin'` |
| Trainer | `trainer_id` | The admin who assigned something |
| Training video | `learning_assets` with `asset_type = 'video_package'` | `body` is the video's JSON |
| Module | `learning_assets.chapter`, `video_scripts.module_index` | |
| Test | `assessments` | |
| Roleplay customer (e.g. Sunita) | `roleplay_scenarios` | A scripted persona in the monolith |
| Lead (call practice) | `leads` in roleplay-service | Imported customers; a scored call on one is a row in `lead_calls` |
| Wealth segment / Profile | `leads.wealth_segment` / `leads.profile_tag` | See the lead columns below |
| Document (uploaded brochure) | monolith `uploaded_files`, `policies.file_id` | The API still says `document_id` for it |

## Naming rules

These rules are already used in most tables. Follow them for anything new.

- A column that points at another record is `<thing>_id`: `user_id`, `policy_id`, `team_id`, `scenario_id`, `trainer_id`.
- A list of learner ids is `user_ids` and is stored as a JSON array, e.g. `[3, 7]`.
- Times end in `_at` (`created_at`, `updated_at`, `ended_at`). Durations say their unit (`duration_seconds`, `duration_minutes`).
- Columns holding JSON text end in `_json` in the older tables (`objections_json`). The newer service tables
  (`courses.plan`, `generation_runs.detail`) do not; read the table notes below.
- Money is whole rupees in an integer (`annual_income`, `gst_value`).

Everything renamed is listed in [Renamed tables and columns](#renamed-tables-and-columns) below. Each service renames its own tables and columns in place when it starts (data and ids are kept), and the API still returns and accepts the old names next to the new ones, so older screens keep working.

## Ids that cross databases

This is where most confusion comes from.

| Id | Comes from | Type | Used in |
|---|---|---|---|
| `user_id`, `trainer_id`, `user_ids` | core-auth `users.id` | integer | Every service |
| `team_id` | core-auth `teams.id` | integer | `assignment_rules`, dashboard filters |
| `policy_id` | monolith `policies.id` | integer | assessments, leads, questions, courses, gateway tables |
| `policies.file_id` | monolith `uploaded_files.id` | integer | Monolith only (the API calls it `document_id`) |
| `document_id` | pdf-service `documents.document_id` | **hex string**, e.g. `172b02988f02` | courses, questions, chunks, both `policy_documents` tables |
| `asset_id` | monolith `learning_assets.id` | integer | `user_progress`, video-service `render_jobs`, gateway `render_writebacks` |
| `assessment_id` | assessment-engine `assessments.id` | integer | `attempts`, `proctor_events` |
| `lead_id` | roleplay-service `leads.id` | integer | `lead_calls` |

The monolith's `uploaded_files` row and pdf-service's `documents` row describe the same brochure, with different ids. The gateway's `policy_documents` table connects a policy to its pdf-service document.

**Ids are reused.** The monolith's ids are plain SQLite `INTEGER PRIMARY KEY`s, so after a product is deleted, the next product can get the same id. Other services do not delete their own rows when a product is deleted. A new product could then pick up an old one's rows. The gateway now removes its own rows (`Links.forget_policy`), but questions and roleplay-service's `policy_documents` are still left behind.

## The databases

### Monolith: `training.db` (backend/models.py)

| Table | What a row is |
|---|---|
| `policies` | A product. `channel` is a comma-separated list of channel names. `approval_status`: Needs Review / Approved. `user_ids`: learners it was assigned to directly (Assign button) |
| `uploaded_files` | An uploaded brochure file and its extracted text (the API calls these "documents") |
| `learning_assets` | Training content: a video (`video_package`), `question_bank` or `trainer_script`. Remedial videos have `"video_type": "remedial"` in `body` and appear only after a failed test |
| `user_progress` | Something a learner finished. Today always `progress_type = 'video_watched'` |
| `roleplay_scenarios` | A scripted practice customer: background, income, GST turnover, vehicle value, liabilities, goals, objections |
| `roleplay_sessions` / `roleplay_messages` / `roleplay_evaluations` | A practice conversation, its turns (`role`: trainee or customer), and its score |
| `roleplay_assignments` | A scenario a trainer assigned to a learner, with an optional `due_date` |

### core-auth-service: `auth.db`

| Table | What a row is |
|---|---|
| `users` | A person. `role`: sales or admin. `active`: 0 when deactivated. The three `*_score` columns are running skill averages copied here for speed. `cheat_count`: proctoring violations. `token_version`: increase it to sign the user out everywhere |
| `teams` / `team_members` | Sales campaigns and who is in them. `teams.channel` is comma-separated |
| `sales_channels` | The channel list (HSBC, Canara, ...) |
| `service_meta` | Internal flags, e.g. whether old data was already imported |

### assessment-engine: `assessment.db`

| Table | What a row is |
|---|---|
| `assessments` | A test. `questions_json` is a copy of the questions taken when the test was made. `path_position` is its place in the product's test sequence (passing one unlocks the next). `is_locked`, `active_window_*` control when it can be taken |
| `attempts` | One test taken by a learner (`attempt_type = 'assessment'`) |
| `proctor_events` | Proctoring log: paper issued, tab switch, fullscreen exit, submitted |

### roleplay-service: `roleplay.db`

| Table | What a row is |
|---|---|
| `leads` | A customer to practise calling. `user_id`: the learner it is assigned to (empty = unassigned). See the lead columns below |
| `lead_calls` | A scored practice call on a lead (`attempt_type = 'lead_roleplay'`), with `lead_id`. Ids start at 1,000,000,000 so they never clash with test attempts. The API lists calls next to test attempts, so it also returns `lead_id` as `assessment_id` |
| `assignment_rules` | Rules for handing out unassigned leads. `wealth_segments` and `user_ids` are JSON lists |
| `policy_documents` | Which pdf-service document a policy's brochure is, used to check product claims during calls |

Lead columns that need explaining:
- `wealth_segment`: Rural HNI, Affluent, ... It comes from the assessed income: income + 10% of GST turnover + 20% of vehicle value − 15% of liabilities.
- `profile_tag`: area and car type, e.g. "Rural · Hatchback" (shown as "Profile").
- `occupation`: e.g. Business Owner, Salaried Professional, Farmer, Freelancer.
- `cibil_score`: credit score (300–900). `epfo_status`: provident-fund record (shows salaried work). `gst_registration`: whether the business is GST-registered. `vahan_no`: vehicle registration number. `tier`: Low / Medium / High, set from the CIBIL score in the demo data (750+ High, 650+ Medium).

### pdf-service: `pdf_service.db`

| Table | What a row is |
|---|---|
| `documents` | An uploaded PDF (key `document_id`, a hex string), with what was read from it (title, summary, ...). `index_*`: state of the search index |
| `chunks` | A piece of the text for search and citations (`kind`: text or table) |
| `chunk_vectors` | The embedding of each chunk |
| `document_structures` | The whole document as JSON: pages, outline, tables, images |

### mcq-gen-service: `mcq_service.db`

| Table | What a row is |
|---|---|
| `questions` | The question bank. A question belongs to one channel; generating for several channels makes one copy per channel. `source`: llm, template or legacy. `source_chunk_id`, `page_number`, `citation_text`: the brochure passage it came from. `fingerprint` catches duplicates. `channel`: one channel name or "All" |

### video-gen-service: `video_service.db`

| Table | What a row is |
|---|---|
| `courses` | One generation request. `request`: what was asked. `plan`: the planned modules. `engine`: llm or template planner |
| `video_scripts` | One planned video: its `video_json` / `audio_json` scripts. `video_type`: regular or remedial |
| `render_jobs` | The render queue. `asset_id` is the monolith video the MP4 is for |

### gateway: `gateway.db`

| Table | What a row is |
|---|---|
| `policy_documents` | Policy id → pdf-service document id |
| `render_writebacks` | Renders whose MP4 still has to be copied into the monolith's video (`synced = 1` when done) |
| `generation_runs` | The latest generation run of each product. `detail` is its progress as JSON |

## Renamed tables and columns

| Database | Old name | New name | Why |
|---|---|---|---|
| roleplay.db | `leads.category` | `leads.wealth_segment` | It is the wealth segment; "category" said nothing |
| roleplay.db | `leads.segment` | `leads.profile_tag` | It holds area and car type, not the segment |
| roleplay.db | `leads.family_profile` | `leads.occupation` | It holds the occupation |
| roleplay.db | table `attempts`, column `assessment_id` | table `lead_calls`, column `lead_id` | They are calls on leads, not test attempts |
| roleplay.db | `assignment_rules.categories` | `assignment_rules.wealth_segments` | Matches `leads.wealth_segment` |
| assessment.db | `assessments."order"` | `assessments.path_position` | `order` is an SQL keyword |
| training.db | table `documents` | table `uploaded_files` | Clashed with pdf-service's `documents` |
| training.db | `policies.document_id` | `policies.file_id` | Was an integer while every other `document_id` is a hex string |
| training.db | `roleplay_scenarios.family_profile`, `monthly_budget` | removed | No longer used |
| video_service.db | table `jobs` | table `render_jobs` | Says what the jobs are |
| gateway.db | table `render_jobs` | table `render_writebacks` | Rows wait for a render's result to be written back |
| gateway.db | table `auto_runs` | table `generation_runs` | Says what runs |
| pdf_service.db | table `structures` | table `document_structures` | Says whose structure |

Earlier renames, from before this list: `leads.assigned_to_id` → `user_id`, `roleplay_assignments.assigned_by` → `trainer_id`, `assigned_to_users` → `user_ids`, `policies.source_document_id` → `document_id` → `file_id`.

## Naming problems left to fix

These were left as they are on purpose: each one touches nearly every service, the API routes and the screens, so the risk is larger than the gain.

| Problem | Suggested fix |
|---|---|
| `policies` / `policy_id` are called "Product" everywhere on screen | Use "product" in new code and docs. A full rename is a large change |
| `teams` are "Sales campaigns" on screen | Same as above |
| On/off columns: `users.active`, `assignment_rules.active` vs `is_archived` / `is_locked` | Use `is_` for all, e.g. `is_active` |
| Channel lists stored as comma text (`policies.channel`, `teams.channel`) and learner lists as JSON (`user_ids`) | Join tables (`policy_channels`, `policy_learners`) so they can be queried and joined |

Code notes marked `FUTURE:` describe these and other improvements where they apply. List them with:

```
grep -rn "FUTURE:" backend microservices frontend-v2/js --include='*.py' --include='*.js'
```
