// Assessments (learner): assigned tests, proctored full-screen exam, AI-graded result with question review and a personal remedial lesson.
import { S, api, esc, icon, tag, fmtDate, passPercentFor, attemptPassed, myAssessments, myAttempts, assessmentState, parseJSON,
  markTestInProgress, clearTestInProgress, videoBody, loadData, drawer, confirmBox, toast, loading, empty, actions } from '../core.js';

let exam = null;          // the running exam
const page = { root: null, ctx: null };

export async function render(root, ctx) {
  Object.assign(page, { root, ctx });
  const tests = myAssessments().sort((a, b) => b.id - a.id);
  const mine = myAttempts();
  if (!tests.length) { root.innerHTML = `<section class="section">${empty('No assessments yet', 'Your trainer has not assigned a test to you. Keep watching your training videos.', '<a class="btn btn-primary mt-16" href="#/videos">Open Training Videos</a>')}</section>`; return; }

  root.innerHTML = `<section class="section">${tests.map(a => {
    const hist = mine.filter(x => x.assessment_id === a.id); const s = assessmentState(a, hist);
    const win = a.active_window_end ? `${a.active_window_start ? `Opens ${fmtDate(a.active_window_start)}. ` : ''}<span class="due-by">Due by ${fmtDate(a.active_window_end)}</span>`
      : a.active_window_start ? `Opens ${fmtDate(a.active_window_start)}, no due date` : 'Always open';
    const last = [...hist].sort((x, y) => y.id - x.id)[0];
    const lessonFor = last && !attemptPassed(last) ? last.id : null;  // the latest attempt, if it failed
    return `<div class="testrow">
      <div><div class="row" style="gap:10px"><span class="strong" style="font-size:16px">${esc(a.title)}</span>${tag(s.label, s.tone)}</div>
        <div class="small muted mt-8">${a.question_count || 0} questions, ${a.duration_minutes || 60} minutes, ${a.max_marks || 50} marks. Pass at ${passPercentFor(a)}%. ${win}. ${hist.length} attempt${hist.length === 1 ? '' : 's'}.</div>
        ${s.note ? `<p class="small mt-8" style="color:var(--ink-2)">${esc(s.note)}</p>` : ''}
        <div class="row mt-12" style="gap:8px;flex-wrap:wrap">
          ${s.canStart ? `<button class="btn btn-primary" data-act="intro" data-id="${a.id}">${icon('play', 16)}${s.label === 'Ready to start' ? 'Start Assessment' : s.label === 'In progress' ? 'Restart Assessment' : 'Retake Assessment'}</button>`
            : `<button class="btn" disabled>${icon('lock', 16)}Not available</button>`}
          ${lessonFor ? `<button class="btn btn-dark" data-act="lesson" data-at="${lessonFor}">${icon('video', 16)}My Remedial Lesson</button>` : ''}
          ${hist.length ? `<button class="btn btn-quiet" data-act="history" data-id="${a.id}">View History</button>` : ''}
        </div></div>
      ${s.best ? `<div><div class="best" style="color:${attemptPassed(s.best) ? 'var(--green)' : 'var(--red)'}">${Math.round(s.best.score_percent)}%</div><div class="small muted" style="text-align:right">best score</div></div>` : '<div></div>'}
    </div>`; }).join('')}</section>`;

  const byId = (b) => tests.find(t => t.id === Number(b.dataset.id));
  actions(root, {
    intro: (b) => intro(byId(b)),
    history: (b) => history(byId(b)),
    lesson: (b) => openLesson(Number(b.dataset.at)),
  });
}

