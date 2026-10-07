# TO-Debug: what's left

Updated 7 Oct 2026. The backend migration and every code fix are done; the full write-up and fix history are in git (`git show f67f1a7:TO-Debug.md`). Only open items are listed here.

## 1. Owner actions (security)

| ID | Priority | What to do |
|---|---|---|
| BUG-11 / SEC-05 | Critical | **Rotate the ElevenLabs API key.** It was committed to git history. Revoke it in ElevenLabs and put the new key in `.env` (`TRAINING_ELEVENLABS_API_KEY`). Then scrub history with `git filter-repo` and force-push, after telling anyone who has cloned the repo. |
| SEC-11 | High | **Change the default passwords** of `admin@gmail.com` (`Hsbc@123`), `aarav.sales@example.com` and `meera.rm@example.com` (`sales123`) in User Management. They are in the public repo. |
| BUG-17 | High | **Replace the wrong brochure PDFs.** `uploads/product-brochure-1.pdf` (policy 4, Promise2Protect) and `uploads/Promise4wealth-3.pdf` (policy 5, Promise4Wealth) are the platform spec, not the brochures. |

## 2. Data and content corrections

| What | How |
|---|---|
| Policy 6 videos | In Training Videos, watch and approve the new modules 78, 80, 86, 88, 90 and 92, then delete the old hardcoded ones: 67, 69, 71, 73, 75, 77. |
| Policy 6 name | Rename it from "test" to the product name; the new videos say "for test". |
| Policies 4 and 5 videos (assets 40–64) | After BUG-17, as admin: `POST /api/admin/policies/4/regenerate-modules`, then the same for 5. Review the new modules and delete the old ones, as for policy 6. |
| Tests #3 and #5 | Assigned to no one, so no learner sees them. Assign or delete them in Test Management. |
| Junk questions | 12 placeholder "Option A is correct…" questions are still in the old `question_bank` assets in `training.db`. The question service already ignores them; delete them during the clean-up. |
| Orphan accounts | `A@gmail.com` and `sales@gmail.com` have passwords no one knows. Reset or deactivate them. |
| Old copied tables | Once the new services' databases have been in use for a while: `python scripts/drop_legacy_tables.py --apply`. It backs up `training.db` first; a backup from 7 Oct also exists (`training.db.bak-20261007-112323`). |
| After deploying | Everyone signs in once more, because old tokens are no longer accepted. |

## 3. Needs installing

| What | Why |
|---|---|
| A bigger local model (e.g. `ollama pull qwen2.5:7b`, then set `TRAINING_OLLAMA_MODEL` in `.env`) | `qwen2.5:0.5b` cannot write JSON. AI questions, grading and video drafting therefore fall back to the offline versions, and practice-call replies sometimes break character. |
| PostgreSQL + pgvector, Redis | Production databases. Redis is needed for login rate limits once core-auth runs as several processes. |
| Poppler + Tesseract (BUG-10) | Scanned PDFs currently yield no text. |

## 4. Frontend only (out of scope)

- BUG-12: no mic volume meter in practice calls.
- BUG-13: the Training Videos progress bar counts videos that can't be played.
- BUG-14: `login-hero.png` is missing.
- SEC-07: the test page should send heartbeats, so that blocked violation reports can be detected.

## 5. Manual checks on a real device

A real microphone in practice calls, fullscreen proctoring on learner laptops, and ElevenLabs voice under real load (after the key rotation).

## Tests

Before and after any change, run each suite as its own command:

```
python -m pytest backend/tests/test_api_regression.py
python -m pytest microservices/<service>/test_service.py   # core_auth_service, pdf_service, mcq_gen_service, video_gen_service, assessment_engine, roleplay_service, analytics_service
python -m pytest microservices/gateway/test_gateway.py
python -m pytest scripts/test_drop_legacy_tables.py
python scripts/ui_smoke.py
```
