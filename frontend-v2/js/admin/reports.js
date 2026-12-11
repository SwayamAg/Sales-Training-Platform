// Reports & Analytics (admin): Overview · Executive AI Report · Learner Deep Dive.
import { S, api, esc, icon, status, tag, avatar, meter, pct, md, fmtDate, fmtDuration, channels, attemptPassed, videoPackages, videoState,
  actions, busy, loading, empty } from '../core.js';

const st = window.__v2reports ||= { tab: 'overview', learner: null, q: '', ch: 'All' };
const TABS = [['overview', 'Overview'], ['executive', 'Executive AI Report'], ['learner', 'Learner Deep Dive']];
const dur = (s) => s == null ? '—' : fmtDuration(s);
const bars = (rows, emptyText = 'No data yet.') => rows.length ? `<div class="hbars">${rows.map(r => `<div class="hbar ${r.value < 50 ? 'low' : ''}" title="${esc(r.tip || `${r.label}: ${r.value}%`)}">
  <span class="lab">${esc(r.label)}</span><span class="trk"><span style="width:${Math.max(0, Math.min(100, r.value))}%"></span></span><span class="val">${Math.round(r.value)}%</span></div>`).join('')}</div>` : `<p class="small muted">${emptyText}</p>`;
const skillBars = (k) => bars([{ label: 'Product knowledge', value: k.product_knowledge }, { label: 'Persuasion', value: k.persuasion }, { label: 'Empathy', value: k.empathy }]);
const stat = (v, l, sub = '') => `<div class="stat"><div class="v">${v}</div><div class="l">${l}</div>${sub ? `<div class="small muted">${sub}</div>` : ''}</div>`;

export function openLearnerReport(uid) { st.tab = 'learner'; st.learner = uid; location.hash = `#/admin/reports?learner=${uid}`; }

export async function render(root, ctx) {
  if (ctx.query.learner) { st.tab = 'learner'; st.learner = Number(ctx.query.learner); delete ctx.query.learner; }
  root.innerHTML = `<div class="tabs" role="tablist" aria-label="Report views">${TABS.map(([id, l]) => `<button role="tab" data-tab="${id}" aria-selected="${st.tab === id}">${l}</button>`).join('')}</div><div id="rp"></div>`;
  root.querySelectorAll('[data-tab]').forEach(b => b.addEventListener('click', () => { st.tab = b.dataset.tab; render(root, ctx); }));
  const body = root.querySelector('#rp');
  if (st.tab === 'overview') overview(body);
  else if (st.tab === 'executive') await executive(body, ctx);
  else await learner(body, ctx);
}

// ── Overview ────────────────────────────────────────────
function learnerRows() {
  const attempts = S.data.attempts.filter(a => a.attempt_type === 'assessment');
  return S.data.users.filter(u => u.role === 'sales').map(u => {
    const ua = attempts.filter(a => a.user_id === u.id);
    const passed = ua.filter(attemptPassed).length;
    const chPol = new Set(S.data.policies.filter(p => (p.channel || 'HSBC').split(',').map(c => c.trim()).includes(u.channel)).map(p => p.id));
    const req = new Set(videoPackages().filter(a => a.status === 'Approved' && chPol.has(a.policy_id) && videoState(a) === 'ready').map(a => a.id));
    const watched = (S.data.user_progress || []).filter(p => p.user_id === u.id && p.progress_type === 'video_watched' && req.has(p.asset_id)).length;
    const p1 = req.size ? watched >= req.size : true;
    return { u, n: ua.length, passed, best: ua.length ? Math.max(...ua.map(a => a.score_percent || 0)) : 0,
      avg: ua.length ? ua.reduce((s, a) => s + (a.score_percent || 0), 0) / ua.length : 0,
      fail: ua.length ? 100 - (passed / ua.length) * 100 : 0, stage: !p1 ? 1 : !passed ? 2 : 3,
      state: !ua.length ? 'Pending' : passed ? 'Passed' : 'Needs Review' };
  });
}

