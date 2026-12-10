// Admin Dashboard: how learners are doing (headline numbers, where each learner is, skills, what they miss),
// then channels with a details drawer, what needs attention, and recent attempts.
import { S, api, esc, icon, avatar, status, meter, pct, empty, fmtDate, channels, allQuestions, videoPackages, videoBody,
  attemptPassed, assessmentById, userById, testStateAdmin, parseJSON, actions, drawer, toast, busy, confirmBox, loading } from '../core.js';
import { refresh } from '../app.js';
import { openLearnerReport } from './reports.js';

const splitCh = (v) => String(v || 'HSBC').split(/[,;]/).map(s => s.trim());
const ratio = (a, b) => (b ? Math.round((a / b) * 100) : 0);

export async function render(root, ctx) {
  root.innerHTML = loading('Loading the dashboard…');
  let ex = null;
  try { ex = await api('/reports/executive'); } catch { /* the local figures below still render */ }
  if (ctx.stale()) return;

  const d = S.data;
  const learners = d.users.filter(u => u.role === 'sales' && u.active !== 0);
  const vids = videoPackages();
  const vidsPending = vids.filter(v => v.status !== 'Approved');
  const vidsBroken = vids.filter(v => v.video_missing || videoBody(v).render_status === 'Failed');
  const qs = allQuestions();
  const qApproved = qs.filter(q => q.review_status === 'Approved');
  const qPending = qs.filter(q => (q.review_status || 'Pending Review') === 'Pending Review');
  const tests = d.assessments;
  const testAttempts = d.attempts.filter(a => a.attempt_type === 'assessment');
  const passedIds = new Set(testAttempts.filter(attemptPassed).map(a => a.user_id));
  const attemptedIds = new Set(testAttempts.map(a => a.user_id));
  const unreached = tests.filter(t => !reach(t));
  const t = ex?.totals || {};
  const avgScore = t.avg_score ?? (testAttempts.length ? testAttempts.reduce((s, a) => s + (a.score_percent || 0), 0) / testAttempts.length : 0);
  const flagged = learners.filter(u => u.cheat_count > 0);

  // Where each learner is in the programme, furthest stage reached.
  const watched = new Set((d.user_progress || []).filter(p => p.progress_type === 'video_watched').map(p => p.user_id));
  const leadCallers = new Set(d.attempts.filter(a => a.attempt_type === 'lead_roleplay').map(a => a.user_id));
  const stageOf = (u) => leadCallers.has(u.id) && passedIds.has(u.id) ? 4 : passedIds.has(u.id) ? 3 : attemptedIds.has(u.id) ? 2 : watched.has(u.id) || leadCallers.has(u.id) ? 1 : 0;
  const STAGES = ['Not started', 'Started videos or practice calls', 'Taking tests, not passed yet', 'Passed, not yet on leads', 'Working on leads'];
  const byStage = STAGES.map((label, i) => ({ label, people: learners.filter(u => stageOf(u) === i) }));
  const maxStage = Math.max(1, ...byStage.map(s => s.people.length));

  const weak = (ex?.weak_topics || []).slice(0, 6);
  const maxMiss = Math.max(1, ...weak.map(w => w.misses));
  const hard = (ex?.top_failed_questions || []).slice(0, 4);
  const skills = ex?.skills;

  const attention = [
    vidsPending.length && { icon: 'video', text: `${vidsPending.length} training video${vidsPending.length > 1 ? 's' : ''} waiting for approval`, href: 'videos' },
    vidsBroken.length && { icon: 'refresh', text: `${vidsBroken.length} video${vidsBroken.length > 1 ? 's' : ''} need re-rendering before learners can watch`, href: 'videos' },
    qPending.length && { icon: 'question', text: `${qPending.length} question${qPending.length > 1 ? 's' : ''} pending review`, href: 'questions' },
    unreached.length && { icon: 'test', text: `${unreached.length} test${unreached.length > 1 ? 's are' : ' is'} not assigned to any learner`, href: 'tests' },
    ...flagged.map(u => ({ icon: 'flag', text: `${u.name} has ${u.cheat_count} proctoring violation${u.cheat_count > 1 ? 's' : ''}`, learner: u.id })),
  ].filter(Boolean);

  const exCh = Object.fromEntries((ex?.channels || []).map(c => [c.channel, c]));
  const chRows = channels().map(ch => {
    const inCh = learners.filter(u => (u.channel || 'HSBC') === ch);
    const passed = inCh.filter(u => passedIds.has(u.id)).length;
    const chVids = vids.filter(v => splitCh(d.policies.find(x => x.id === v.policy_id)?.channel).includes(ch));
    return `<tr class="is-clickable" data-ch="${esc(ch)}" tabindex="0" role="button" aria-label="Open ${esc(ch)} channel details">
      <td><span class="strong">${esc(ch)}</span></td>
      <td class="num">${inCh.length}</td>
      <td class="num">${chVids.filter(v => v.status === 'Approved').length} / ${chVids.length}</td>
      <td class="num">${exCh[ch] ? pct(exCh[ch].avg_best_score) : '—'}</td>
      <td><div class="score"><b>${inCh.length ? pct(ratio(passed, inCh.length)) : '—'}</b>${meter(ratio(passed, inCh.length), 'good')}</div></td>
      <td class="num">${icon('chevR', 16)}</td></tr>`;
  }).join('');

  const recent = d.attempts.slice(0, 8).map(a => {
    const u = userById(a.user_id), isTest = (a.attempt_type || 'assessment') === 'assessment';
    const test = isTest ? assessmentById(a.assessment_id) : null, ok = isTest && attemptPassed(a);
    // practice calls have no pass mark: show their score, not "Passed" / "Not passed"
    const label = isTest ? (test ? test.title : 'Assessment') : a.attempt_type === 'roleplay_scenario' ? 'Roleplay call' : 'Lead call rehearsal';
    return `<tr>
      <td><div class="person">${avatar(u?.name)}<span class="name">${esc(u?.name || 'Unknown')}</span></div></td>
      <td>${esc(label)}<span class="sub">${fmtDate(a.created_at)}</span></td>
      <td><div class="score"><b>${pct(a.score_percent, 1)}</b>${meter(a.score_percent, isTest ? (ok ? 'good' : 'bad') : a.score_percent >= 65 ? 'good' : a.score_percent < 45 ? 'bad' : '')}</div></td>
      <td>${isTest ? status(ok ? 'Passed' : 'Not passed') : '<span class="tag plain">Practice call</span>'}</td></tr>`;
  }).join('');

  root.innerHTML = `
    <section class="section"><div class="stats">
      <div class="stat"><div class="v">${learners.length}</div><div class="l">Active learners</div><div class="small muted mt-8">${attemptedIds.size} have taken a test</div></div>
      <div class="stat"><div class="v">${pct(ratio(passedIds.size, learners.length))}</div><div class="l">Learners passed a test</div><div class="small muted mt-8">${passedIds.size} of ${learners.length}</div></div>
      <div class="stat"><div class="v">${pct(avgScore, 1)}</div><div class="l">Average test score</div><div class="small muted mt-8">across ${t.attempts ?? testAttempts.length} attempts</div></div>
      <div class="stat"><div class="v">${t.roleplay_calls ?? '—'}</div><div class="l">Practice calls scored</div><div class="small muted mt-8">Roleplay and lead rehearsals</div></div>
      <div class="stat"><div class="v" style="color:${flagged.length ? 'var(--red)' : 'inherit'}">${flagged.length}</div><div class="l">Learners with violations</div><div class="small muted mt-8">${flagged.length ? 'Review in Reports' : 'No proctoring issues'}</div></div>
    </div></section>

    <div class="grid-2 mt-24">
      <section class="section">
        <div class="section-head"><div><h2>Where learners are</h2><p>Each learner counted once, at the furthest stage they reached</p></div></div>
        <div class="section-body"><ul class="stage-list">${byStage.map(s => `
          <li><div class="row between"><span>${esc(s.label)}</span><b class="strong">${s.people.length}</b></div>
            <div class="stage-bar"><span style="width:${(s.people.length / maxStage) * 100}%"></span></div>
            ${s.people.length ? `<div class="chips mt-8">${s.people.map(u => `<button class="chip is-clickable" data-learner="${u.id}" title="Open ${esc(u.name)}'s report">${esc(u.name)}</button>`).join('')}</div>` : ''}</li>`).join('')}</ul></div>
      </section>
      <section class="section">
        <div class="section-head"><div><h2>Team skill averages</h2><p>Across all tests and practice calls</p></div></div>
        <div class="section-body skills">${skills ? [['Product knowledge', skills.product_knowledge], ['Persuasion', skills.persuasion], ['Empathy', skills.empathy]].map(([l, s]) =>
          `<div class="skill"><div class="row"><span>${l}</span><b>${pct(s)}</b></div>${meter(s, s >= 65 ? 'good' : s >= 45 ? '' : 'bad')}</div>`).join('') : '<p class="small muted">Skill averages are not available right now.</p>'}
          <p class="small muted mt-16">${skills ? `The lowest is ${[['product knowledge', skills.product_knowledge], ['persuasion', skills.persuasion], ['empathy', skills.empathy]].sort((a, b) => a[1] - b[1])[0][0]}. Consider a roleplay scenario that practises it.` : ''}</p></div>
      </section>
    </div>

    <div class="grid-2 mt-24">
      <section class="section">
        <div class="section-head"><div><h2>Topics learners miss most</h2><p>Times each topic appeared as a weak area in test feedback</p></div></div>
        <div class="section-body">${weak.length ? `<ul class="stage-list">${weak.map(w => `<li><div class="row between"><span>${esc(w.topic)}</span><b class="strong">${w.misses}</b></div>
          <div class="stage-bar"><span style="width:${(w.misses / maxMiss) * 100}%"></span></div></li>`).join('')}</ul>` : '<p class="small muted">No weak topics recorded yet.</p>'}</div>
      </section>
      <section class="section">
        <div class="section-head"><div><h2>Hardest questions</h2><p>Highest share of wrong answers</p></div><a class="btn btn-sm" href="#/admin/questions">Question Validation</a></div>
        ${hard.length ? `<ul class="list">${hard.map(q => `<li style="align-items:flex-start"><div class="grow"><div class="title" style="font-weight:500">${esc(q.prompt.length > 140 ? `${q.prompt.slice(0, 140)}…` : q.prompt)}</div>
          <div class="meta">${esc(q.test || '')}${q.topic ? `, ${esc(q.topic)}` : ''}. ${q.wrong} of ${q.attempts} answered wrongly.</div></div><b class="strong" style="color:var(--red)">${pct(q.fail_rate)}</b></li>`).join('')}</ul>`
          : '<div class="section-body"><p class="small muted">No answered questions yet.</p></div>'}
      </section>
    </div>

    <div class="split mt-24">
      <section class="section">
        <div class="section-head"><div><h2>Channels</h2><p>Open a channel for its learners, products and tests</p></div>
          <button class="btn btn-sm" data-act="channels">${icon('settings', 16)}Manage channels</button></div>
        <div class="table-wrap"><table class="tbl">
          <thead><tr><th>Channel</th><th class="num">Learners</th><th class="num">Videos approved</th><th class="num">Avg best score</th><th>Learners passed</th><th class="num"><span class="sr-only">Open</span></th></tr></thead>
          <tbody>${chRows}</tbody></table></div>
      </section>
      <section class="section">
        <div class="section-head"><div><h2>Needs your attention</h2><p>${attention.length ? 'Open an item to act on it.' : 'Everything is up to date.'}</p></div></div>
        ${attention.length ? `<ul class="list">${attention.map(a => `
          <li class="is-clickable" ${a.learner ? `data-learner="${a.learner}"` : `data-href="${a.href}"`} tabindex="0" role="button">${icon(a.icon)}<span class="grow">${esc(a.text)}</span>${icon('chevR', 16)}</li>`).join('')}</ul>`
          : '<div class="empty"><p>No videos, questions or tests are waiting on you.</p></div>'}
      </section>
    </div>

    <section class="section mt-24">
      <div class="section-head"><div><h2>Recent attempts</h2><p>The latest results across all channels</p></div>
        <a class="btn btn-sm" href="#/admin/reports">Open Reports</a></div>
      ${recent ? `<div class="table-wrap"><table class="tbl"><thead><tr><th>Learner</th><th>Assessment</th><th>Score</th><th>Result</th></tr></thead><tbody>${recent}</tbody></table></div>`
        : empty('No attempts yet', 'Results appear here once learners take a test.')}
    </section>`;

  const open = (el) => {
    if (el.dataset.ch) openChannel(el.dataset.ch, { learners, passedIds, testAttempts, qApproved, vids, exCh });
    else if (el.dataset.learner) openLearnerReport(Number(el.dataset.learner));
    else if (el.dataset.href) location.hash = `#/admin/${el.dataset.href}`;
  };
  root.querySelectorAll('[data-ch], [data-learner], [data-href]').forEach(el => {
    el.addEventListener('click', () => open(el));
    el.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); open(el); } });
  });
  actions(root, { channels: () => openChannels() });

  function reach(test) {
    const ids = parseJSON(test.assigned_to_users || '[]', []);
    if (Array.isArray(ids) && ids.length) return true;
    const ch = test.channel || 'HSBC';
    return learners.some(u => ch === 'All' || ch === 'Global' || (u.channel || 'HSBC') === ch);
  }
}