// ── Personal remedial lesson ────────────────────────────
// Written from the learner's own mistakes in one attempt (gateway: /assessments/attempts/{id}/remedial):
// where it went wrong, the rule again from the brochure, how to say it to a customer. Its video renders in
// the background, so the text shows at once and the player appears when the video is ready.
function lessonVideo(v) {
  if (v.video_url) return `<div class="player"><video controls src="${esc(v.video_url)}"></video></div>`;
  if (v.video_status === 'failed' || v.video_status === 'cancelled') return `<div class="callout warn">The video could not be made${v.error ? ` (${esc(String(v.error).slice(0, 140))})` : ''}. The lesson below has everything it would say. Close and reopen this lesson to try the video again.</div>`;
  if (v.video_status === 'none') return '';
  const p = v.progress || {}; const step = p.scenes_total ? ` ${p.stage || 'working'}, ${p.scenes_done || 0} of ${p.scenes_total} scenes` : '';
  return `<div class="callout">${icon('video', 16)} Your video is being made (a few minutes).${esc(step)} You can read the lesson below meanwhile.</div>`;
}
function lessonBody(v) {
  const L = v.lesson || {};
  return `<div id="lesson-video">${lessonVideo(v)}</div>
    ${(L.topics || []).map((t, k) => `<section class="mt-24">
      <h3 class="strong" style="font-size:16px">${k + 1}. ${esc(t.topic)}${t.figure ? ` <span class="chip">${esc(t.figure)}</span>` : ''}</h3>
      <div class="mt-8"><div class="small strong" style="color:var(--red)">Where it went wrong</div>
        <ul class="small mt-8" style="padding-left:18px;display:grid;gap:6px">${(t.what_went_wrong || []).map(w => `<li>${esc(w.said)}</li>`).join('')}</ul></div>
      ${(t.brochure || []).length ? `<div class="mt-12"><div class="small strong">The brochure says${t.pages?.length ? ` (page ${t.pages.join(', ')})` : ''}</div><blockquote class="small mt-8" style="margin:0;padding-left:12px;border-left:3px solid var(--line);color:var(--ink-2)">${t.brochure.map(esc).join('<br>')}</blockquote></div>` : ''}
      <div class="mt-12"><div class="small strong">In plain words</div><p class="small mt-8" style="max-width:70ch">${esc(t.plain_words)}</p></div>
      <div class="mt-12"><div class="small strong">Remember it</div><p class="small mt-8" style="max-width:70ch">${esc(t.memory_tip)}</p></div>
      <div class="mt-12"><div class="small strong" style="color:var(--green)">With a customer</div><p class="small mt-8" style="max-width:70ch">${esc(t.with_a_customer)}</p></div>
    </section>`).join('')}`;
}
async function openLesson(attemptId) {
  const h = drawer({ title: 'Your remedial lesson', sub: 'Made from the questions you got wrong in this attempt', wide: true,
    body: loading('Writing your lesson from your answers… this can take a minute.'), foot: `<button class="btn btn-primary" data-close>Close</button>` });
  const body = h.el.querySelector('.drawer-body') || h.el;
  let v;
  try { v = await api(`/assessments/attempts/${attemptId}/remedial`, { method: 'POST' }); }
  catch (err) { body.innerHTML = `<div class="callout warn">${esc(err.message)}</div>`; return; }
  body.innerHTML = lessonBody(v);
  while (h.el.isConnected && !v.video_url && !['failed', 'cancelled', 'none', 'unknown'].includes(v.video_status)) {
    await new Promise(r => setTimeout(r, 8000));
    if (!h.el.isConnected) break;
    try { v = await api(`/assessments/attempts/${attemptId}/remedial`); } catch { break; }
    const slot = h.el.querySelector('#lesson-video'); if (slot) slot.innerHTML = lessonVideo(v);
  }
}