function overview(body) {
  const rows = learnerRows();
  const tried = rows.filter(r => r.n);
  const STAGE = ['', 'Watching videos', 'Taking tests', 'Practising leads'];
  body.innerHTML = `
    <section class="section"><div class="stats">
      ${stat(rows.length, 'Learners')}
      ${stat(pct(rows.length ? rows.reduce((s, r) => s + r.avg, 0) / rows.length : 0, 1), 'Average score')}
      ${stat(pct(rows.length ? rows.reduce((s, r) => s + r.fail, 0) / rows.length : 0, 1), 'Average fail rate')}
      ${stat(S.data.attempts.filter(a => a.attempt_type === 'assessment').length, 'Tests completed')}
      ${stat(rows.filter(r => r.state === 'Pending').length, 'Yet to take a test')}
    </div></section>
    <section class="section mt-24"><div class="section-head"><div><h2>Pass rate by channel</h2><p>Learners who passed at least one test</p></div></div>
      <div class="section-body">${bars(channels().map(ch => { const cr = rows.filter(r => r.u.channel === ch); const pass = cr.filter(r => r.passed).length;
        return { label: `${ch} (${cr.length})`, value: cr.length ? pass / cr.length * 100 : 0, tip: `${ch}: ${pass} of ${cr.length} learners passed` }; }))}</div></section>
    <div class="grid-2 mt-24">
      <section class="section"><div class="section-head"><h2>Needs support</h2><p>Highest fail rate first</p></div>
        ${tried.length ? `<ul class="list">${[...tried].sort((a, b) => b.fail - a.fail || a.avg - b.avg).slice(0, 4).map(r => personRow(r, `${Math.round(r.fail)}% failed`)).join('')}</ul>` : empty('No attempts yet')}</section>
      <section class="section"><div class="section-head"><h2>Top performers</h2><p>Highest average score</p></div>
        ${tried.length ? `<ul class="list">${[...tried].sort((a, b) => b.avg - a.avg || b.best - a.best).slice(0, 4).map(r => personRow(r, `${r.avg.toFixed(1)}% average`)).join('')}</ul>` : empty('No attempts yet')}</section>
    </div>
    <section class="section mt-24">
      <div class="toolbar"><div class="search grow">${icon('search')}<input class="input" id="ov-q" placeholder="Search learner by name or email" aria-label="Search learners" value="${esc(st.q)}"></div>
        <select class="select" id="ov-ch" aria-label="Channel"><option value="All">All channels</option>${channels().map(c => `<option ${c === st.ch ? 'selected' : ''}>${esc(c)}</option>`).join('')}</select></div>
      <div id="ov-table"></div></section>`;
  const table = () => {
    const s = st.q.toLowerCase();
    const list = rows.filter(r => (st.ch === 'All' || r.u.channel === st.ch) && (!s || `${r.u.name} ${r.u.email}`.toLowerCase().includes(s)));
    body.querySelector('#ov-table').innerHTML = list.length ? `<div class="table-wrap"><table class="tbl"><thead><tr><th>Learner</th><th>Channel</th><th>Stage</th><th class="num">Tests</th><th>Average</th><th class="num">Best</th><th>Status</th><th></th></tr></thead>
      <tbody>${list.map(r => `<tr><td><div class="person">${avatar(r.u.name)}<div><div class="name">${esc(r.u.name)}</div><div class="small muted">${esc(r.u.email)}</div></div></div></td>
        <td>${esc(r.u.channel || 'HSBC')}</td><td><span class="small">${r.stage}. ${STAGE[r.stage]}</span></td><td class="num">${r.n}</td>
        <td><div class="score"><b>${r.avg.toFixed(1)}%</b>${meter(r.avg, r.avg >= 70 ? 'good' : r.avg < 40 && r.n ? 'bad' : '')}</div></td><td class="num">${Math.round(r.best)}%</td>
        <td>${status(r.state)}</td><td class="actions"><a class="btn btn-sm" href="#/admin/reports?learner=${r.u.id}">Report</a></td></tr>`).join('')}</tbody></table></div>` : empty('No learners match');
  };
  let t; body.querySelector('#ov-q').addEventListener('input', (e) => { st.q = e.target.value; clearTimeout(t); t = setTimeout(table, 150); });
  body.querySelector('#ov-ch').addEventListener('change', (e) => { st.ch = e.target.value; table(); });
  table();
}
const personRow = (r, right) => `<li class="is-clickable" onclick="location.hash='#/admin/reports?learner=${r.u.id}'">${avatar(r.u.name)}<div class="grow"><div class="title">${esc(r.u.name)}</div><div class="meta">${esc(r.u.channel || 'HSBC')}, ${r.n} test${r.n === 1 ? '' : 's'}</div></div><span class="strong small">${right}</span></li>`;