// One channel: its learners and their best scores, the products and videos tagged with it, and the tests it receives.
function openChannel(ch, { learners, passedIds, testAttempts, qApproved, vids, exCh }) {
  const d = S.data;
  const inCh = learners.filter(u => (u.channel || 'HSBC') === ch);
  const best = (uid) => { const xs = testAttempts.filter(a => a.user_id === uid); return xs.length ? Math.max(...xs.map(a => a.score_percent || 0)) : null; };
  const products = d.policies.filter(p => !p.is_archived && splitCh(p.channel).includes(ch));
  const chTests = d.assessments.filter(t => [ch, 'All', 'Global'].includes(t.channel || 'HSBC'));
  const qCount = qApproved.filter(q => splitCh(q.channel).includes(ch)).length;
  const e = exCh[ch];
  const h = drawer({
    title: `${ch} channel`, sub: 'Learners, content and tests for this channel', wide: true,
    body: `
      <div class="stats" style="border:1px solid var(--line);border-radius:var(--r-section)">
        <div class="stat"><div class="v">${inCh.length}</div><div class="l">Learners</div></div>
        <div class="stat"><div class="v">${inCh.filter(u => passedIds.has(u.id)).length}</div><div class="l">Passed a test</div></div>
        <div class="stat"><div class="v">${e ? pct(e.avg_best_score) : '—'}</div><div class="l">Average best score</div></div>
        <div class="stat"><div class="v">${qCount}</div><div class="l">Approved questions</div></div></div>

      <h3 class="strong mt-24" style="font-size:15px">Learners</h3>
      ${inCh.length ? `<div class="table-wrap mt-8" style="border:1px solid var(--line);border-radius:var(--r-section)"><table class="tbl"><thead><tr><th>Learner</th><th>Best test score</th><th>Status</th><th class="num"></th></tr></thead><tbody>
        ${inCh.map(u => { const b = best(u.id); return `<tr><td><div class="person">${avatar(u.name)}<span class="name">${esc(u.name)}<span class="sub">${esc(u.region || u.email || '')}</span></span></div></td>
          <td>${b == null ? '<span class="muted">No attempts</span>' : `<div class="score"><b>${pct(b)}</b>${meter(b, passedIds.has(u.id) ? 'good' : 'bad')}</div>`}</td>
          <td>${status(passedIds.has(u.id) ? 'Passed' : b == null ? 'Not started' : 'Not passed')}</td>
          <td class="actions"><button class="btn btn-sm" data-act="report" data-id="${u.id}">Report</button></td></tr>`; }).join('')}</tbody></table></div>`
        : '<p class="small muted mt-8">No learners in this channel yet. Add them in User Management.</p>'}

      <h3 class="strong mt-24" style="font-size:15px">Products and training videos</h3>
      ${products.length ? `<ul class="list mt-8" style="border:1px solid var(--line);border-radius:var(--r-section)">${products.map(p => { const pv = vids.filter(v => v.policy_id === p.id);
        return `<li><div class="grow"><div class="title">${esc(p.title)}</div><div class="meta">${esc(p.product_type || '')}</div></div><span class="small">${pv.filter(v => v.status === 'Approved').length} of ${pv.length} modules approved</span></li>`; }).join('')}</ul>`
        : '<p class="small muted mt-8">No products are tagged with this channel.</p>'}

      <h3 class="strong mt-24" style="font-size:15px">Tests this channel receives</h3>
      ${chTests.length ? `<ul class="list mt-8" style="border:1px solid var(--line);border-radius:var(--r-section)">${chTests.map(t => { const s = testStateAdmin(t); const n = testAttempts.filter(a => a.assessment_id === t.id && inCh.some(u => u.id === a.user_id)).length;
        return `<li><div class="grow"><div class="title">${esc(t.title)}</div><div class="meta">${t.channel === ch ? 'This channel only' : 'All channels'}. ${n} attempt${n === 1 ? '' : 's'} from this channel.</div></div>${status(s.label)}</li>`; }).join('')}</ul>`
        : '<p class="small muted mt-8">No tests target this channel.</p>'}`,
    foot: '<button class="btn" data-act="manage">Manage channels</button><button class="btn btn-primary" data-close>Close</button>',
  });
  actions(h.el, {
    report: (b) => { h.close(); openLearnerReport(Number(b.dataset.id)); },
    manage: () => { h.close(); openChannels(); },
  });
}

