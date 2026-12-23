# video-gen-service: the complete trace

This document follows video-gen-service (port 8004) end to end:
- which button in the UI starts it;
- which API call carries the request;
- which gateway function forwards it;
- which video-service function runs, and every function it calls after that;
- how the finished MP4 gets back to the screen.

Every step is written as `file:line`, with paths from the project root.

For the general wiring (browser → UI server → gateway), see [CONNECTIONS.md](CONNECTIONS.md). For the design of the pipeline, see [Video_Gen.md](Video_Gen.md).

---

## 0. The whole loop on one page

```
 ADMIN UI                         GATEWAY :8000                     VIDEO-GEN :8004                    MONOLITH :8010
 ───────────                      ─────────────                     ───────────────                    ──────────────
 [Generate content] ──POST /api/admin/policies/{id}/regenerate-modules──►  regenerate_modules()
 [Upload document]  ──POST /api/documents/upload──► upload() ─► auto_generate()
                                        │
                                        ▼
                                  run_course() ──POST /courses──────────►  create_course()
                                        │                                    └► CourseEngine.run()
                                        │                                         plan → write → review
                                        │◄──GET /courses/{id} (every 5 s)──  course status + videos
                                        │◄──GET /scripts/{video_id}───────  video.json + audio.json
                                        ├──POST /api/internal/assets/modules──────────────────────────► saves the video row
                                        └──POST /videos/render-script───────►  render_script_video()
                                                                              └► JobStore.create() → worker.wake()
 [Render video] ──POST /api/assets/{id}/render-video──► render_video() ─┘           RenderWorker._loop()
                                                                                     └► run_render_job()  (separate process)
                                                                                          narrate → draw → lip sync
                                                                                          → captions → ffmpeg → MP4
                                  render_sync_loop() ──GET /jobs/{id} (every 5 s)──►  get_job()
                                        └──PATCH /api/internal/assets/{id}/package────────────────────► saves the video URL
 [Stop render] ──POST /api/assets/{id}/stop-render──► stop_render() ──POST /jobs/{id}/cancel──► cancel_job()
 page refresh  ──GET /api/bootstrap──► (assets with preview_video_url) ◄──────────────────────────────── reads the video rows
 <video src="/generated/x.mp4"> ──GET /generated/x.mp4──► generated_media() ──GET /videos/x.mp4──► get_video() → file
```

Two background loops keep things moving:

| Loop | Where it starts | What it does |
|---|---|---|
| Gateway's render sync | `microservices/gateway/main.py:49` starts `render_sync_loop()` | Every 5 seconds, asks the video service about unfinished render jobs and copies each result onto its video |
| Video service's worker | `microservices/video_gen_service/main.py:59-60` starts `RenderWorker` | Takes queued render jobs and runs each in a separate process |

---

## 1. Where the frontend starts it

Every call goes through `api()` in `frontend-v2/js/core.js:17`. It adds the login token (`core.js:19`) and sends `fetch('/api' + path)` (`core.js:23`) to the UI server on 8011. The UI server passes it to the gateway unchanged (`frontend-v2/serve.py:49`).

There are **five triggers**:

| # | Where in the UI | Button | Handler wired at | Handler function | API call it makes |
|---|---|---|---|---|---|
| T1 | Admin → Create Content → Generate | **Generate content** (videos ticked) | `frontend-v2/js/admin/content.js:133` | `generate()`, `content.js:234` | `POST /api/admin/policies/{policyId}/regenerate-modules` (`content.js:260`) |
| T2 | Admin → Create Content → Upload | **Upload document** with "generate now" ticked | `frontend-v2/js/admin/content.js:122` | `upload()`, `content.js:209` | `POST /api/documents/upload` (form data, `content.js:225`) |
| T3 | Admin → Training Videos → open a product | **Render video** / **Re-render** | `frontend-v2/js/admin/videos.js:131` (button), action map `videos.js:151` | `render` action, `videos.js:154` | `POST /api/assets/{id}/render-video` |
| T4 | Admin → Training Videos → open a product | **Stop render** / **Stop all N renders** | `videos.js:130` and `videos.js:114` (buttons) | `stop`, `videos.js:155-157`; `stop-all`, `videos.js:159-162` | `POST /api/assets/{id}/stop-render` (once per video) |
| T5 | Admin preview, learner video page, learner "Watch Remedial Video" | the `<video>` player | `admin/videos.js:120`, `learner/videos.js:102`, `learner/assessments.js:53` | the browser | `GET /generated/<file>.mp4` |

**What T1 sends** (`content.js:255-258`):

```js
{ modules: 6, channel, topic, instructions, voice, render_video }
```

So from this page a run makes at most 6 videos. If you picked different channels, the product's channels are saved first with `PUT /api/policies/{id}` (`content.js:259`).

**What T2 sends** (`content.js:215-224`): the file, `content_name`, `product_type`, `category`, `channel` and `auto_generate`. If you entered notes, `additional_prompt` is sent too.

**How the UI shows progress**

| What | Where |
|---|---|
| Create Content checks `GET /api/admin/auto-generation/{policyId}` every 2.5 seconds until the run is done | `poll()`, `content.js:190-207`; the call is at `content.js:195` |
| Training Videos lists every product's run | `GET /api/admin/auto-generation`, `videos.js:17` |
| While anything is generating or rendering, the page reloads its data every 6 seconds | `videos.js:67-68` |
| An open product refreshes every 6 seconds while one of its videos renders | `watch()`, `videos.js:145-150` |