// ── Executive ───────────────────────────────────────────
async function executive(body, ctx) {
  body.innerHTML = loading('Building the executive report…');
  let r; try { r = await api('/reports/executive'); } catch (e) { body.innerHTML = `<div class="callout bad">${esc(e.message)}</div>`; return; }
  if (ctx.stale() || st.tab !== 'executive') return;
  const t = r.totals; const passRate = t.attempted ? Math.round(100 * t.passed / t.attempted) : 0;
  body.innerHTML = `
    <section class="section"><div class="stats">
      ${stat(t.learners, 'Active learners')}${stat(t.attempted, 'Took a test', `${t.learners ? Math.round(100 * t.attempted / t.learners) : 0}% of learners`)}
      ${stat(`${passRate}%`, 'Pass rate', `${t.passed} of ${t.attempted} passed`)}${stat(`${t.avg_score}%`, 'Average score', `${t.attempts} attempts`)}
      ${stat(t.roleplay_calls, 'Practice calls')}${stat(t.flagged_learners, 'Integrity flags', 'learners with violations')}</div></section>
    <section class="section mt-24"><div class="section-head"><div><h2>${icon('spark', 16)} AI summary of knowledge gaps</h2><p>Written from the figures on this page.</p></div>
      <button class="btn btn-primary btn-sm" data-act="ai">Generate summary</button></div>
      <div class="section-body" id="ex-ai"><p class="small muted">Generate a short readout for management.</p></div></section>
    <div class="grid-2 mt-24">
      <section class="section"><div class="section-head"><div><h2>Pass rate by channel</h2><p>Learners who passed at least one test</p></div></div>
        <div class="section-body">${bars(r.channels.map(c => ({ label: c.channel, value: c.pass_rate, tip: `${c.channel}: ${c.passed} of ${c.attempted} passed` })), 'No channel has test attempts yet.')}
        <details class="mt-16"><summary class="small strong" style="cursor:pointer;color:var(--blue)">Show channel table</summary><div class="table-wrap mt-8"><table class="tbl">
          <thead><tr><th>Channel</th><th class="num">Learners</th><th class="num">Attempted</th><th class="num">Passed</th><th class="num">Avg best</th><th class="num">Violations</th></tr></thead>
          <tbody>${r.channels.map(c => `<tr><td class="strong">${esc(c.channel)}</td><td class="num">${c.learners}</td><td class="num">${c.attempted}</td><td class="num">${c.passed}</td><td class="num">${c.avg_best_score}%</td><td class="num">${c.violations}</td></tr>`).join('')}</tbody></table></div></details></div></section>
      <section class="section"><div class="section-head"><div><h2>Team skill averages</h2><p id="ex-sk-sub">Across tests and practice calls</p></div></div>
        <div class="toolbar" style="padding:12px 20px 0;border:0">
          <select class="select" id="ex-sk-ch" aria-label="Channel"><option value="">All channels</option>${channels().map(c => `<option>${esc(c)}</option>`).join('')}</select>
          <select class="select" id="ex-sk-team" aria-label="Sales campaign"><option value="">All sales campaigns</option>${(S.data.teams || []).map(tm => `<option value="${tm.id}">${esc(tm.name)}</option>`).join('')}</select></div>
        <div class="section-body"><div id="ex-skills">${skillBars(r.skills)}</div>
        ${r.weak_topics.length ? `<h3 class="strong mt-24" style="font-size:14px">Most-missed topics</h3><div class="row mt-8" style="gap:6px;flex-wrap:wrap">${r.weak_topics.map(w => `<span class="chip">${esc(w.topic)} <b>${w.misses}</b></span>`).join('')}</div>` : ''}</div></section>
    </div>
    <section class="section mt-24"><div class="section-head"><div><h2>Top failed questions</h2><p>Highest share of wrong answers across all attempts</p></div></div>
      ${r.top_failed_questions.length ? `<div class="table-wrap"><table class="tbl"><thead><tr><th>Question</th><th>Topic</th><th>Test</th><th class="num">Wrong</th><th class="num">Fail rate</th></tr></thead>
        <tbody>${r.top_failed_questions.map(q => `<tr><td style="max-width:420px">${esc(q.prompt)}</td><td>${esc(q.topic)}</td><td>${esc(q.test)}</td><td class="num">${q.wrong}/${q.attempts}</td><td class="num strong">${q.fail_rate}%</td></tr>`).join('')}</tbody></table></div>` : empty('No graded attempts yet')}</section>
    ${r.tests.length ? `<section class="section mt-24"><div class="section-head"><h2>Tests by pass rate</h2></div><div class="table-wrap"><table class="tbl">
      <thead><tr><th>Test</th><th>Audience</th><th class="num">Attempts</th><th class="num">Average score</th><th>Pass rate</th></tr></thead>
      <tbody>${r.tests.map(x => `<tr><td class="strong">${esc(x.title)}</td><td>${esc(x.channel)}</td><td class="num">${x.attempts}</td><td class="num">${x.avg_score}%</td><td><div class="score"><b>${x.pass_rate}%</b>${meter(x.pass_rate, 'good')}</div></td></tr>`).join('')}</tbody></table></div></section>` : ''}`;
  // Team skill averages: filter by channel and/or sales campaign (team); both apply together
  const skillFilter = async () => {
    const ch = body.querySelector('#ex-sk-ch').value, team = body.querySelector('#ex-sk-team').value;
    const box = body.querySelector('#ex-skills'), sub = body.querySelector('#ex-sk-sub');
    box.innerHTML = loading('Updating…');
    try {
      const q = new URLSearchParams(Object.entries({ channel: ch, team_id: team }).filter(([, v]) => v));
      const res = await api(`/reports/team-skills${q.toString() ? `?${q}` : ''}`);
      box.innerHTML = res.learners ? skillBars(res.skills) : '<p class="small muted">No active learners match these filters.</p>';
      sub.textContent = ch || team ? `${res.learners} learner${res.learners === 1 ? '' : 's'}, ${res.scored} with scores` : 'Across tests and practice calls';
    } catch (e) { box.innerHTML = `<div class="callout bad">${esc(e.message)}</div>`; }
  };
  body.querySelector('#ex-sk-ch').addEventListener('change', skillFilter);
  body.querySelector('#ex-sk-team').addEventListener('change', skillFilter);
  actions(body, { ai: async (b) => {
    const box = body.querySelector('#ex-ai'); box.innerHTML = loading('Analysing the training data…');
    try { const res = await busy(b, () => api('/reports/executive/ai-summary', { method: 'POST' }));
      box.innerHTML = `<div class="markdown">${md(res.summary)}</div>${res.source === 'offline' ? '<p class="small muted mt-12">The AI service is offline, so this summary was built directly from the report figures.</p>' : ''}`; }
    catch (e) { box.innerHTML = `<div class="callout bad">${esc(e.message)}</div>`; }
  } });
}