// Add or remove sales channels (same /channels calls as v1).
export function openChannels() {
  const listHtml = () => `<ul class="list" style="border:1px solid var(--line);border-radius:var(--r-section)">${channels().map(c => `
    <li><span class="grow strong">${esc(c)}</span><button class="btn btn-sm btn-danger" data-act="del" data-ch="${esc(c)}">Remove</button></li>`).join('')}</ul>`;
  const h = drawer({
    title: 'Manage channels',
    sub: 'Channels decide which learners see which videos, questions and tests.',
    body: `<div id="ch-list">${listHtml()}</div>
      <form class="row mt-16" id="ch-form"><input class="input" id="ch-name" placeholder="New channel name" style="flex:1"><button class="btn btn-primary">Add channel</button></form>`,
  });
  h.el.querySelector('#ch-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const name = h.el.querySelector('#ch-name').value.trim();
    if (!name) return;
    await busy(e.submitter, () => api('/channels', { method: 'POST', body: { name } }));
    toast(`Channel "${name}" added`, 'good');
    h.close(); refresh();
  });
  actions(h.el, {
    del: async (b) => {
      const ch = b.dataset.ch;
      if (!(await confirmBox({ title: `Remove the ${ch} channel?`, text: 'Learners and content tagged with it keep the tag, but it no longer appears in channel lists.', ok: 'Remove channel', danger: true }))) return;
      await busy(b, () => api(`/channels/${encodeURIComponent(ch)}`, { method: 'DELETE' }));
      toast(`Channel "${ch}" removed`, 'good');
      h.close(); refresh();
    },
  });
}
