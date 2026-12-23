// My Dashboard (learner): the three-stage track, the next step, my tests and the deadline calendar.
import { S, api, esc, icon, tag, greeting, fmtDate, myAssessments, myAttempts, assessmentState, attemptPassed, leadPracticeUnlocked, parseJSON, empty } from '../core.js';

const cal = window.__v2cal ||= { offset: 0 };
const dayKey = (d) => `${d.getFullYear()}-${d.getMonth()}-${d.getDate()}`;

export async function render(root) {
  const ph = S.phases || { phase1: { complete: false, watched: 0, total: 0 }, phase2: { complete: false, best_score: 0 }, phase3: { complete: false }, overall_progress: 0 };
  const p1 = ph.phase1 || {}, p2 = ph.phase2 || {}, p3 = ph.phase3 || {};
  const attempts = myAttempts();
  const tests = myAssessments();
  const unlocked = leadPracticeUnlocked();
  const watchedIds = new Set((S.data.user_progress || []).filter(p => p.user_id === S.user.id && p.progress_type === 'video_watched').map(p => p.asset_id));
  const nextVideo = S.data.assets.find(a => a.asset_type === 'video_package' && a.status === 'Approved' && !watchedIds.has(a.id));
  const hist = (a) => attempts.filter(x => x.assessment_id === a.id);
  const nextTest = tests.find(a => { const s = assessmentState(a, hist(a)); return s.canStart && !attemptPassed(s.best); }) || tests.find(a => assessmentState(a, hist(a)).canStart);

  const current = !p1.complete && !p1.no_videos ? 1 : !p2.complete ? 2 : 3;  // no released videos: start at the tests
  const fill1 = p1.total ? Math.round(100 * (p1.watched || 0) / p1.total) : 0;
  // The header figure must agree with the track below it, even when the backend's overall_progress lags.
  const derived = Math.round((p1.complete ? 100 : fill1) / 3 + (p2.complete ? 100 : 0) / 3 + (p3.complete ? 100 : 0) / 3);
  const overall = Math.max(0, Math.min(100, Math.max(ph.overall_progress || 0, derived)));
  const stops = [
    { t: 'Watch training videos', s: p1.no_videos ? 'No videos released yet' : `${p1.watched || 0} of ${p1.total || 0} watched`, done: p1.complete, fill: fill1 },
    { t: 'Pass an assessment', s: p2.complete ? 'Passed' : `Best score ${Math.round(p2.best_score || 0)}%`, done: p2.complete, fill: Math.min(100, Math.round(p2.best_score || 0)) },
    { t: 'Work on your leads', s: unlocked ? 'Unlocked' : 'Opens after you pass a test', done: p3.complete, locked: !unlocked, fill: 10 },
  ];

  let next;
  if (current === 1 && nextVideo) {
    next = { kind: 'Training video', title: nextVideo.title, sub: nextVideo.chapter || parseJSON(nextVideo.body || '{}', {}).module_title || '', cta: 'Continue watching', href: '#/videos', ic: 'play',
      why: `You have watched ${p1.watched || 0} of ${p1.total || 0} videos. Finish them to be ready for your assessment.` };
  } else if (!p2.complete) {
    next = { kind: 'Assessment', title: nextTest ? nextTest.title : 'No test is open for you yet', sub: nextTest ? `${nextTest.question_count || 0} questions, ${nextTest.duration_minutes || 60} minutes` : 'Your trainer will assign one soon.',
      cta: nextTest ? 'Go to the assessment' : 'See my assessments', href: '#/assessments', ic: 'test', why: 'Pass any assigned assessment to unlock My Leads.' };
  } else {
    next = { kind: 'My Leads', title: 'Work on your assigned leads', sub: 'Real customers assigned by your manager', cta: 'Open My Leads', href: '#/my-leads', ic: 'target',
      why: 'You have finished the videos and passed an assessment. Prepare with the AI guidance, then contact your leads.' };
  }

  root.innerHTML = `
    <section class="track">
      <div class="row between" style="align-items:flex-start;gap:20px;flex-wrap:wrap">
        <div><h2>${greeting()}, ${esc((S.user.name || '').split(' ')[0])}</h2><p>Your training path for the ${esc(S.user.channel || 'HSBC')} channel.</p></div>
        <div style="text-align:right"><div style="font-size:34px;font-weight:600;letter-spacing:-.02em;font-variant-numeric:tabular-nums;line-height:1">${overall}%</div><div class="small" style="color:rgba(255,255,255,.65);margin-top:4px">complete</div></div>
      </div>
      <ol class="track-rail" aria-label="Training stages" style="list-style:none;padding:0">${stops.map((s, i) => {
        const cls = s.done ? 'done' : i + 1 === current ? 'current' : s.locked ? 'locked' : '';
        return `<li class="track-stop ${cls}" style="--fill:${s.fill}%" ${i + 1 === current ? 'aria-current="step"' : ''}>
          <span class="dot" aria-hidden="true">${s.done ? icon('check', 12) : s.locked ? '' : ''}</span>
          <div class="t">${s.locked ? `${icon('lock', 13)} ` : ''}${i + 1}. ${s.t}</div><div class="s">${s.done ? 'Done' : esc(s.s)}</div></li>`; }).join('')}</ol>
    </section>

    <div class="split mt-24">
      <section class="section">
        <div class="section-head"><div><h2>Your next step</h2><p>${esc(next.kind)}</p></div></div>
        <div class="section-body">
          <div class="row" style="gap:14px;align-items:flex-start">
            <span class="thumb" style="width:120px;flex:0 0 120px">${icon(next.ic, 26)}</span>
            <div class="grow"><div class="strong" style="font-size:17px;line-height:1.3">${esc(next.title)}</div>${next.sub ? `<div class="small muted mt-8">${esc(next.sub)}</div>` : ''}</div>
          </div>
          <p class="small mt-16" style="color:var(--ink-2)">${esc(next.why)}</p>
          <a class="btn btn-primary mt-16" href="${next.href}">${icon(next.ic, 16)}${esc(next.cta)}</a>
        </div>
      </section>
      <section class="section">
        <div class="section-head"><div><h2>Training calendar</h2><p>Assessment and roleplay due dates</p></div></div>
        <div class="cal" id="cal"></div>
      </section>
    </div>

    <section class="section mt-24">
      <div class="section-head"><div><h2>My tests</h2><p>Assessments assigned to you</p></div><a class="btn btn-sm" href="#/assessments">Open Assessments</a></div>
      ${tests.length ? `<ul class="list">${tests.map(a => { const s = assessmentState(a, hist(a));
        return `<li class="is-clickable" onclick="location.hash='#/assessments'"><span class="thumb" style="width:44px;flex:0 0 44px;aspect-ratio:1">${icon('test', 18)}</span>
          <div class="grow"><div class="title">${esc(a.title)}</div><div class="meta">${a.question_count || 0} questions, ${a.duration_minutes || 60} min${a.active_window_end ? `. <span class="due-by">Due by ${fmtDate(a.active_window_end, false)}</span>` : ''}</div></div>
          ${s.best ? `<span class="small strong" style="font-variant-numeric:tabular-nums">${Math.round(s.best.score_percent)}%</span>` : ''}${tag(s.label, s.tone)}</li>`; }).join('')}</ul>`
        : empty('No tests assigned yet', 'Your trainer will assign assessments to you.')}
    </section>`;

  // Deadlines on the calendar: assessments (with a time) and roleplay calls a trainer assigned (a whole day)
  const deadlines = tests.filter(a => a.active_window_end).map(a => {
    const when = new Date(a.active_window_end), st = assessmentState(a, hist(a));
    return { title: a.title, kind: 'Assessment', when, done: attemptPassed(st.best),
      meta: `${when.toLocaleTimeString('en-IN', { hour: 'numeric', minute: '2-digit' })} · ${esc(st.label)}`, href: '#/assessments' };
  });
  drawCal(root, deadlines);
  // FUTURE: deadlines come from two calls (tests above, roleplay here). One /me/deadlines endpoint in the
  // gateway would return both, already sorted, and let other pages reuse them.
  api('/roleplay/my-path').then((path) => {
    if (!root.querySelector('#cal')) return;  // the learner has moved to another page
    (path?.levels || []).flatMap(lv => lv.scenarios || []).filter(x => x.assigned_by_trainer && x.due_date).forEach(x => {
      const [y, m, d] = x.due_date.split('-').map(Number);
      deadlines.push({ title: `Roleplay: ${x.customer_name}`, kind: 'Roleplay call', when: new Date(y, m - 1, d, 23, 59), done: x.passed,
        meta: `${esc(x.level || '')} · ${x.passed ? 'Passed' : x.overdue ? 'Overdue' : x.status === 'attempted' ? 'Not passed yet' : 'To do'}`, href: '#/roleplay' });
    });
    drawCal(root, deadlines);
  }).catch(() => {});
}