**How the UI decides what to show for each video.** `videoState()` (`frontend-v2/js/core.js:326-333`) reads the video's `render_status` and `preview_video_url`:
- A video with a URL is **ready**.
- `Processing` means **rendering**, and the Stop button is shown.
- `Script Ready`, `Not Rendered` or `Queued` means **unrendered**, and the Render video button is shown.
- Anything else is **missing**, and Re-render is shown.

The video data comes from `/api/bootstrap` (`core.js:38`), read through `videoBody()` (`core.js:169`).

---

## 2. Gateway: what each trigger calls

The gateway sends every call to video-gen through one shared client (`microservices/gateway/upstreams.py:39`). That client adds `X-Internal-Token` to every request (`upstreams.py:22-25`, token made at `upstreams.py:50-60`). The address `http://127.0.0.1:8004` is set at `microservices/gateway/config.py:26`.

### T1: Generate content → `regenerate_modules()`

| Step | Where | What happens |
|---|---|---|
| 1 | `microservices/gateway/uploads.py:89-90` | The route `POST /api/admin/policies/{policy_id}/regenerate-modules` is received |
| 2 | `uploads.py:98` | `require_admin()` checks the caller is an admin |
| 3 | `uploads.py:100` | The product's details come from the monolith: `GET /api/internal/policies/{id}` |
| 4 | `uploads.py:102` | `modules` becomes a cap on the number of videos (6 from the UI, never more than 20) |
| 5 | `uploads.py:105-107` | If this product is already generating, the request is refused with 409 |
| 6 | `uploads.py:108-110` | Topic and instructions are joined into `focus`; `voice` and `render` are read |
| 7 | `uploads.py:111` | The run is marked "queued" (`ctx.links.set_auto_run`, `microservices/gateway/links.py:81`) |
| 8 | `uploads.py:112` | `regenerate()` is started in the background, and the browser gets its answer straight away (`uploads.py:115`) |
| 9 | `regenerate()`, `uploads.py:72` | It calls `ensure_document()` (`uploads.py:78`), then `run_course()` (`uploads.py:79`), then marks the run done or failed (`uploads.py:82`) |

### T2: Upload with auto-generate → `upload()` → `auto_generate()`

| Step | Where | What happens |
|---|---|---|
| 1 | `microservices/gateway/uploads.py:119-126` | Route and admin check |
| 2 | `uploads.py:134` | The monolith stores the file and creates the product: `POST /api/documents/upload` (handled at `backend/main.py:173`) |
| 3 | `uploads.py:140-143` | If auto-generate was asked for, `auto_generate()` starts in the background |
| 4 | `auto_generate()`, `uploads.py:30` | `ensure_document()` (`:38`), then questions are generated in mcq-gen (`:40`, not part of video-gen), then `run_course()` (`:49`) |

### Both T1 and T2: `ensure_document()` makes sure pdf-service has the brochure

`microservices/gateway/documents.py:20`:

| Step | Where |
|---|---|
| Already linked and still in pdf-service? Use it | `documents.py:25-27` |
| Otherwise, get the file from the monolith: `GET /api/internal/policies/{id}/file` | `documents.py:30` |
| Send it to pdf-service: `POST /documents/upload` (handled at `microservices/pdf_service/main.py:72`) | `documents.py:37` |
| Remember the link | `documents.py:41` (`links.py:59`) |

### Both T1 and T2: `run_course()` drives video-gen

`microservices/gateway/courses.py:82`. **This is where video-gen-service is first called.**

| Step | Where | Call to video-gen |
|---|---|---|
| 1. Start the course | `courses.py:87-89` | `POST /courses` with `document_id`, `policy_id`, `policy_title`, `channel`, `engine`, `max_videos` and `focus` |
| 2. Every 5 seconds, ask for status | `courses.py:105` (loop from `courses.py:101`; wait at `:191`) | `GET /courses/{course_id}` |
| 3. If video-gen briefly can't be reached, retry for about 90 seconds | `courses.py:109-114` | |
| 4. For each video with a finished script, save it | `courses.py:129-132` → `_store_video()`, `courses.py:68` | |
| 4a. Get the script | `courses.py:71` | `GET /scripts/{video_id}` |
| 4b. Build the package the monolith stores | `_package()`, `courses.py:23` (`render_status: "Script Ready"` at `:51`) | |
| 4c. Write the trainer script | `_trainer_script()`, `courses.py:57` | |
| 4d. Save it as a video row in the monolith (status "Needs Review") | `courses.py:75` → `backend/internal_routes.py:79` | |
| 5. Queue its render (if rendering is on) | `courses.py:140-145` | `GET /scripts/{video_id}` (`:142`), then `queue_script_render()` (`:143`), see below |
| 6. Check on each render job | `courses.py:151-158` | `GET /jobs/{job_id}` (`:154`) |
| 7. Work out the progress % and message the UI shows | `courses.py:163-180` | |
| 8. Stop when the course is done, failed or planned, or after 1 hour | `courses.py:185-190` (limits at `gateway/config.py:42`, `:48`) | |
| 9. Record failed videos and the course review | `courses.py:192-197` | |

### `queue_script_render()`: the shared "render this" step (used by T1, T2 and T3)

`microservices/gateway/videos.py:42`:

