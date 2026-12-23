# Feature breakdown: Canara HSBC Life Sales Training Platform

This document lists every feature of the platform, one at a time. For each one it says what it does, who uses it and where to find it, how it works, the rules it follows, and the code behind it.

The exact lead rules are in [§21](#21-lead-segments-and-matching-in-detail) and the insurance terms in the [glossary (§22)](#22-glossary-insurance-and-sales-terms). Other references: [Navigate.md](Navigate.md) is the screen-by-screen user guide, [Video_Gen.md](Video_Gen.md) covers the video pipeline in full, [backend.md](backend.md) describes every backend file, and [db.md](db.md) explains every database column.

**Contents**

1. [The platform in one page](#1-the-platform-in-one-page)
2. [Accounts, sign-in and access](#2-accounts-sign-in-and-access)
3. [Products and brochures](#3-products-and-brochures)
4. [Document reading and search](#4-document-reading-and-search)
5. [Video courses](#5-video-courses)
6. [Video rendering](#6-video-rendering)
7. [Watching videos (learner)](#7-watching-videos-learner)
8. [Question bank](#8-question-bank)
9. [Tests](#9-tests)
10. [Taking a test and proctoring (learner)](#10-taking-a-test-and-proctoring-learner)
11. [Roleplay scenarios](#11-roleplay-scenarios)
12. [Leads](#12-leads)
13. [Practice calls and the scorecard](#13-practice-calls-and-the-scorecard)
14. [Reports and analytics](#14-reports-and-analytics)
15. [Dashboards and the learner journey](#15-dashboards-and-the-learner-journey)
16. [People: users, channels and sales campaigns](#16-people-users-channels-and-sales-campaigns)
17. [AI models and what happens without them](#17-ai-models-and-what-happens-without-them)
18. [Security](#18-security)
19. [Running, operating and maintaining it](#19-running-operating-and-maintaining-it)
20. [Known limits](#20-known-limits)
21. [Lead segments and matching in detail](#21-lead-segments-and-matching-in-detail)
22. [Glossary: insurance and sales terms](#22-glossary-insurance-and-sales-terms)

---

## 1. The platform in one page

The platform turns one product brochure into a complete sales training programme and then checks that each salesperson is ready to sell.

| Step | Feature | Who |
|---|---|---|
| 1 | Upload a product brochure (PDF, DOCX or TXT) | Admin |
| 2 | The platform reads it and builds a searchable index of it | System |
| 3 | AI writes a narrated, animated **video course** and a **question bank** from it, citing brochure pages | System |
| 4 | Admin reviews and approves the videos and questions, then builds **tests** | Admin |
| 5 | Learners watch the videos, then sit a **proctored test** | Learner |
| 6 | Learners practise **sales calls with an AI customer**, by voice or text, and get a scorecard that checks every product claim against the brochure | Learner |
| 7 | Learners who pass are given **leads** matched to their skills, and can rehearse each call first | System and learner |
| 8 | Managers see readiness by channel, sales campaign and learner, with AI summaries | Admin |

There are two roles: **admin** (trainers and managers) and **sales** (learners). The web interface (v2, the only UI) runs at http://127.0.0.1:8011.

---

## 2. Accounts, sign-in and access

### Sign-in
- **What:** users sign in with email and password. The UI then shows the admin or learner menu, depending on their role.
- **How:** core-auth-service checks the password and issues a signed token (a JWT) that lasts one working day (12 hours). The browser sends it with every call. When the token expires, the UI signs the user out.
- **Rules:**
  - An unknown email and a wrong password get exactly the same answer, so the login cannot be used to find out which emails exist.
  - Deactivated users cannot sign in.
- **Code:** `microservices/core_auth_service/main.py` (`login`), `tokens.py`, `frontend-v2/js/app.js`.

### Login rate limits
- **What:** stops password guessing.
- **Rules:**
  - Each IP address gets 30 attempts in 5 minutes.
  - Each email gets 5 failures in 15 minutes. After that the email is locked for a while, even for the right password. Other accounts are not affected.
  - A successful login resets the email's failure count.
  - A blocked user is told how many minutes to wait.
- **Code:** `microservices/core_auth_service/ratelimit.py`.

### Signing out everywhere
- **What:** some changes sign the user out on every device at once: a new role, channel, email or password, or deactivation.
- **How:** each user has a `token_version`. Those changes raise it, and tokens carrying the old version stop working.

### Who can see what
- **Rules:**
  - Learners only ever see their own data: their tests, leads, calls and reports.
  - Admin pages and admin API routes refuse learners with HTTP 403.
  - The browser cannot pretend to be someone else. Only the gateway checks logins, and services take the caller from the gateway's headers, never from the request body.
- **Code:** `microservices/gateway/identity.py`, `microservices/common/identity.py`.

---

## 3. Products and brochures

A **product** (called `policy` in the code) is one insurance plan with its brochure, videos, questions and tests.

### Upload a brochure
- **Where:** Admin → Create Content → *Upload document*.
- **What:** upload a PDF, DOCX or TXT (up to 50 MB and 300 pages), with a name, category, product type and channel.
- **How:**
  - The monolith stores the file and creates the product.
  - The gateway links it to pdf-service, which reads and indexes it (section 4).
  - If automatic generation is on, the gateway then generates questions and a video course from the brochure in the background (sections 5 and 8). Progress is shown on the page.
- **Code:** `microservices/gateway/uploads.py`, `backend/main.py` (`upload_document`).

### Edit, approve, archive and delete a product
- **Where:** Admin → Training Videos, on each product.
- **What each action does:**
  - **Edit** changes the title, product type, category or channels.
  - **Approve** makes the product live.
  - **Archive** hides the product without deleting it; pressing it again brings it back.
  - **Delete** removes the product and its videos, and **retires its tests**. Past call records are kept.
- **Also:** when a product changes, the AI guidance cached on leads is cleared, so it never recommends a changed or deleted product.
- **Code:** `microservices/gateway/roleplay.py` (`_policy_change`, `delete_policy`).

### View the original PDF
- **Where:** *View Original PDF* on a product or video.
- **What:** opens the brochure the content was built from, so the admin can check a claim.

### Assign a product
- **What:** assign a product to a channel, a sales campaign, chosen learners, or everyone.
- **Code:** `backend/ext_routes.py`, `frontend-v2/js/admin/assign.js`.

---

## 4. Document reading and search

Everything the AI writes or checks is grounded in the brochure through this feature.

### Reading the document
- **How:** pdf-service extracts:
  - the text of each page;
  - **tables**, kept as Markdown tables;
  - **scanned pages**, read with OCR (Tesseract, when installed);
  - the **heading outline**, taken from PDF bookmarks when present, otherwise from headings in the text;
  - images larger than 200 px (smaller ones are logos and icons), and metadata.
- **Text clean-up:** broken characters and ligatures from PDF extraction are fixed. Brand lines and product codes are not mistaken for headings.
- **Code:** `microservices/pdf_service/extractor.py`.

### Chunking
- **What:** the text is split into chunks of about 500 tokens, with a 50-token overlap.
- **Rules:**
  - A heading always starts a new chunk, and a chunk never spans two sections or two pages. So every answer can cite its page and section.
  - Each table is a chunk of its own.
  - Exact duplicate chunks are dropped.
- **Code:** `microservices/pdf_service/chunker.py`.

### Hybrid search
- **What:** finds the passages that best answer a question, even when they use different words.
- **How:**
  1. Keyword search (BM25) and meaning-based search (Qwen3-Embedding-0.6B) each produce a ranked list.
  2. The two lists are merged by reciprocal-rank fusion.
  3. A cross-encoder (bge-reranker-v2-m3) reranks the result.
- **Fallback:** if the embedding model is not installed or fails to load, search uses keywords alone, and the health check reports "keyword-only".
- **Code:** `microservices/pdf_service/retriever.py`.

### Re-indexing
- **What:** reads stored documents again and rebuilds their search vectors, for example after a chunker change or a new embedding model.
- **How:** `scripts/reindex_pdf_documents.py`, or `POST /admin/reindex` on pdf-service. A dry run reports what would change; `--apply` makes a backup first.

---

## 5. Video courses

### Generate a video course
- **Where:** Admin → Create Content → *Generate content*.
- **Inputs:** the product, one or more channels, a topic, extra instructions, a narrator voice, whether to render, and how many videos to make. The Create Content page asks for at most 6 videos per run. The engine's own limits are up to 4 modules of up to 3 videos each, at most 10 videos, 2 of them kept for remedial videos. Each video lasts 1 to 3 minutes.
- **How:** video-gen-service runs a pipeline of AI agents:

| Stage | What happens |
|---|---|
| **Plan** | A planner agent reads the brochure's outline and plans modules, then videos, then the keywords each video teaches. It covers every part of the document, and the admin's topic and instructions steer it. If the plan is unusable, a template planner builds one from the brochure's headings |
| **Write** | For each video, a script agent writes the scenes and two files: `video.json` (what is drawn) and `audio.json` (what is said) |
| **Check** | Every figure is checked against the brochure. A validator checks both files against the contracts, the animation engine's catalogue and the timing rules, and sends problems back to be fixed |
| **Review** | A reviewer agent checks each script (up to 3 rounds), then the course as a whole. It can re-plan a weak module once |
| **Store** | The gateway saves each finished script as a video with status **Needs Review** |
| **Render** | Each video is turned into an MP4 (section 6) |

- **Progress:** shown live on Create Content and Training Videos (Generating, then Rendering, then Needs Review). Only one run per product can be active at a time.
- **Code:** `microservices/video_gen_service/` (`planner.py`, `scriptwriter.py`, `validator.py`, `reviewer.py`, `course_engine.py`), `microservices/gateway/courses.py`.

### Lecture-style scripts
- **What:** the narration reads like a lesson from a trainer, not a reading of the brochure.
- **Rules:**
  - A video has 5 to 10 scenes.
  - Each scene teaches one idea in three or four sentences (about 35 to 45 words), so there is time to explain *why* it matters and give an example.
  - Narration copied word for word from the brochure is caught and sent back to be rewritten.
  - A figure shown on screen but never spoken is removed.
- **Code:** `microservices/video_gen_service/scriptwriter.py` (`llm_scenes`), `reviewer.py` (`auto_checks`).

### Quality safeguards
- **Rules:**
  - A video that never passes review fails on its own; the rest of the course carries on.
  - A worse rewrite never replaces a better earlier draft.
  - A reviewer using the same model as the writer cannot fail a video by itself.
  - In "models only" mode, an unusable model answer fails the video instead of quietly using template text.

### Generate a single module
- **What:** creates one video module on a chosen topic, from the product's brochure.
- **How:** a request to the gateway's content module route. The topic must appear in the document; otherwise the request is refused.
- **Code:** `microservices/gateway/videos.py` (`content_module`), `microservices/video_gen_service/scripts.py`.

### Regenerate a product's modules
- **What:** replaces a product's videos with a new course generated from its own brochure. It never replaces the built-in sample chapters.
- **Code:** `microservices/gateway/uploads.py` (`regenerate`).

### Remedial videos
- **What:** short revision videos (`video_type: "remedial"`) for learners who failed a test.
- **Rules:** they are kept out of the normal course list. A learner sees one only through *Watch Remedial Video* after failing.

### Review and approve videos
- **Where:** Admin → Training Videos.
- **What:**
  - Every product is listed with its videos and their status: Generating, Rendering, Needs Review, Published or Failed.
  - The admin can preview, approve (one or all), re-render, assign, archive or delete.
  - Failed renders show the reason.
  - The page refreshes itself while work is running.
- **Code:** `frontend-v2/js/admin/videos.js`.

---

## 6. Video rendering

### The render queue
- **What:** turns a script into a 1080p MP4 in the background, so the admin never waits on a page.
- **How:**
  - Renders are queued in a job table and run in separate worker processes, so encoding never slows the API.
  - The gateway checks every 5 seconds and copies finished results (video URL, length, narration status) onto the video.
- **Rules:**
  - Asking to render the same file twice reuses the job already running.
  - Jobs cut off by a shutdown are queued again on the next start.
  - A job the video service has lost is marked failed with "Re-render it", so it never shows "Processing" forever.
- **Code:** `microservices/video_gen_service/jobs.py`, `worker.py`, `microservices/gateway/videos.py` (`sync_renders`).

### Stop a render
- **Where:** Admin → Training Videos → *Stop render* on one video, or *Stop all*.
- **What:** stops a queued or running render straight away.
- **How:**
  - The job is marked **cancelled**.
  - The worker checks for this every few seconds and kills the tools it started (ffmpeg, the Node.js engine, lip-sync) together with their child processes.
  - The video goes back to **Not Rendered** with a note that it was stopped, and can be rendered again later.
  - A stopped job keeps its cancelled status even if the worker reports a result afterwards.
- **Code:** `microservices/video_gen_service/stopping.py`, `microservices/gateway/videos.py` (`POST /api/assets/{id}/stop-render`).

### Animated scenes
- **What:** each scene is drawn by the vector animation engine, using React and Remotion on Node.js. It shows characters, icons, charts, comparisons and calculations, with camera moves and transitions.
- **How:** `anim_adapter.py` translates `video.json` into the engine's format and runs it. Scene transitions are aligned so every scene starts exactly where `video.json` says.
- **Code:** `microservices/video_gen_service/anim_adapter.py`, `vector-anim-engine/`.

### Narration
- **What:** every scene is spoken.
- **Which voice is used:**
  1. **ElevenLabs**, when an API key is set and the account has enough credits for the whole video.
  2. Otherwise the **free voices**: Microsoft Edge's Indian English voices, then Windows built-in voices, then timed silence.
- **Rules:**
  - The key is read fresh on every render, from the environment and then `.env`.
  - If ElevenLabs fails partway (for example, out of credits), the **whole video** is narrated with the free voice, so voices are never mixed and the render does not fail.
  - Finished clips are cached, so re-rendering the same text costs nothing.
  - Scenes whose speech runs longer than planned are lengthened to fit, and the scenes after them move later.
- **Code:** `microservices/video_gen_service/narration.py`, `elevenlabs.py`, `tts.py`.

### Spoken numbers
- **What:** numbers are read the way an Indian trainer would say them. For example, "₹10,29,080" is read as "ten lakh twenty-nine thousand and eighty rupees", "8%" as "eight percent", and years are read as years.
- **Code:** `microservices/video_gen_service/numbers.py`.

### Presenter with lip sync
- **What:** a 2D presenter in the corner of the video talks along with the narration.
- **How:**
  - Mouth shapes follow the speech, using Rhubarb Lip Sync when installed and otherwise the audio's loudness.
  - The presenter blinks at natural intervals, tilts their head and breathes gently.
  - Gestures play at the right moments: a wave to greet, explaining, emphasis, and a close.
  - Frames are identical on every render of the same script.
  - If lip-sync is configured but missing, the job fails at once, before the slow render.
- **Code:** `microservices/video_gen_service/presenter/` (`rig.py`, `lipsync.py`, `make_assets.py`).

### Burned-in captions
- **What:** captions are drawn onto the video, timed to the voice.
- **Rules:**
  - Font size is 54 px, with at most two lines at a time.
  - A caption never joins two sentences.
  - The words are balanced across the two lines, so one word is never left alone on the second line.
  - Captions stay clear of the presenter.
  - Silent scenes have no captions.
- **Code:** `microservices/video_gen_service/captions.py` (setting: `VIDEO_CAPTION_FONT_SIZE`).

### Where videos are saved
- New renders go to `OUTPUT/`, next to `uploads/`. Older renders stay in `generated/` and are still served.

### Re-render old videos
- **What:** renders again the monolith's old video assets whose MP4 is missing. A dry run lists what would be rendered.
- **Code:** `microservices/video_gen_service/legacy.py` (`POST /admin/rerender-legacy`).

---

## 7. Watching videos (learner)

- **Where:** Learner → Training Videos.
- **What:**
  - A library of the products released to the learner's channel.
  - A course view with the video player and the list of chapters.
  - Three tabs beside the player:
    - **AI Study Notes:** key features, talking points and pitfalls, written by the AI the first time anyone opens the module, then cached.
    - **Script:** the trainer script, scene by scene.
    - **Objections:** customer objections and how to answer them.
- **Progress:** watching a video records it. Watched videos count towards Phase 1 of the journey (section 15).
- **Code:** `frontend-v2/js/learner/videos.js`, `backend/main.py` (`generate_study_notes`, `update_progress`).

---

## 8. Question bank

### Generate questions
- **Where:** Admin → Create Content → *Generate questions*.
- **Inputs:** the product, one or more channels, how many questions (1 to 30), difficulty (Easy, Medium, Hard or Mixed), question types and extra instructions.
- **Question types:**
  - **MCQ** and **Scenario** are always included. They are ticked and cannot be unticked.
  - **True/False** is optional.
  - **Short Answer** questions can be added by hand.
- **How:**
  - mcq-gen-service searches the brochure for passages on each topic and asks the AI for questions in **batches of 5**. Asking a small local model for 30 at once overran its time and context.
  - Each question keeps its source chunk, page and the exact sentence it came from.
  - Every AI answer is checked against its passage, and figures that are not in the brochure are rejected.
  - When the AI's time budget (8 minutes) runs out, or the AI is down, the rest are built from facts in the brochure: days, years, percentages and rupee amounts.
  - Questions are generated once, for the first channel, and copied into each extra channel's bank with the same page citations. Extra channels cost no AI time.
- **Rules:**
  - Duplicates are never added: a fingerprint of question and answer is checked.
  - A document with no policy facts is refused instead of being filled with made-up questions.
  - Every new question starts as **Needs Review**.
- **Code:** `microservices/mcq_gen_service/generator.py`, `microservices/grounding/facts.py`, `microservices/gateway/questions.py`, `frontend-v2/js/admin/content.js`.

### Validate questions
- **Where:** Admin → Question Validation.
- **What:**
  - Filter by status, channel, product and type.
  - Approve, reject, edit or delete a question, or move it to another channel.
  - Bulk actions: select all N, then approve, reject, move or delete all N.
- **Rules:** a hand edit is checked; for example, an MCQ's answer must be one of its options. Only approved questions can go into tests.
- **Code:** `frontend-v2/js/admin/questions.js`, `microservices/mcq_gen_service/storage.py`.

### Add a question by hand
- **What:** an admin writes a question for a product (or a general one), which is saved as Approved.

### Legacy question import
- **What:** on first start, the gateway copies the old question banks out of the monolith's database into mcq-gen-service. Placeholder and invalid questions are skipped.
- **Code:** `microservices/mcq_gen_service/legacy_import.py`.

---

## 9. Tests

### Build a test
- **Where:** Admin → Test Management → *Create test*.
- **What:** a four-step composer:
  1. Details: title, product, length and pass mark.
  2. Questions from the bank.
  3. Audience and the time window when the test is open.
  4. Review and publish.
- **Rules:**
  - Questions are **copied into the test** when it is built, so later edits to the bank never change a test already given.
  - The gateway looks the questions up itself; questions sent by the browser are ignored.
  - The pass mark defaults to 70% and is capped at 100%.
- **Code:** `frontend-v2/js/admin/tests.js`, `microservices/gateway/assessments.py`, `microservices/assessment_engine/main.py`.

### Dynamic tests
- **What:** each learner gets their own random mix of MCQ and scenario questions from a pool.
- **How:** the draw is seeded with the test and learner ids, so the same paper can be rebuilt for reports.

### Assign, schedule, approve and delete tests
- **What:**
  - Assign a test to a channel, a sales campaign, chosen learners, or everyone.
  - Set the dates it is open.
  - Approve tests one at a time or in bulk.
  - Delete a test.
- **How:** core-auth-service turns the chosen audience into a list of active learners.

---

## 10. Taking a test and proctoring (learner)

### Sitting a test
- **Where:** Learner → Assessments → *Start Test*.
- **What:** the test runs full screen with a countdown, one question at a time.
- **Rules:**
  - Answers are never sent to the browser while a test is in progress.
  - Only learners the test is assigned to can open or submit it.
- **Code:** `frontend-v2/js/learner/assessments.js`.

### Grading
- **How:**
  - MCQ and True/False answers are right or wrong.
  - Written answers (scenario and short answer) are marked against the question's rubric. Answers that are just a list of keywords, repeat the question, or are fragments get less credit. A written answer earning under 60% of its marks counts as wrong, and its topic as weak.
- **Soft-skill scores:**
  - Empathy, persuasion and language are rated by the AI from **scenario answers only**, never from MCQs.
  - Blank or token answers ("idk", "na", fewer than 5 words) score 0 and are never sent to the AI.
  - A skipped question lowers the average, and the feedback says how many were skipped.
  - If the AI's reply is unusable, no soft-skill score is given rather than a guess.
- **Code:** `microservices/assessment_engine/grading.py`, `feedback.py`.

### Results
- **What the learner sees:**
  - their score and pass or fail;
  - weak topics and the videos to revise;
  - feedback on their written answers;
  - *Watch Remedial Video* if they failed;
  - a full answer review;
  - *Retake Assessment* where allowed.
- **After grading:** passing a test can unlock My Leads (section 12), and the learner's skill scores and lead matching are refreshed.

### Proctoring
- **Rules:**
  - Leaving full screen, switching tabs or leaving the window is a violation. The first gives **one warning**; the second **submits the test automatically**.
  - Every event (paper issued, violation, submitted) is recorded on the server. The server's record wins over anything the browser claims.
  - A submission well after the time limit is flagged as **overtime**.
  - Answers submitted without a paper having been issued are flagged.
  - Each learner's violation total (`cheat_count`) appears in their report.
- **Code:** `microservices/assessment_engine/main.py` (`proctor_event`, `submit`).

---

## 11. Roleplay scenarios

### The scenario path
- **Where:** Learner → Roleplay.
- **What:** scripted customer personas in three levels: Beginner, then Intermediate, then Advanced.

| Level | Customer | Situation |
|---|---|---|
| Beginner | Priya Sharma, 32, software engineer | Young professional with a dependent family |
| Beginner | Sunita Mehta, 28, marketing consultant | First-time buyer: tax saving, starting early |
| Intermediate | Rajesh Verma, 46, spare-parts trader | Sceptical business owner who wants "money back" |
| Advanced | Amit Patel, 55, general manager | Pre-retiree worried about health and exclusions |

- **Rules:**
  - A call **passes** with 60/100 or more and no high-severity compliance flag.
  - A level opens only when **every** scenario in the level below has been passed. The server refuses to start a locked scenario, so the lock cannot be bypassed from the browser.
- **What the learner sees:** each scenario's status (locked, not started, attempted or passed), their best score and their past attempts with full reports.
- **Code:** `backend/roleplay_routes.py` (`learner_path`), `frontend-v2/js/learner/roleplay.js`.

### Trainer assignments with due dates
- **Where:** Admin → Roleplay → *Assign Roleplay*.
- **What:**
  - Assign scenarios to learners, a sales campaign or a channel, with an optional due date.
  - The learner sees "Assigned by your trainer" and, in red, "Due by <date>" or "Overdue". The due date also appears on their calendar.
  - The admin page shows every learner's progress through every scenario, and assignments can be removed.

### Abandon a call
- **What:** a learner can leave a call without it being scored.

---

## 12. Leads

### Upload leads
- **Where:** Admin → Leads → *Bulk Upload CSV*, with *Download template*.
- **What:** add leads from a CSV file of up to 5,000 rows.
- **Rules:**
  - The template's headers are the database column names. Common spoken headers ("income", "loans", "cibil", ...) are accepted too.
  - Bad rows are skipped and listed; they do not fail the upload.
  - Leads are assigned straight after the upload (admin rules first, then performance matching). The upload is kept even if assignment fails.
- **What a lead holds:** name, masked phone, age, location, occupation, intent and need, lead source, confidence level, CIBIL score, annual income, GST turnover, vehicle value, loans, EPFO status, GST registration, vehicle number and the product it is for.
- **Code:** `microservices/roleplay_service/leads.py`.

### Wealth segments
- **What:** each lead is placed in a wealth segment, from Mass Market up to Ultra HNI.
- **How:** an **assessed income** is worked out:

  annual income + 10% of GST turnover + 20% of vehicle value − 15% of loans (never below zero)

  That figure decides the segment. The CIBIL score is deliberately not used. The thresholds are in [§21](#wealth-segment).

### Assignment rules (admin overrides)
- **Where:** Admin → Leads → *Assignment Rules*.
- **What:** ordered rules such as "leads in these segments go to this channel, sales campaign or these learners, at most N each".
- **Rules:**
  - For each unassigned lead, the first active rule that matches decides.
  - Within a rule, the learner holding the fewest leads gets the next one.
  - Rules can be added, edited, switched on or off, reordered, deleted, and run on demand (*Apply Rules Now*).

### Performance matching (automatic)
- **Where:** Admin → Leads → *Performance Matching*. The preview shows each learner's tier and the leads they would get; *Assign Now* hands them out.
- **When it runs:** automatically after every graded test, every scored call and every lead upload.
- **How:**
  - Each learner gets a skill profile scored 0 to 10: product knowledge, judgement, persuasion and empathy. It is built from their latest test attempts and last three scored calls.
  - A **gate**: a learner gets leads only with a passed test, at least one scored call, and no compliance hold.
  - A **tier** sets how many open leads they may hold and which segments they may get:

    | Tier | Open leads |
    |---|---|
    | Starter | 5 |
    | Silver | 10 |
    | Gold | 15 |
    | Platinum | 20 |

  - Leads are matched to strengths. For example, strong persuaders get cold leads and strong empathy gets family leads. Customers aged 60 and over need clean compliance and empathy of 6 or more.
  - Each lead stores **why** it was given, and the learner sees it.
  - Assigning a lead by hand clears that reason.
- **Code:** `microservices/roleplay_service/performance.py`, `matching.py`. Full formulas: [§21](#who-gets-which-lead).

### Manual assignment
- **What:** an admin can assign chosen leads (one or many) to a learner, a channel or a sales campaign.

### My Leads (learner)
- **Where:** Learner → My Leads. It stays **locked until the learner passes a test**, and says so.
- **What:**
  - The learner's assigned leads, each with the reason it was given.
  - A tier panel: their tier, strengths, weaknesses and what would unlock more leads.
  - **AI guidance** for each lead: how to open, needs to explore, which real product to suggest, and likely objections. It is generated once and cached, it names only real products, and it is cleared when products change.
  - *Rehearse call* to practise the call first (section 13).
- **Code:** `frontend-v2/js/learner/leads.js`, `microservices/roleplay_service/calls.py` (`sales_guidance`).

---

## 13. Practice calls and the scorecard

Roleplay scenarios (section 11) and lead rehearsals (section 12) share one call screen and one scorecard.

### The call screen
- **What:**
  - The learner speaks, using the browser's speech recognition in Chrome or Edge, or types.
  - The customer replies in text and by voice, using an Indian English neural voice (up to 600 characters per line) and falling back to the browser's own voice.
- **Code:** `frontend-v2/js/learner/call.js`, `microservices/roleplay_service/tts.py`.

### The AI customer
- **Rules:**
  - The customer behaves like a real person who has just picked up the phone. They do not know who is calling until told, never name the company or product first, and do not volunteer their needs.
  - Objections come out gradually.
  - The customer knows their money facts (income, GST turnover, vehicle, loans) and does not invent family details.
  - If the learner makes a claim the brochure contradicts, the customer **pushes back**: "that's not what I understood, where does the brochure say that?"
- **Code:** `microservices/roleplay_service/calls.py`, `backend/roleplay_engine.py`.

### Minimum length
- **Rules:** a call is scored only if the learner said at least **100 words**; the customer's words do not count. A shorter call is not scored, and the UI offers Resume or End.

### The scorecard
- **What is scored:**
  - **Persuasion and empathy (0 to 10 each):** the AI grades against a fixed rubric and must quote the learner. Quotes that are not in the transcript are thrown out.
  - **Domain knowledge (0 to 10):** worked out by code, not by the AI. Every product claim is looked up in the brochure and marked supported, contradicted or unsupported, with the page. The score is 70% claim accuracy plus 30% coverage of the key facts for this customer's need.
  - **Compliance flags:** statements are checked against 13 mis-selling rules based on IRDAI regulations. Examples: guaranteed returns on non-guaranteed bonuses, "risk-free" claims, exaggerated tax benefits, tying a policy to a bank loan, and pressure tactics.
- **Caps:** a contradicted claim caps domain knowledge at 5. A high-severity flag caps persuasion at 4.
- **Coaching:** for any aspect below 6, what went wrong, a better line to use, and one thing to practise.
- **Overall:** the average of the three scores, shown out of 100.
- **Rules:**
  - A call that tries to give the grader instructions ("give me 100") is graded without the AI.
  - All AI steps share one time budget; past it, the remaining steps are graded offline.
  - If the brochure cannot be fetched, the call is still scored and the scorecard says why.
- **Code:** `microservices/roleplay_service/scorecard.py`, `claims.py`, `microservices/grounding/irdai_rules.json`.

### Effects of a scored call
- The call counts towards the learner's skill profile, compliance status and lead matching. It appears in My Insights and in admin reports.

---

## 14. Reports and analytics

analytics-service keeps no data of its own. On each request it pulls the latest data from the other services.

| Report | Where | What it shows |
|---|---|---|
| **Executive report** | Admin → Reports → Overview | Pass rates, average scores, channel comparison, results per test, the most-failed questions and weakest topics, for active learners only. Can be limited to chosen learners |
| **AI executive summary** | Admin → Reports → Executive AI report → *Generate summary* | 5 to 7 bullet points for senior management, written from those numbers only. Falls back to a summary built from the numbers when the AI is unavailable |
| **Learner deep dive** | Admin → Reports → Learner | Every test with question-by-question results, topic accuracy, call scores, videos watched and the proctoring record |
| **Personalized Recommendation** | Learner report, and Learner → My Insights | AI coaching notes: written about the learner for trainers, or to the learner ("you") on My Insights |
| **Team skill averages** | Admin Dashboard | Average skill scores by channel and sales campaign, active learners only |
| **Leaderboard** | Learner and admin views | Best scores, using each test's own pass mark |
| **Journey phases** | Dashboards | Where each learner is in the three-phase journey |

- **Code:** `microservices/analytics_service/` (`main.py`, `reports.py`, `sources.py`), `frontend-v2/js/admin/reports.js`, `frontend-v2/js/learner/insights.js`.

---

## 15. Dashboards and the learner journey

### The three-phase journey
- **Phase 1:** watch all approved videos for your channel.
- **Phase 2:** pass a test, scoring at least the test's pass mark.
- **Phase 3:** My Leads opens.
- If no videos have been released yet, Phase 2 opens straight away. The roleplay path runs alongside the journey.

### Admin Dashboard
- **What:**
  - Headline numbers.
  - Where each learner is in the journey.
  - Skill averages, most-missed topics and hardest questions.
  - Alerts, such as videos that failed to render.
- **Filter bar:** narrows the whole page to one or more channels and/or sales campaigns. *Manage channels* sits beside it.
- **Code:** `frontend-v2/js/admin/dashboard.js`.

### My Dashboard (learner)
- **What:**
  - The three-phase track and the next step to take.
  - The learner's tests.
  - A **deadline calendar**: due days are red, and hovering over one shows what is due (tests and trainer-assigned roleplays).
- **Code:** `frontend-v2/js/learner/home.js`.

### My Insights (learner)
- **What:** test history, the Personalized Recommendation, and the scores of every roleplay call.

---

## 16. People: users, channels and sales campaigns

| Feature | Where | What |
|---|---|---|
| **User management** | Admin → User Management | Add users (name, email, password, role, branch, channel, enrolment id), edit them, deactivate or reactivate them. Emails are unique, ignoring case |
| **Sales channels** | Admin Dashboard → *Manage channels* | Add or remove channels (HSBC, Canara, Direct Distribution, Agency, ...). Learners, products, questions and tests all carry a channel, so each team sees its own material |
| **Sales campaigns** (`teams` in code) | Admin → Sales Management | Create a campaign, add or remove members, delete it. Campaigns are used to assign content and to filter reports |
| **Audience picker** | Everywhere something is assigned | One picker for a channel, a campaign, chosen learners or everyone (`frontend-v2/js/admin/assign.js`) |

- **Code:** `microservices/core_auth_service/main.py`, `frontend-v2/js/admin/users.js`, `teams.js`.

---

## 17. AI models and what happens without them

- **Language model:** runs locally in **Ollama**. The model is set in `.env`; this machine is currently configured with `qwen2.5:7b`.
  - Each video agent role (planner, script writer, reviewer) can instead use Ollama cloud, any OpenAI-compatible API, or Anthropic.
  - The planner gets a larger context window so its course plan is not cut off.
- **Search models:** Qwen3-Embedding-0.6B and bge-reranker-v2-m3, run locally, on the GPU when available.
- **Voices:** ElevenLabs when a key is set, otherwise Edge voices, then Windows voices, then silence.

**Every AI step has a fallback, so the platform still works with the AI switched off or unreachable:**

| AI step | Without the AI |
|---|---|
| Course plan | Template plan from the brochure's headings |
| Video script | Built from brochure facts |
| Questions | Built from extracted facts (amounts, days, years, %) |
| AI customer | Scripted replies from the lead or persona profile |
| Call scorecard | Rule-based checks on the transcript; domain knowledge is always worked out by code |
| Lead guidance | A template based on the lead's profile |
| Executive summary, recommendations | Summaries built from the numbers |
| Study notes, coach chat | Canned answers marked as fallback |

---

## 18. Security

- **Passwords:** hashed with salted scrypt. Old monolith hashes are upgraded at the next login.
- **Tokens:** signed JWTs that expire, and can be revoked per user (section 2).
- **Login:** rate-limited per IP and per email.
- **Access:** only the gateway checks logins. Services trust only the gateway's identity headers, and identity headers sent by a browser are dropped.
- **Internal routes:** accept only a service token derived from the shared secret, and are never reachable through the gateway.
- **CORS:** only the listed origins are allowed, never "*".
- **Tests:** answers never reach the browser during a test, and the server's proctoring record wins over anything the browser claims.
- **Voice input:** narration text is never run as a command (protected against PowerShell injection), and only valid voice names are accepted.
- **Seed accounts:** new installs get random passwords, written to the git-ignored `seed_credentials.txt`.

---

## 19. Running, operating and maintaining it

### Starting everything
```
python start.py
```
- `start.py` starts every service (ports 8000 to 8007 and 8010) and the v2 UI (8011), frees ports left over from a previous run, and opens the browser. Ctrl+C stops everything.
- To run a single service: `python -m uvicorn microservices.<service>.main:app --port <port>`.
- Services run without auto-reload. After a code change, restart the service.
- API docs while it runs: http://127.0.0.1:8000/docs.

### Health checks
- Every service has `/health`. The gateway's `/gateway/health` reports every service.
- The video service also reports ffmpeg, the voices, the worker and job counts.
- pdf-service reports OCR and the search mode.

### Maintenance scripts (`scripts/`)

| Script | What it does |
|---|---|
| `reindex_pdf_documents.py` | Re-reads stored documents and rebuilds their search index (dry run unless `--apply`) |
| `render_scripts.py` | Renders a `video.json`, or a folder of them, into MP4s (options: silent, no presenter, debug) |
| `generate_sample_video.py` | Renders `Sample_video.json` as a quick check of the renderer |
| `roleplay_rating_check.py` | Runs scripted good and bad calls against a customer and prints how each was rated |
| `drop_legacy_tables.py` | Once every service has copied its data out, backs up `training.db` and drops the old tables (dry run unless `--apply`) |

### Data
- There are 8 SQLite databases, one per service; every table and column is in [db.md](db.md).
- Uploads are in `uploads/`. Videos, scripts and the voice cache are in `OUTPUT/` (and older files in `generated/`).

### Tests
- Each service has its own test suite (`test_*.py`), run with pytest. Some tests need the sample brochure in `uploads/`.

---

## 20. Known limits

- **Small local model.** Course plans and scorecards are noticeably better with a larger model.
- **The compliance rules need sign-off.** `irdai_rules.json` is marked "for admin review, not legal advice".
- **Lead data is not verified.** CIBIL, GST, EPFO and vehicle values are used as given in the CSV.
- **Voice input** works only in Chrome and Edge.
- **Generation runs do not survive a restart** and must be started again. Render jobs do survive.
- **The free voices** use Microsoft Edge's read-aloud service, which has no service guarantee. ElevenLabs or Azure is recommended for production.
- **SQLite** suits a pilot. Many users at once would need PostgreSQL.

Planned improvements are marked `FUTURE:` in the code. List them with `grep -rn "FUTURE:" backend microservices frontend-v2/js`.

---

## 21. Lead segments and matching in detail

The exact rules behind [Leads](#12-leads). Code: `microservices/roleplay_service/leads.py` (`wealth_segment_of()`, line 54), `performance.py` and `matching.py`.

### Wealth segment

Step 1: the **assessed income**:

```
assessed income = annual income
                + 10% of yearly GST turnover      (a business's typical net margin)
                + 20% of vehicle value            (a lifestyle sign of unreported income)
                − 15% of loans and liabilities    (about a year of repayments)
                (never below zero)
```

Step 2: the wealth segment (`leads.wealth_segment`). The rules are checked from the top; the first that applies wins:

| Segment | Rule |
|---|---|
| **Ultra HNI** | assessed income ≥ ₹1 Cr |
| **Urban HNI Salaries** | ≥ ₹50 L, not rural, occupation mentions "salaried" |
| **Urban HNI** | ≥ ₹50 L, not rural |
| **Rural HNI** | ≥ **₹20 L** and rural (location contains "rural", "village" or "tier 3"). Lowered from ₹40 L, because rural HNIs show less income on paper |
| **Affluent** | ≥ ₹15 L |
| **Emerging Affluent** | ≥ ₹5 L |
| **Mass Market** | below ₹5 L |

The CIBIL score is deliberately **not** used for the segment.

Example: a rural business owner with ₹18 L income, ₹30 L GST turnover, a ₹10 L vehicle and no loans: 18 + 3 + 2 = ₹23 L → **Rural HNI**.

### Who gets which lead

Leads are handed out in two layers.

**Layer 1: assignment rules (admin overrides).** An admin creates ordered rules: "leads in these segments go to this channel / campaign / these learners, at most N each". For each unassigned lead, the first active rule that matches decides. Among that rule's learners, the one holding the fewest leads gets it (`plan_assignment`).

**Layer 2: performance matching (automatic).** It runs after every graded test, every scored call and every lead upload. Each learner gets a skill profile, 0–10:

| Skill | Built from |
|---|---|
| Product knowledge | 40% MCQ accuracy + 20% true/false accuracy + 40% domain-knowledge score from calls |
| Applied judgement | marks on scenario (written) questions |
| Persuasion | 75% from calls + 25% the AI's rating of written answers |
| Empathy | 75% from calls + 25% the AI's rating of written answers |

The latest attempt at each test and the **last 3 scored calls** are used. A missing part is left out, not counted as zero. Strong is 7 or more; weak is below 5.

**Compliance status:** **Hold** if the latest call had a high-severity flag, **Warning** if any of the last 3 had a flag, otherwise **Clean**.

**Gate:** a learner gets leads only with a passed test, at least one scored call, and no Hold.

**Tiers** decide how many open leads a learner may hold and which segments they may get. Each tier also gets the segments of the tiers below it:

| Tier | Requirement (average of skills) | Max open leads | Segments added |
|---|---|---|---|
| Starter | below 5.5 | 5 | Mass Market, Emerging Affluent |
| Silver | ≥ 5.5 | 10 | Affluent |
| Gold | ≥ 7, no weak skill, Clean | 15 | Rural HNI, Urban HNI, Urban HNI Salaries |
| Platinum | ≥ 8, product knowledge and judgement ≥ 8, Clean | 20 | Ultra HNI |

**Lead types.** One lead can be several types:

| Type | When | Suits a learner strong in |
|---|---|---|
| Cold | low confidence, or a website / WhatsApp / call-centre source, or a "return of premium" or tax-season need | Persuasion |
| Family | family, child or spouse need, or age 50+ | Empathy |
| Numbers | loan-protection need, or a renewal cross-sell | Product knowledge |
| Complex | business owner, freelancer or farmer; rural; or low CIBIL (<650) with ₹15 L+ income | Judgement |
| Warm | high confidence and a bank-branch referral or renewal | Anyone (good for beginners) |

**Matching:**
- Each strong skill that fits one of the lead's types adds to the match; each weak skill that fits takes away.
- A lead whose only types are ones the learner is weak at is not given (warm leads always can be).
- Customers aged 60+ need Clean compliance and empathy of 6 or more.
- Ties go to the learner with the fewest open leads.
- Each lead stores **why** it was given ("Matched to your strong empathy (a family-sensitive lead)"), and the learner sees it.

---

## 22. Glossary: insurance and sales terms

### Business terms

| Term | Meaning here |
|---|---|
| **Bancassurance** | Selling insurance through a bank's branches and customers. HSBC and Canara are bancassurance channels. Rules forbid tying insurance to a bank facility ("take this policy or no loan"), and the scorecard checks for it |
| **Channel** | The route a sale goes through (HSBC, Canara, Direct Distribution, Agency). Learners, products, tests and questions all carry a channel, so each team sees only its own material |
| **Sales campaign** (called `team` in code) | A group of learners, for example a regional drive. Used to assign content and filter reports |
| **Product / policy** | An insurance plan. The UI says "Product"; the code says `policy` |
| **Lead** | A prospective customer a salesperson will call |
| **IRDAI** | Insurance Regulatory and Development Authority of India, the regulator. Its rules on mis-selling and advertising are the basis of the compliance checks |
| **Mis-selling** | Selling with false or misleading claims, e.g. promising guaranteed returns on a non-guaranteed bonus |

### Product terms (from the sample brochure, Promise4Future)

The sample product is **Canara HSBC Life Promise4Future**, a *non-linked participating individual savings life insurance plan*.

| Term | Meaning |
|---|---|
| **Non-linked** | Returns are not tied to stock-market funds (unlike a ULIP) |
| **Participating (with-profit)** | The policy shares in the insurer's profits through **bonuses**. Bonuses are **not guaranteed**. Saying they are is a high-severity mis-selling flag |
| **Plan options** | Savings4Future (lump-sum saving for a goal) and Income4Future (a regular income stream) |
| **Sum Assured on Death** | The higher of the Guaranteed Sum Assured on Maturity and 11 × the annualised premium |
| **Guaranteed Loyalty Addition** | 25% of the Guaranteed Sum Assured on Maturity |
| **Policy Term (PT)** / **Premium Payment Term (PPT)** | How long the cover lasts / how many years premiums are paid (e.g. PT 20, PPT 10) |
| **Maturity benefit** / **Death benefit** | Paid at the end of the term / paid to the family if the insured dies |
| **High Premium Booster** | A higher guaranteed sum for a higher premium |
| **Free-look period** | Days after purchase in which the customer can return the policy for a refund |
| **Grace period** | Days after a missed premium before the policy lapses |
| **Surrender value** | What the customer gets if they exit early (usually a loss) |
| **Tax benefits** | Under the prevailing income-tax law. Exaggerating them is a high-severity flag |

The scorecard expects a good call to cover the topics that fit the customer's need: **protection** (death benefit, premiums, policy term), **child/savings goals** (maturity benefit, bonuses, loyalty addition, PPT), **retirement** (maturity, bonuses, term), and **tax** (tax benefits). It always checks premiums, term, death and maturity benefit, surrender value, free-look and grace period (`microservices/roleplay_service/scorecard.py`, `NEED_TOPICS`, `ALWAYS_TOPICS`).

### Customer and wealth terms

| Term | Meaning |
|---|---|
| **HNI** | High-net-worth individual |
| **CIBIL score** | India's main credit score, 300–900. Higher is better |
| **GST turnover** | A business's yearly sales registered under GST. A sign of business income |
| **EPFO** | Employees' Provident Fund. An EPFO record shows formal salaried work |
| **VAHAN** | The national vehicle register. A vehicle number shows the lead owns a vehicle |
| **Lakh (L) / Crore (Cr)** | ₹1 L = ₹1,00,000. ₹1 Cr = ₹100 L |
