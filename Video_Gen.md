# Video_Gen: new video engine plan

**Status:** PDF input **built** (8 Oct 2026). Script engine **built** (8 Oct 2026; see "Script engine: built"). It generates with models only (local Ollama or an API); the template writer is for tests and demos. **Narrated preview** built (10 Oct 2026): `vector-anim-engine/` draws each script, ElevenLabs narrates it (free edge-tts when no key is set) and a lip-synced 2D presenter sits bottom-right, all in one MP4 (see "Interim preview: vector-anim-engine" and "Narration and presenter"). The video generation API and the final review gates are for the later pipeline.

**Current scope:** the engine's output is **scripts, not videos**: a video spec (`video.json`, as in `Sample_video.json`) and a narration script without timestamps (`audio.json`, as in `Sample_audio.json`) for each video. Rendering, TTS and timestamp enforcement belong to a separate pipeline built later. See "Current scope" below.

## Progress: done vs left

| Part | Status |
|---|---|
| PDF input: parsing (tables, section-aware chunks, outline, images, per-page OCR, metadata from the document) | **Done** 8 Oct |
| PDF input: hybrid retrieval (BM25 + Qwen3-Embedding-0.6B, reranked by bge-reranker-v2-m3), plus the `/structure`, `/images` and `/admin/reindex` routes | **Done** 8 Oct |
| mcq_gen ranks its passages with the new search | **Done** 8 Oct |
| Old index (2 documents) and the 6 videos generated from it (assets 78–92) deleted | **Done** 8 Oct (backup: `backups/2026-10-08-pdf-index-cleanup/`) |
| Install Poppler + Tesseract so the per-page OCR runs (BUG-10) | Left |
| Decisions: final LLM per role (local `qwen2.5:7b` for now), learner load, existing videos; video API and budget for the later pipeline (see "To decide") | Left |
| Presenter avatar with lip-sync ("To decide" item 9): free POC built, see "Narration and presenter" below. Final artwork, voice choice and pacing are left | **POC done** 10 Oct |
| ElevenLabs key rotation (BUG-11): new key in `.env`; revoke the old one and scrub git history | Partly done |
| Step 1: planner agent (PDF → modules → videos → keywords) | **Done** 8 Oct |
| Step 2: script agent (scene plan → both files, timeline fixed by the engine) and step 3: grounding check | **Done** 8 Oct |
| Output contracts: `VideoSpec` and `AudioScript` models + JSON Schemas, matching the two samples | **Done** 8 Oct |
| Step 3b: validator (schemas, cross-file sync rules, asset/element catalogue, number agreement, pace) | **Done** 8 Oct |
| Step 7: reviewer agent, script gate (7A) and course check (7D), re-triggering the planner or script agent | **Done** 8 Oct |
| Delivery: store both files with the asset ("Script Ready"), write them to `OUTPUT/scripts/`, serve `GET /scripts/...` | **Done** 8 Oct |
| Gateway wiring (upload → plan → one asset per finished script) | **Done** 8 Oct |
| Tests for the script engine (contracts, validator, numbers, offline course, fake-model review loop) | **Done** 8 Oct |
| Models only: courses default to `engine: llm`; a model that gives no usable answer costs a review round, then fails that video (no template text) | **Done** 8 Oct |
| Interim preview: `vector-anim-engine` draws each finished script into a silent MP4 (narration as captions); the gateway queues it and `sync_renders` shows it as "Preview Ready" | **Done** 8 Oct |
| A real run with a local model (`qwen2.5:7b`) on the Promise4Future brochure, rendered, checked by hand | **Done** 8 Oct: 4 videos, all "needs_review", 4 MP4s (`uploads/video_scripts_local_llm/`). The narration reads well, but the judge found wrong figures in the case-study video, and the visuals are sparse. A stronger or different reviewer model is the next step |
| Swap in the rendering team's catalogue ("To decide" 10) | Left |
| Steps 4 (ElevenLabs narrator) and 6 (compose), plus the presenter, for script renders | **Done** 10 Oct (POC) |
| Step 5 (video API), gates 7B/7C | **Not in this engine**: the other pipeline, later |

## Workflow diagram

The engine as built (10 Oct 2026). Solid boxes run today. Dashed boxes are the later rendering pipeline. The numbers match the steps in this document.

```mermaid
flowchart TD
    %% ── Entry ──────────────────────────────────────────────
    A(["Admin uploads a policy PDF<br/>or clicks regenerate-modules"]) --> GW["Gateway<br/>POST /api/documents/upload<br/>POST /api/admin/policies/{id}/regenerate-modules"]
    GW --> MONO[("Monolith<br/>stores the policy")]
    GW --> PDF

    %% ── PDF input ──────────────────────────────────────────
    subgraph PDFS["pdf-service: PDF input (built)"]
        PDF["Parse: text per page, OCR on empty pages,<br/>tables, outline, images, clean metadata"] --> CH["Section-aware chunks<br/>(tables are their own chunks)"]
        CH --> IDX["Hybrid index<br/>BM25 + Qwen3 embeddings, bge reranker"]
    end

    GW -->|"POST /courses"| P1

    %% ── Script engine ──────────────────────────────────────
    subgraph ENGINE["video-gen-service: script engine (built)"]
        P1["[1] Planner agent<br/>reads /structure: modules → videos → keywords"] --> PV{"Plan valid?<br/>keywords in the PDF,<br/>one video per keyword, caps"}
        PV -->|"no: retry once with feedback"| P1
        PV -->|"yes"| PO{"plan_only?"}
        PO -->|"yes"| PLANNED(["Course 'planned'<br/>admin approves, then<br/>POST /courses/{id}/scripts"])

        subgraph PERVIDEO["For each video (2 at a time)"]
            V["Passages: the video's source chunks<br/>+ hybrid search for its keywords"] --> S2["[2] Script agent<br/>scene plan: narration, elements, animations"]
            S2 --> BUILD["Engine fixes the timeline<br/>scene length = narration at 2.5 words/s<br/>builds video.json + audio.json from one model"]
            BUILD --> AUTO["[3] + [3b] Automatic checks<br/>schemas · timeline · sync · catalogue<br/>figures in the PDF · compliance · keywords · pace"]
            AUTO --> J{"Any blocker?"}
            J -->|"no"| JUDGE["[7A] LLM judge<br/>(reviewer model)<br/>scores + issues"]
            J -->|"yes"| VERDICT
            JUDGE --> VERDICT{"Verdict"}
            VERDICT -->|"passed"| OK(["succeeded"])
            VERDICT -->|"script issues and<br/>rounds left (max 3)"| FB["Feedback: issues + fix hints"]
            FB --> S2
            VERDICT -->|"limit reached,<br/>only major/minor left"| NR(["needs_review"])
            VERDICT -->|"limit reached,<br/>blocker left"| FAIL(["failed<br/>(only this video)"])
        end

        PO -->|"no"| V
        PLANNED --> V

        OK --> C7D
        NR --> C7D
        FAIL --> C7D
        C7D["[7D] Course check<br/>keywords taught, no failed videos,<br/>overlap and order (reviewer model)"] --> RP{"Module to re-plan?<br/>(at most once)"}
        RP -->|"yes"| P1M["Planner re-plans that module"] --> V
        RP -->|"no"| DONE(["Course 'done'"])
    end

    P1 -. "reads" .-> IDX
    V -. "searches" .-> IDX

    %% ── Outputs ────────────────────────────────────────────
    OK --> OUT
    NR --> OUT
    subgraph OUTS["Outputs per video"]
        OUT["video.json + audio.json"] --> FILES[("OUTPUT/scripts/{policy}/{course}/<br/>m{m}-v{v}.video.json / .audio.json")]
        OUT --> API["GET /scripts/{video_id}/video.json<br/>GET /scripts/{video_id}/audio.json"]
        OUT --> ASSET["Gateway → monolith asset<br/>'Needs Review', render_status 'Script Ready'<br/>+ trainer script"]
        ASSET --> PREV["Preview render: POST /videos/render-script<br/>(render job, synced back as 'Preview Ready')"]
    end
    subgraph RENDER["video-gen-service: narrated preview (built, 10 Oct)"]
        N1["[4] Narrator: ElevenLabs per segment<br/>(key re-read every job; no key: edge-tts)<br/>cached by text + voice"] --> N2["Fit: scenes lengthened<br/>when speech overruns"]
        N2 --> N3["vector-anim-engine draws<br/>the re-timed video.json"]
        N3 --> N4["Rhubarb: mouth cues<br/>from the speech"]
        N4 --> N5["[6] Compose (one ffmpeg pass):<br/>presenter bottom-right + narration<br/>→ H.264/AAC MP4"]
    end
    PREV --> N1
    N5 --> ADMIN(["Admin reviews in Training Videos"])

    %% ── Later pipeline (not built here) ───────────────────
    API -.-> R1
    subgraph LATER["Later: rendering pipeline (another team)"]
        R1["[5] Video API clips<br/>for the scenes"] -.-> R3["Gates 7B / 7C<br/>(narration and video review)"]
        R3 -.-> R4["MP4"]
    end
    R4 -. "POST /videos/{id}/rendered (planned)" .-> ADMIN

    classDef later stroke-dasharray: 5 5,color:#666
    class R1,R3,R4 later
    classDef stop fill:#fdecea,stroke:#c62828
    class FAIL stop
    classDef good fill:#e8f5e9,stroke:#2e7d32
    class OK,DONE good
```