| Step | Where | Call |
|---|---|---|
| Ask video-gen to render the video | `videos.py:44-45` | `POST /videos/render-script` with `video_spec`, `asset_id` and `narrator_voice` |
| Remember the job, so the sync loop checks on it | `videos.py:46` (`links.py:65`) | |
| Mark the video "Processing" in the monolith | `videos.py:47-48` → `backend/internal_routes.py:98` | `PATCH /api/internal/assets/{id}/package` |

### T3: Render video → `render_video()`

| Step | Where |
|---|---|
| Route `POST /api/assets/{asset_id}/render-video` and admin check | `microservices/gateway/videos.py:86-89` |
| Read the video row from the monolith (`backend/internal_routes.py:69`) | `videos.py:90` |
| Only animation-engine scripts can be rendered; old slide videos are refused | `videos.py:94-100` |
| `queue_script_render()` | `videos.py:95` |
| Answer with the future video address and job id | `videos.py:101-102` |

### T4: Stop render → `stop_render()`

| Step | Where | Call |
|---|---|---|
| Route and admin check | `microservices/gateway/videos.py:105-109` | |
| Read the video row and its `render_job_id` | `videos.py:110-112` | |
| Find any other running or queued jobs for this video | `videos.py:113-115` | `GET /jobs?asset_id=..&status=running` and `...&status=queued` |
| Cancel each one | `videos.py:117-121` | `POST /jobs/{job_id}/cancel` |
| Nothing was running? Answer 409 | `videos.py:122-123` | |
| Set the video back to "Not Rendered", with the note "Rendering was stopped by an admin." | `videos.py:124-126` (note at `:130`) | `PATCH /api/internal/assets/{id}/package` |

### T5: Playing a video → `generated_media()`

| Step | Where |
|---|---|
| `GET /generated/{name}` arrives | `microservices/gateway/videos.py:133` |
| `.mp4` files come from video-gen: `GET /videos/{name}` | `videos.py:136-137` |
| Anything else comes from the monolith | `videos.py:138` |
| `forward()` streams the file back | `microservices/gateway/proxy.py:13` |

### The background sync: copying finished renders back

| Step | Where | Call |
|---|---|---|
| Started when the gateway starts | `microservices/gateway/main.py:49` | |
| Loop: `sync_renders()` every 5 seconds | `render_sync_loop()`, `microservices/gateway/videos.py:180-187` | |
| For each unfinished job the gateway is tracking (`links.py:70`) | `videos.py:162` | `GET /jobs/{job_id}` (`:163`) |
| Job lost (404)? Mark the video "Preview Failed: Re-render it" | `videos.py:164-169` | `PATCH .../package` |
| Still queued or running? Skip it | `videos.py:171-172` | |
| Finished? Copy the result onto the video | `videos.py:173-176`; fields chosen by `_result_fields()`, `videos.py:142-151` | `PATCH .../package` |

`_result_fields()` works like this:
- **succeeded** saves `preview_video_url`, the length and the narration status, and clears the error;
- **failed** saves "Preview Failed" with the error;
- **cancelled** saves "Not Rendered" with the stop note.

---

## 3. Inside video-gen-service: startup

| Step | Where |
|---|---|
| `start.py` runs `uvicorn microservices.video_gen_service.main:app --port 8004` | `start.py:22`, launched at `start.py:165-166` |
| The app is created | `microservices/video_gen_service/main.py:70` |
| Every route except `/health` needs `X-Internal-Token` | `main.py:79` → `microservices/common/service_auth.py:49` |
| The course routes are added | `main.py:80` (`course_routes.py:13`) |
| **Startup** (`lifespan`, `main.py:54`) opens the job store (`main.py:57-58`) | `JobStore`, `microservices/video_gen_service/jobs.py:21`; DB at `video_gen_service/config.py:22` (`data/video_service.db`) |
| Starts the render worker | `main.py:59-60` → `RenderWorker.start()`, `worker.py:38` |
| Opens the course store and engine | `main.py:61-63` (`course_store.py:20`, `course_engine.py:35`) |
| Carries on with courses cut off by a restart | `main.py:64` → `CourseEngine.resume()`, `course_engine.py:51` |
| A pdf-service client is made when needed | `_pdf()`, `main.py:49-51` → `microservices/grounding/retrieval.py` |

**All the endpoints:**

| Endpoint | Function | Called by |
|---|---|---|
| `POST /courses` | `create_course()`, `course_routes.py:44` | gateway `courses.py:87` |
| `GET /courses/{id}` | `get_course()`, `course_routes.py:61` | gateway `courses.py:105` |
| `GET /courses` | `list_courses()`, `course_routes.py:53` | (tools only) |
| `POST /courses/{id}/scripts` | `script_course()`, `course_routes.py:71` | (plan-only runs) |
| `GET /scripts/{video_id}` | `get_script()`, `course_routes.py:99` | gateway `courses.py:71`, `:142` |
| `GET /scripts`, `GET /scripts/{id}/video.json` and `/audio.json` | `course_routes.py:85`, `:109` | (tools only) |
| `POST /scripts/{id}/regenerate` | `regenerate_script()`, `course_routes.py:119` | (tools only) |
| `GET /contracts/{name}` | `course_routes.py:130` | (tools only) |
| `POST /videos/render-script` | `render_script_video()`, `main.py:128` | gateway `videos.py:44` |
| `POST /videos/render` | `render_video()`, `main.py:122` | gateway `videos.py:35` (old slide packages) |
| `GET /jobs` | `list_jobs()`, `main.py:155` | gateway `videos.py:114` |
| `GET /jobs/{id}` | `get_job()`, `main.py:162` | gateway `videos.py:163`, `courses.py:154` |
| `POST /jobs/{id}/cancel` | `cancel_job()`, `main.py:171` | gateway `videos.py:118` |
| `GET /videos/{name}` | `get_video()`, `main.py:183` | gateway `videos.py:137` |
| `POST /scripts/generate` | `generate_script()`, `main.py:192` | (no UI caller today) |
| `POST /admin/rerender-legacy` | `main.py:217` | (tools only) |
| `GET /health` | `main.py:102` | gateway health check |

