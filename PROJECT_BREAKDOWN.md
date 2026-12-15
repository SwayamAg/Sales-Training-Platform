# Sales Training Platform: complete project breakdown

This document explains the whole platform: what it is for, the insurance ideas behind it, how each part works from the browser down to the database, and the exact rules it uses (lead segments, lead assignment, scoring, unlocking). Each section names the files that hold the code, so you can open them next to this document.

**Contents**

1. [What the platform does](#1-what-the-platform-does)
2. [Insurance and sales concepts used](#2-insurance-and-sales-concepts-used)
3. [Who uses it: roles and the learner journey](#3-who-uses-it-roles-and-the-learner-journey)
4. [Architecture](#4-architecture)
5. [Backend pipelines, step by step](#5-backend-pipelines-step-by-step)
6. [Leads: data, segments and assignment criteria](#6-leads-data-segments-and-assignment-criteria)
7. [Roleplay and call scoring](#7-roleplay-and-call-scoring)
8. [Tests, grading and proctoring](#8-tests-grading-and-proctoring)
9. [Reports and analytics](#9-reports-and-analytics)
10. [Frontend: every page and what it does](#10-frontend-every-page-and-what-it-does)
11. [AI models and offline fallbacks](#11-ai-models-and-offline-fallbacks)
12. [Security](#12-security)
13. [Data storage](#13-data-storage)
14. [Running it](#14-running-it)
15. [Known limits and next steps](#15-known-limits-and-next-steps)

---

## 1. What the platform does

Canara HSBC Life sells insurance through several **distribution channels**: partner banks (HSBC, Canara Bank), its own direct sales team, and agents. Before selling a product, every salesperson must understand it, explain it correctly and avoid mis-selling. Writing training for each product by hand is slow.

The platform turns **one product brochure (PDF)** into a full training programme:

| Step | What happens | Who |
|---|---|---|
| 1 | Admin uploads the brochure | Admin |
| 2 | The platform reads it, and AI writes a **narrated video course** and a **question bank** from it, citing brochure pages | System |
| 3 | Admin reviews and approves the videos and questions, then builds **tests** | Admin |
| 4 | Learners watch the videos, then take a **proctored test** | Learner |
| 5 | Learners practise **sales calls with an AI customer**, by voice or text, and get a scorecard that checks every product claim against the brochure | Learner |
| 6 | Learners who pass get **real leads** matched to their skills | System |
| 7 | Managers see readiness by channel, campaign and learner | Admin |

---

## 2. Insurance and sales concepts used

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

---

## 3. Who uses it: roles and the learner journey

There are two roles (`users.role`): **admin** (trainers and managers) and **sales** (learners).

The learner journey has three phases (`microservices/analytics_service/reports.py`, `phases`):

```
Phase 1: Watch videos  ──►  Phase 2: Pass a test  ──►  Phase 3: My Leads opens
(all approved videos           (score ≥ the test's          (real leads, matched
 for their channel)             pass mark, default 70%)       to their skills)
```

- If no videos have been released yet, Phase 2 opens straight away.
- The Roleplay path runs alongside: Beginner → Intermediate → Advanced (section 7).

---

## 4. Architecture

The backend is a set of small FastAPI services behind one gateway. It began as one app (the "monolith"), and most areas have been moved out into services.

```
Browser
  └─ v2 UI  :8011   (frontend-v2/, plain JavaScript; forwards /api calls to the gateway)
       └─ API gateway  :8000   (microservices/gateway/: checks the login, routes each call)
            ├─ core-auth-service   :8001  users, campaigns, channels, login
            ├─ pdf-service         :8002  reads brochures, splits them into chunks, search
            ├─ mcq-gen-service     :8003  question bank and question generation
            ├─ video-gen-service   :8004  course planning, video scripts, rendering
            ├─ assessment-engine   :8005  tests, papers, grading, proctoring
            ├─ roleplay-service    :8006  leads, assignment, AI customer calls, scorecard
            ├─ analytics-service   :8007  reports, recommendations, journey phases
            └─ monolith (backend/) :8010  products, documents, videos (assets), scenario roleplay
```

Rules every service follows:

- **Only the gateway checks logins.** It verifies the token with core-auth-service and passes who the caller is in `X-User-ID`, `X-User-Role` and `X-User-Channel` headers. Services never trust a user id sent in a request body.
- **Each service owns its own database** and reads other services' data only through their APIs.
- **Service-to-service calls carry a service token** derived from a shared secret.
- **Everything still works without the AI model.** Every AI step has a rule-based fallback (section 11).

More detail on every file: [backend.md](backend.md). Every table and column: [docs/database.md](docs/database.md).

---

## 5. Backend pipelines, step by step

### 5.1 Brochure upload and reading

Files: `microservices/gateway/uploads.py`, `microservices/pdf_service/` (`extractor.py`, `chunker.py`, `retriever.py`)

1. The admin uploads a PDF, DOCX or TXT on **Create Content**.
2. The monolith stores the file and creates the **product** (`policies` row) with title, type, summary and channel.
3. pdf-service reads it:
   - text per page with pypdf; tables with pdfplumber (kept as Markdown tables); scanned pages through OCR (Tesseract)
   - the heading outline, images and metadata
4. **Chunking:** the text is split by section. A new heading starts a new chunk, and a chunk never spans two pages, so every answer can cite its page.
5. **Search index (hybrid search):**
   - BM25 keyword search
   - plus dense embeddings (Qwen3-Embedding-0.6B)
   - the two lists merged by reciprocal-rank fusion, then reranked by a cross-encoder (bge-reranker-v2-m3)
   - with no embedding model installed, it uses keyword search alone

Everything that follows (videos, questions, the call scorecard) searches this index, so content is **grounded in the brochure**.

### 5.2 Video course generation

Files: `microservices/gateway/courses.py`, `microservices/video_gen_service/` (`planner.py`, `scriptwriter.py`, `validator.py`, `reviewer.py`, `course_engine.py`, `renderer.py`, `anim_adapter.py`, `narration.py`, `presenter/`), `vector-anim-engine/`. Full detail: [Video_Gen.md](Video_Gen.md).

The admin picks the product, one or more channels, a topic and instructions, a voice, and how many modules (up to 6 videos per run). Then:

| Stage | What happens |
|---|---|
| **Plan** | The planner AI reads the brochure outline and plans modules → videos → keywords, with a target length per video. The admin's topic and instructions are passed to it. If the AI's plan is unusable, a template planner builds one from the brochure's headings |
| **Write** | For each video, the script agent writes a scene plan, then two files: `video.json` (what is drawn) and `audio.json` (what is said) |
| **Ground and validate** | Facts are checked against the brochure. The validator checks the files against the contracts, the renderer's catalogue and timing rules, and sends problems back to be fixed |
| **Review** | A reviewer agent checks each script (up to 3 rounds), then the whole course. A weak module can be re-planned |
| **Store** | The gateway saves each finished script as a video (`learning_assets`, status "Needs Review") |
| **Render** | For each scene: narration audio (ElevenLabs if a key is set, otherwise the free edge-tts voices); the Remotion engine (Node.js) draws the animated scenes; Rhubarb Lip Sync turns the speech into mouth shapes for a 2D presenter; ffmpeg combines it all into a 1080p MP4 |
| **Publish** | The admin watches it on Training Videos and approves it. Learners in the product's channels then see it |

Progress is shown live in Create Content and Training Videos ("Generating", "Rendering", then "Needs Review"). Only one run per product can be active. A render takes about 3–4 minutes per video on a laptop.

**Remedial videos** (`video_type: "remedial"`) are kept out of the normal course list. A learner sees one only after failing a test, through "Watch Remedial Video".

### 5.3 Question generation

Files: `microservices/mcq_gen_service/` (`generator.py`, `questions.py`)

- Question types: **MCQ**, **True/False**, **Scenario** (written answer) and **Short Answer**.
- The service searches the brochure for passages on each topic and asks the AI for questions. Each question keeps its source chunk, page and the sentence it came from.
- A fingerprint of question + answer stops duplicates.
- Without the AI, questions are built from facts pulled out of the brochure (days, years, %, rupee amounts: `microservices/grounding/facts.py`).
- The admin picks **one or more channels**. Questions are generated once and copied into each extra channel's bank (with the same page citations), so several channels cost no extra AI time.
- Every question starts as **Needs Review**. Only approved questions can go into tests.

### 5.4 Test composition and assignment

Files: `microservices/assessment_engine/main.py`, `frontend-v2/js/admin/tests.js`

- A 4-step composer: details → questions → audience and time window → review and publish.
- **Dynamic tests** give each learner a different random subset of a question pool. The draw is seeded with the test and learner ids, so the same paper can be rebuilt for reports.
- Questions are **copied into the test** when it is built, so later edits to the bank do not change a test already given.
- Audience: a channel, a sales campaign, chosen learners, or everyone (`frontend-v2/js/admin/assign.js`). core-auth-service turns that choice into a list of learner ids.

---

## 6. Leads: data, segments and assignment criteria

Files: `microservices/roleplay_service/leads.py` (segments, CSV, rules), `performance.py` (skill-based matching, pure functions), `matching.py` (fetches the data and runs it), `frontend-v2/js/admin/leads.js`.

### 6.1 What a lead holds

Name, masked phone, age, location, occupation, intent and inferred need, lead source, confidence level, CIBIL score, **annual income, GST turnover, vehicle value, liabilities (loans)**, EPFO status, GST registration, vehicle number, and the product it is for.

Leads arrive by **CSV upload**. `GET /api/admin/leads/template` downloads a template whose headers are the database column names. Common spoken headers are accepted too ("income", "loans", "cibil", ...). Bad rows are skipped and listed, not fatal.

### 6.2 Wealth segment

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

### 6.3 Who gets which lead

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

### 6.4 AI guidance per lead

On My Leads, each lead has AI guidance: how to open, which needs to explore, which real product to suggest, and likely objections. It only names real policies. When a product changes, the cached guidance is cleared.

---

## 7. Roleplay and call scoring

There are two kinds of practice call. They share one call screen (`frontend-v2/js/learner/call.js`) and one scorecard.

| | Roleplay scenarios | Lead rehearsal |
|---|---|---|
| Customer | A scripted persona, e.g. Sunita Mehta, 28, first-time buyer interested in tax saving | Built from a real lead's profile |
| Where | Roleplay page | My Leads |
| Code | `backend/roleplay_engine.py`, `backend/roleplay_routes.py` | `microservices/roleplay_service/calls.py` |

### 7.1 The AI customer

- Each persona has a background, income, GST turnover, vehicle and loans, goals, concerns, and **objections that come out gradually**.
- The customer behaves like a real person who has just answered the phone. They do not know who is calling until told, never name the company or product first, and do not volunteer their needs.
- The learner speaks (browser speech recognition, Chrome or Edge) or types. The customer replies by voice (edge-tts Indian English voices, with the browser's own voice as fallback).

The 4 scenarios:

| Level | Customer | Situation |
|---|---|---|
| Beginner | Priya Sharma, 32, software engineer | Young professional with a dependent family |
| Beginner | Sunita Mehta, 28, marketing consultant | First-time buyer: tax saving, starting early |
| Intermediate | Rajesh Verma, 46, spare-parts trader | Sceptical business owner who wants "money back" |
| Advanced | Amit Patel, 55, general manager | Pre-retiree worried about health and exclusions |

### 7.2 The scorecard

File: `microservices/roleplay_service/scorecard.py` (with `claims.py` and `microservices/grounding/irdai_rules.json`)

1. **Minimum length:** the learner must say at least **100 words**. Shorter calls are not scored (the UI offers Resume or End).
2. **Persuasion and empathy (0–10 each):** the AI grades against a fixed rubric and must quote the learner. Quotes not actually in the transcript are thrown out.
3. **Domain knowledge (0–10):** calculated by code, not the AI:
   - every product claim the learner made is looked up in the brochure and marked **supported**, **contradicted** or **unsupported**, with the page
   - score = 70% claim accuracy + 30% coverage of the key facts for this customer's need
4. **Compliance:** statements are checked against 13 mis-selling rules based on IRDAI regulations, for example:

   | Rule | Severity |
   |---|---|
   | Guaranteed returns on non-guaranteed benefits | high |
   | Bonuses presented as guaranteed | high |
   | Hiding lock-in or surrender charges | high |
   | False or exaggerated tax claims | high |
   | "Free insurance" / no premium | high |
   | Tying the policy to a bank facility | high |
   | Misrepresenting exclusions | high |
   | "Risk-free" claims | high |
   | Misstating the free-look or grace period | medium |
   | Misleading comparison with bank deposits | medium |
   | Pressure tactics and false urgency | medium |
   | Misrepresenting claim settlement | medium |

5. **Caps:** a contradicted claim caps domain knowledge at **5**. A high-severity flag also caps persuasion at **4**.
6. **Coaching** for any aspect below 6: what went wrong, a better line to use, and one thing to practise.
7. **Overall** = average of the three, shown out of 100.

If roleplay-service cannot be reached, the monolith's rubric engine scores the call instead: empathy 30%, persuasion 35%, product knowledge 35%, each built from weighted sub-criteria (`backend/roleplay_engine.py`).

### 7.3 Roleplay levels

- A call **passes** with overall **60/100 or more** and **no high-severity compliance flag**.
- A level opens only when **every** scenario at the level below has been passed. The server refuses to start a locked one (HTTP 403), so this cannot be bypassed from the browser.
- Trainers can assign any scenario with a **due date**. It shows as "Assigned by your trainer", and in red as "Due by <date>" or "Overdue". It also appears on the learner's calendar.

---

## 8. Tests, grading and proctoring

Files: `microservices/assessment_engine/` (`grading.py`, `feedback.py`, `main.py`), `frontend-v2/js/learner/assessments.js`

**Grading**
- MCQ and true/false: right or wrong.
- Written answers (scenario, short answer): scored on whole-word matches with the question's rubric keywords. Answers that are just a keyword list, repeat the question, or are fragments get less credit. A written answer earning under 60% of its marks counts as wrong, and its topic as weak.
- Pass mark per test (default **70%**).

**Soft-skill scores from written answers**
- Empathy, persuasion and language are rated by the AI from **scenario answers only** (never from MCQs).
- A blank or token answer ("idk", "na", fewer than 5 words) scores 0 and is never sent to the AI.
- A skipped question lowers the average, and the feedback says how many were skipped.

**After the test** the learner sees the score, the weak topics, the videos to revise, and "Watch Remedial Video" if they failed.

**Proctoring**
- The test runs full screen.
- Leaving full screen, switching tab or leaving the window is a violation. The first gives **one warning**; the second **submits the test automatically**.
- Every event (paper issued, violation, submitted) is logged on the server (`proctor_events`). Each learner's total is kept as `cheat_count` and shown in their report.
- Answers are never sent to the browser while a test is in progress.

---

## 9. Reports and analytics

Files: `microservices/analytics_service/` (`main.py`, `reports.py`, `sources.py`), `frontend-v2/js/admin/dashboard.js`, `reports.js`

analytics-service keeps no data of its own. On each request it pulls test attempts, calls and users from the other services and computes:

- **Executive report:** pass rates, average scores, channel comparison, most-failed questions, weakest topics. It can be filtered to a set of learners (the dashboard's channel/campaign bar uses this).
- **AI executive summary:** 5–7 bullet points for senior management, written from those numbers only. It falls back to a rule-based summary without the AI.
- **Learner deep dive:** test history, call scores, proctoring audit, and a **Personalized Recommendation**, written about the learner for trainers or to the learner ("you") on My Insights.
- **Team skill averages,** filtered by channel and sales campaign.
- **Journey phases** and the leaderboard.

---

## 10. Frontend: every page and what it does

The UI is plain HTML, CSS and JavaScript ES modules with no framework (`frontend-v2/`). `js/app.js` is the shell: sign-in, menu and routing (`#/admin/<page>` or `#/learner/<page>`). Each page is one module exporting `render(root, ctx)`. `js/core.js` holds shared helpers: the `api()` call with the login token, the loaded data (`S.data`), formatting, drawers, dialogs, toasts, and status rules such as `videoState`, `assessmentState` and `leadPracticeUnlocked`.

### Admin pages (`frontend-v2/js/admin/`)

| Page | File | What it does |
|---|---|---|
| Admin Dashboard | `dashboard.js` | Headline numbers, where each learner is in the journey, skill averages, most-missed topics, hardest questions, alerts (e.g. videos that failed to render). A **filter bar** at the top narrows the whole page to one or more channels and/or campaigns; Manage channels sits beside it |
| Create Content | `content.js` | Upload a brochure. Generate a video course (product, **multiple channels**, topic, instructions, voice), questions (**multiple channels**, count, difficulty, types), or both. Shows live progress per module |
| Training Videos | `videos.js` | Every product and its videos with status (Generating, Rendering, Needs Review, Published, Failed). Watch, approve, re-render, assign, archive. Refreshes itself while work is running |
| Question Validation | `questions.js` | Approve, reject, edit or move questions. Filter by status, channel, product and type. Bulk "Select all N → Approve all N" |
| Test Management | `tests.js` | List, assign, schedule and delete tests; the 4-step composer |
| Roleplay | `roleplay.js` | Each learner's progress through every scenario; assign scenarios with a due date |
| Leads | `leads.js` | The lead pool and segment mix, CSV upload and template, manual assignment, assignment rules, and Performance Matching (preview each learner's tier and the leads they would get, then "Assign Now") |
| Reports | `reports.js` | Overview, Executive AI report, Learner deep dive |
| User Management | `users.js` | Add, edit, activate or deactivate users |
| Sales Management | `teams.js` | Create sales campaigns and manage their members |
| (shared) | `assign.js` | The audience picker: channel, campaign, chosen learners or everyone |

### Learner pages (`frontend-v2/js/learner/`)

| Page | File | What it does |
|---|---|---|
| My Dashboard | `home.js` | The three-phase track, the next step, my tests, and a **deadline calendar**: due days are red, and hovering one shows what is due (tests and trainer-assigned roleplays) |
| Training Videos | `videos.js` | The product library, then a course view with player, chapters and AI study notes |
| Assessments | `assessments.js` | Assigned tests, the proctored full-screen exam, results with feedback, the remedial video and an answer review |
| Roleplay | `roleplay.js` | The Beginner → Advanced path, the live call, the scorecard and past attempts |
| (shared) | `call.js` | The call screen: voice in and out, typed replies, the 100-word check |
| My Leads | `leads.js` | Opens after a passed test. Assigned leads with the reason each was given, the tier panel, AI guidance and a rehearsal call |
| My Insights | `insights.js` | Test history, Personalized Recommendation, and every roleplay's scores |

`frontend-v2/serve.py` serves the UI on :8011 and forwards `/api` and media calls to the gateway on :8000. There is also an older single-page UI in `frontend/`, still served on :8000 as a fallback.

---

## 11. AI models and offline fallbacks

- **Default model:** Gemma 4 E2B (`gemma4:e2b-it-qat`, about 4 GB) running locally in **Ollama**, with "thinking" turned off. Each video agent role (planner, script writer, reviewer) can instead use Ollama cloud, any OpenAI-compatible API, or Anthropic, set in `.env`.
- The planner gets a larger context window (16k tokens) so its course plan is not cut off. Malformed videos in a plan are dropped one at a time instead of rejecting the whole plan.
- **Embeddings and reranking** for search: Qwen3-Embedding-0.6B and bge-reranker-v2-m3 (local, sentence-transformers).
- **Narration:** ElevenLabs if a key is set, otherwise edge-tts, otherwise Windows speech, otherwise silence.

| AI step | Fallback without the model |
|---|---|
| Course plan | Template plan from the brochure's headings |
| Video script | Built from brochure facts |
| Questions | Built from extracted facts (amounts, days, years, %) |
| AI customer | Scripted replies from the lead or persona profile |
| Call scorecard | Rule-based checks on the transcript (domain knowledge is always computed by code) |
| Executive summary, recommendations | Rule-based summaries |

---

## 12. Security

- Passwords are hashed with salted **scrypt**. Old hashes are upgraded on the next login.
- Login tokens are **JWTs (HS256)** that expire. Raising a user's `token_version` signs them out everywhere (done automatically when the password, role or active flag changes).
- Login is **rate-limited** per IP and per email.
- Learners can only read their own data. Services take the caller from the gateway's headers, never from the request body.
- Internal routes accept only the service token.
- Test answers are never sent to the browser during a test.
- New installs get random passwords, written to the git-ignored `seed_credentials.txt`.

---

## 13. Data storage

There are 8 SQLite databases, one per service (analytics-service has none: it reads the others through their APIs). The full guide to every table and column, the ids shared between services, and naming problems still to fix is in **[docs/database.md](docs/database.md)**.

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

## 14. Running it

```
ollama pull gemma4:e2b-it-qat        # once
.venv/bin/python start.py            # starts every service and the UI, then opens http://127.0.0.1:8011
```

Setup, `.env` settings and test commands: [docs/setup.md](docs/setup.md). The user guide for every screen: [Navigate.md](Navigate.md). API docs while it runs: http://127.0.0.1:8000/docs.

---

## 15. Known limits and next steps

**Limits to be aware of**

- **Small local model.** Gemma 4 E2B is small. Course plans and scorecards are noticeably better with a larger model.
- **The compliance rules need sign-off.** `irdai_rules.json` is marked "for admin review, not legal advice". A compliance officer should confirm each rule against the current IRDAI regulations.
- **Lead data is not verified.** CIBIL, GST, EPFO and VAHAN values come from the uploaded CSV as given.
- **Product type is chosen by hand.** The upload form's product-type list starts at "Term Insurance", and the current Promise4Future product is saved as Term Insurance although it is a savings plan. An admin can correct it under Training Videos → Edit.
- **Voice input** works only in Chrome and Edge.
- **Generation runs do not survive a restart.** A restart stops a running generation, and it must be started again. Render jobs do survive.
- **SQLite** suits a pilot. Many users at once would need PostgreSQL.

**Next steps.** These are noted in the code as `FUTURE:` comments; list them with `grep -rn "FUTURE:" backend microservices frontend-v2/js`:

- Official text-to-speech (Azure AI Speech or ElevenLabs) instead of the free edge-tts service
- Speech-to-text through an API (Whisper, Azure, Deepgram), for every browser and for Hinglish
- Verified data APIs for leads (GSTN, VAHAN, credit bureau, EPFO through an account aggregator), with customer consent, and a CRM sync instead of CSV uploads
- Company single sign-on (Microsoft Entra ID / OIDC) instead of separate passwords
- Push updates (server-sent events or webhooks) instead of polling for video progress
- A job queue (Redis + RQ/Arq) so generation survives restarts; a long-running Remotion render server or Remotion Lambda for faster renders
- JSON-schema structured output from Ollama so small models cannot return malformed plans
- PostgreSQL + pgvector, and finishing the move from the monolith to services
- Clearer database names (`policies` → products, `teams` → campaigns, and others listed in [docs/database.md](docs/database.md))