How to read the review loop:
- **Automatic checks first.** The LLM judge runs only when they find no blocker.
- **Each round sends the findings back to the script agent** as feedback.
- **The best round is kept, not the last one.** If a rewrite comes back worse (e.g. it invents a figure), the earlier, better script is used, and its notes say which round it came from.
- **A model answer that can't be used** (not JSON, wrong shape) counts as a failed round with a blocker; the next round asks again. After the round limit the video fails. There is no template fallback in real runs.
- **The offline template writer** (tests and demos only, `engine: template`) stops after one round, because it would produce the same script again.
- **A plan-level problem stops the video's loop.** The course check deals with it instead.

## Why

Today `video_gen_service` makes slide videos. An LLM or a template writes the scenes, edge-tts reads them, PIL draws bullet slides and ffmpeg joins them. The gateway picks the PDF's top 3 topics by fact count. The PDF's real structure is ignored, and every video looks the same.

In the new engine, an agent reads the whole PDF and splits it into **modules**, and each module into **videos**. Each video runs 30 s – 2 min and covers its own keywords. Its visuals come from a **video generation API**, and **ElevenLabs** narrates it. The script, visuals, narration and on-screen text all follow one timeline that the agent decides first.

## Ideation

### The idea

From a PDF uploaded by an admin:

1. **An agent reads and understands the whole PDF and splits it into modules.**
2. **For each module, the agent decides how many videos are needed.** For example, a PDF might need 4 modules of 3 videos each. The count comes from the content; it is not fixed.
3. **Each video is 30 s – 2 min** and is made with **a video generation engine (API)** and **a narrator (TTS API)**, both based on what the video covers.
4. **The script is written for both:** what to show, and what the narrator says, in sync with the video's elements.
5. **Each video covers the keywords of its own segment**, so together the videos cover the document's topics, and nothing more.

### Ideas added while planning (8 Oct 2026)

| # | Idea | Where it lives in this plan |
|---|---|---|
| 1 | **A better PDF engine first.** Every model (video, questions, role-play) depends on how well the PDF is read and searched. Tables, real sections, clean text and embedding-based search come before the video engine. | "PDF input". Built 8 Oct. |
| 2 | **A reviewer agent** validates the script, the narration content and the final video. It can **re-trigger the engine** (the right stage, only the affected shots) when the output isn't up to the mark. | Step 7 |
| 3 | **One timeline, decided by the agent first.** The script, the video elements and the TTS narration all keep to it, so voice, pictures and on-screen text stay in sync. | "Timeline: the sync contract" |
| 4 | **A presenter avatar with lip-sync**, maybe later. The plan leaves room for it, but whether to add it is still open. | "To decide" item 9 |
| 5 | **Scripts, not videos, for now.** The engine's final output is a video spec (`Sample_video.json` format) and a narration script without timestamps (`Sample_audio.json` format). A separate pipeline renders the video, records the voice and enforces the timestamps later. | "Current scope" |

### Design principles

- **Grounded or nothing.** Every fact, figure and keyword comes from the uploaded document. Numbers on screen are drawn by our code, never by the video model.
- **Cheap checks before expensive steps.** Validate the plan, script and narration before paying for video clips.
- **The timeline is the contract.** Nothing later in the engine sets its own timing.
- **Fix the cause, not the symptom.** A problem goes back to the stage that caused it, and only the affected shots are redone.
- **Every provider behind an adapter.** The LLM, the video API, the embedder, the reranker and a future avatar can each be swapped without touching the engine.
- **No frontend changes.** The gateway and the services adapt to what the UI already shows.
- **Bounded cost.** A budget per PDF, a reserve for review re-runs, caching, and a fixed number of rounds.

### How the plan changed

| Earlier | Now | Why |
|---|---|---|
| The gateway picks the top 3 topics by fact count, and each becomes one slide video | The planner splits the whole PDF into modules and videos | Follows the document's real structure; no fixed count |
| Still slides (PIL) with edge-tts or SAPI | Video API clips with ElevenLabs narration | Real video; a better voice |
| Fall back to slides when the video API fails | Fail the video ("Preview Failed") | Owner's decision: no half-quality videos |
| Narration first: the audio length decides each shot's length | Timeline first: the agent decides the timing, and the narration, clips and overlays are fitted to it | Sync is planned, not left to chance |
| A one-off figure check on the script | A reviewer agent at three gates plus a course check, with targeted re-runs | Quality is checked end to end, and fixed automatically within limits |
| Keyword-only (TF-IDF) search over page-split chunks | Section-aware chunks, tables, and hybrid search (BM25 + embeddings + reranker) | Recall@5 went from 7/14 to 13/14 on real questions |
| No presenter | Room left for a lip-synced avatar | Decide after seeing the first videos |
| The engine produces finished MP4s (video API + TTS + compose) | The engine produces `video.json` + `audio.json` per video; rendering is a separate, later pipeline | Owner's decision: get the content and timing right first, and render separately |

### Options considered