---

## 4. Part A: planning and writing the scripts (`POST /courses`)

### 4.1 The request arrives
| Step | Where |
|---|---|
| `create_course()` receives it | `microservices/video_gen_service/course_routes.py:44-45` |
| Saves a course row (status `queued`) | `course_routes.py:48` → `CourseStore.create_course()`, `course_store.py:109` |
| Runs `CourseEngine.run()` in the background | `course_routes.py:49` → `spawn()`, `course_engine.py:45` |
| Answers at once with `course_id` | `course_routes.py:50` |

### 4.2 `CourseEngine.run()`: the main flow
`microservices/video_gen_service/course_engine.py:76`

| Step | Where | Calls |
|---|---|---|
| 1. Read the brochure from pdf-service | `course_engine.py:81` → `_document()`, `:65` | `fetch_document()` (`course_engine.py:67`), which asks pdf-service for `GET /documents/{id}` and `GET /documents/{id}/chunks` (`grounding/retrieval.py:41`, calls at `:45`, `:49`) |
| | | `fetch_structure()` (`course_engine.py:69`) asks for `GET /documents/{id}/structure` (`grounding/retrieval.py:62`, call at `:66`) |
| 2. Status → `planning` | `course_engine.py:84` | `update_course()`, `course_store.py:133` |
| 3. **Plan the course** | `course_engine.py:85-86` | `planner.plan_course()` (section 4.3) |
| 4. Save the plan, and one row per planned video | `course_engine.py:87-89` | `update_course()`; `replace_videos()`, `course_store.py:149` |
| 5. Plan-only runs stop here (`planned`) | `course_engine.py:90-92` | |
| 6. **Write all the scripts** | `course_engine.py:93` | `script_all()` (section 4.4) |
| On error: status → `failed`, with the reason | `course_engine.py:96-101` | |

### 4.3 Planning: `planner.plan_course()`
`microservices/video_gen_service/planner.py:645`

| Step | Where | Notes |
|---|---|---|
| Try the AI planner | `planner.py:651-653` → `llm_plan()`, `planner.py:492` | |
| 1. Outline of modules from the whole document | `llm_plan()` → `llm_outline()`, `planner.py:499` → `:252` | The prompt holds a digest of the document (`document_digest()`, `:195`, used at `:258`). AI call: `agent_llm.complete_json("planner", ...)` at `:272` |
| 2. Give each module its chunks of the document | `assign_chunks()`, `planner.py:500` → `:275` | |
| 3. How many videos each module gets | `video_budget()`, `planner.py:506` → `:313` | Some videos are kept back for remedial videos |
| 4. Split a module's chunks across its videos | `split_for_videos()`, `planner.py:513` → `:372` | |
| 5. Plan each video (title, keywords, key points) | `plan_video()`, `planner.py:514` → `:451` → `llm_video()`, `:460` → `:406` | AI call at `planner.py:433`; keywords checked by `_video_keywords()`, `:436` |
| 6. Add remedial ("Getting it right") videos | `planner.py:522-531` | |
| Check the plan against the document | `validate_plan()`, `planner.py:657` → `:121` | Every keyword must appear in the brochure (`in_document()`, `:114`) |
| Cut it to the video limit | `_cap()`, `planner.py:659` → `:634` | |
| Report any part of the document no video covers | `coverage_gaps()`, `planner.py:660` → `:220` | |
| **Fallback:** the AI is down or the plan is unusable, so build one from the headings | `planner.py:666` → `template_plan()`, `:579` | |
| Nothing usable at all, so fail | `planner.py:667-668` | |

### 4.4 Writing every script: `script_all()`
`microservices/video_gen_service/course_engine.py:115`

| Step | Where |
|---|---|
| Status → `scripting` | `course_engine.py:117` |
| Write each pending video | `_script_videos()`, `:118` → `:147` |
| Each video runs inside `_guarded()` (one at a time, a failure is recorded instead of crashing) | `course_engine.py:150` → `:152`; the limit is set at `:42` (`script_concurrency`, `config.py:107`) |
| → `script_video()` for that video (section 4.5) | `course_engine.py:156` |
| Status → `reviewing` | `course_engine.py:121` |
| **Review the course as a whole** | `reviewer.review_course()`, `course_engine.py:122` → `reviewer.py:229` (AI call at `reviewer.py:250`) |
| If a module is weak, plan it again once | `course_engine.py:124-141` → `planner.replan_module()`, `planner.py:672` |
| Status → `done` (at least one usable video) or `failed` | `course_engine.py:142-145` |

### 4.5 One video: `script_video()`
`microservices/video_gen_service/course_engine.py:179`