// ── Remedial video ──────────────────────────────────────
// A recommended course video, matched by id or title (no guessing: an unmatched one is listed without a link)
function videoForRec(rec) {
  const assets = S.data.assets.filter(x => x.asset_type === 'video_package');
  if (rec && typeof rec === 'object') return assets.find(x => x.id === rec.id) || (rec.title && assets.find(x => (x.title || '').toLowerCase().includes(rec.title.toLowerCase()))) || null;
  const t = String(rec || '').trim().toLowerCase();
  return t ? assets.find(x => (x.title || '').toLowerCase().includes(t)) || null : null;
}
function videoBlock(v) {
  const b = videoBody(v);
  return b.preview_video_url && !v.video_missing ? `<div class="player"><video controls autoplay src="${esc(b.preview_video_url)}"></video></div>`
    : `<div class="callout warn">This video has not been rendered yet.${b.chapter_summary ? ` In short: ${esc(b.chapter_summary)}` : ''}</div>`;
}
// ── History ─────────────────────────────────────────────
function history(a) {
  const list = myAttempts().filter(x => x.assessment_id === a.id).sort((x, y) => y.id - x.id);
  const h = drawer({ title: 'Attempt history', sub: esc(a.title), body: `<ul class="list" style="margin:-8px -24px">${list.map((x, i) => `<li class="is-clickable" data-at="${x.id}" tabindex="0" role="button">
    <div class="grow"><div class="title">Attempt ${list.length - i}</div><div class="meta">${fmtDate(x.created_at)}${x.proctor_warnings > 0 ? `, ${x.proctor_warnings} proctoring warning${x.proctor_warnings === 1 ? '' : 's'}` : ''}</div></div>
    <span class="strong" style="font-size:18px;color:${attemptPassed(x) ? 'var(--green)' : 'var(--red)'}">${Math.round(x.score_percent || 0)}%</span>${tag(attemptPassed(x) ? 'Passed' : 'Not passed', attemptPassed(x) ? 'good' : 'bad')}</li>`).join('')}</ul>`,
    foot: '<button class="btn" data-close>Close</button>' });
  h.el.querySelectorAll('[data-at]').forEach(li => li.addEventListener('click', () => { h.close(); result(list.find(x => x.id === Number(li.dataset.at)), a.title); }));
}

// ── Instructions and exam ───────────────────────────────
function intro(a) {
  const max = a.max_marks || 50, pass = passPercentFor(a);
  const h = drawer({ title: 'Before you start', sub: esc(a.title), body: `
    <dl class="kv"><dt>Questions</dt><dd>${a.question_count || 0}</dd><dt>Time limit</dt><dd>${a.duration_minutes || 60} minutes</dd><dt>To pass</dt><dd>${pass}%, which is ${Math.ceil(max * pass / 100)} of ${max} marks</dd></dl>
    <div class="callout bad mt-24" style="display:block"><div class="strong">The test is proctored</div>
      <ul class="small mt-8" style="padding-left:18px;display:grid;gap:4px"><li>Stay in full screen for the whole test.</li><li>Do not switch tabs or open other applications.</li><li>Right-click and copy are turned off.</li></ul>
      <p class="small mt-8 strong">The first time you leave, you get one warning. The second time, your test is submitted automatically.</p></div>
    <h3 class="strong mt-24" style="font-size:14px">How you are graded</h3>
    <p class="small mt-8" style="color:var(--ink-2)">AI grades your answers and scores your product knowledge, persuasion and empathy. You see your result and a question-by-question review straight after you submit.</p>`,
    foot: `<button class="btn" data-close>Back</button><button class="btn btn-primary" id="ex-go">${icon('play', 16)}Start Test</button>` });
  h.el.querySelector('#ex-go').addEventListener('click', () => { h.close(); start(a); });
}

async function start(a) {
  toast('Loading questions…');
  let data;
  try { data = await api(`/assessments/${a.id}/questions?user_id=${S.user.id}`); } catch (e) { toast(`The questions could not load: ${e.message}`, 'bad'); return; }
  const qs = data.questions || [];
  if (!qs.length) { toast('This assessment has no questions yet.', 'warn'); return; }
  exam = { a, qs, ans: {}, i: 0, left: (a.duration_minutes || 60) * 60, startedAt: Date.now(), warnings: 0, lastViolation: 0, timer: null, el: null };
  markTestInProgress(a.id);
  exam.el = document.createElement('div'); exam.el.className = 'exam'; exam.el.setAttribute('role', 'dialog'); exam.el.setAttribute('aria-modal', 'true'); exam.el.setAttribute('aria-label', a.title);
  document.body.append(exam.el);
  proctor(true);
  draw();
  exam.timer = setInterval(() => { exam.left--; const t = exam.el.querySelector('.timer'); if (t) { t.textContent = clock(exam.left); t.classList.toggle('low', exam.left <= 60); } if (exam.left <= 0) submit(true); }, 1000);
}
const clock = (s) => `${String(Math.floor(Math.max(0, s) / 60)).padStart(2, '0')}:${String(Math.max(0, s) % 60).padStart(2, '0')}`;
const isBlank = (q) => (q.question_type || q.type || '') === 'FillBlank';
const isScenario = (q) => !isBlank(q) && (q.question_type || q.type || '') !== 'MCQ';
function keepText() { const ta = exam?.el.querySelector('textarea, #ex-blank'); if (ta) exam.ans[exam.i] = ta.value; }

