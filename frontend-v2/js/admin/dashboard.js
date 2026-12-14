// Admin Dashboard: how learners are doing (headline numbers, where each learner is, skills, what they miss),
// then what needs attention and recent attempts. The bar on top narrows the whole page to one or more
// channels and/or sales campaigns (a learner shows if they are in any of the ones picked).
import { S, api, esc, icon, avatar, status, meter, pct, empty, fmtDate, channels, allQuestions, videoPackages, videoBody, videoState,
  attemptPassed, assessmentById, userById, parseJSON, actions, drawer, toast, busy, confirmBox, loading } from '../core.js';
import { refresh } from '../app.js';
import { openLearnerReport } from './reports.js';

const splitCh = (v) => String(v || 'HSBC').split(/[,;]/).map(s => s.trim());
const ratio = (a, b) => (b ? Math.round((a / b) * 100) : 0);
// What the dashboard shows: nothing picked means All. Kept while the admin moves between pages.
const sel = window.__v2dashSel ||= { channels: [], teams: [] };

export async function render(root, ctx) {
  const d = S.data;
  const teams = d.teams || [];
  // Drop picks for channels or campaigns that no longer exist
  sel.channels = sel.channels.filter(c => channels().includes(c));
  sel.teams = sel.teams.filter(id => teams.some(t => t.id === id));
  const all = !sel.channels.length && !sel.teams.length;
  const allLearners = d.users.filter(u => u.role === 'sales' && u.active !== 0);
  const learners = all ? allLearners : allLearners.filter(u => sel.channels.includes(u.channel || 'HSBC')
    || (u.team_ids || []).some(id => sel.teams.includes(id)));
  const ids = new Set(learners.map(u => u.id));
  // Content and tests follow the channels in view: those picked, plus the channels of the campaigns' learners
  const inView = new Set([...sel.channels, ...learners.map(u => u.channel || 'HSBC')]);
  const chOk = (v) => all || splitCh(v).some(c => inView.has(c) || c === 'All' || c === 'Global');
  const scope = all ? 'all channels and campaigns' : [...sel.channels, ...teams.filter(t => sel.teams.includes(t.id)).map(t => t.name)].join(', ');

  root.innerHTML = filterBar(teams) + loading('Loading the dashboard…');
  let ex = null;
  // FUTURE: the filter is turned into learner ids here and sent in the URL, which gets long with many
  // learners. /reports/executive could take ?channels=&teams= and resolve the learners itself.
  try { ex = await api(all ? '/reports/executive' : `/reports/executive?user_ids=${[...ids].join(',')}`); } catch { /* the local figures below still render */ }
  if (ctx.stale()) return;

  const vids = videoPackages().filter(v => chOk(d.policies.find(x => x.id === v.policy_id)?.channel));
  const vidsPending = vids.filter(v => v.status !== 'Approved');
  // Only videos whose render failed or whose file is gone; ones still rendering are not a problem
  const vidsBroken = vids.filter(v => videoState(v) === 'missing');
  const vidsUnrendered = vids.filter(v => videoState(v) === 'unrendered');
  const qs = allQuestions().filter(q => chOk(q.channel));
  const qPending = qs.filter(q => (q.review_status || 'Pending Review') === 'Pending Review');
  const tests = d.assessments.filter(t => all || chOk(t.channel || 'HSBC') || [].concat(parseJSON(t.user_ids || '[]', []) || []).some(id => ids.has(id)));
  const attempts = all ? d.attempts : d.attempts.filter(a => ids.has(a.user_id));
  const testAttempts = attempts.filter(a => a.attempt_type === 'assessment');
  const passedIds = new Set(testAttempts.filter(attemptPassed).map(a => a.user_id));
  const attemptedIds = new Set(testAttempts.map(a => a.user_id));
  const unreached = tests.filter(t => !reach(t));
  const t = ex?.totals || {};
  const avgScore = t.avg_score ?? (testAttempts.length ? testAttempts.reduce((s, a) => s + (a.score_percent || 0), 0) / testAttempts.length : 0);
  const flagged = learners.filter(u => u.cheat_count > 0);

  // Where each learner is in the programme, furthest stage reached.
  const watched = new Set((d.user_progress || []).filter(p => p.progress_type === 'video_watched').map(p => p.user_id));
  const leadCallers = new Set(attempts.filter(a => a.attempt_type === 'lead_roleplay').map(a => a.user_id));
  const stageOf = (u) => leadCallers.has(u.id) && passedIds.has(u.id) ? 4 : passedIds.has(u.id) ? 3 : attemptedIds.has(u.id) ? 2 : watched.has(u.id) || leadCallers.has(u.id) ? 1 : 0;
  const STAGES = ['Not started', 'Started videos or practice calls', 'Taking tests, not passed yet', 'Passed, not yet on leads', 'Working on leads'];
  const byStage = STAGES.map((label, i) => ({ label, people: learners.filter(u => stageOf(u) === i) }));
  const maxStage = Math.max(1, ...byStage.map(s => s.people.length));

  const weak = (ex?.weak_topics || []).slice(0, 6);
  const maxMiss = Math.max(1, ...weak.map(w => w.misses));
  const hard = (ex?.top_failed_questions || []).slice(0, 4);
  const skills = ex?.skills && Object.values(ex.skills).some(v => v) ? ex.skills : null;  // no scores yet: say so, not 0%

  const attention = [
    vidsPending.length && { icon: 'video', text: `${vidsPending.length} training video${vidsPending.length > 1 ? 's' : ''} waiting for approval`, href: 'videos' },
    vidsBroken.length && { icon: 'refresh', text: `${vidsBroken.length} video${vidsBroken.length > 1 ? 's' : ''} failed to render; re-render before learners can watch`, href: 'videos' },
    vidsUnrendered.length && { icon: 'video', text: `${vidsUnrendered.length} video${vidsUnrendered.length > 1 ? 's have' : ' has'} a script but no rendered video yet`, href: 'videos' },
    qPending.length && { icon: 'question', text: `${qPending.length} question${qPending.length > 1 ? 's' : ''} pending review`, href: 'questions' },
    unreached.length && { icon: 'test', text: `${unreached.length} test${unreached.length > 1 ? 's are' : ' is'} not assigned to any learner`, href: 'tests' },
    ...flagged.map(u => ({ icon: 'flag', text: `${u.name} has ${u.cheat_count} proctoring violation${u.cheat_count > 1 ? 's' : ''}`, learner: u.id })),
  ].filter(Boolean);

  const recent = attempts.slice(0, 8).map(a => {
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

  root.innerHTML = filterBar(teams) + `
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
        <div class="section-head"><div><h2>Team skill averages</h2><p>Across all tests and practice calls${all ? '' : ` for ${esc(scope)}`}</p></div></div>
        <div class="section-body skills">${skills ? [['Product knowledge', skills.product_knowledge], ['Persuasion', skills.persuasion], ['Empathy', skills.empathy]].map(([l, s]) =>
          `<div class="skill"><div class="row"><span>${l}</span><b>${pct(s)}</b></div>${meter(s, s >= 65 ? 'good' : s >= 45 ? '' : 'bad')}</div>`).join('') : `<p class="small muted">${ex ? `No skill scores yet${all ? '' : ` for ${esc(scope)}`}.` : 'Skill averages are not available right now.'}</p>`}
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

    <div class="mt-24">
      <section class="section">
        <div class="section-head"><div><h2>Needs your attention</h2><p>${attention.length ? 'Open an item to act on it.' : 'Everything is up to date.'}</p></div></div>
        ${attention.length ? `<ul class="list">${attention.map(a => `
          <li class="is-clickable" ${a.learner ? `data-learner="${a.learner}"` : `data-href="${a.href}"`} tabindex="0" role="button">${icon(a.icon)}<span class="grow">${esc(a.text)}</span>${icon('chevR', 16)}</li>`).join('')}</ul>`
          : '<div class="empty"><p>No videos, questions or tests are waiting on you.</p></div>'}
      </section>
    </div>

    <section class="section mt-24">
      <div class="section-head"><div><h2>Recent attempts</h2><p>The latest results across ${esc(scope)}</p></div>
        <a class="btn btn-sm" href="#/admin/reports">Open Reports</a></div>
      ${recent ? `<div class="table-wrap"><table class="tbl"><thead><tr><th>Learner</th><th>Assessment</th><th>Score</th><th>Result</th></tr></thead><tbody>${recent}</tbody></table></div>`
        : empty('No attempts yet', all ? 'Results appear here once learners take a test.' : `No one in ${scope} has an attempt yet.`)}
    </section>`;

  const open = (el) => {
    if (el.dataset.learner) openLearnerReport(Number(el.dataset.learner));
    else if (el.dataset.href) location.hash = `#/admin/${el.dataset.href}`;
  };
  root.querySelectorAll('[data-learner], [data-href]').forEach(el => {
    el.addEventListener('click', () => open(el));
    el.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); open(el); } });
  });
  actions(root, {
    channels: () => openChannels(),
    // All clears the picks; a channel or campaign toggles on and off, and several can be on together
    pick: (el) => {
      const { ch, team } = el.dataset;
      if (ch) sel.channels = sel.channels.includes(ch) ? sel.channels.filter(c => c !== ch) : [...sel.channels, ch];
      else if (team) { const id = Number(team); sel.teams = sel.teams.includes(id) ? sel.teams.filter(t => t !== id) : [...sel.teams, id]; }
      else { sel.channels = []; sel.teams = []; }
      render(root, ctx);
    },
  });

  function reach(test) {
    const ids = parseJSON(test.user_ids || '[]', []);
    if (Array.isArray(ids) && ids.length) return true;
    const ch = test.channel || 'HSBC';
    return allLearners.some(u => ch === 'All' || ch === 'Global' || (u.channel || 'HSBC') === ch);
  }
}

// The bar on top of the dashboard: All, every channel, every sales campaign, and Manage channels.
function filterBar(teams) {
  const all = !sel.channels.length && !sel.teams.length;
  const chip = (label, attrs, on) => `<button class="chip${on ? ' on' : ''}" data-act="pick" ${attrs} aria-pressed="${on}">${esc(label)}</button>`;
  return `<section class="section dash-filter" aria-label="Show the dashboard for">
    <div class="dash-filter-row">
      <div class="chips">${chip('All', '', all)}</div>
      <div class="dash-filter-group"><span class="dash-filter-label">Channels</span><div class="chips">${channels().map(c => chip(c, `data-ch="${esc(c)}"`, sel.channels.includes(c))).join('')}</div></div>
      ${teams.length ? `<div class="dash-filter-group"><span class="dash-filter-label">Campaigns</span><div class="chips">${teams.map(t => chip(t.name, `data-team="${t.id}"`, sel.teams.includes(t.id))).join('')}</div></div>` : ''}
      <button class="btn btn-sm dash-filter-manage" data-act="channels">${icon('settings', 16)}Manage channels</button>
    </div></section>`;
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