| Step | Where | Calls |
|---|---|---|
| Load the planned video and the catalogue (the icons and shapes the engine can draw) | `course_engine.py:181-193` | `load_catalogue()` (`contracts.py:178`, file at `config.py:58`) |
| Status → `running` | `course_engine.py:194` | |
| Find the brochure passages for this video | `_passages()`, `course_engine.py:195` → `:164` | Chunks named in the plan, plus a search: `pdf.search()` (`course_engine.py:169`), which asks for `GET /documents/{id}/search` (`grounding/retrieval.py:75`, call at `:80`) |
| **Up to 3 rounds** (`review_rounds`, `config.py:105`) | loop at `course_engine.py:200` | |
| → write the script | `scriptwriter.write_script()`, `course_engine.py:202-203` (section 4.6) | |
| → no usable answer from the AI? That round fails and the next one starts | `course_engine.py:204-214` | |
| → review it | `reviewer.review_script()`, `course_engine.py:215` (section 4.7) | |
| → keep the best round so far | `course_engine.py:218-220` (ranked by `_rank()`, `:27`) | |
| → passed? Stop | `course_engine.py:221-222` | |
| → otherwise, write again using the reviewer's feedback | `reviewer.feedback_for()`, `course_engine.py:225` → `reviewer.py:221` | |
| Final status: `succeeded`, `needs_review`, or `failed` if blockers remain | `course_engine.py:233-237` | |
| Save it | `course_engine.py:238` → `update_video()`, `course_store.py:189` | |
| Also write the files to disk | `_write_files()`, `course_engine.py:240` → `:243`, into `OUTPUT/scripts/<policy>/<course>/m1-v1.video.json` and `.audio.json` (`config.py:57`) | |

### 4.6 Writing: `scriptwriter.write_script()`
`microservices/video_gen_service/scriptwriter.py:652`

| Step | Where |
|---|---|
| Ask the AI for the scene list | `llm_scenes()`, `scriptwriter.py:661` → `:361` |
| → the prompt includes the passages and a summary of the catalogue | `scriptwriter.py:396-401` (`catalogue_brief()`, `:266`) |
| → AI call | `agent_llm.complete_json("script", ...)`, `scriptwriter.py:455` |
| No AI? Build the scenes from brochure sentences (unless "models only" mode) | `scriptwriter.py:662-667` → `template_scenes()`, `:512` |
| Turn the scenes into the two files | `build_outputs()`, `scriptwriter.py:668` → `:111` |
| → numbers written as words ("₹10,29,080" → "ten lakh ...") | `numbers.speak()`, `scriptwriter.py:121` → `numbers.py:56` |
| → scene length from the amount of narration | `scene_seconds()`, `scriptwriter.py:127` → `:104` |
| → an icon picked from the catalogue | `pick_asset()`, `scriptwriter.py:93` |
| Returns (`video.json`, `audio.json`, notes, engine used) | `scriptwriter.py:672` |

### 4.7 Reviewing: `reviewer.review_script()`
`microservices/video_gen_service/reviewer.py:185`

| Step | Where |
|---|---|
| Automatic checks | `auto_checks()`, `reviewer.py:189` → `:75` |
| → the format rules: files match the contracts, every drawn item is in the catalogue, timings line up | `validator.validate()`, `reviewer.py:78` → `validator.py:40` (`_video_rules` `:63`, `_audio_rules` `:144`, `_sync_rules` `:175`) |
| → every figure must appear in the brochure | `figures_in()`, `reviewer.py:81-103` (`numbers.py:131`) |
| → narration copied word for word from the brochure is caught | `copied_run()`, `reviewer.py:66` |
| AI judge (only when the automatic checks found no blockers) | `judge()`, `reviewer.py:192` → `:163`; AI call at `reviewer.py:169` |
| The judge uses the same model as the writer? Its blockers count only as major | `reviewer.py:196-198` |
| Result: `passed`, `issues`, `scores`, and what to redo | `reviewer.py:217-218` |

### 4.8 How every AI call is made: `agent_llm`
`microservices/video_gen_service/agent_llm.py`

| Step | Where |
|---|---|
| `complete_json(role, ...)`, where the role is planner, script or reviewer | `agent_llm.py:94` |
| → `complete()` | `agent_llm.py:68` |
| → each role can use its own provider (settings `<role>_provider`) | `_cfg()`, `agent_llm.py:34-36` |
| → Anthropic | `_anthropic()`, `agent_llm.py:79-80` → `:124` |
| → OpenAI-compatible | `_openai()`, `agent_llm.py:81-82` → `:105` |
| → Ollama (the default) | `agent_llm.py:90` → `microservices/grounding/llm.py:30-34` |
| The planner gets a bigger context window | `context_for()`, `agent_llm.py:58-62` (`planner_num_ctx`, `config.py:87`) |

---

## 5. Part B: rendering the MP4 (`POST /videos/render-script`)

### 5.1 The request arrives and a job is queued
| Step | Where |
|---|---|
| `render_script_video()` receives it | `microservices/video_gen_service/main.py:128-129` |
| Checks the `video.json` can be drawn (format, timeline, animation, catalogue); otherwise 422 | `main.py:131-135` → `validator.validate()`; a matching audio stub is built by `_audio_stub()`, `main.py:143` |
| Builds the job package (`video_spec` plus the voice) | `main.py:136-139` |
| `_enqueue()` | `main.py:140` → `:90` |
| → already rendering the same file? Reuse that job | `main.py:94-96` → `JobStore.active_for_output()`, `jobs.py:110` |
| → otherwise create the job (status `queued`) | `main.py:97` → `JobStore.create()`, `jobs.py:80` (INSERT at `:87`) |
| → wake the worker | `main.py:98` → `RenderWorker.wake()`, `worker.py:46` |
| Answers 202 with `job_id`, `status_url` and `output_name` | `_accepted()`, `main.py:83-87` |