| Choice | Options looked at | Status |
|---|---|---|
| Video generation API | Prices in Oct 2026 per third-party comparisons (check the vendor's own page): **Runway Gen-4 Turbo** about $0.05/s (self-serve API, silent clips); **Veo 3.1 Lite/Fast** about $0.05–0.12/s; **Kling 3.0** about $0.08–0.17/s; **Veo 3.1 Standard** about $0.40/s. **Sora**: its API is being retired, so avoid it. | Open ("To decide" 1) |
| Narrator (TTS) | **ElevenLabs** (best voices, Indian English, word timestamps); edge-tts (free, no service guarantee); Google or Azure TTS | **ElevenLabs** chosen |
| Agent LLMs | A hosted API (Claude, OpenAI, Gemini) for long context and reliable JSON; a bigger local Ollama model (free, weaker, needs a GPU). The current `qwen2.5:0.5b` can't write JSON. | Open; keys will be supplied per model ("To decide" 2) |
| PDF tables | **pdfplumber** (MIT), Docling (MIT, heavier), PyMuPDF (rejected: AGPL) | **pdfplumber**, built |
| Embeddings and reranker | **Qwen3-Embedding-0.6B** + **bge-reranker-v2-m3** (local, Apache-2.0); BGE-M3 as a fallback; hosted embedding APIs later | Local models, built |
| On failure | Fall back to slides; fail the video; remove the old engine entirely | **Fail the video**; the old slide engine is removed once the new one is live |
| Presenter avatar | Hosted avatar APIs (HeyGen, D-ID, Synthesia); an open lip-sync model on the GPU; none | Later ("To decide" 9) |

### A worked example

A 12-page brochure is planned as 4 modules × 3 videos = 12 videos of about 75 s each, roughly 900 s of video:

1. The planner reads `/structure` and names modules such as "Plan at a glance", "Benefits", "If premiums stop" and "Terms and conditions". Each video gets 3–6 keywords, e.g. "paid-up", "revival", "grace period".
2. For one video ("If premiums stop", 75 s), the script agent fixes a timeline of 9 shots.
   - Shot 4 runs from 28.0 to 36.0 s. Its narration has 18 words, and its picture is "a calendar page turning; then a policy folder marked inactive". A "Paid-up" overlay is cued on the word "paid-up".
3. ElevenLabs reads shot 4 in 7.7 s, and "paid-up" is spoken at 31.4 s against a plan of 31.2 s, well within tolerance. The video API returns a 10 s clip, which is trimmed to 8.0 s. Compose shows "Paid-up" at 31.4 s.
4. The reviewer finds that shot 6 says "within 30 days", but the brochure says "within 15 days". That is a blocker, so the script is re-run for shot 6 only. That shot's narration and clip are redone; the other 8 come from the cache.
5. At the end, the course check confirms every keyword is covered exactly once. The video arrives in Training Videos as "Needs Review".

## Decisions so far

| Topic | Decision |
|---|---|
| Engine output (for now) | **Scripts only:** `video.json` (scenes, elements, animations, timed narration) and `audio.json` (narration text, no timestamps) per video. No video API, TTS or rendering in this engine. |
| Narrator | **ElevenLabs**, for the later pipeline. Keep the key only in the git-ignored `.env` (`TRAINING_ELEVENLABS_API_KEY`), and rotate any key that was ever committed. |
| Video generation API | **To be decided**, for the later pipeline. Built behind an adapter. |
| Agent LLM(s) | **To be decided.** Keys supplied per model when the build starts. Built behind an adapter. |
| Video API failure or budget exhausted | **Fail the video** ("Preview Failed"). No slide fallback. |
| Sync | **Timeline-first.** The script agent fixes one timeline (shots, narration, visual beats, overlay cues) before anything is produced. The narration, clips and overlays are all fitted to it. |
| Quality control | **A reviewer agent** checks the script, the narration and the final video, and re-runs the stage that caused a problem (step 7). |
| Frontend | **No changes.** The gateway and services adapt. |

## Current scope: the engine delivers scripts, not videos

**For now, the engine's final output is two script files per video, not a generated video.** It does not call a video generation API or a TTS engine, and it does not render anything. A separate pipeline, built later by another team, takes these files, renders the video, records the narration and enforces the real timestamps.

| | In this engine (now) | In the other pipeline (later) |
|---|---|---|
| Read and search the PDF | ✔ pdf-service (built) | |
| Plan modules → videos → keywords | ✔ Planner agent (step 1) | |
| Write what the video shows, scene by scene, with element timings | ✔ `video.json`, as in [`Sample_video.json`](Sample_video.json) | Renders it into frames and an MP4 |
| Write what the narrator says | ✔ `audio.json`, as in [`Sample_audio.json`](Sample_audio.json): text plus estimated durations, **no timestamps** | Records it with TTS and enforces the real timestamps after the video is generated |
| Grounding check, validation, reviewer | ✔ Steps 3, 3b, 7A and 7D | Checks of the rendered output (the later gates 7B and 7C) |
| Video API, TTS, compose, lip-sync | ✘ Not in this engine | Steps 4, 5, 6 and the avatar (kept below as reference for that pipeline) |

### Output 1: the video spec (`video.json`)

This is the format of `Sample_video.json`, version `1.0`. It describes what the renderer must draw, and when:

| Part | Content | Rules the engine follows |
|---|---|---|
| `project` | `id`, `title`, `width` 1920, `height` 1080, `fps` 30, `duration` (seconds) | `duration` equals the plan's `target_seconds` (30–120). `id` is stable per video, e.g. `{policy}_{module}_{video}`. |
| `theme` | `name`, e.g. `insurance_training` | From a fixed list the renderer supports. |
| `assets` | Logical name → library asset id (`family` → `family_01`) | Only ids from the renderer's **asset catalogue**. The engine never invents an asset. |
| `narration.segments[]` | `id`, `text`, `start`, `duration` | This is **the timeline the agent fixes first**. Segments tile 0 → `project.duration` with no gaps, `start` = the sum of the earlier durations, and each segment's text is the same as in `audio.json`. |
| `scenes[]` | `id`, `duration`, `elements[]`, `animations[]` | One scene per narration segment, in the same order and with the same duration. The scene durations add up to `project.duration`. |
| `elements[]` | `id`, `type` (`illustration`, `text`, `metric`, `group`), plus `asset` / `text` / `value`, `prefix`, `label`, `position`, `style` | Element types, positions (`center`, `left`, `right`, `top_center`, `bottom_center`, …) and styles come from the catalogue. Every `metric` value and every figure in `text` must be grounded in the PDF, or clearly framed as an illustration. |
| `animations[]` | `target`, `action` (`fadeIn`, `scale`, `move`, `counter`, `pulse`, `highlight`), `start`, `duration`, plus `from` / `to` | Times are relative to the scene. `start + duration` ≤ the scene's duration. `target` is an element in the same scene, and a `counter`'s `to` equals its metric's `value`. Elements animate in when the narration mentions them. |

### Output 2: the narration script (`audio.json`)

This is the format of `Sample_audio.json`, version `1.0`. It holds what the narrator says, with **no timestamps**; the other pipeline enforces timing after the video is generated:

| Part | Content | Rules the engine follows |
|---|---|---|
| `lesson` | `id`, `title`, `audience` (`life_insurance_salesperson`), `language` (`en-IN`), `target_duration` | `id` and `title` are the same as in `video.json`'s `project`, and `target_duration` equals `project.duration`. |
| `narration.voice` | `language`, `style`, `tone`, `pace` | From a fixed list, e.g. `professional_friendly`, `conversational`, `moderate`. |
| `narration.segments[]` | `id`, `scene_id`, `text`, `purpose`, `visual_cues[]`, `estimated_duration` | One segment per scene, with the same `id`s as `video.json`'s narration segments. `scene_id` names an existing scene. `estimated_duration` is within ±10% of that scene's duration (the engine makes them equal), and the text fits it at the chosen pace (`moderate` allows 2.0–3.0 words/s; above is too fast, below leaves silences). `visual_cues` name what is on screen during the segment. Figures are spelled as spoken in Indian English ("ten lakh rupees", "one crore"). |
| `narration.total_estimated_duration` | The sum of the segments | Within ±5% of `target_duration`. |

### How the two files stay in sync

The timeline is decided once, by the script agent, and written into both files from the same internal model. They therefore can't drift apart:

- Same `id`, `title` and total duration in both.
- Segment `n_k` ↔ scene `scene_k`, one to one: the same text, a scene duration equal to the segment duration in `video.json`, and an `estimated_duration` in `audio.json` close to it.
- What the narration names is what the scene shows: each `visual_cue` maps to an element in that scene, and each video keyword appears both in the narration and on screen (in a `text` or a metric `label`).
- Numbers agree everywhere: "ten lakh rupees" in the narration, `1000000` in the metric, and `to: 1000000` in its counter.

### Validator (step 3b, automatic, before the reviewer)

The validator checks both files against JSON Schemas (`VideoSpec` and `AudioScript` pydantic models, also published as JSON Schema files for the other team). It then checks every rule above: tiling, durations, id references, the asset and element catalogue, animation bounds, number agreement and pace. A failure goes back to the script agent with the exact rule that broke (one retry, then the reviewer's normal limits).

### Notes on the two sample files

- **Both samples are wrapped in a Markdown code fence** (` ```json … ``` `), so a JSON parser rejects them as they are. The engine writes plain JSON.
- **The samples disagree with each other**, which the engine's rules prevent. Running the validator on them (8 Oct) shows:
  - The narration text differs between the files in 5 of the 6 segments (`n2`–`n6`).
  - The segment durations differ slightly (e.g. `n2` is 9 s in the video spec but 9.5 s in the audio script).
  - Three audio segments are too fast for a `moderate` pace: `n2` (3.2 words/s), `n4` (3.1) and `n6` (3.6).
  - Scene 5 shows ₹1 crore, but its narration never says it.
- `visual_cues` in the sample are free tags (`home_loan`, `education`), while the scene's element ids are `expense_home`, `expense_education`. The engine maps each cue to an element id, so the renderer can tell which element a cue means ("To decide" 10).
- The sample's figures (₹10 lakh income, ₹1 crore requirement, ₹80 lakh gap) are an illustrative example, not policy facts. The engine allows such examples only when the narration frames them as one ("Let's take a simple example…"). Figures about the product itself must come from the PDF.

### Where the outputs go

- **Stored with the video asset.** Each planned video is still one `video_package` asset in the monolith, created through `/api/internal/assets/modules`. Its package body holds `video_spec` and `audio_script`, plus the plan entry and the review report, and its status is "Needs Review". It starts as `render_status` "Script Ready"; the gateway then queues the interim preview render, and once the MP4 is drawn the asset shows "Preview Ready" (silent, narration as captions).
- **As files:** `OUTPUT/scripts/{policy_id}/{course_id}/m{module}-v{video}.video.json` and `.audio.json`.
- **Through the API:** video_gen_service serves `GET /scripts/{video_id}` (both files), `GET /scripts/{video_id}/video.json` and `/audio.json` (each file as-is) and `GET /scripts?policy_id=` (a policy's latest course), so the other pipeline can pull them.
- **When the other pipeline finishes**, it posts the rendered MP4 back: `POST /videos/{video_id}/rendered`, a later addition (not built yet). Until then "Re-render" on a script asset draws the interim preview again with `vector-anim-engine` (never the old slide renderer). The existing `asset-{id}-preview.mp4` flow and `sync_renders` then show it in the UI with no frontend change.

## Script engine: built (8 Oct 2026)

The scripts-only engine is built in `microservices/video_gen_service/`. Real runs use models only: local Ollama (`qwen2.5:7b` for now) or any API model per role. The offline template engine is kept for tests and demos.

| Part | Code |
|---|---|
| Output contracts (`VideoSpec`, `AudioScript`) and JSON Schemas | `contracts.py`, `contract_schemas/*.schema.json` (`python -m microservices.video_gen_service.contracts` rewrites them) |
| Catalogue, seeded from the samples until the rendering team sends theirs | `catalogue.json` |
| Spoken Indian-English numbers, in both directions ("ten lakh rupees" ↔ 1000000; years stay digits) | `numbers.py` |
| Step 1: planner agent (LLM, or an offline template from sections, facts and product terms) + plan validation | `planner.py` |
| Step 2: script agent (LLM, or offline template) → scene plan → both files from one model | `scriptwriter.py` |
| Step 3b: validator (schemas, timeline, sync rules, catalogue, number agreement, pace) | `validator.py` |
| Steps 3 + 7A + 7D: grounding, compliance, coverage, LLM judge, re-trigger, course check with one re-plan | `reviewer.py` |
| One LLM per role: Ollama (JSON mode, 16k context), OpenAI-compatible or Anthropic | `agent_llm.py`, `grounding/llm.py` |
| Interim preview: `video.json` → vector-anim-engine project → silent MP4 | `anim_adapter.py`, `renderer.render_script`, `POST /videos/render-script` |
| Engine, storage, API | `course_engine.py`, `course_store.py`, `course_routes.py` |
| Gateway: upload / regenerate-modules run a course; each finished script becomes a "Needs Review" asset | `microservices/gateway/courses.py`, `uploads.py` |

**How the timeline is fixed.** The script agent decides the scenes, what each says and shows, and when elements animate within a scene. The engine then sets each scene's length from its narration at the planned pace (2.5 words/s plus 0.6 s, in half-second steps, never under 3 s). It starts each segment where the previous one ends and gives `audio.json` the same durations as its estimates. The agent's animation times are scaled to the final scene length. Both files are built from that one scene plan, so they agree on ids, text, durations and numbers.

**API (video-gen-service; through the gateway only for upload and regenerate):**

| Route | What it does |
|---|---|
| `POST /courses` `{document_id, policy_id?, policy_title?, engine: llm (default)\|auto\|template, plan_only?, max_videos?}` | Plans the course and scripts every video, in the background. Returns `status_url`. |
| `GET /courses/{id}`, `GET /courses?policy_id=` | The plan, each video's status, the course review |
| `POST /courses/{id}/scripts` | Scripts a course planned with `plan_only` |
| `GET /scripts?course_id=\|policy_id=`, `GET /scripts/{video_id}` | Video summaries; one video's files, plan entry and every review round |
| `GET /scripts/{video_id}/video.json`, `/audio.json` | The files exactly as the renderer consumes them |
| `POST /scripts/{video_id}/regenerate` | Writes one video's script again |
| `GET /contracts/video-spec`, `/audio-script`, `/catalogue` | The JSON Schemas and the catalogue |
| `POST /videos/render-script` `{video_spec, asset_id?, output_name?}` | Queues the interim preview render; 422 if the script has a blocker |

Files are also written to `OUTPUT/scripts/{policy_id}/{course_id}/m{module}-v{video}.video.json` and `.audio.json`.

**Configuration** (`.env`, prefix `VIDEO_`):

| Variable | Default | Meaning |
|---|---|---|
| `VIDEO_PLANNER_PROVIDER`, `VIDEO_SCRIPT_PROVIDER`, `VIDEO_REVIEWER_PROVIDER` | `ollama` | `ollama`, `openai` (any OpenAI-compatible endpoint) or `anthropic` |
| `VIDEO_{ROLE}_MODEL`, `VIDEO_{ROLE}_API_KEY`, `VIDEO_{ROLE}_ENDPOINT` | shared Ollama settings | One model, key and endpoint per role; `anthropic` defaults to `claude-opus-5-5` (refusal fallback on) |
| `VIDEO_LLM_ENABLED` | `true` | `false` turns the models off; with the default `engine: llm`, courses then fail |
| `VIDEO_LLM_TIMEOUT`, `VIDEO_OLLAMA_NUM_CTX` | 120, 16384 | Per-call timeout (use 900 for a 7b model on this GPU); Ollama context, so the planner sees the whole document |
| `VIDEO_ANIM_ENGINE_DIR` | `vector-anim-engine/vector-anim-engine` | Where the preview renderer lives |
| `GATEWAY_COURSE_ENGINE`, `GATEWAY_RENDER_SCRIPTS` | `llm`, `true` | The engine the gateway asks for; whether each finished script is drawn into a preview |
| `VIDEO_REVIEW_ROUNDS` / `VIDEO_REPLAN_ROUNDS` | 3 / 1 | Script attempts per video; course re-plans |
| `VIDEO_WORDS_PER_SECOND`, `VIDEO_MAX_VIDEOS`, `VIDEO_MAX_MODULES`, `VIDEO_MAX_VIDEOS_PER_MODULE` | 2.5, 20, 8, 4 | Pacing and course caps |
| `VIDEO_ALLOW_ILLUSTRATIVE_FIGURES` | `true` | Made-up example amounts allowed only when framed as an example ("To decide" 13) |
| `VIDEO_CATALOGUE_PATH` | `catalogue.json` | Swap in the rendering team's catalogue |

**Verified:**
- Offline, the brochure gives a 10-video course, and all 10 scripts pass the validator and the automatic review.
- With fake models, the tests show the review loop working: an invented figure is caught and sent back to the writer with feedback, then fixed on the second round. An unresolved blocker fails only that video. Plan-only mode then scripting works, and the course check re-plans one module once.
- All suites pass, and so does the UI smoke test.

**Known limits:**
- `qwen2.5:0.5b` is too small: it times out, returns non-JSON, and its reviewer verdicts contradict themselves. Use `qwen2.5:7b` or larger, or an API model.
- The same local model writes and reviews. Its judge flagged nitpicks as blockers ("Missing 'Individual'…"), so when the reviewer is the writer's own model, its blockers count as major: only the automatic checks can fail a video then. A different reviewer model is still recommended ("To decide" 7).
- The 7b model put metrics on screen with numbers the narration never says. The engine now leaves such a metric out, and notes it, so it can't reach the screen or trip the grounding check.
- If the gateway restarts during a course, scripts finished after the restart are not turned into assets automatically. They remain in video-gen-service (`GET /scripts?policy_id=`).

## Interim preview: vector-anim-engine (8 Oct 2026)

Until the later pipeline exists, each finished script is drawn into an MP4 by the in-repo `vector-anim-engine/` (TypeScript, React, Remotion 4.0.272), so admins can watch what the script describes.

- **Conversion** (`anim_adapter.to_engine_project`):
  - asset ids are mapped to the engine's registry (`person_male_01` → `family_father`, …);
  - `left`/`right` become `center_left`/`center_right`;
  - headings become titles, or subtitles if over 60 characters;
  - `group` elements are dropped and animations are clamped to their scene;
  - a background, a fade transition and a bottom caption with the narration are added.
- **Render:** `npx ts-node scripts/render.ts` inside the engine folder, in the existing render worker (job queue, progress, `sync_renders`). About 30–60 s per video; the MP4's length matches the script's timeline (59.5 s planned → 59.56 s rendered).
- **What the admin sees:** "Preview Ready" with `audio_status` "Narration Ready", and the presenter in the corner. Re-render redraws it. If the engine is not installed the job fails with "vector-anim-engine is not installed"; if Rhubarb is missing it fails at once with install steps.
- **Narration and presenter (10 Oct, POC, free apart from ElevenLabs):** `renderer.render_script` runs, in order:
  1. **Narrator** (`narration.py`, `elevenlabs.py`): one clip per narration segment. The ElevenLabs key is re-read from the environment and `.env` on every job; with a key, ElevenLabs (`/with-timestamps`, `eleven_multilingual_v2`) is the only voice and an error fails the job (no mixed voices); with no key, edge-tts → SAPI → silence. Clips are cached in `OUTPUT/.cache/tts/` by hash of text, voice, model and settings.
  2. **Fit:** speech starts 0.25 s into its scene; a scene is lengthened (to the next 0.5 s) only when its speech plus 0.35 s does not fit. Speech is never cut or sped up.
  3. **Engine render** of the re-timed script. Each faded scene is padded by its 0.4 s fade (`align_transitions`), because the engine starts every scene a fade early, which otherwise drifts 2 s ahead of the voice by scene 6. Elements in the presenter's corner move to `center_right`.
  4. **Lip-sync:** Rhubarb Lip Sync 1.14 (`tools/`, MIT) on each clip, with its text as dialog, giving mouth shapes A–H, X.
  5. **Presenter** (`presenter/rig.py`): sprite layers drawn per frame (idle sway, breathing, seeded blinks, mouth from cues, greeting / explaining / emphasis / closing gestures), streamed as RGBA into **one ffmpeg pass** that overlays it bottom-right (18 % of the width) and adds the narration track. H.264 + AAC, cut to the timeline's length.
- Output: every new render, script and cached clip is written to `OUTPUT/` (next to `uploads/`), still served at the `/generated/` URL. Older renders stay in `generated/` and are served from there until re-rendered.
- Settings: `VIDEO_NARRATE_SCRIPTS`, `VIDEO_ELEVENLABS` (auto/off), `VIDEO_ELEVENLABS_VOICE_ID`, `VIDEO_PRESENTER`, `VIDEO_PRESENTER_WIDTH_PERCENT`, `VIDEO_PRESENTER_MARGIN_*_PERCENT`, `VIDEO_RHUBARB_PATH`, `VIDEO_RHUBARB_RECOGNIZER`. CLI: `python scripts/render_scripts.py Sample_video.json --out OUTPUT/sample-presenter.mp4` (`--silent`, `--no-presenter`, `--debug`).
- **Engine fixes made to get it running:**
  - broken template strings in `src/schemas/index.ts` and `src/engine/validator/index.ts`;
  - `registerRoot` in `src/video/index.ts`;
  - duration, fps and size from props (`calculateMetadata` in `Root.tsx`);
  - props passed through a temp file, plus `--out=`, in `scripts/render.ts`;
  - the registry moved to `index.tsx`, and import paths fixed.
- **Rough edges:** titles wrap early, the font falls back to a serif, and the asset mapping is approximate. This is a preview, not the final look.
- **By hand:** `python scripts/render_scripts.py <folder>` renders every `*.video.json` in a folder.

## PDF input (shared by every model)

> **Built 8 Oct 2026.** Code: `microservices/pdf_service/` (`extractor.py`, `chunker.py`, `retriever.py`, `ingest.py`, `main.py`). All test suites pass, and so does the UI smoke test. On 14 hand-written questions (8 for SUN_7_JUNE, 6 for the Promise4Future brochure), recall@5 rose from **7/14** (old TF-IDF) to **13/14** (hybrid + rerank). On the RTX 4060 a search takes about 0.5–1 s. The old index was deleted on 8 Oct, so documents are uploaded and indexed again on first use. `python scripts/reindex_pdf_documents.py --apply` re-parses and re-embeds stored documents after any later parser or model change.

pdf-service (`microservices/pdf_service/`, port 8002) stays the **one parser** for video_gen, mcq_gen, roleplay and any later model. Models keep reading it through the shared client `PdfServiceClient` (`microservices/grounding/retrieval.py`). This section upgrades its parsing and its retrieval. A copy of the old parser also lives in the monolith (`backend/services.py`); it is retired once the gateway sends every upload through pdf-service.

### What it does today, and the gaps

Checked on 8 Oct 2026 against two real uploads: the Promise4Future brochure (12 pages, 59.6k chars, 20 chunks) and the SUN_7_JUNE spec (21 pages, 17.8k chars, 21 chunks).

| Today | Gap |
|---|---|
| `pypdf` text per page, with ligature/U+FFFD repair | Tables are flattened into jumbled lines, and premium/benefit tables hold the figures that matter most. Font glyph names leak into the text (`bene/f_its`, `/one.numeratorBonus`). Images are not extracted. |
| Section headings guessed from ALL-CAPS lines | Noisy headings (`"Give"`, `"Uin: 136N119V01 …"`). The PDF's own bookmarks are not used. The `sections` field is a fixed list of 13 insurance headings, not the document's. |
| Metadata | `summary` falls back to stock text. `target_customer` and `suitability_rules` are fixed text. The title is only recognised for the "Promise…" brochures. |
| OCR (`pdf2image` + `pytesseract`) | Runs only when the whole PDF yields < 300 chars, and only on the first 10 pages. The Poppler and Tesseract programs are not installed (BUG-10), so in practice it never runs. |
| Chunking: ~500 tokens, 50-token overlap, split by page | Chunks don't follow sections. A table can be cut in half. Overlap repeats text, and no route returns the whole document in order. |
| Retrieval: TF-IDF keyword match (`rank_chunks`, `/documents/{id}/search`) | Matches exact words only. "What happens if I stop paying?" will not find "lapse" or "paid-up". There are no embeddings and no reranking. |

### Parsing upgrades

1. **Tables:** `pdfplumber` (MIT) extracts tables as rows. Each table becomes its own chunk, written as a Markdown table under its section heading, and is never split. Docling (MIT) is the alternative if layout-aware Markdown is worth a heavier install. Do not use PyMuPDF: it is AGPL.
2. **Outline:** use the PDF's bookmarks (`pypdf` `reader.outline`). When there are none, use cleaned headings: drop UIN/form codes, one-word fragments and running headers/footers repeated on most pages.
3. **Glyph clean-up:** in `clean_extracted_text`, turn leaked glyph names back into text (`/f_i` → `fi`), drop footnote marks (`/one.numerator`), and map private-use-area icon characters to "•".
4. **OCR on each page:** install Poppler and Tesseract (BUG-10). OCR any page whose text layer is empty or nearly empty, across the whole document, not just the first 10 pages.
5. **Images:** save the page images and figures with their page number, so the video API can use them as reference frames (image-to-video).
6. **Honest metadata:** remove the stock summary, target customer and suitability rules. Return what the document says, or nothing. The planner agent writes the summary.
7. **Section-aware chunking:** chunks follow the outline (one section, split only when longer than ~500 tokens, with a little overlap inside the section). Every chunk keeps `section_path` (e.g. `Benefits > Death Benefit`), `page_number` and `kind` (`text` / `table`).

### Retriever and embedding upgrade

Hybrid retrieval in three stages, inside pdf-service, so every model gets the same quality:

```
query → [a] BM25 keyword (top 30)  ┐
      → [b] dense embeddings (top 30) ┘→ reciprocal-rank fusion → [c] cross-encoder rerank → top k
```

| Part | Choice | Why |
|---|---|---|
| Embedding model | **Qwen3-Embedding-0.6B** (Apache-2.0, 32k context, 100+ languages) | Top open-weight family on MTEB; the 0.6B size runs fast on the local CUDA GPU (torch 2.5.1 + CUDA already installed). The 4B/8B sizes can be swapped in through config. Queries use its "Instruct:" retrieval prefix. |
| Keyword | BM25 (replaces the TF-IDF in `rank_chunks`) | Exact terms such as UINs, plan names and figures still need keyword matching. |
| Reranker | **bge-reranker-v2-m3** (Apache-2.0, 568M) | The most widely used open cross-encoder. It reorders the fused top ~30 down to the final top k. |
| Fallback | BGE-M3 (MIT) if Qwen3 ever needs replacing | One model gives both dense and sparse vectors. |

- **What gets embedded:** each chunk's text, prefixed with its context: `"{doc title} > {section_path}\n{content}"`. Tables are embedded as their Markdown.
- **Adapter:** `Embedder.embed(texts)` and `Reranker.rerank(query, passages)`, so a hosted API model (OpenAI, Voyage, Gemini, …) can replace the local one once keys are supplied. The model name and vector size are stored with every vector, and changing the model triggers a re-index.
- **Storage:** for now, vectors in pdf-service's SQLite (float32 blob per chunk, cosine in numpy). That is enough for a few hundred chunks per document. Move to PostgreSQL + pgvector when it is installed for production (already in TO-Debug §3).
- **When:** embed at upload time. Re-index all existing documents once with a one-off script.
- **No GPU:** fall back to CPU (slower but works). If the model can't be loaded at all, keep the BM25-only path, and have `/health` report it.

### New and changed pdf-service routes

| Route | Returns | Used by |
|---|---|---|
| `GET /documents/{id}/structure` (new) | Ordered pages, outline tree, tables (rows + Markdown), image list, clean metadata | Planner agent (reads the whole document) |
| `GET /documents/{id}/search?q=&limit=&mode=hybrid\|keyword\|dense` (upgraded) | Ranked chunks with `score`, `section_path`, `page_number`, `kind` | Script agent, mcq_gen, roleplay, grounding checks |
| `GET /documents/{id}/images/{name}` (new) | One extracted picture (PNG/JPEG) | Video API reference frames |
| `GET /documents/{id}/chunks` | Unchanged shape, new fields added | Existing callers keep working |
| `POST /admin/reindex` (new) | Re-parse and re-embed every stored document | One-off migration and model swaps |

mcq_gen now ranks passages with the `search` route (`PdfServiceClient.relevant_passages`), and falls back to local keyword ranking if the route is unavailable. video_gen's current `select_passages` call is left as it is, because the new video engine replaces it.

### Tests for this part

`microservices/pdf_service/test_service.py` covers the following. It uses small stand-in models, so it runs in seconds:

- Tables become their own chunks and keep their section.
- Chunks follow the sections, and no noise headings remain.
- The structure route returns every page in order, and images are served.
- PDF bookmarks become the outline.
- Glyph clean-up and heading noise filters work.
- Title and metadata come from the document itself.
- Uploading builds the index.
- Hybrid search finds what keyword search misses.
- Search falls back to keyword mode without an embedder.
- Re-indexing parses and embeds again.
- Deleting a document removes its vectors and structure.

The real-model recall check runs with `PDF_REAL_MODELS=1 python -m pytest microservices/pdf_service/test_service.py -k real_models -s`. The other suites (mcq_gen, video_gen, gateway, UI smoke) switch the models off and search in keyword mode.

### Configuration (environment variables, unprefixed)

| Variable | Default | Meaning |
|---|---|---|
| `EMBEDDING_MODEL` | `Qwen/Qwen3-Embedding-0.6B` | Empty means keyword-only search |
| `RERANKER_MODEL` | `BAAI/bge-reranker-v2-m3` | Empty means no rerank |
| `RETRIEVAL_DEVICE` | `auto` | `cuda` if available, else `cpu` |
| `PRELOAD_MODELS` | `true` | Load both models in the background when the service starts |

The models download to the Hugging Face cache on first use (about 3.4 GB). New packages are listed in `backend/requirements.txt`: pdfplumber, sentence-transformers and transformers 4.x. Pillow stays below 12 for moviepy, so pdfplumber is pinned below 0.11.8.

## Workflow

**Now (this engine):**

```
Admin uploads PDF
  → pdf-service: structured text, outline, tables, hybrid search index
  → [1] Planner agent: modules → videos → keywords, target_seconds
  → for each video (one queued job):
       [2] Script agent: fixes the timeline, then writes video.json (scenes, elements, animations, timed narration)
           and audio.json (the same narration text, purpose, visual cues, estimated durations, no timestamps)
       [3] Grounding check: narration figures, metric values and on-screen text must exist in the PDF
       [3b] Validator: schemas + cross-file sync rules + catalogue ─ fail → back to [2]
       [7A] Reviewer, script gate ──── fail → back to [2] (or [1] if the plan entry is the problem)
       → video.json + audio.json stored with the asset ("Script Ready"), in OUTPUT/scripts/, and served by the API
       → interim preview: vector-anim-engine draws a silent MP4 with captions ("Preview Ready")
  → [7D] Reviewer, course check: coverage and overlap across the whole plan → [1]
  → hand-off: the other pipeline pulls the files, renders, records the narration, enforces timestamps
```

**Later (the other pipeline, for reference):** the full flow, including the steps this engine no longer runs:

```
Admin uploads PDF
  → pdf-service: structured text, outline, tables, hybrid search index (see PDF input)
  → [1] Planner agent: course plan (modules → videos → keywords), stored per policy
  → for each video (one queued job):
       [2] Script agent: the TIMELINE (shots with start/end, narration, visual beats, overlay cues), the sync contract
       [3] Grounding check: every figure/term in narration and overlays must exist in the PDF
       [7A] Reviewer, script gate ──── fail → back to [2] (or [1] if the plan entry is the problem)
       [4] Narrator (ElevenLabs): each shot's audio fitted to its timeline slot, with word timestamps
       [7B] Reviewer, narration gate ── fail → redo the failing shots' audio in [4] (or their text in [2])
       [5] Video API: one clip per shot, at least as long as its slot, then trimmed to it (async, polled)
       [6] Compose (ffmpeg): everything placed at its timeline time; overlays locked to the spoken cue words
       [7C] Reviewer, final video gate ─ fail → redo only what failed: clips [5], overlays/timing [6], audio [4], text [2]
       → OUTPUT/asset-{id}-preview.mp4  (same name and URL as today)
  → [7D] Reviewer, course check (once every video is done): coverage and overlap across the whole plan → [1]
  → gateway copies the result into the monolith asset ("Needs Review") (existing sync_renders)
```

The gates sit before each expensive step. A bad script is caught before any money is spent on voice or video, and bad audio before any clip is generated.

### Timeline: the sync contract

> **In the current scope**, the timeline is written into `video.json`: the narration segments' `start` / `duration`, the scene durations and the animation times. `audio.json` carries only `estimated_duration` per segment, and the other pipeline enforces the real timestamps after the video is generated. The rules below for narration (4), clips (5) and compose (6) are for that pipeline.

The script, the video elements and the narration all follow **one timeline, which the script agent fixes first**, before any voice or video is made. Every later step fits itself to the timeline; none of them sets its own timing. The timeline is stored with the job. For every timed item it keeps the **planned** time and, once produced, the **actual** time, so drift is measurable.

```
timeline: {video_id, total_seconds (= the plan's target_seconds), style_preamble,
  shots[]: {index, start, end,                          # seconds from the video start; shots tile the timeline with no gaps
            narration, word_budget,                     # word_budget = (end - start - padding) × words_per_second
            visual_prompt, visual_beats[]: {at, description},   # what is on screen, and when it changes inside the shot
            cues[]: {at, word, overlay: {text, kind: keyword|figure|title}, hold_seconds},  # overlay shows when `word` is spoken
            transition: {type: cut|fade, seconds},
            presenter: none}}                          # reserved for a lip-synced avatar later ("To decide" item 9)
```

**Rules set when the timeline is made:**
- The shots add up to `total_seconds` exactly. No shot is longer than the video API's maximum clip length (a longer idea is split into shots), and none is shorter than 3 s.
- Each shot's narration fits its `word_budget` at the chosen pace (about 2.5 words/s), with about 0.3 s of breathing room at the end.
- Every cue lies inside its shot and is tied to a word in that shot's narration. Each video keyword has at least one cue.
- Visual beats are timed against the narration: the picture shows what is being said, when it is said.

**How each step keeps to it:**

| Step | Fits the timeline by | Tolerance | If it can't |
|---|---|---|---|
| Narration (4) | Generating each shot's audio to its slot: measure it, adjust ElevenLabs' speed setting (within about 0.85–1.15×) and regenerate once; pad a short gap with silence at the end of the shot. Speech is never cut or sped past the limit. | Audio within ±5% of the slot; each cue word within ±0.3 s of its planned `at` | Re-run the script agent for that shot, to fit the word budget |
| Video clips (5) | Requesting the shortest clip length the API offers that is ≥ the shot, then trimming to the exact `start–end`. The visual beats are written into the prompt in order ("first …, then …"). | Clip speed changed by at most ±10% (`setpts`); never looped visibly | Regenerate the clip; if the shot itself is the problem, re-plan the shot |
| Overlays and compose (6) | Placing every overlay at the **actual** time its cue word is spoken (from the word timestamps), which is within ±0.3 s of the plan. Each clip is cut to its slot, each transition goes at its shot boundary, and the shot audio sits at its shot's `start`. | The final file's duration equals `total_seconds` (±0.1 s) | Compose re-runs (cheap); an audio or clip problem goes back to step 4 or 5 |

The result: a keyword appears on screen exactly as the narrator says it, over a picture of that thing, at the moment the timeline planned. The reviewer (step 7) checks this against the timeline at each gate.

### 1. Planner agent: PDF → course plan

- **Input:** the whole document from `GET /documents/{id}/structure` (pages in order, outline, tables), plus the policy title and channel.
- **Output:** JSON, validated with pydantic:
  ```
  modules[]: {index, title, objective, source_chunk_ids[],
              videos[]: {index, title, keywords[3–6], key_points[], target_seconds (30–120)}}
  ```
- **Rules:**
  - The content decides how many modules and videos there are; there is no fixed 4×3. Caps: at most 8 modules, 4 videos per module and 20 videos per PDF.
  - Each keyword belongs to exactly one video and must appear in the PDF text.
  - `target_seconds` scales with how much material the video covers.
- **Validation:** every keyword and key point must be found in the cited chunks. If not, the planner reruns once, then fails with a clear error.
- **Review:** the plan is stored per policy, so an admin can review it before any money is spent on renders (optional "plan only" mode).

### 2. Script agent: video → timeline

> **In the current scope** the script agent's output is the two files described in "Current scope": `video.json` (scenes, catalogue elements, animations and the timed narration) and `audio.json` (the same narration text, without timestamps). The shot, visual prompt and cue fields below map onto them: shot ↔ scene, visual beats ↔ animations, overlay cues ↔ `text` and `metric` elements. They are what a video API would need if one is used later.

- **Input:** the video's entry from the plan, plus its source chunks and the top hybrid-search hits for its keywords (`/documents/{id}/search`), plus the video API's allowed clip lengths.
- **Output:** the **timeline** described above. It decides the shots' timing first, then writes each shot's narration to its word budget, its visual prompt and beats to the same moments, and its overlay cues on the words that carry the keywords.
- **Shot count:** about `target_seconds / clip_length`. Video APIs make clips of about 5–10 s per call. The timeline validator rejects any shot longer than the API's maximum.
- **Visual prompts** describe scenes only. They never ask for text, numbers or logos, because video models garble them.
- **Style:** one style preamble (look, palette, setting) per video, put in front of every prompt so the clips match. Use a reference image if the chosen API supports image-to-video.
- **Coverage:** each keyword assigned to the video appears in at least one shot's narration and overlay.

### 3. Grounding check (reuse)

- Narration and overlays go through the existing figure check. Any number that is not in the source fails the script.
- Reuse `_figures`, `draft_problem` and `NotGrounded` from `microservices/video_gen_service/scripts.py`, and `microservices/grounding/facts.py`.
- On failure the script agent gets one retry. After that, the video fails.

### 4. Narrator (ElevenLabs): *later pipeline, not in this engine*

- One TTS call per shot, using the endpoint that also returns character/word timestamps.
- **Fitted to the timeline:** each shot's audio must fill its slot (±5%). The narrator measures the audio, adjusts ElevenLabs' speed setting and regenerates once if needed, and pads any small gap with silence. It never changes the slot. If the text can't fit at a natural pace, the shot goes back to the script agent (see "Timeline: the sync contract").
- **Cue check:** the word timestamps give the actual time of every cue word. Each must be within ±0.3 s of its planned `at`. The actual times are written back to the timeline for compose and the reviewer.
- **Voices:** map the existing `voice` keys (`indian`, `indian_male`, `default`) to ElevenLabs voice IDs in config.

### 5. Video API adapter (provider to be decided): *later pipeline, not in this engine*

- **Interface:** `submit(prompt, seconds, aspect, style_ref?) → task_id`, `poll(task_id) → status/url`, `download(url) → path`.
- **Clip cache:** keyed by a hash of `(provider, prompt, seconds)`, so retries and re-renders don't pay twice.
- **Retries:** a concurrency limit, plus per-clip retry with backoff. If a clip still fails, the whole video fails.
- **Budget guard:** a cap per PDF, in seconds or currency, checked before each submit. Going over it fails the video with "budget exceeded".

### 6. Compose (reuse and extend `media.py`): *later pipeline, not in this engine*

- Place everything by the timeline: each clip cut to its shot's `start–end` (speed changed by at most ±10%, never visibly looped), each shot's audio at its `start`, and transitions at shot boundaries.
- Burn in each overlay (lower third) at the **actual** time its cue word is spoken, held for `hold_seconds`. Also add a small module/video title card and the footer brand line.
- Check that the output's duration equals the timeline's `total_seconds` (±0.1 s).
- Join the shots and write the file atomically to `OUTPUT/asset-{id}-preview.mp4`.
- Reuse `concat`, `probe_duration` and `ffmpeg_exe`.

### 7. Reviewer agent (validator) and re-triggering

A separate agent checks the work at three gates inside each video's job, and checks the whole course once at the end. **In the current scope only 7A (the script gate, which now reviews `video.json` and `audio.json`) and 7D (the course check) run.** 7B and 7C are for the later pipeline. In 7A, "visual prompts" means the scenes' elements and animations: they must show what the narration says, when it says it, using only catalogue assets. When something isn't good enough, it sends the problem back to **the earliest stage that caused it**, re-runs **only the affected shots**, and passes its findings to that stage as feedback.

**Two layers in every gate:** cheap automatic checks run first. The LLM judge runs only if they pass, so obvious failures cost nothing. The judge uses **a different model or prompt from the generator**, so the engine never grades its own work with the same bias.

#### 7A. Script gate (after steps 2–3, before any spend)

| Check | How |
|---|---|
| Facts | Every figure, term and claim matches the cited chunks. Builds on the step 3 figure check, and adds claim-level matching against hybrid-search hits for each sentence. |
| Compliance | No promises the document does not make ("guaranteed returns", "tax-free" without its conditions). Required caveats are kept, e.g. "bonuses are not guaranteed". No comparisons with other insurers. |
| Coverage | Each of the video's keywords is explained, not just mentioned. Nothing outside the video's plan entry, which belongs to another video. |
| Timeline | Shots tile `total_seconds` with no gaps, every shot is within the API's clip-length limits, each narration fits its word budget, every cue sits inside its shot on a word that is in the narration, and each visual beat matches what is said at that moment. |
| Clarity and pacing | Plain language for sales staff. About 2.5 words/s. One idea per shot. |
| Visual prompts | Scenes only: no text, numbers, logos or real people's faces. Each prompt fits its shot's narration. |

#### 7B. Narration gate (after step 4): *later pipeline*

| Check | How |
|---|---|
| Spoken = written | Transcribe the audio back (ElevenLabs Scribe, or local faster-whisper on the GPU at no cost) and compare it with the script. Word error rate ≤ 5% per shot. |
| Figures read correctly | Amounts in Indian format are spoken as written ("10,29,080" → "ten lakh twenty-nine thousand and eighty"). The script spells risky figures in words for the TTS if needed. |
| Pace and silence | Words per second within range. No long silences (`ffmpeg silencedetect`) and no clipping. |
| Fits the timeline | Each shot's audio fills its slot within ±5%, and every cue word is spoken within ±0.3 s of its planned time. |

#### 7C. Final video gate (after step 6): *later pipeline*

| Check | How |
|---|---|
| Technical | `ffprobe`: resolution, duration, an audio stream present. `blackdetect` / `freezedetect` find dead frames. `ebur128` checks loudness (about −16 LUFS). |
| Sync against the timeline | Total duration = `total_seconds`. Every shot boundary, transition and clip sits at its planned time. Each overlay appears within ±0.1 s of its spoken cue word, which is within ±0.3 s of the plan. Frames sampled at each visual beat show what that beat describes. |
| Visual quality | Sample 2–3 frames per shot. A vision-capable LLM checks that the frames match the visual prompt and narration, and looks for garbled text, fake logos, distorted people, off-brand or unsuitable content, and style drift between shots. |
| Overlays | On-screen keywords and figures are present, readable, spelled right, and match the script. |
| Overall | A score of 1–5 for accuracy, clarity, engagement, visual fit and polish. The pass mark is set in config (e.g. every dimension ≥ 3 and accuracy = 5). |

#### 7D. Course check (once per PDF, after every video's job)

- Every keyword in the plan is covered by exactly one video. Nothing important from the document's sections is missing.
- Videos don't repeat each other, and the module and video order builds up logically.
- On failure: re-plan only the affected module (step 1), then run its videos through the engine again.

#### Verdict format (stored with the job and in the package body)

```
review: {gate, round, passed, scores{accuracy, clarity, engagement, visual_fit, polish},
         issues[]: {severity: blocker|major|minor, shot_index?, stage: plan|script|narration|clip|compose,
                    problem, evidence (quote / timestamp / frame), fix_hint},
         retrigger: {from_stage, shots[]} | null}
```

#### Re-trigger rules

| Problem found | Re-run from | Scope |
|---|---|---|
| Wrong fact, compliance issue, missing keyword, bad pacing | Script (2) → then everything after it | Affected shots only, unless the issue spans the video |
| Plan entry is the cause (wrong keywords, overlap with another video) | Planner (1) | That video, or that module |
| Mispronounced figure, word error rate too high, silence | Narrator (4); if it fails again, rewrite the text (2) | Affected shots |
| Garbled or off-topic clip, style drift | Video API (5) with an adjusted prompt and a new seed | Affected clips only |
| Audio doesn't fit its timeline slot, or a cue word lands off its planned time | Narrator (4) with an adjusted speed; then the script (2) for that shot's text | Affected shots |
| A visual beat at the wrong moment, or a clip that can't be fitted to its slot | Video API (5) with the beats re-ordered in the prompt; then the timeline (2) for that shot | Affected shots |
| Overlay timing, loudness, a technical defect | Compose (6) | The whole video (cheap, no API spend) |

- Downstream steps rerun only for changed shots. Unchanged audio and clips come from the cache (step 5's clip cache, plus an audio cache keyed by text and voice).
- The feedback goes into the re-run stage's prompt: the issues plus `fix_hint`, so the second try is a correction, not a blind retry.

#### Limits (so the loop always ends)

- **Rounds:** at most 2 re-runs per stage and 3 review rounds per video in total. The course check re-plans at most once.
- **Budget:** re-generated clips count against the PDF's budget. 20% of the budget is held back for review re-runs, and a re-run that would exceed it stops the loop.
- **When the limits are reached:**
  - A blocker (wrong fact or compliance issue) still unresolved → **fail the video** ("Preview Failed"), with the review report as the error.
  - Only major or minor issues left → deliver the video as "Needs Review" with the reviewer's notes in the package body, so the admin decides.
- Every round is recorded, so an admin can see why a video was regenerated and what changed.

#### Interface

- A `Reviewer` adapter with `review_script(...)`, `review_narration(...)`, `review_video(...)` and `review_course(...)`, each returning the verdict above. Fake reviewers in tests drive each re-trigger path.
- The automatic checks live in `video_gen_service/checks.py` (ffmpeg/ffprobe filters, word error rate, sync). The LLM judge uses the LLM adapter; the video gate needs a model that can see images.

## Fit with the existing system

| Area | Change |
|---|---|
| Jobs | Reuse `JobStore` (`jobs.py`) and `RenderWorker` (`worker.py`). **Now:** one job writes one video's scripts, through `scripting → validating → reviewing_script → done`. **Later:** one job renders one video. New progress stages: `scripting → reviewing_script → narrating → reviewing_narration → generating_clips (n/m) → composing → reviewing_video → done`. Each re-run is recorded with its `review_round`. |
| Assets | Each planned video becomes one `video_package` asset in the monolith, created through `/api/internal/assets/modules`. Title format: `Module {m} · Video {v} — {title}`, so the frontend's flat list still reads in course order. The package body holds the plan entry, the shot list, the keywords and the clip/narration report. |
| Result fields | **Now:** `render_status` goes from "Script Ready" to "Preview Ready" once the interim preview (silent, captions) is drawn. The video stays "Needs Review". **Later**, unchanged, so the UI keeps working: `preview_video_url`, `render_status`, `audio_status`, `duration_seconds`, `estimated_minutes`. |
| Gateway (`gateway/uploads.py`) | `auto_generate` and `regenerate` stop picking the top-N topics. They call the planner, then create one asset and one render job per planned video. `sync_renders` (`gateway/videos.py`) stays as it is. |
| Approval | Unchanged. Each video arrives as "Needs Review"; an admin approves or deletes it in Training Videos. |
| Failure | The job is `failed`, and the asset shows `Preview Failed` with the error (`_result_fields` already handles this). An admin can re-run one video with `/api/assets/{id}/render-video`. |
| Old engine | `frames.py`, `renderer.py` and the edge/SAPI parts of `tts.py` are removed once the new path is live, since there is no slide fallback. |

## Risks to keep in mind

- **Cost now:** only LLM tokens for the planner, script agent and reviewer; there is no video or TTS spend in this engine. The video cost below applies to the later pipeline.
- **Catalogue drift.** If the renderer's assets, element types or animation actions change, scripts written earlier may no longer render. The catalogue is versioned, and each `video.json` records the version it was written against.
- **Cost (later pipeline).** 12 videos at about 75 s each is about 900 s of generated video per PDF. Third-party comparisons in Oct 2026 put the cheapest tiers around $0.05/s (about $45 per PDF) and premium tiers around $0.40/s (about $360 per PDF), before retries. Check the chosen vendor's own price page before budgeting.
- **Fixed clip lengths.** Video APIs offer only a few lengths (e.g. 5 or 10 s), so slots are planned around them and clips are trimmed, never stretched far. Ask for the allowed lengths in "To decide" item 1.
- **Clip consistency.** Joining many short clips can drift in look. The style preamble or reference image is there to limit this.
- **Accuracy.** This is an insurance product. On-screen figures and terms come only from our overlays, never from the video model.
- **Speed.** About 100+ clip jobs per PDF, at minutes each. Renders run in the background, with rate limits.
- **Review loops cost money.** Re-generated clips are paid for again. The round limits, the 20% review reserve and shot-level re-runs keep this bounded.
- **A reviewer that judges its own model's work** tends to pass it. Use a different model or prompt for the judge, and keep the automatic checks as the first gate.
- **Sora's API is being retired.** Don't build on it.

## To decide

Open decisions, to be settled before (or, for 9, after) the first build. Items 1, 7 (the vision part) and 9 matter only to the later rendering pipeline; items 10–13 are new with the scripts-only scope.

1. Video API provider: price per second, allowed and maximum clip lengths (these shape the timeline's shots), image-to-video support and rate limits.
2. LLM(s) for the planner and script agents. The planner needs long context and reliable JSON. `qwen2.5:0.5b` is not enough; local `qwen2.5:7b` is in use for now (8 Oct), with API models as the option for better quality.
3. Budget: the cap per PDF and per video, and whether "plan only → approve → render" is the default flow.
4. Learner load: 12 or more required videos per policy, against about 3–6 today. Is that acceptable for course completion?
5. Existing videos: re-run policies 4, 5 and 6 through the new engine after BUG-17, or keep the current ones.
6. Embedding model: keep the local Qwen3-Embedding-0.6B + bge-reranker-v2-m3, or switch to a hosted embedding API once keys are supplied.
7. Reviewer model: it needs vision for the video gate, and should differ from the generator model. Also: ElevenLabs Scribe (paid) or local faster-whisper (free, on the GPU) for the narration check.
8. Reviewer thresholds: pass marks per score, round limits, and the size of the review reserve. Also: after the limits, should only blockers fail the video (proposed), or every unresolved issue?
9. **Presenter avatar with lip-sync (decide later; not in the first build).** Today's plan has topic visuals from the video API and ElevenLabs narration fitted to the timeline, with no on-screen presenter. To be decided:
   - **Whether to have one at all.** A presenter can make videos feel like a trainer is teaching, but it adds cost, render time and another thing that can look wrong.
   - **How it appears:**
     - a corner presenter (picture-in-picture) over the topic visuals;
     - full-frame presenter shots for intros, summaries or key points, alternating with topic shots;
     - or both.
   - **How it's made:**
     - a hosted avatar API, e.g. HeyGen, D-ID or Synthesia, which takes our ElevenLabs audio and returns a lip-synced presenter clip;
     - or an open lip-sync model on our GPU, at no API cost but with more setup. Check licences: some well-known lip-sync models are for non-commercial use only.
   - **Who the avatar is:**
     - a stock synthetic presenter;
     - or a real Canara HSBC trainer, which needs written consent and brand or compliance approval.
     - Whether videos must say the presenter is AI-generated.
   - **Cost and time:** one more paid render per shot that shows the presenter. It also counts against the same per-PDF budget.

   **Already prepared for it, so adding it later needs no redesign:**
   - The timeline will carry a `presenter: none | corner | full` field on each shot. It defaults to `none`, and the first build ignores it.
   - Each shot's narration is stored as its own audio file with word timestamps, which is exactly what a lip-sync engine needs.
   - Compose will draw layers in a fixed order (clip, then optional presenter, then overlays), so a presenter layer slots in.

   **If chosen, it adds:**
   - an `Avatar` adapter, `render(audio, presenter_id, seconds) → clip`, called between steps 4 and 6 for shots with a presenter;
   - a reviewer check at 7C that lips match the audio (offset within ±0.1 s, with no visible drift over the shot), and that the face shows no artefacts;
   - a re-trigger rule: bad lip-sync re-renders that shot's avatar only.
10. **The catalogue from the rendering team:** the asset ids (`family_01`, `shield_01`, …), element types, positions, styles, themes and animation actions the renderer supports, and its version. The engine may only use what is in it. Also: must `visual_cues` be element ids (proposed), or are free tags fine?
11. **Narration text in `video.json`:** the same as `audio.json` (proposed, so the files can't disagree), or a shorter on-screen version as in the sample?
12. **Hand-off:** the other pipeline pulls through `GET /scripts/...` (proposed), files in a shared folder, or a push or webhook to them. Also: how does a rendered MP4 come back (`POST /videos/{id}/rendered`)?
13. **Illustrative figures:** may scripts use worked examples with made-up amounts (like the sample's ₹10 lakh income), if they're clearly framed as examples? Or only the PDF's own figures?

## Verification (once built)

**For the current scope (scripts only):**
- **Contract tests:**
  - The two sample files, unwrapped from their code fences, load into the `VideoSpec` and `AudioScript` models.
  - The validator then flags exactly the samples' known disagreements: `n2`'s text and duration, and `n2`'s pace.
- **Validator tests:** gaps or overlaps in the timeline, scene durations that don't add up, an animation outside its scene, an unknown asset or action, a counter that doesn't match its metric, a narration number that disagrees with the metric, and too many words for a segment's time.
- **Engine tests** with fake LLMs:
  - PDF → plan → two valid files per video.
  - A validator failure goes back to the script agent with the broken rule.
  - The reviewer's verdicts re-trigger the planner or the script agent within the round limits.
  - Files are stored with the asset as "Script Ready" and served by `GET /scripts/...`.
- **One real run** on a small PDF: read the generated `video.json` and `audio.json` for a few videos and check them against the PDF. Ideally, the rendering team also loads them into their renderer.

**For the later pipeline (reference):**

- **PDF input:** the tests listed under "Tests for this part", in `microservices/pdf_service/test_service.py`.
- **Unit tests** in `microservices/video_gen_service/test_service.py`, with fake adapters for the LLM, ElevenLabs and the video API. They cover plan validation, keyword coverage, grounding rejection, the budget stop, a clip-cache hit, and failure leading to "Preview Failed". **Timeline tests** cover:
  - The validator rejects gaps, overlaps, over-long shots and over-budget narration.
  - The narrator adjusts its speed and pads audio to fit each slot.
  - A shot that cannot fit goes back to the script agent.
  - Compose places clips, audio, transitions and overlays at their timeline times, and the output matches `total_seconds`.
- **Reviewer tests** (fake reviewer verdicts):
  - Each re-trigger rule re-runs the right stage and only the affected shots, and cached shots are not paid for twice.
  - Feedback reaches the re-run prompt.
  - The round limits and the budget reserve stop the loop.
  - An unresolved blocker gives "Preview Failed", and minor issues give "Needs Review" with notes.
  - The automatic checks catch a planted defect: black frames, silence, a wrong figure, a late overlay.
- **Gateway test:** upload → plan → N assets and N jobs → sync (extend `microservices/gateway/test_gateway.py`).
- **One real run** on a small PDF with low caps. Compare the MP4 with its timeline: shot boundaries, cue words and overlays at their planned times, and the visual beats on screen when they are spoken. Read the review report. Plant one wrong figure in a script to confirm the reviewer catches it and re-runs the script.
- **Existing suites** listed in [docs/setup.md](docs/setup.md#tests), and `scripts/ui_smoke.py`, still pass.