function drawCal(root, deadlines) {
  const box = root.querySelector('#cal');
  if (!box) return;
  const today = new Date();
  const month = new Date(today.getFullYear(), today.getMonth() + cal.offset, 1);
  const due = {};
  deadlines.forEach(x => { (due[dayKey(x.when)] ||= []).push(x); });
  const cells = ['S', 'M', 'T', 'W', 'T', 'F', 'S'].map(d => `<div class="dow" aria-hidden="true">${d}</div>`);
  for (let i = 0; i < month.getDay(); i++) cells.push('<div></div>');
  const days = new Date(month.getFullYear(), month.getMonth() + 1, 0).getDate();
  for (let d = 1; d <= days; d++) {
    const date = new Date(month.getFullYear(), month.getMonth(), d), k = dayKey(date);
    const cls = [k === dayKey(today) ? 'today' : '', due[k] ? 'due' : ''].join(' ');
    // A due day opens a small popup (on hover or keyboard focus) listing what is due that day
    const col = date.getDay(), side = col <= 1 ? 'pop-left' : col >= 5 ? 'pop-right' : '';
    const pop = due[k] ? `<span class="cal-pop ${side}" role="tooltip"><span class="cal-pop-head">Due by ${date.toLocaleDateString('en-IN', { weekday: 'short', day: 'numeric', month: 'short' })}</span>${
      due[k].map(x => `<span class="cal-pop-item"><span class="cal-pop-title">${esc(x.title)}</span><span class="cal-pop-meta">${esc(x.kind)} · ${x.meta}</span></span>`).join('')}</span>` : '';
    cells.push(`<div class="d ${cls}"${due[k] ? ' tabindex="0"' : ''}>${d}${pop}</div>`);
  }
  const upcoming = deadlines.filter(x => x.when >= today && !x.done).sort((a, b) => a.when - b.when).slice(0, 3);
  box.innerHTML = `<div class="cal-head"><button class="btn btn-sm btn-icon btn-quiet" data-m="-1" aria-label="Previous month">${icon('chevL', 16)}</button>
      <span class="strong">${month.toLocaleDateString('en-IN', { month: 'long', year: 'numeric' })}</span>
      <button class="btn btn-sm btn-icon btn-quiet" data-m="1" aria-label="Next month">${icon('chevR', 16)}</button></div>
    <div class="cal-grid">${cells.join('')}</div>
    <div class="mt-16 small">${upcoming.length ? upcoming.map(x => `<a class="row between" href="${x.href}" style="padding:6px 0;border-top:1px solid var(--line-2);color:inherit;text-decoration:none"><span>${esc(x.title)}</span><span class="due-by">Due by ${x.when.toLocaleDateString('en-IN', { day: 'numeric', month: 'short' })}</span></a>`).join('')
      : '<p class="muted">No upcoming due dates.</p>'}</div>`;
  box.querySelectorAll('[data-m]').forEach(b => b.addEventListener('click', () => { cal.offset += Number(b.dataset.m); drawCal(root, deadlines); }));
}