### 5.2 The worker picks the job up
`microservices/video_gen_service/worker.py`

| Step | Where |
|---|---|
| At startup, jobs cut off by a shutdown are queued again | `worker.py:40` → `JobStore.requeue_interrupted()`, `jobs.py:154` |
| A process pool is created (`workers = 1`, `config.py:29`) | `worker.py:43` |
| `_loop()` starts | `worker.py:44` → `:62` |
| Waits while all workers are busy | `worker.py:67-71` |
| Takes the next queued job and marks it `running` | `worker.py:72` → `JobStore.claim_next()`, `jobs.py:117` (UPDATE at `:124`) |
| Nothing queued? Wait for a wake-up or 2 seconds | `worker.py:73-79` |
| **Runs the job in a separate process** | `worker.py:80-81` → `run_render_job()` in `renderer.py`, given the settings from `render_options()` (`worker.py:34-36` → `renderer.py:84`) |
| When the process ends: if it crashed, the job is marked failed | `_done()`, `worker.py:85-94` |

### 5.3 `run_render_job()`: inside the render process
`microservices/video_gen_service/renderer.py:246`

| Step | Where |
|---|---|
| Load the job | `renderer.py:249-250` |
| Make a working folder: `OUTPUT/.work/<job_id>` (`generated_dir`, `config.py:25`) | `renderer.py:251` |
| Use the voice the admin picked for this video | `renderer.py:252-253` |
| **Start watching for Stop:** every check looks at whether the job is now `cancelled` | `renderer.py:255` → `stopping.install()` (`stopping.py:23`) with `stopping.throttled()` (`stopping.py:40`) |
| `progress()` saves the stage and checks for Stop every time it is called | `renderer.py:257-260` → `stopping.checkpoint()` (`stopping.py:34`), `JobStore.set_progress()` (`jobs.py:128`) |
| Stopped while it was waiting? | `renderer.py:263` |
| Pick the renderer: `render_script()` for animation scripts, `render_package()` for old slide packages | `renderer.py:264-265` |
| Success → status `succeeded`, with the result | `renderer.py:266-268` → `JobStore.finish()`, `jobs.py:133` |
| Stopped → return `cancelled` (the job row already says so) | `renderer.py:269-271` |
| Error → status `failed`, with the error | `renderer.py:272-276` |
| Always: stop watching and delete the working folder | `renderer.py:277-279` |

### 5.4 `render_script()`: the steps that make the MP4
`microservices/video_gen_service/renderer.py:143`

The steps run in this order: **narrate**, then **draw**, then **captions**, then **lip sync**, then **combine**.

| # | Step | Where | Calls |
|---|---|---|---|
| 0 | Check the presenter's tools before the slow parts: Rhubarb and the presenter artwork | `renderer.py:163-171` | `find_rhubarb()`, `presenter/lipsync.py:29` |
| 1 | **Narrate every scene** | `renderer.py:172-176` | `narration.narrate()` (section 5.5); returns the scenes re-timed to fit the speech (`narrated.spec`) |
| 2 | **Draw the animation** | `renderer.py:183-186` | `anim_adapter.render()` (section 5.6) → `render.mp4` |
| 3 | **Captions** (on by default, `config.py:102`) | `renderer.py:189` | `_write_captions()`, `renderer.py:115` (section 5.7) → `captions.ass` |
| 4 | **Lip-synced presenter** | `renderer.py:197-213` | `_lip_sync()`, `renderer.py:201` → `:103` → `mouth_cues()`, `presenter/lipsync.py:112` (section 5.8) |
| | | | `rig.Presenter(...)`, `renderer.py:203` → `presenter/rig.py:83` |
| | | | `rig.plan_gestures()`, `renderer.py:209` → `rig.py:49` |
| | | | `rig.frames()`, `renderer.py:210` → `rig.py:168` (the presenter frames, made one at a time as needed) |
| 5 | **Combine** the drawn video, the narration, the presenter and the captions in one ffmpeg pass | `renderer.py:215` | `media.compose()`, `media.py:68` (section 5.9) → `final.mp4` |
| 5b | (No narration, captions only) | `renderer.py:221-225` | `media.burn_captions()`, `media.py:118` |
| 6 | Move the finished file into place in one step, so a player never sees half a file | `renderer.py:228` | `os.replace` → `OUTPUT/<output_name>.mp4` |
| 7 | Return the result: `preview_video_url: /generated/<file>`, length, narrated scenes, `render_status: "Preview Ready"` | `renderer.py:229-243` | `probe_duration()`, `media.py:35` |

Progress stages saved along the way: `narrating`, `rendering`, `lip-sync`, `composing` and `done` (`renderer.py:178`, `:200`, `:214`, `:266`).

### 5.5 Narration: `narration.narrate()`
`microservices/video_gen_service/narration.py:140`