function draw() {
  const { qs, i, ans } = exam; const q = qs[i]; const n = qs.length; const done = Object.values(ans).filter(Boolean).length;
  exam.el.innerHTML = `
    <div class="exam-bar"><h1>${esc(exam.a.title)}</h1><span class="proctor">${icon('flag', 14)}Proctored. Stay in full screen.</span><span class="timer" aria-live="off">${clock(exam.left)}</span></div>
    <div class="exam-body">
      <aside><div class="small muted" style="margin-bottom:8px">${done} of ${n} answered</div>
        <nav class="qmap" aria-label="Questions">${qs.map((_, k) => `<button data-q="${k}" class="${ans[k] ? 'answered' : ''}" aria-current="${k === i}" aria-label="Question ${k + 1}${ans[k] ? ', answered' : ''}">${k + 1}</button>`).join('')}</nav></aside>
      <div><div class="question">
          <div class="qn">Question ${i + 1} of ${n}, ${q.marks || (isScenario(q) ? 5 : 2)} marks</div>
          <h2>${esc(q.prompt || q.question || '')}</h2>
          ${isBlank(q) ? `<label class="small muted" for="ex-blank" style="display:block;margin-bottom:6px">Type the missing word or figure</label><input class="input" id="ex-blank" autocomplete="off" style="max-width:320px" value="${esc(ans[i] || '')}">`
            : isScenario(q) ? `<label class="sr-only" for="ex-ta">Your answer</label><textarea class="textarea ta" id="ex-ta" placeholder="Write your answer here. Explain it as you would to a customer.">${esc(ans[i] || '')}</textarea>
            <p class="small muted mt-8">Answer in 2-3 full sentences. A figure on its own earns only part of the marks and gives nothing to score your empathy, persuasion or language on.</p>`
            : `<div class="answers" role="group" aria-label="Options">${(q.options || []).map((o, k) => `<button class="answer" data-opt="${k}" aria-pressed="${ans[i] === o}"><span class="k">${String.fromCharCode(65 + k)}</span><span>${esc(o)}</span></button>`).join('')}</div>`}
        </div>
        <div class="exam-nav">${i > 0 ? `<button class="btn" data-nav="-1">${icon('chevL', 16)}Previous</button>` : '<span></span>'}
          ${i === n - 1 ? '<button class="btn btn-primary" data-submit>Submit Assessment</button>' : `<button class="btn btn-primary" data-nav="1">Next question${icon('chevR', 16)}</button>`}</div></div>
    </div>`;
  const el = exam.el;
  el.querySelectorAll('[data-opt]').forEach(b => b.addEventListener('click', () => { exam.ans[exam.i] = q.options[Number(b.dataset.opt)]; el.querySelectorAll('[data-opt]').forEach(x => x.setAttribute('aria-pressed', String(x === b))); el.querySelector(`[data-q="${exam.i}"]`).classList.add('answered'); }));
  el.querySelector('textarea, #ex-blank')?.addEventListener('input', (e) => { exam.ans[exam.i] = e.target.value; el.querySelector(`[data-q="${exam.i}"]`).classList.toggle('answered', !!e.target.value.trim()); });
  el.querySelectorAll('[data-q]').forEach(b => b.addEventListener('click', () => { keepText(); exam.i = Number(b.dataset.q); draw(); }));
  el.querySelectorAll('[data-nav]').forEach(b => b.addEventListener('click', () => { keepText(); exam.i += Number(b.dataset.nav); draw(); }));
  el.querySelector('[data-submit]')?.addEventListener('click', async () => {
    keepText(); const answered = Object.values(exam.ans).filter(Boolean).length;
    exam.confirming = true;
    const ok = await confirmBox({ title: 'Submit your assessment?', text: `${answered < n ? `You have answered ${answered} of ${n} questions. Unanswered questions score zero. ` : ''}You cannot change your answers after you submit.`, ok: 'Submit now' });
    exam && (exam.confirming = false);
    if (ok) submit(false);
  });
  el.querySelector('textarea, #ex-blank, .answer')?.focus({ preventScroll: true });
}

