# TO-Debug: what's left

Updated 10 Oct 2026. The full write-up and fix history are in git (`git show f67f1a7:TO-Debug.md`). Apart from the status table, only open items are listed here.

## Status

| Done | Left |
|---|---|
| Backend migration to microservices and every code fix (7 Oct) | Owner actions, data corrections, installs and device checks (§1–4) |
| PDF input: tables, section-aware chunks, outline, images, OCR on every empty page, hybrid search with embeddings and a reranker (8 Oct; see `Video_Gen.md`) | The new video engine: decisions, then the build (§5, `Video_Gen.md`) |
| Old pdf-service index deleted (2 documents, 41 chunks), along with the 6 "Needs Review" videos generated from it (assets 78–92 and their trainer scripts). Done 8 Oct; backup in `backups/2026-10-08-pdf-index-cleanup/` | |
| Script engine (8 Oct): planner, script agent, validator, reviewer with re-triggering, `video.json` + `audio.json` per video, gateway wiring (upload and regenerate-modules now make script assets). Models only (local `qwen2.5:7b` or APIs; no template text) | A better reviewer model; the rendering team's catalogue (§5) |
| Narrated preview (10 Oct): `vector-anim-engine` draws each script, ElevenLabs narrates it (free edge-tts when no key is set), and a lip-synced 2D presenter (Rhubarb) sits bottom-right. One MP4 per script ("Preview Ready") | Pacing, presenter artwork, nicer fonts and titles (§5) |

## 1. Owner actions (security)

| ID | Priority | What to do |
|---|---|---|
| BUG-11 / SEC-05 | Critical | **Finish the ElevenLabs key rotation.** A new key is in `.env` (10 Oct). Make sure the old key, which is in git history, is revoked in ElevenLabs. Then scrub history with `git filter-repo` and force-push, after telling anyone who has cloned the repo. |
| SEC-11 | High | **Change the seeded default passwords** of `admin@gmail.com`, `aarav.sales@example.com` and `meera.rm@example.com` in User Management. The old seed code that set them is in the repo's history, so treat them as known. |
| BUG-17 | High | **Replace the wrong brochure PDFs.** `uploads/product-brochure-1.pdf` (policy 4, Promise2Protect) and `uploads/Promise4wealth-3.pdf` (policy 5, Promise4Wealth) are the platform spec, not the brochures. |

## 2. Data and content corrections

| What | How |
|---|---|
| Policy 6 videos | Only the old hardcoded chapters remain (assets 67–77); the generated modules were deleted on 8 Oct. Once the new video engine generates replacements, approve those and delete 67–77. |
| Policy 6 name | Rename it from "test" to the product name; the new videos say "for test". |
| Policies 4 and 5 videos (assets 40–64) | After BUG-17, generate their modules with the new video engine, review them, then delete the old ones, as for policy 6. |
| Tests #3 and #5 | Assigned to no one, so no learner sees them. Assign or delete them in Test Management. |
| Junk questions | 12 placeholder "Option A is correct…" questions are still in the old `question_bank` assets in `training.db`. The question service already ignores them; delete them during the clean-up. |
| Orphan accounts | `A@gmail.com` and `sales@gmail.com` have passwords no one knows. Reset or deactivate them. |
| Old copied tables | Once the new services' databases have been in use for a while: `python scripts/drop_legacy_tables.py --apply`. It backs up `training.db` first; a backup from 7 Oct also exists (`training.db.bak-20261007-112323`). |
| After deploying | Everyone signs in once more, because old tokens are no longer accepted. |

## 3. Needs installing

| What | Why |
|---|---|
| Switch the other services to the bigger model: `qwen2.5:7b` is pulled (8 Oct) and the video engine uses it; set `TRAINING_OLLAMA_MODEL=qwen2.5:7b` in `.env` too | On `qwen2.5:0.5b`, AI questions and grading fall back to the offline versions, and practice-call replies sometimes break character. |
| PostgreSQL + pgvector, Redis | Production databases. Redis is needed for login rate limits once core-auth runs as several processes. |
| Poppler + Tesseract (BUG-10) | Scanned PDFs currently yield no text. pdf-service now OCRs every empty page once both are on PATH. |

## 4. Manual checks on a real device

A real microphone in practice calls, fullscreen proctoring on learner laptops, and ElevenLabs voice under real load (a full course, not one sample).

## 5. New video engine (`Video_Gen.md`)