| Step | Where |
|---|---|
| Voice clips are cached in `OUTPUT/.cache/tts` | `narration.py:148` (folder set at `renderer.py:92`) |
| **Choose the voice:** read the ElevenLabs key fresh from the environment or `.env` | `narration.py:152` → `elevenlabs.current_key()`, `elevenlabs.py:24` |
| → there is a key: use ElevenLabs. No voice set? Pick one | `narration.py:153-160` → `elevenlabs.pick_voice()`, `elevenlabs.py:78` |
| → no key: use the free voices | `narration.py:161-164` |
| Make every scene's clip in parallel | `speak_all()`, `narration.py:168-177`, called at `:181` |
| → ElevenLabs clip (cached when possible) | `_eleven_clip()`, `narration.py:61` → `elevenlabs.synthesize()`, `narration.py:72` → `elevenlabs.py:93` (HTTP retries at `_request()`, `:55`) |
| → free clip (cached when possible) | `_free_clip()`, `narration.py:80` → `tts.synthesize()`, `narration.py:93` → `tts.py:86` |
| &nbsp;&nbsp;&nbsp;tries Edge voices first | `tts.py:93` → `_edge()`, `tts.py:44` (`edge_tts.Communicate(...)` at `:58`) |
| &nbsp;&nbsp;&nbsp;then Windows voices | `tts.py:95` → `_sapi()`, `tts.py:64` (PowerShell at `:74`) |
| &nbsp;&nbsp;&nbsp;then silence for the reading time | `tts.py:96-97`, `:107` → `silent_audio()`, `media.py:45` |
| **ElevenLabs fails partway (for example, out of credits)?** The whole video is redone with the free voice | `narration.py:182-188` (`fallback` note at `:186`) |
| Convert each clip to WAV and measure it | `narration.py:196-198` → `to_wav()`, `media.py:62`; `wav_seconds()`, `narration.py:55` |
| **Lengthen scenes whose speech runs long**, and lay the scenes end to end | `fit_timeline()`, `narration.py:200` → `:102` |
| Build one narration track, each clip at its scene's start | `build_track()`, `narration.py:203` → `:121` → `narration.wav` |
| Return the re-timed scenes, the track, the clips, the engine, the voice and any fallback note | `narration.py:204-205` |

### 5.6 Drawing: `anim_adapter.render()`
`microservices/video_gen_service/anim_adapter.py:249`

| Step | Where |
|---|---|
| Is the Node.js engine installed? Otherwise fail with a hint | `anim_adapter.py:254-255` (`available()` `:242`, `engine_dir()` `:226` → `config.py:110`) |
| Translate `video.json` into the engine's project format | `to_engine_project()`, `anim_adapter.py:256` → `:156` (each item via `_element()`, `:107`) |
| Write `project.json` | `anim_adapter.py:262-264` |
| **Run the engine:** `npx ts-node scripts/render.ts project.json --out=render.mp4` (React and Remotion) | `anim_adapter.py:272` → `stopping.run()`, `stopping.py:82` (Stop kills it and its Chrome) |
| The engine failed? Show the end of its output | `anim_adapter.py:277` |

### 5.7 Captions: `_write_captions()` and `captions.py`
| Step | Where |
|---|---|
| Font size scaled to the video's height (54 px at 1080p, `caption_font_size`) | `renderer.py:131` |
| Keep clear of the presenter's corner | `renderer.py:133-135` |
| How many characters fit on a line | `captions.line_chars_for()`, `renderer.py:136` → `captions.py:114` |
| One cue per caption, timed to each spoken clip | `captions.cues()`, `renderer.py:136` → `captions.py:60` |
| → each clip's text split into 1-2 line pieces; a piece never joins two sentences | `chunks()`, `captions.py:43` → `_lines()`, `:19` |
| → words spread evenly over two lines (no single word left alone) | `_balanced()`, `captions.py:30` |
| Write the `.ass` captions file | `captions.write_ass()`, `renderer.py:139` → `captions.py:90` |

### 5.8 Lip sync and the presenter
| Step | Where |
|---|---|
| Mouth shapes for each spoken clip (3 at a time), placed on the video's timeline | `_lip_sync()`, `renderer.py:103-112` |
| → run Rhubarb (Stop-aware) | `mouth_cues()`, `presenter/lipsync.py:112`; run at `:125` → `stopping.run()` |
| → Rhubarb not there? Use the loudness of the audio instead | `_audio_envelope_cues()`, `presenter/lipsync.py:43` |
| Load the presenter artwork | `Presenter.__init__`, `presenter/rig.py:85` (artwork from `config.py:122`; made by `presenter/make_assets.py`) |
| Plan the gestures: wave, explain, emphasis on figure scenes, close | `plan_gestures()`, `rig.py:49` (figure scenes picked at `renderer.py:207-208`) |
| Plan blinks, the same on every render | `plan_blinks()`, `rig.py:73` |
| Draw each frame: mouth, eyes, gesture, breathing | `Presenter.frame()`, `rig.py:131` (mouth shape from `mouth_for()`, `:116`) |
| Hand the frames over one by one | `frames()`, `rig.py:168` |

### 5.9 Combining: `media.compose()`
`microservices/video_gen_service/media.py:68`

