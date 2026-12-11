# Navigation Guide

How to use the Canara HSBC Life Sales Training Platform as an **admin** or a **sales learner**: where each feature lives and what to do, step by step.

Open the app at **http://127.0.0.1:8011** and sign in with your email and password. Demo account details are in `pass.txt`, which is kept private and not in git. This guide describes that UI (v2). If it is not running, the old UI at http://127.0.0.1:8000 is the fallback; its pages have the same names, apart from the older "Lead Practice" in place of My Leads.

---

## 1. Roles at a glance

| | Admin | Sales learner |
|---|---|---|
| Upload documents, create content | ✓ | — |
| Review and approve videos and questions | ✓ | — |
| Create, assign and lock tests | ✓ | — |
| Assign leads, by hand or by rules | ✓ | — |
| Manage users, sales campaigns and channels | ✓ | — |
| Reports for everyone | ✓ | — |
| Watch videos, take tests, practise roleplays | — | ✓ |
| Work on assigned leads | — | ✓ |
| See own training report | — | ✓ |

The system enforces this: learners cannot open admin pages or admin data.

---

## 2. Admin guide

The top bar has three groups: **Dashboard**, **Training modules** (Create Content, Training Videos, Question Validation, Test Management, Leads) and **Analytics** (Reports, User Management, Sales Management).

### Typical flow
1. **Create Content**: upload the product document, then generate videos, questions or both.
2. **Training Videos**: review the generated modules and approve them.
3. **Question Validation**: approve the questions you want to use.
4. **Test Management → Create test**: compose a test and assign it.
5. **Leads**: assign leads to learners by hand, or set Assignment Rules that do it automatically.
6. **Reports**: track results and coach learners who are struggling.

### Admin Dashboard
- **Headline numbers**: active learners, the share who have passed, average test score, practice calls and proctoring violations.
- **Where learners are**: how many learners are at each stage (not started; watching videos or practising; taking tests but not passed; passed but not on leads; working on leads). Click a name to open that learner's report.
- **Team skill averages**, **Topics learners miss most** and **Hardest questions** show where the team is weak.
- **Channels**: one row per channel. Click a row for its learners, products, training videos and tests. **Manage channels**, next to the heading, adds or removes channels.
- **Needs your attention** lists what is waiting for you, such as questions to review. **Recent attempts** lists the latest test results.

### Create Content
The page has two steps.
1. **Upload a document**: training name, product type, category, channels and optional instructions for the AI, then the PDF, DOCX or TXT file (up to 50 MB). Tick the box to plan and generate an animated video course straight after upload.
2. **Generate training content**: pick a source document, then choose **Animated course videos**, **Questions** or both.
   - **Videos**: the AI plans modules and renders short narrated videos with a lip-synced presenter.
   - **Questions**: choose how many, the types (MCQ, true/false, scenario) and the difficulty. They go to Question Validation for review.

A progress panel shows each generation as it runs. **Create assessment** at the top opens the test composer.

> AI options need the AI service. If it is down, generation falls back to content built from the document itself, and the page says so.

### Question Validation
- Tabs: **Needs Review**, **Approved**, **Rejected** and **All**, each with a count.
- Filter by channel, product and type, or search the question text.
- On each question you can approve, reject or edit it. When editing, choose *Save* or *Save and approve*.
- Bulk actions: tick questions, then approve, reject, delete or change their channel.
- Only **approved** questions can be used in tests.

### Test Management and the composer
Click **Create test** and follow the four steps:
1. **Details**: title, product, channel, time limit, pass mark (%) and maximum marks.
2. **Questions**: tick approved questions, or **Generate new questions** to write fresh ones and add them to this test.
3. **Audience**: a whole channel, a sales campaign, chosen staff or everyone, with optional start and end dates. You can also publish it **locked**.
4. **Review**: check the summary, then **Publish Assessment**.

Each test in the list has **Assign** (change who can see it) and **Settings** (title, time limit, pass mark, window, lock or unlock, delete). A test shows as *Live*, *Locked*, *Upcoming* or *Closed*.

### Training Videos
- Approve or delete each generated module, per product, or **Approve all**.
- New modules arrive as **Script Ready** (the script is written and reviewed). They turn **Preview Ready** once the video is rendered: the scenes, a narrator voice and a presenter in the bottom-right corner whose lips follow the speech. Rendering takes about a minute per video.
- **Assign** sends a module to a channel, a sales campaign or chosen staff.
- **Archive** hides a product from learners; unarchive it to bring it back.
- A video marked **"Video file missing"** or **"Preview render failed"** cannot be watched. Click **Re-render** to rebuild it. Until then it does not count towards learners' progress.

### Leads
- Tick leads, then **Assign Selected** and choose a channel, a sales campaign or individual staff. Each learner gets their own copy of the lead with its full profile.
- **Bulk Upload CSV** adds leads; they are put into a wealth segment automatically. Click **Download template** for the sheet: its headers are the database column names (`annual_income`, `gst_value`, `vehicle_value`, `liabilities`, ...), and common headers such as "GST Turnover" or "Loans" are accepted too.
- The segment comes from the **assessed income**: annual income + 10% of GST turnover + 20% of vehicle value − 15% of loans and liabilities.

  | Segment | Assessed income |
  |---|---|
  | Ultra HNI | ₹1 Cr or more |
  | Urban HNI | ₹50 L or more |
  | Urban HNI Salaries | ₹50 L or more, salaried |
  | Rural HNI | ₹20 L or more, in a rural area |
  | Affluent | ₹15 L or more |
  | Emerging Affluent | ₹5 L or more |
  | Mass Market | Below ₹5 L |

  Example: a rural lead earning ₹18 L with ₹30 L GST turnover and a ₹10 L car is assessed at ₹23 L, so Rural HNI. The car type and CIBIL score stay on the lead as signals, but they do not change its segment.