// ── Learner deep dive ───────────────────────────────────
async function learner(body, ctx) {
  const people = S.data.users.filter(u => u.role === 'sales').sort((a, b) => a.name.localeCompare(b.name));
  if (!people.length) { body.innerHTML = empty('No learners yet', 'Add learners in User Management.'); return; }
  const uid = people.some(u => u.id === st.learner) ? st.learner : people[0].id; st.learner = uid;
  body.innerHTML = `<div class="row" style="gap:10px;margin-bottom:16px"><label class="strong small" for="rp-l">Learner</label>
    <select class="select" id="rp-l" style="max-width:360px">${people.map(u => `<option value="${u.id}" ${u.id === uid ? 'selected' : ''}>${esc(u.name)}, ${esc(u.channel)}${u.active ? '' : ' (inactive)'}</option>`).join('')}</select></div><div id="rp-d">${loading('Loading learner report…')}</div>`;
  body.querySelector('#rp-l').addEventListener('change', (e) => { st.learner = Number(e.target.value); learner(body, ctx); });
  let r; try { r = await api(`/reports/learner/${uid}`); } catch (e) { body.querySelector('#rp-d').innerHTML = `<div class="callout bad">${esc(e.message)}</div>`; return; }
  if (ctx.stale() || st.learner !== uid || st.tab !== 'learner') return;
  const s = r.summary, m = r.metrics, g = r.integrity, flagged = g.violations || g.warnings_in_tests;
  body.querySelector('#rp-d').innerHTML = `
    <section class="section"><div class="person-head">${avatar(r.user.name, 'lg')}<div class="grow"><h2>${esc(r.user.name)}</h2>
      <div class="small muted">${esc(r.user.email)}, ${esc(r.user.enrollment_id || 'no enrolment ID')}, ${esc(r.user.channel)}, ${esc(r.user.branch || '—')}</div></div>
      ${s.passed ? tag('Passed', 'good') : s.tests_taken ? tag('Not yet passed', 'bad') : tag('No tests yet')}</div>
      <div class="stats" style="border-top:1px solid var(--line-2)">${stat(s.tests_taken, 'Tests taken')}${stat(`${s.best_score}%`, 'Best score', `${s.avg_score}% average`)}${stat(s.roleplay_calls, 'Practice calls')}${stat(`${s.videos_watched}/${s.videos_total}`, 'Videos watched')}</div></section>
    <div class="grid-2 mt-24">
      <section class="section"><div class="section-head"><div><h2>Skill scores</h2><p>Averaged over tests and practice calls</p></div></div>
        <div class="section-body">${bars([{ label: 'Product knowledge', value: m.product_knowledge }, { label: 'Persuasion', value: m.persuasion }, { label: 'Empathy', value: m.empathy }])}</div></section>
      <section class="section"><div class="section-head"><div><h2>Proctoring and integrity</h2><p>Tab switches and fullscreen exits during tests</p></div>${flagged ? tag('Review', 'bad') : tag('Clean', 'good')}</div>
        <div class="stats">${stat(g.violations, 'Violations')}${stat(g.warnings_in_tests, 'Warnings in tests', `${g.tests_with_warnings} test(s)`)}${stat(dur(g.avg_duration_seconds), 'Average time')}${stat(dur(g.fastest_duration_seconds), 'Fastest test')}</div></section>
    </div>
    <section class="section mt-24"><div class="section-head"><div><h2>${icon('spark', 16)} Personalized Recommendation</h2><p>Based on this learner's scores, topics and calls</p></div>
      <button class="btn btn-primary btn-sm" data-act="coach">Get Personalized Recommendation</button></div>
      <div class="section-body" id="rp-coach"><p class="small muted">Get a recommendation tailored to this learner.</p></div></section>
    ${r.topics.length ? `<section class="section mt-24"><div class="section-head"><div><h2>Accuracy by topic</h2><p>Weakest first</p></div></div>
      <div class="section-body">${bars(r.topics.slice(0, 10).map(x => ({ label: x.topic, value: x.accuracy, tip: `${x.topic}: ${x.accuracy}% correct over ${x.questions} question(s)` })))}</div></section>` : ''}
    <section class="section mt-24"><div class="section-head"><h2>Attempt history</h2></div>
      ${r.tests.length ? `<div class="table-wrap"><table class="tbl"><thead><tr><th>Test</th><th>Date</th><th>Score</th><th>Result</th><th>Time taken</th><th class="num">Warnings</th><th></th></tr></thead>
      <tbody>${r.tests.map(t => `<tr><td class="strong">${esc(t.title)}</td><td>${fmtDate(t.date)}</td><td>${Math.round(t.score_percent)}% <span class="sub">${t.earned_marks}/${t.max_marks} marks</span></td>
        <td>${status(t.status)}</td><td>${dur(t.duration_seconds)}${t.duration_limit_minutes ? `<span class="sub">of ${t.duration_limit_minutes} min</span>` : ''}</td>
        <td class="num">${t.proctor_warnings ? tag(String(t.proctor_warnings), 'bad') : '0'}</td><td class="actions"><button class="btn btn-sm" data-act="bd" data-id="${t.id}" aria-expanded="false">Questions</button></td></tr>
        <tr id="bd-${t.id}" hidden><td colspan="7" style="background:var(--sunken)">${breakdown(t)}</td></tr>`).join('')}</tbody></table></div>` : empty('No tests taken yet')}</section>
    ${r.calls.length ? `<section class="section mt-24"><div class="section-head"><h2>Practice calls</h2></div><div class="table-wrap"><table class="tbl">
      <thead><tr><th>Date</th><th class="num">Overall</th><th class="num">Product</th><th class="num">Persuasion</th><th class="num">Empathy</th><th>Customer verdict</th><th>Coach feedback</th></tr></thead>
      <tbody>${r.calls.map(c => `<tr><td>${fmtDate(c.date)}</td><td class="num strong">${Math.round(c.score_percent)}%</td><td class="num">${Math.round(c.product_knowledge || 0)}%</td><td class="num">${Math.round(c.persuasion || 0)}%</td><td class="num">${Math.round(c.empathy || 0)}%</td>
        <td>${esc(c.verdict)}</td><td style="max-width:380px" class="small">${esc(c.feedback)}</td></tr>`).join('')}</tbody></table></div></section>` : ''}`;
  actions(body, {
    bd: (b) => { const row = body.querySelector(`#bd-${b.dataset.id}`); row.hidden = !row.hidden; b.setAttribute('aria-expanded', String(!row.hidden)); b.textContent = row.hidden ? 'Questions' : 'Hide'; },
    coach: async (b) => {
      const box = body.querySelector('#rp-coach'); box.innerHTML = loading('Preparing the personalized recommendation…');
      try { const res = await busy(b, () => api(`/reports/learner/${uid}/coaching`, { method: 'POST' })); if (st.learner !== uid) return;
        box.innerHTML = `<div class="markdown">${md(res.advice)}</div>${res.source === 'offline' ? '<p class="small muted mt-12">The AI service is offline, so this recommendation was built from the learner\'s scores and weak topics.</p>' : ''}`; }
      catch (e) { box.innerHTML = `<div class="callout bad">${esc(e.message)}</div>`; }
    },
  });
}

function breakdown(t) {
  if (!t.questions.length) return '<p class="small muted">The questions for this attempt are no longer available.</p>';
  return `<ol class="answers-list">${t.questions.map(q => `<li class="${q.correct ? '' : 'miss'}"><span class="sr-only">${q.correct ? 'Correct' : 'Incorrect'}: </span>${esc(q.prompt)}
    <div class="a">Answered: ${esc(q.answer_given || '(blank)')}${!q.correct ? `. Expected: <span class="strong" style="color:var(--ink-2)">${esc(q.correct_answer || '—')}</span>` : ''}</div>
    ${q.explanation && !q.correct ? `<div class="a">${esc(q.explanation)}</div>` : ''}</li>`).join('')}</ol>`;
}
