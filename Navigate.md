# Navigation Guide

How to use the Canara HSBC Life Sales Training Platform as an **admin** or a **sales learner**: where each feature lives and what to do, step by step.

Sign-in details for the demo accounts are in `pass.txt` (kept private, not in git). Open the app at **http://127.0.0.1:8011** (the v2 UI, the default) and sign in with email and password. If the v2 UI is not running, the old UI at http://127.0.0.1:8000 is the fallback.

---

## 1. Roles at a glance

| | Admin | Sales learner |
|---|---|---|
| Upload documents, create content | ✓ | — |
| Review and approve videos and questions | ✓ | — |
| Create, assign and lock tests | ✓ | — |
| Assign practice leads | ✓ | — |
| Manage users, teams and channels | ✓ | — |
| Reports for everyone | ✓ | — |
| Watch videos, take tests, practise calls | — | ✓ |
| See own progress and insights | — | ✓ |

The system enforces this: learners cannot open admin pages or admin data.

---

## 2. Admin guide

### Typical flow
1. **Create Content → Upload Document**: upload the product PDF and choose its channel(s).
2. **Training Videos**: review the generated modules and approve them.
3. **Question Bank**: approve the questions you want to use.
4. **Test Management → + Create Test**: compose a test and assign it.
5. **Leads**: assign practice leads to learners.
6. **Reports**: track results and coach weak learners.

### Create Content
The page has four options at the top:

| Option | What it does |
|---|---|
| 📄 Upload Document | Upload a PDF/DOCX/TXT. "Upload & Generate Now" also plans a video course from it and drafts a question bank. |
| 📹 Video / Script Module | Pick a product and a topic; the AI writes the narration script, talking points, key takeaways and summary notes, and renders a preview video. It is saved as *Needs Review* under Training Videos. |
| ❓ Create Questions | **Generate with AI**: choose product, channel, how many (1–30), types (MCQ, True/False, Scenario) and difficulty; the results land in the Question Bank as *Pending Review*. **Write your own**: type the question, options (click the circle for the correct one) and an explanation; it is approved straight away. |
| 📝 Create Assessment | Opens the test composer, either from the question bank or with freshly generated questions. |

> AI options need the AI service to be running. If it is down you get a clear "AI unavailable" message, and you can still write questions by hand.

### Question Bank (review and approval)
- Tabs at the top: **Pending Review**, **Approved**, **Rejected**, **All**, each with a count.
- Filter by channel, product and type, or search the question text.
- On each question: **✓** approve, **✕** reject, **✏️** quick edit (edit, then *Save* or *Save & Approve*).
- Bulk: tick questions (or *Select all shown*), then **Approve (N)**, **Reject (N)**, **Delete (N)** or **Change channel…**.
- Only **approved** questions can be used in tests.

### Test Management and the composer
Click **+ Create Test** and follow the four steps:
1. **Details**: title, product, channel, time limit, pass mark (%), max marks (blank = sum of question marks).
2. **Questions**: tick approved questions, or use **Auto-select 10 / 20**. **Generate fresh** writes new questions and adds them to this test.
3. **Audience & window**: whole channel, a team, specific learners, or everyone; optional start/end dates; optionally publish **locked**.
4. **Review & publish**: check the summary, then **🚀 Publish Assessment**.

Each test in the list has:
- **Assign**: change who can see it. The table shows how many learners currently can.
- **Settings**: title, time limit, pass mark, window, lock/unlock.
- **🗑**: delete the test.

A test shows as *Live*, *Locked*, *Upcoming* or *Closed*.

### Training Videos
- Approve or delete each generated module per product.
- New modules arrive as **Script Ready** (the script is written and reviewed), then turn **Preview Ready** once the video is rendered: the scenes, a narrator voice and a presenter in the bottom-right corner whose lips follow the speech. Rendering takes about a minute per video.
- **Archive** hides a product from learners; **Unarchive** brings it back.
- A video marked **"Video file missing"** or **"Preview render failed"** cannot be watched. Click **Re-render** to rebuild it. Until then it does not count towards learners' progress.

### Leads
- Tick leads, then **Assign Selected** and choose a channel, a team or individual staff. Each learner gets their own copy of the lead with its full profile.
- **Bulk Upload CSV** adds leads; they are categorised automatically (Ultra HNI, Affluent, Mass Market…).

### Users, teams and channels
- **User Management**: add, edit (including a new password), deactivate or reactivate users. **Report** opens that learner's deep dive.
- **Teams Management**: create teams and add members; teams can be targeted when assigning tests and leads.

### Reports
| Tab | Shows |
|---|---|
| Overview | Channel cards, learner table, phase of each learner |
| Executive AI Report | Pass rate, channel comparison, team skill averages, most-missed topics, top failed questions, tests by pass rate, and an AI summary (**Generate summary**) |
| Learner Deep Dive | Pick a learner: product knowledge, persuasion and empathy scores, progress, proctoring audit (violations, warnings, time taken), accuracy by topic, attempt history with a question-by-question breakdown, practice calls, and **Generate coaching** |

---

## 3. Sales learner guide

### Your journey
| Phase | Where | Done when |
|---|---|---|
| 1. Watch videos | Training Videos | Every available video for your channel is watched to the end |
| 2. Assessments | Assessments | You pass at least one test |
| 3. Lead practice | Lead Practice / Roleplay | Ongoing practice |

**My Dashboard** shows your phase, progress, **My Tests** (assigned tests with their status), recent results, your skills and a calendar of test deadlines.

### Assessments
Each test shows a status:
- **Available to Start**: you can begin.
- **In Progress**: you started but did not submit; starting again begins a fresh attempt.
- **Completed: Pass / Fail**: your best result. You can retake to improve.
- **Locked / Upcoming / Closed**: not available right now (locked by your trainer, not open yet, or the window has ended).

**Rules during a test**
- The test opens in fullscreen. Right-click and copy are disabled.
- Leaving the test (switching tab, leaving fullscreen, clicking outside the window) gives you **one warning**. A second time submits the test automatically.
- Scenario answers are marked on the key points they mention, so write full answers.

After submitting you see your score, the pass mark, which answers were wrong, and suggested videos. **View History** reopens any past attempt.

### Lead Practice and the live call
1. Read your assigned leads and their **AI Strategy**, then click **📞 Practice Call**.
2. Talk to the customer by tapping the **mic**, or **type** your reply in the box and press **Send**.
3. The customer replies in character, using the lead's profile (income, family, credit score, vehicle).
4. Click the red **End Call** button to get your **scorecard**: product knowledge, persuasion, empathy, the customer's verdict, your strongest and weakest moments, and better ways to phrase what you said.

> If the mic is blocked or your browser does not support voice input, just type. If the AI customer is offline, you practise with a scripted customer built from the same profile, and the screen tells you so.

### My Insights
Your three skill scores, test history with scores, and your progress over time.

---

## 4. Best practices

**Admins**
- Approve questions before composing tests; reject weak AI questions rather than leaving them pending.
- Check the **Assign** column so every test reaches someone.
- Re-render videos flagged as missing so learners can finish Phase 1.
- Use the Learner Deep Dive before one-to-one coaching.

**Learners**
- Finish the videos before attempting tests.
- Read the explanations for wrong answers after every attempt.
- Practise several calls; ask about family and goals before pitching.

For known issues and planned work, see [TO-Debug.md](TO-Debug.md).