| Step | Where |
|---|---|
| The captions filter `ass=captions.ass` | `media.py:79` |
| ffmpeg inputs: the drawn video, the narration WAV and the presenter frames (raw RGBA through stdin) | `media.py:80-83` |
| Lay the presenter over the video, then burn in the captions | the filter chain at `media.py:83` |
| Start ffmpeg (in the captions' folder, so the file path needs no drive letter) | `media.py:93-95` |
| Feed the presenter frames, checking for Stop as it goes | `media.py:99-102` (`stopping.checkpoint()` at `:101`) |
| Wait for ffmpeg (Stop kills it) | `media.py:107` → `stopping.wait()`, `stopping.py:67` |
| The ffmpeg program used | `ffmpeg_exe()`, `media.py:22` |

---

## 6. Part C: stopping a render (`POST /jobs/{id}/cancel`)

| Step | Where |
|---|---|
| The gateway calls `cancel_job()` | `microservices/video_gen_service/main.py:171-180` |
| Mark the job `cancelled`, only if it is queued or running | `JobStore.cancel()`, `jobs.py:139-146` (UPDATE at `:144`) |
| Already finished? 409 | `main.py:178-179` |
| **A queued job:** the worker skips it when its turn comes | `renderer.py:263` (first `checkpoint()`) |
| **A running job:** the next `progress()` or `checkpoint()` call sees `cancelled` and raises `RenderStopped` | `stopping.checkpoint()`, `stopping.py:34`; class at `:16` |
| Any tool running at that moment is killed together with its children | `stopping.run()` (`:82`) / `wait()` (`:67`) → `kill_tree()`, `stopping.py:53` |
| &nbsp;&nbsp;&nbsp;those tools are: ffmpeg (`media.py:29`, `:107`, `:121`), the animation engine (`anim_adapter.py:272`) and Rhubarb (`presenter/lipsync.py:125`) | |
| The render process exits as `cancelled` and deletes its working folder | `renderer.py:269-271`, `:277-279` |
| A late result never overwrites `cancelled` (`finish()` only updates jobs that are still `running`) | `jobs.py:136` |
| Back in the gateway: the video is set to "Not Rendered" | `microservices/gateway/videos.py:124-126` |

---

## 7. Part D: the video reaches the screen

| Step | Where |
|---|---|
| 1. The render finishes and the job row says `succeeded`, with `result.preview_video_url = /generated/<file>.mp4` | `renderer.py:231-233`, `:267` |
| 2. Within 5 seconds the gateway's sync loop sees it (`GET /jobs/{id}`) | `microservices/gateway/videos.py:163` |
| 3. It copies the URL, length and status onto the video in the monolith | `videos.py:173-174` → `backend/internal_routes.py:98` |
| 4. The admin page's timer reloads `/api/bootstrap` | `frontend-v2/js/admin/videos.js:68` or `:147`; `core.js:38` |
| 5. `videoState()` now says **ready** | `frontend-v2/js/core.js:328` |
| 6. **Preview video** shows `<video src="/generated/<file>.mp4">` | `frontend-v2/js/admin/videos.js:120` |
| 7. The browser asks 8011 for the file, and `serve.py` passes `/generated/` paths on | `frontend-v2/serve.py:22`, `:49` |
| 8. The gateway sends `.mp4` requests to video-gen | `microservices/gateway/videos.py:133-137` |
| 9. `get_video()` checks the name is safe, finds the file in `OUTPUT/` (or the older `generated/`) and streams it | `microservices/video_gen_service/main.py:183-189` (name check at `:38`, folders at `config.py:130`) |
| 10. After the admin approves the video (`POST /api/assets/{id}/approve` → `backend/main.py:266`), learners see it | `frontend-v2/js/learner/videos.js:102` |

---

## 8. Where everything is stored

| What | Where | Set at |
|---|---|---|
| Courses, video scripts and render jobs | `microservices/video_gen_service/data/video_service.db` (tables: `courses`, `video_scripts`, `render_jobs`) | `video_gen_service/config.py:22`; tables at `course_store.py:45`, `:62` and `jobs.py:50` |
| Script files (`video.json`, `audio.json`) | `OUTPUT/scripts/<policy>/<course>/` | `config.py:57`, written at `course_engine.py:243` |
| Finished MP4s | `OUTPUT/<name>.mp4` | `config.py:25`, written at `renderer.py:228` |
| Voice cache | `OUTPUT/.cache/tts/` | `renderer.py:92` |
| Working files for one render (deleted afterwards) | `OUTPUT/.work/<job_id>/` | `renderer.py:251`, deleted at `:279` |
| The video rows the UI lists | monolith `training.db` (written through `/api/internal/assets/...`) | `backend/internal_routes.py:79`, `:98` |
| Product ↔ document links, generation runs, tracked render jobs | the gateway's own small DB | `microservices/gateway/links.py:53-105` |

---

## 9. Settings that change the flow

| Setting | Default | Where | Effect |
|---|---|---|---|
| `render_scripts` | `True` | `microservices/gateway/config.py:52` | Off: scripts are stored but never rendered |
| `render_poll_seconds` | `5` | `gateway/config.py:42` | How often the gateway checks courses and jobs |
| `course_timeout_seconds` | `3600` | `gateway/config.py:48` | The gateway stops waiting on a course after this long |
| `review_rounds` | `3` | `video_gen_service/config.py:105` | Write-and-review attempts per video |
| `replan_rounds` | `1` | `config.py:106` | How many times the course check may re-plan a module |
| `script_concurrency` | `1` | `config.py:107` | Scripts written at the same time |
| `workers` | `1` | `config.py:29` | Renders at the same time |
| `narrate_scripts` | `True` | `config.py:113` | Off: silent videos with captions |
| `presenter` | `True` | `config.py:121` | The lip-synced presenter in the corner |
| `captions` | `True` | `config.py:102` | Burned-in captions |
| `generated_dir` | `OUTPUT/` | `config.py:25` | Where MP4s go |
| `VIDEO_ELEVENLABS_API_KEY` (or `TRAINING_ELEVENLABS_API_KEY`) | (none) | environment or `.env`; names at `elevenlabs.py:15`, read at `:24` | Set: ElevenLabs voice. Not set: free voices |