**Gist** (the full plan, ideation and options are in [`Video_Gen.md`](Video_Gen.md)):
- **Idea:** an agent reads the admin's PDF, splits it into modules, and decides how many 30 s – 2 min videos each module needs (e.g. 4 × 3). Each video is made with a video generation API plus an ElevenLabs narrator, and covers its segment's keywords.
- **Scope now: scripts, not videos.** For each video the engine outputs `video.json` (scenes, elements, animations and timed narration, as in `Sample_video.json`) and `audio.json` (narration text without timestamps, as in `Sample_audio.json`). Rendering, TTS and timestamp enforcement are a separate pipeline, built later.
- **Pipeline now:** PDF input (built) → planner → script agent → grounding check + validator → reviewer → both files stored with the asset ("Script Ready") and served by the API → interim preview: `vector-anim-engine` draws a silent MP4 with captions ("Preview Ready"). **Later**, the other pipeline adds TTS, the final rendering and compose.
- **Sync:** the script agent fixes one **timeline** first and writes it into `video.json`. `audio.json` has the same segments, with estimated durations only. Validator rules keep the two files consistent (ids, text, durations, numbers, pace).
- **Quality:** a **reviewer agent** checks both files (facts, compliance, coverage, pace, whether the visuals fit the narration) and the whole course. It re-triggers the script agent or the planner within round limits; an unresolved blocker fails the video. Its narration and final-video gates come later, with the rendering pipeline.
- **Rules:** grounded in the document only; no slide fallback; no frontend changes; every provider behind an adapter.
- **Presenter (POC, 10 Oct):** ElevenLabs narration per segment (cached), scenes lengthened when speech overruns, Rhubarb mouth cues, a sprite presenter (`video_gen_service/presenter/`) composed bottom-right in one ffmpeg pass.

| What | Status |
|---|---|
| Get the renderer's catalogue (assets, element types, positions, styles, animations) from the rendering team, and swap it in (`VIDEO_CATALOGUE_PATH`); confirm the hand-off and the narration-text rule (`Video_Gen.md` "To decide" 10–13; the proposed answers are what is built) | Open |
| Choose the video generation API (price per second, clip length, image-to-video) | Later pipeline |
| Model per agent role: `.env` sets `VIDEO_{PLANNER,SCRIPT,REVIEWER}_MODEL=qwen2.5:7b` (local). For better quality, or a reviewer that differs from the writer, set `_PROVIDER/_MODEL/_API_KEY` to an API model (openai or anthropic). Without a working model, courses fail; there is no template fallback | Open |
| `qwen2.5:7b` run (8 Oct): 4 videos, all "needs_review", in `uploads/video_scripts_local_llm/`. Check them by hand: "Total Get and Case Study" has wrong figures (premium term, death benefit), and the planner's video count varies between runs (4 to 12). A different or stronger reviewer model would catch these | Open |
| Preview rough edges: titles wrap early, serif fallback font, approximate asset mapping | Open (cosmetic) |
| Budget cap per PDF and per video; whether "plan → approve → render" is the default | Open |
| Learner load: 12 or more required videos per policy; acceptable? | Open |
| Reviewer agent: choose a vision-capable judge model (different from the generator) and the transcription option (ElevenLabs Scribe or local faster-whisper); set pass marks, round limits and the review reserve | Open |
| Presenter: the artwork is an original placeholder. Decide who it should show and get final art (swap the PNGs, `presenter/README.md`) | Open |
| Narration pacing: ElevenLabs speaks faster than the planner's 2.5 words/s, so scenes end with 2–4 s of quiet. Raise `VIDEO_WORDS_PER_SECOND` or shrink scenes to the speech | Open |
| ElevenLabs voice: the account has no Indian-accent female voice, so "Sarah" is picked. Choose one and set `VIDEO_ELEVENLABS_VOICE_ID` | Open |
| Build (now): output models/schemas, planner, script agent, grounding + validator, reviewer (script gate + course check), storage and `GET /scripts`, gateway wiring | **Done** 8 Oct |
| Gateway restart during a course: scripts finished after the restart are not turned into assets (they stay in video-gen-service, `GET /scripts?policy_id=`). Fine for now; add a resume if it matters | Known limit |
| Build (later pipeline): video API adapter, narration and video review gates | Not in this engine |

pdf-service is empty now: each policy's document is uploaded and indexed again the first time content is generated for it. If documents are ever stored under an older parser, `python scripts/reindex_pdf_documents.py --apply` re-parses and re-embeds them (backing up first).

## Tests

Before and after any change, run each suite as its own command:

```
python -m pytest backend/tests/test_api_regression.py
python -m pytest microservices/<service>/test_service.py   # core_auth_service, pdf_service, mcq_gen_service, video_gen_service, assessment_engine, roleplay_service, analytics_service
python -m pytest microservices/video_gen_service/test_presenter.py
python -m pytest microservices/gateway/test_gateway.py
python -m pytest scripts/test_drop_legacy_tables.py
python scripts/ui_smoke.py
```

Optional: `PDF_REAL_MODELS=1 python -m pytest microservices/pdf_service/test_service.py -k real_models -s` checks the real embedding and reranker models (recall@5 7/14 → 13/14 on 8 Oct 2026).
