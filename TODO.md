# TODO

What is done, what is still broken, and what to pick up next. Last updated: 5 October 2026.

---

## Original to-do list

| Item | Status |
|---|---|
| Create content: videos / questions / assessment | ✅ Done: Create Content hub with 4 options |
| Questions (approval) and training live call | ✅ Done: new review screen; live call works by voice or typing |
| Assign test / lead not working | ✅ Fixed: tests, leads, videos and policies reach the right learners |
| AI report and individual report | ✅ Done: Executive AI Report and Learner Deep Dive |

---

## Done

### Features
- [x] Frontend and backend split into `frontend/` and `backend/`
- [x] **Create Content** hub: upload document, AI video/script module, AI or manual questions (MCQ, True/False, Scenario, with difficulty and explanation), assessment entry points
- [x] **Question Bank**: Pending/Approved/Rejected tabs, inline ✓ ✕ ✏️, bulk approve/reject/delete/change channel, filters and search
- [x] **Test composer** (4 steps): pass mark, max marks, Auto-select 10/20, generate fresh questions, audience (channel/team/learners/everyone), window, lock
- [x] **Assign** and **Settings** for existing tests
- [x] Learner test statuses: Available to Start, In Progress, Completed Pass/Fail, Locked, Upcoming, Closed
- [x] Learner dashboard: **My Tests** card and a real calendar of test deadlines
- [x] Live call: typed input, mic error messages, browser-voice fallback, offline customer persona, scorecard highlights
- [x] **Executive AI Report** and **Learner Deep Dive** (tri-metric, proctoring audit, question breakdown, AI coaching); **Report** button in User Management
- [x] Login required on every API call; learners limited to learner routes

### Bugs fixed
- [x] Submitting a multiple-choice-only test crashed (500)
- [x] Assigning a single lead from the Leads page always failed (422)
- [x] "Assign individually" ignored the chosen staff for tests, leads, videos and policies
- [x] Tests assigned to specific staff were invisible to everyone
- [x] Archive didn't hide policies (duplicate route)
- [x] "Delete Selected" in the question bank called a missing function
- [x] Assigning a video showed a false "Assignment failed"
- [x] AI-generated questions had no ID, so they could never be approved; IDs shifted after a delete
- [x] Video re-render endpoint always crashed
- [x] Single-question generator returned the policy summary when the AI was down
- [x] Times displayed 5½ hours off (UTC not marked)
- [x] One tab switch auto-submitted a test instead of warning first
- [x] Past attempts opened as "Fail" / "0/0 correct"; history mixed in practice calls
- [x] Dashboard calendar stuck on June 2026
- [x] My Insights showed invented "dialect / objection / rapport" scores and labelled every test "Roleplay Assessment"
- [x] Admin overview counted a non-existent video type, so Phase 1 always looked complete
- [x] Training Videos never refreshed after a render, polled the server every 4 s forever, and showed "Rendering…" forever for failed renders
- [x] Videos with missing files blocked Phase 1; now flagged with **Re-render** and excluded from progress
- [x] "Watched" tick could land on the wrong video (id 4 matched 44)
- [x] Live call froze when server text-to-speech was unavailable
- [x] Hard-coded ElevenLabs key and token-signing secret removed from code
- [x] Hard-coded 70% pass mark replaced with each test's own pass mark

---

## Still to fix (code)

### Security
- [ ] **Learners can act for other learners via the request body.** The server checks the user id in the URL but not `user_id` in the body of `/assessments/submit`, `/leads/{id}/evaluate` and `/progress`. Use the id from the token instead.
- [ ] `/api/bootstrap` sends every user, lead and attempt to learners. Return only the learner's own data.
- [ ] Tokens never expire; passwords are unsalted SHA-256. Move to bcrypt/argon2 and expiring tokens.
- [ ] **Rotate the ElevenLabs API key.** The old key is still in git history.

### Features / behaviour
- [ ] No live microphone waveform during calls (the mic button only pulses)
- [ ] The learner Training Videos progress bar still counts videos whose file is missing (Phase 1 and reports already exclude them)
- [ ] **Re-render** runs inside the request; long modules may time out. Move rendering to a background job.
- [ ] Attempts made before this update have no recorded duration (reports show "—")
- [ ] Login page asks for `login-hero.png`, which was never added (a gradient shows instead)
- [ ] `backend/fix.py` is a one-off database patch script; remove it
- [ ] `backend/tests/test_roleplay.py` needs the live AI; add offline tests to the repo

---

## Data clean-up (do from the admin portal)
- [ ] Tests **#3 "HSBC Manual Test"** and **#5 "HSBC Test"** are assigned to nobody. Use **Assign** in Test Management.
- [ ] **24 placeholder questions** ("Option A is correct…") from a failed AI run are in *Pending Review*. Reject or delete them.
- [ ] **12 approved videos** (Promise2Protect / HSBC and Promise4Wealth / Canara) have no video file. Click **Re-render** in Training Videos.
- [ ] Two learner accounts (A@gmail.com, sales@gmail.com) have unknown passwords. Reset them in User Management and record them in `pass.txt`.

---

## Not yet verified
These were built but only tested with the AI service offline (fallback paths):
- [ ] AI video/script module generation
- [ ] AI question generation (batch and in the composer)
- [ ] AI executive summary and learner coaching text
- [ ] AI customer replies and AI call scoring
- [ ] Speaking into the mic (only typed input was tested)
- [ ] Taking a proctored test in a real browser window (fullscreen cannot run in automated tests)

---

## Next steps
- [ ] Commit the current work on a branch and open a PR
- [ ] Add the API and browser test suites to the repo
- [ ] PostgreSQL and a background job queue
- [ ] Docker setup