// ── Proctoring ──────────────────────────────────────────
const stop = (e) => e.preventDefault();
const onFs = () => { if (exam && !document.fullscreenElement) violation('You left full screen'); };
const onVis = () => { if (exam && document.hidden) violation('You switched tabs or minimised the window'); };
const onBlur = () => { if (exam && !exam.confirming) violation('You clicked outside the assessment window'); };
function proctor(on) {
  const m = on ? 'addEventListener' : 'removeEventListener';
  document[m]('fullscreenchange', onFs); document[m]('visibilitychange', onVis); window[m]('blur', onBlur);
  document[m]('contextmenu', stop); document[m]('copy', stop);
  document.body.classList.toggle('in-exam', on);
  if (on) document.documentElement.requestFullscreen?.().catch(() => {});
  else { document.querySelector('.lockout')?.remove(); if (document.fullscreenElement) document.exitFullscreen().catch(() => {}); }
}
function violation(reason) {
  const now = Date.now();
  if (document.querySelector('.lockout') || now - exam.lastViolation < 2000) return;
  exam.lastViolation = now; exam.warnings++;
  api(`/users/${S.user.id}/violation`, { method: 'POST' }).catch(() => {});
  if (exam.warnings === 1) {
    const o = document.createElement('div'); o.className = 'lockout'; o.setAttribute('role', 'alertdialog'); o.setAttribute('aria-modal', 'true');
    o.innerHTML = `<div><div class="ring">${icon('flag', 28)}</div><h2>This is your only warning</h2><p>${esc(reason)}. If you leave the test again, it is submitted automatically with the answers you have given so far.</p>
      <button class="btn btn-primary btn-lg mt-24">Return to the assessment</button></div>`;
    document.body.append(o);
    o.querySelector('button').focus();
    o.querySelector('button').addEventListener('click', () => { o.remove(); exam.lastViolation = Date.now(); if (!document.fullscreenElement) document.documentElement.requestFullscreen?.().catch(() => {}); });
  } else {
    toast(`${reason}, so your test was submitted automatically.`, 'bad', 6000);
    keepText(); submit(false);
  }
}

async function submit(timedOut) {
  if (!exam || exam.submitting) return;
  exam.submitting = true;
  clearInterval(exam.timer); proctor(false);
  const e = exam;
  e.el.innerHTML = `<div style="display:grid;place-items:center;height:100%;grid-row:1/-1">${loading(`${timedOut ? 'Time is up. ' : ''}Submitting and grading your answers…`)}</div>`;
  const answers = Object.fromEntries(e.qs.map((_, k) => [String(k), e.ans[k] || '']));
  try {
    const res = await api('/assessments/submit', { method: 'POST', body: { user_id: S.user.id, assessment_id: e.a.id, answers, proctor_warnings: e.warnings, duration_seconds: Math.round((Date.now() - e.startedAt) / 1000) } });
    clearTestInProgress(e.a.id);
    await loadData();
    e.el.remove(); exam = null;
    await result(res, e.a.title);
  } catch (err) {
    e.el.remove(); exam = null;
    toast(`Your test could not be submitted: ${err.message}`, 'bad', 6000);
    if (page.root) render(page.root, page.ctx);
  }
}