- Filter the table by segment and by assigned or unassigned, and click a lead for its full profile.
- **Assignment Rules** hand out unassigned leads automatically.
  - **What a rule sets:** the segments it takes (none ticked takes any lead) and who receives them: a channel, a sales campaign or chosen staff. It can also limit how many leads one learner may hold.
  - **Who gets each lead:** rules are tried from the top; use the arrows to reorder them. Each lead goes to the first active rule it matches, and to the learner in that rule who holds the fewest leads.
  - **Running them:** **Preview** shows what would happen without changing anything. **Apply Rules Now** hands out the current unassigned leads, and every Bulk Upload CSV runs the active rules on the new leads.
  - **Existing leads:** leads already assigned are never moved.

### Users, sales campaigns and channels
- **User Management**: add, edit (including a new password), deactivate or reactivate users. Filter by role (Sales or Admins) and status. **Report** opens that learner's deep dive.
- **Sales Management**: create sales campaigns (teams) and choose their members. A campaign can be the audience for tests, videos and leads.
- Channels are managed from the dashboard (**Manage channels**).

### Reports
| Tab | Shows |
|---|---|
| Overview | Channel comparison, learners at each stage, top performers and learners needing support |
| Executive AI Report | Pass rate by channel, team skill averages (filter them by **Channel** and **Sales Campaign**), most-missed topics, top failed questions, tests by pass rate, and a written summary (**Generate summary**) |
| Learner Deep Dive | Pick a learner: skill scores, accuracy by topic, attempt history with a question-by-question review, proctoring and integrity, practice calls, and **Get Personalized Recommendation** |

---

## 3. Sales learner guide

The top bar has My Dashboard, Training Videos, Assessments, Roleplay, My Leads and My Insights.

### Your journey
| Step | Where | Done when |
|---|---|---|
| 1. Watch videos | Training Videos | Every available video for your channel is watched to the end |
| 2. Pass a test | Assessments | You pass at least one test |
| 3. Work on your leads | My Leads | Opens once you pass a test |

Roleplay practice is open at any time.

**My Dashboard** shows your next step, your overall progress, **My tests** (assigned tests and their status) and a **Training calendar** of test deadlines.

### Training Videos
Watch the approved modules for your channel. Each product also lists its key features, who to offer it to and why, and an elevator pitch.

### Assessments
Each test shows a status:
- **Ready to start**: you can begin.
- **In progress**: you started but did not submit; starting again begins a fresh attempt.
- **Passed / Not passed**: your best result. You can retake it to improve.
- **Locked / Upcoming / Closed**: not available right now. Either your trainer locked it, it has not opened yet, or the window has ended.

**Rules during a test**
- The test opens in full screen. Right-click and copy are disabled.
- Leaving the test the first time (switching tab, leaving full screen, clicking outside the window) gives you **one warning**. The second time, the test is submitted automatically.
- Scenario answers are marked on the key points they mention, so write full answers.

After you submit, you see your score and the pass mark, your skill scores, strong areas and areas to improve, and coaching points. You also get a question-by-question review and videos to revise, which you can play right there next to the retake button. **View History** reopens any past attempt.

### Roleplay
Practise selling to AI customers built from realistic personas. Filter scenarios by difficulty and click **Start Roleplay Session**.
1. Talk to the customer by tapping the **mic**, or **type** your reply and send it.
2. The customer replies in character, out loud.
3. Click **End call and get feedback** for your report. It shows:
   - your empathy, persuasion and product knowledge scores, and how each was scored
   - the customer's decision
   - your strengths and what to work on next
   - any policy claims you made
   - the transcript, with coaching on each turn

A call needs enough conversation to score; very short calls are not scored. **Roleplay history** lists your past sessions, each with **View Report**.

> If the mic is blocked or your browser does not support voice input, just type. If the AI customer is offline, you practise with a scripted customer and the screen tells you so.

### My Leads
These are real leads assigned to you. The page opens after you pass a test.
- The table lists each lead's contact number, segment, likely need, income and priority.
- **Prepare** opens the AI guidance for that lead:
  - what we know about them
  - how to open the call
  - conversation starters
  - handling objections
  - products to recommend
  - milestones for the call
- **Rehearse call** (or **Rehearse this call** inside Prepare) starts a practice call with an AI customer who plays that lead. You get the same report as in Roleplay.

### My Insights
Your training report:
- **Headline numbers**: tests attempted and passed, average test score, roleplays, and average roleplay score.
- **Assessment history**: every test attempt. Open one to see skill scores, strong and weak topics, and the AI's note.
- **Personalized Recommendation**: your next steps, the note from your latest test, and topics to revise, each with a link to the video. **Get Personalized Recommendation** asks the AI for a fuller one.
- **Roleplays attempted**: each roleplay and lead rehearsal, with its empathy, persuasion and product-knowledge scores, overall grade and **View Report**.

---

## 4. Best practices

**Admins**
- Approve questions before composing tests; reject weak AI questions rather than leaving them pending.
- Check each test's audience so every test reaches someone.
- Re-render videos flagged as missing so learners can finish step 1.
- Set assignment rules before uploading a lead file, so new leads are handed out straight away.
- Use the Learner Deep Dive before one-to-one coaching.

**Learners**
- Finish the videos before attempting tests.
- Read the review of wrong answers after every attempt.
- Practise several roleplays, and rehearse each lead before you call them. Ask about family and goals before pitching.