// ── Result ──────────────────────────────────────────────
async function result(r, title) {
  const root = page.root; if (!root) return;
  window.scrollTo({ top: 0 });
  const pct = r.score_percent || 0;
  const a = S.data.assessments.find(x => x.id === r.assessment_id);
  const pass = r.status ? r.status === 'Pass' : attemptPassed(r);
  const fb = parseJSON(r.ai_feedback || '{}', {});
  const weak = (fb.weak_topics || r.weak_topics || []).slice(0, 5), strong = (fb.strong_topics || r.strong_topics || []).slice(0, 5);
  const recs = r.video_recommendations?.length ? r.video_recommendations : (fb.recommended_revision_videos || []);
  root.innerHTML = loading('Preparing your result…');

  // Sent with the submit response; the paper endpoint must not be re-opened here (it starts a new sitting)
  const qr = r.question_results || [];
  const right = qr.filter(q => q.is_correct).length;
  const skills = [['Empathy', fb.empathy_score], ['Persuasion', fb.persuasion_score], ['Language', fb.language_score]].filter(([, v]) => v != null);
  const dialColor = pass ? 'var(--green)' : 'var(--red)';

  root.innerHTML = `
    <section class="section"><div class="result">
      <div class="dial" style="--p:${Math.round(pct)};--dial-color:${dialColor}"><div><div><b>${Math.round(pct)}%</b><small>score</small></div></div></div>
      <div>${tag(pass ? 'Passed' : 'Not passed', pass ? 'good' : 'bad')}
        <h2 style="font-size:22px;font-weight:600;margin-top:8px">${esc(title || 'Assessment result')}</h2>
        <p class="muted mt-8">${r.earned_marks != null ? `${r.earned_marks} of ${r.max_marks || 50} marks` : ''}${qr.length ? `. ${right} of ${qr.length} questions correct` : ''}. ${pass ? 'My Leads is now open to you.' : `You need ${passPercentFor(a)}% to pass.`}</p>
        <div class="row mt-16" style="gap:8px;flex-wrap:wrap">
          ${a ? `<button class="btn ${pass ? '' : 'btn-primary'}" data-act="retake">${icon('refresh', 16)}Retake Assessment</button>` : ''}
          ${r.attempt_id && qr.some(q => !q.is_correct) ? `<button class="btn btn-dark" data-act="lesson">${icon('video', 16)}Get My Remedial Lesson</button>` : ''}
          ${pass ? `<a class="btn btn-primary" href="#/my-leads">${icon('target', 16)}Go to My Leads</a>` : ''}
          <button class="btn btn-quiet" data-act="back">Back to Assessments</button>
        </div></div>
    </div>
    <div id="rem-host" style="padding:0 24px 24px" hidden></div></section>

    ${fb.summary || skills.length || fb.coaching_points ? `<div class="split mt-24">
      <section class="section"><div class="section-head"><h2>${icon('spark', 16)} AI feedback</h2></div><div class="section-body">
        ${fb.summary ? `<p style="max-width:70ch">${esc(fb.summary)}</p>` : ''}
        ${fb.coaching_points ? `<h3 class="strong mt-16" style="font-size:14px">Coaching points</h3><p class="mt-8" style="max-width:70ch;color:var(--ink-2)">${esc(fb.coaching_points)}</p>` : ''}
        ${weak.length || strong.length ? `<div class="grid-2 mt-16" style="gap:16px">
          ${weak.length ? `<div><h3 class="strong" style="font-size:14px;color:var(--red)">Areas to improve</h3><ul class="small mt-8" style="padding-left:18px;display:grid;gap:4px">${weak.map(t => `<li>${esc(t)}</li>`).join('')}</ul></div>` : ''}
          ${strong.length ? `<div><h3 class="strong" style="font-size:14px;color:var(--green)">Strong areas</h3><ul class="small mt-8" style="padding-left:18px;display:grid;gap:4px">${strong.map(t => `<li>${esc(t)}</li>`).join('')}</ul></div>` : ''}</div>` : ''}
      </div></section>
      <section class="section"><div class="section-head"><h2>Skill scores</h2></div><div class="section-body skills">${skills.length ? skills.map(([l, v]) => `<div class="skill"><div class="row"><span>${l}</span><b>${v}%</b></div><div class="meter ${v >= 70 ? 'good' : v < 40 ? 'bad' : ''}"><span style="width:${v}%"></span></div></div>`).join('') : '<p class="small muted">No skill scores for this attempt.</p>'}
        ${recs.length ? `<h3 class="strong mt-16" style="font-size:14px">Videos to revise</h3><ul class="list mt-8" style="margin:0 -20px">${recs.map(v => { const t = typeof v === 'string' ? v : (v.title || 'Recommended topic'); const m = videoForRec(v);
          return m ? `<li class="is-clickable" data-act="rem" data-v="${m.id}">${icon('video', 16)}<span class="grow small strong">${esc(t)}</span>${icon('play', 14)}</li>` : `<li class="small">${icon('video', 16)}<span>${esc(t)}</span></li>`; }).join('')}</ul>` : ''}
      </div></section></div>` : ''}

    ${qr.length ? `<section class="section mt-24"><div class="section-head"><div><h2>Question review</h2><p>Every question, your answer and the correct one</p></div>
      <div class="seg" role="group" aria-label="Show"><button data-rf="all" aria-pressed="true">All<span class="n">${qr.length}</span></button><button data-rf="good" aria-pressed="false">Correct<span class="n">${right}</span></button><button data-rf="bad" aria-pressed="false">Incorrect<span class="n">${qr.length - right}</span></button></div></div>
      ${qr.map(reviewQ).join('')}</section>` : ''}`;

  root.querySelectorAll('[data-rf]').forEach(b => b.addEventListener('click', () => { root.querySelectorAll('[data-rf]').forEach(x => x.setAttribute('aria-pressed', String(x === b)));
    root.querySelectorAll('.review-q').forEach(q => { q.hidden = b.dataset.rf !== 'all' && q.dataset.s !== b.dataset.rf; }); }));
  actions(root, {
    retake: () => intro(a),
    lesson: () => openLesson(r.attempt_id),
    back: () => render(root, page.ctx),
    rem: (b) => { const v = S.data.assets.find(x => x.id === Number(b.dataset.v)); const host = root.querySelector('#rem-host'); if (!v) return;
      host.hidden = false; host.innerHTML = `<div class="row between" style="margin-bottom:10px"><div><div class="small muted">Remedial video</div><div class="strong">${esc(v.title)}</div></div><button class="btn btn-sm" data-act="rem-close">Close</button></div>${videoBlock(v)}`;
      host.scrollIntoView({ behavior: 'smooth', block: 'nearest' }); },
    'rem-close': () => { const host = root.querySelector('#rem-host'); host.hidden = true; host.innerHTML = ''; },
  });
}

function reviewQ(q) {
  const you = (q.selected_answer || '').trim().toLowerCase(), right = (q.correct_answer || '').trim().toLowerCase();
  const mcq = (q.type || '').toUpperCase() === 'MCQ' || q.options?.length;
  return `<div class="review-q" data-s="${q.is_correct ? 'good' : 'bad'}">
    <div class="row between"><span class="small muted">Question ${q.index}${q.topic ? `, ${esc(q.topic)}` : ''}, ${q.earned_marks != null ? `${q.earned_marks} of ` : ''}${q.marks || 1} mark${(q.marks || 1) === 1 ? '' : 's'}</span>${tag(q.is_correct ? 'Correct' : q.partly_correct ? 'Partly correct' : 'Incorrect', q.is_correct ? 'good' : q.partly_correct ? 'warn' : 'bad')}</div>
    <div class="strong mt-8" style="max-width:76ch">${esc(q.prompt)}</div>
    <div class="mt-12">${mcq ? q.options.map((o, k) => { const ol = String(o).trim().toLowerCase(); const mine = ol === you, isRight = ol === right;
        const cls = mine ? (q.is_correct ? 'good' : 'bad') : isRight && !q.is_correct ? 'good' : '';
        const why = mine ? (q.is_correct ? 'Your answer, correct' : 'Your answer') : isRight && !q.is_correct ? 'Correct answer' : '';
        return `<div class="rv-opt ${cls}"><span><b class="muted">${String.fromCharCode(65 + k)}.</b> ${esc(o)}</span>${why ? `<span class="why">${why}</span>` : ''}</div>`; }).join('')
      : `<div class="rv-opt ${q.is_correct ? 'good' : 'bad'}" style="display:block"><div class="why">Your answer</div><div class="mt-8">${esc(q.selected_answer || '(no answer)')}</div></div>
         ${q.correct_answer ? `<div class="rv-opt good" style="display:block"><div class="why">${q.type === 'FillBlank' ? 'Correct answer' : 'What a strong answer covers'}</div><div class="mt-8">${esc(q.correct_answer)}</div></div>` : ''}
         ${q.grading_note ? `<p class="small mt-8 muted" style="max-width:76ch"><span class="strong">How it was marked:</span> ${esc(q.grading_note)}</p>` : ''}`}</div>
    ${q.explanation ? `<p class="small mt-8" style="color:var(--ink-2);max-width:76ch"><span class="strong">Why:</span> ${esc(q.explanation)}</p>` : ''}</div>`;
}
