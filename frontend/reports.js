// ═══════════════════════════════════════════════════════════
//  Admin: Reports — Overview · Executive AI report · Learner deep dive
// ═══════════════════════════════════════════════════════════

window._reportTab = window._reportTab || 'overview';
window._reportLearner = window._reportLearner || null;

function renderReports(tab) {
  if (tab) window._reportTab = tab;
  const active = window._reportTab;
  const tabs = [['overview', 'Overview'], ['executive', 'Executive AI Report'], ['learner', 'Learner Deep Dive']];
  $('#main-content').innerHTML = `
    <div class="rpt-tabs" role="tablist" aria-label="Report views">
      ${tabs.map(([id, label]) => `<button role="tab" aria-selected="${id === active}" class="rpt-tab ${id === active ? 'active' : ''}" onclick="renderReports('${id}')">${label}</button>`).join('')}
    </div>
    <div id="reports-body"></div>`;
  ({ overview: renderReportsOverview, executive: renderExecutiveReport, learner: renderLearnerDeepDive }[active])();
}

function openLearnerReport(userId) {
  window._reportLearner = userId;
  window._reportTab = 'learner';
  renderAdmin('reports');
}

// Horizontal magnitude bars: one hue, value as text, hover tooltip on each bar
function barRows(rows, { max = 100, unit = '%', empty = 'No data yet.' } = {}) {
  if (!rows.length) return `<p class="form-hint">${empty}</p>`;
  return `<div class="bar-chart">${rows.map(r => {
    const pct = Math.max(0, Math.min(100, (r.value / (max || 1)) * 100));
    return `<div class="bar-row" title="${escHtml(r.tip || `${r.label}: ${r.value}${unit}`)}">
      <span class="bar-label">${escHtml(r.label)}</span>
      <span class="bar-track"><span class="bar-fill" style="width:${pct}%"></span></span>
      <span class="bar-value">${r.value}${unit}</span>
    </div>`;
  }).join('')}</div>`;
}

function statTile(value, label, sub = '') {
  return `<div class="rpt-tile"><div class="rpt-tile-value">${value}</div><div class="rpt-tile-label">${label}</div>${sub ? `<div class="rpt-tile-sub">${sub}</div>` : ''}</div>`;
}

function loadingBlock(text) {
  return `<div class="rpt-loading"><span class="spinner"></span> ${text}</div>`;
}

const fmtDuration = (secs) => secs == null ? '—' : `${Math.floor(secs / 60)}m ${String(secs % 60).padStart(2, '0')}s`;

// ── Executive report ──────────────────────────────────────
async function renderExecutiveReport() {
  const body = $('#reports-body');
  body.innerHTML = loadingBlock('Building the executive report…');
  let r;
  try {
    r = await api('/reports/executive');
  } catch (e) {
    body.innerHTML = `<div class="info-box rose">${Icons.alert} ${escHtml(e.message)}</div>`;
    return;
  }
  const t = r.totals;
  const passRate = t.attempted ? Math.round((100 * t.passed) / t.attempted) : 0;
  body.innerHTML = `
    <div class="rpt-tiles">
      ${statTile(t.learners, 'Active learners')}
      ${statTile(`${t.attempted}`, 'Took a test', `${t.learners ? Math.round(100 * t.attempted / t.learners) : 0}% of learners`)}
      ${statTile(`${passRate}%`, 'Pass rate', `${t.passed} of ${t.attempted} passed`)}
      ${statTile(`${t.avg_score}%`, 'Average score', `${t.attempts} attempts`)}
      ${statTile(t.roleplay_calls, 'Practice calls')}
      ${statTile(t.flagged_learners, 'Integrity flags', 'learners with violations')}
    </div>

    <div class="card rpt-ai">
      <div class="card-header"><div><div class="card-title">${Icons.sparkles} AI summary of knowledge gaps</div>
        <div class="card-subtitle">Written from the numbers on this page</div></div>
        <button class="btn btn-primary btn-sm" id="exec-ai-btn" onclick="loadExecutiveSummary()">Generate summary</button></div>
      <div class="card-body" id="exec-ai"><p class="form-hint">Click “Generate summary” for a management-ready readout.</p></div>
    </div>

    <div class="rpt-grid">
      <div class="card"><div class="card-header"><div><div class="card-title">Pass rate by channel</div>
        <div class="card-subtitle">Share of learners who took a test and passed at least one</div></div></div>
        <div class="card-body">
          ${barRows(r.channels.map(c => ({ label: c.channel, value: c.pass_rate, tip: `${c.channel}: ${c.passed} of ${c.attempted} passed (${c.pass_rate}%)` })), { empty: 'No channel has test attempts yet.' })}
          <details class="cc-details"><summary>Channel table</summary>
            <div class="table-wrap"><table class="data-table"><thead><tr><th>Channel</th><th>Learners</th><th>Attempted</th><th>Passed</th><th>Pass rate</th><th>Avg best score</th><th>Violations</th></tr></thead>
            <tbody>${r.channels.map(c => `<tr><td class="td-bold">${escHtml(c.channel)}</td><td>${c.learners}</td><td>${c.attempted}</td><td>${c.passed}</td><td>${c.pass_rate}%</td><td>${c.avg_best_score}%</td><td>${c.violations}</td></tr>`).join('')}</tbody></table></div>
          </details>
        </div></div>
      <div class="card"><div class="card-header"><div><div class="card-title">Team skill averages</div>
        <div class="card-subtitle">Across tests and practice calls</div></div></div>
        <div class="card-body">${barRows([
          { label: 'Product knowledge', value: r.skills.product_knowledge },
          { label: 'Persuasion', value: r.skills.persuasion },
          { label: 'Empathy', value: r.skills.empathy },
        ])}
        ${r.weak_topics.length ? `<div class="cc-section-title" style="margin-top:20px">Most-missed topics</div>
          <div class="rpt-chips">${r.weak_topics.map(w => `<span class="chip chip-static">${escHtml(w.topic)} <strong>${w.misses}</strong></span>`).join('')}</div>` : ''}
        </div></div>
    </div>

    <div class="card"><div class="card-header"><div><div class="card-title">Top failed questions</div>
      <div class="card-subtitle">Highest share of wrong answers across all attempts</div></div></div>
      <div class="card-body" style="padding:0">${r.top_failed_questions.length ? `<div class="table-wrap"><table class="data-table">
        <thead><tr><th>Question</th><th>Topic</th><th>Test</th><th>Wrong</th><th>Fail rate</th></tr></thead>
        <tbody>${r.top_failed_questions.map(q => `<tr><td class="rpt-q">${escHtml(q.prompt)}</td><td>${escHtml(q.topic)}</td><td>${escHtml(q.test)}</td><td>${q.wrong}/${q.attempts}</td><td><strong>${q.fail_rate}%</strong></td></tr>`).join('')}</tbody>
      </table></div>` : '<div class="empty-state" style="padding:30px"><div class="empty-subtitle">No graded attempts yet.</div></div>'}</div>
    </div>

    ${r.tests.length ? `<div class="card"><div class="card-header"><div class="card-title">Tests by pass rate</div></div>
      <div class="card-body" style="padding:0"><div class="table-wrap"><table class="data-table">
        <thead><tr><th>Test</th><th>Audience</th><th>Attempts</th><th>Average score</th><th>Pass rate</th></tr></thead>
        <tbody>${r.tests.map(x => `<tr><td class="td-bold">${escHtml(x.title)}</td><td>${escHtml(x.channel)}</td><td>${x.attempts}</td><td>${x.avg_score}%</td><td>${x.pass_rate}%</td></tr>`).join('')}</tbody>
      </table></div></div></div>` : ''}`;
}

async function loadExecutiveSummary() {
  const btn = $('#exec-ai-btn');
  setBusy(btn, true, 'Writing…');
  $('#exec-ai').innerHTML = loadingBlock('Analysing the training data…');
  try {
    const res = await api('/reports/executive/ai-summary', { method: 'POST' });
    $('#exec-ai').innerHTML = `<div class="rpt-md">${parseMd(res.summary)}</div>
      ${res.source === 'offline' ? '<p class="rpt-note">The AI service is offline, so this summary was assembled directly from the report figures.</p>' : ''}`;
  } catch (e) {
    $('#exec-ai').innerHTML = `<div class="info-box rose">${Icons.alert} ${escHtml(e.message)}</div>`;
  } finally {
    setBusy(btn, false);
  }
}

// ── Learner deep dive ─────────────────────────────────────
async function renderLearnerDeepDive() {
  const body = $('#reports-body');
  const learners = (App.data.users || []).filter(u => u.role === 'sales').sort((a, b) => a.name.localeCompare(b.name));
  if (!learners.length) { body.innerHTML = '<div class="empty-state"><div class="empty-title">No learners yet</div></div>'; return; }
  const uid = window._reportLearner && learners.some(u => u.id === window._reportLearner) ? window._reportLearner : learners[0].id;
  window._reportLearner = uid;
  body.innerHTML = `
    <div class="rpt-picker">
      <label class="form-label" for="rpt-learner">Learner</label>
      <select class="form-select" id="rpt-learner" onchange="window._reportLearner=parseInt(this.value); renderLearnerDeepDive()">
        ${learners.map(u => `<option value="${u.id}" ${u.id === uid ? 'selected' : ''}>${escHtml(u.name)} — ${escHtml(u.channel)}${u.active ? '' : ' (inactive)'}</option>`).join('')}
      </select>
    </div>
    <div id="learner-report">${loadingBlock('Loading learner report…')}</div>`;
  let r;
  try {
    r = await api(`/reports/learner/${uid}`);
  } catch (e) {
    $('#learner-report').innerHTML = `<div class="info-box rose">${Icons.alert} ${escHtml(e.message)}</div>`;
    return;
  }
  if (window._reportLearner !== uid) return; // a newer selection is loading
  const s = r.summary, m = r.metrics, g = r.integrity;
  $('#learner-report').innerHTML = `
    <div class="rpt-person">
      <div class="rpt-avatar" aria-hidden="true">${escHtml(r.user.name.charAt(0))}</div>
      <div><div class="rpt-name">${escHtml(r.user.name)}</div>
        <div class="tm-sub">${escHtml(r.user.email)} · ${escHtml(r.user.enrollment_id || 'No ID')} · ${escHtml(r.user.channel)} · ${escHtml(r.user.branch || '—')}</div></div>
      ${s.passed ? statusBadge('Passed') : s.tests_taken ? statusBadge('Fail', 'Not yet passed') : '<span class="badge badge-gray">No tests yet</span>'}
    </div>

    <div class="rpt-grid">
      <div class="card"><div class="card-header"><div><div class="card-title">Skill scores</div>
        <div class="card-subtitle">Averaged over tests and practice calls</div></div></div>
        <div class="card-body">${barRows([
          { label: 'Product knowledge', value: m.product_knowledge },
          { label: 'Persuasion', value: m.persuasion },
          { label: 'Empathy', value: m.empathy },
        ])}</div></div>
      <div class="card"><div class="card-header"><div class="card-title">Progress</div></div>
        <div class="card-body rpt-mini-tiles">
          ${statTile(s.tests_taken, 'Tests taken')}
          ${statTile(`${s.best_score}%`, 'Best score', `avg ${s.avg_score}%`)}
          ${statTile(s.roleplay_calls, 'Practice calls')}
          ${statTile(`${s.videos_watched}/${s.videos_total}`, 'Videos watched')}
        </div></div>
    </div>

    <div class="card ${g.violations || g.warnings_in_tests ? 'rpt-flag' : ''}"><div class="card-header"><div><div class="card-title">Proctoring &amp; integrity</div>
      <div class="card-subtitle">Tab switches and fullscreen exits during tests</div></div>
      ${g.violations || g.warnings_in_tests ? `<span class="badge badge-rose">${Icons.alert} Review</span>` : '<span class="badge badge-green">Clean</span>'}</div>
      <div class="card-body rpt-mini-tiles">
        ${statTile(g.violations, 'Recorded violations')}
        ${statTile(g.warnings_in_tests, 'Warnings in tests', `${g.tests_with_warnings} test(s) affected`)}
        ${statTile(fmtDuration(g.avg_duration_seconds), 'Average test time')}
        ${statTile(fmtDuration(g.fastest_duration_seconds), 'Fastest test')}
      </div></div>

    <div class="card rpt-ai">
      <div class="card-header"><div><div class="card-title">${Icons.sparkles} Personalised coaching</div>
        <div class="card-subtitle">Based on this learner's scores, topics and calls</div></div>
        <button class="btn btn-primary btn-sm" id="coach-btn" onclick="loadLearnerCoaching(${uid})">Generate coaching</button></div>
      <div class="card-body" id="coach-body"><p class="form-hint">Click “Generate coaching” for tailored advice.</p></div>
    </div>

    ${r.topics.length ? `<div class="card"><div class="card-header"><div><div class="card-title">Accuracy by topic</div>
      <div class="card-subtitle">Weakest first</div></div></div>
      <div class="card-body">${barRows(r.topics.slice(0, 10).map(x => ({ label: x.topic, value: x.accuracy, tip: `${x.topic}: ${x.accuracy}% correct over ${x.questions} question(s)` })))}</div></div>` : ''}

    <div class="card"><div class="card-header"><div class="card-title">Attempt history</div></div>
      <div class="card-body" style="padding:0">${r.tests.length ? `<div class="table-wrap"><table class="data-table">
        <thead><tr><th>Test</th><th>Date</th><th>Score</th><th>Result</th><th>Time taken</th><th>Warnings</th><th></th></tr></thead>
        <tbody>${r.tests.map(t => `
          <tr>
            <td class="td-bold">${escHtml(t.title)}</td><td>${fmtDate(t.date)}</td>
            <td>${Math.round(t.score_percent)}% <span class="tm-sub">${t.earned_marks}/${t.max_marks}</span></td>
            <td>${statusBadge(t.status)}</td>
            <td>${fmtDuration(t.duration_seconds)}${t.duration_limit_minutes ? `<span class="tm-sub"> of ${t.duration_limit_minutes}m</span>` : ''}</td>
            <td>${t.proctor_warnings ? `<span class="badge badge-rose">${t.proctor_warnings}</span>` : '0'}</td>
            <td><button class="btn btn-ghost btn-sm" aria-expanded="false" onclick="toggleAttemptBreakdown(${t.id}, this)">Questions</button></td>
          </tr>
          <tr class="rpt-breakdown" id="bd-${t.id}" hidden><td colspan="7">${attemptBreakdownHtml(t)}</td></tr>`).join('')}
        </tbody></table></div>` : '<div class="empty-state" style="padding:30px"><div class="empty-subtitle">No tests taken yet.</div></div>'}</div></div>

    ${r.calls.length ? `<div class="card"><div class="card-header"><div class="card-title">Practice calls</div></div>
      <div class="card-body" style="padding:0"><div class="table-wrap"><table class="data-table">
        <thead><tr><th>Date</th><th>Overall</th><th>Product</th><th>Persuasion</th><th>Empathy</th><th>Customer verdict</th><th>Coach feedback</th></tr></thead>
        <tbody>${r.calls.map(c => `<tr><td>${fmtDate(c.date)}</td><td><strong>${Math.round(c.score_percent)}%</strong></td>
          <td>${Math.round(c.product_knowledge || 0)}%</td><td>${Math.round(c.persuasion || 0)}%</td><td>${Math.round(c.empathy || 0)}%</td>
          <td>${escHtml(c.verdict)}</td><td class="rpt-q">${escHtml(c.feedback)}</td></tr>`).join('')}</tbody>
      </table></div></div></div>` : ''}`;
}

function attemptBreakdownHtml(t) {
  if (!t.questions.length) return '<p class="form-hint">The questions for this attempt are no longer available.</p>';
  return `<ol class="rpt-qlist">${t.questions.map(q => `
    <li class="${q.correct ? 'ok' : 'miss'}">
      <div class="rpt-qhead"><span aria-label="${q.correct ? 'Correct' : 'Incorrect'}">${q.correct ? '✓' : '✕'}</span> ${escHtml(q.prompt)}</div>
      <div class="rpt-qanswers"><span><span class="qb-label">Answered</span> ${escHtml(q.answer_given || '— (blank)')}</span>
        ${!q.correct ? `<span><span class="qb-label">Expected</span> ${escHtml(q.correct_answer || '—')}</span>` : ''}</div>
      ${q.explanation && !q.correct ? `<div class="qb-explanation"><span class="qb-label">Why</span> ${escHtml(q.explanation)}</div>` : ''}
    </li>`).join('')}</ol>`;
}

function toggleAttemptBreakdown(id, btn) {
  const row = $(`#bd-${id}`);
  row.hidden = !row.hidden;
  btn.setAttribute('aria-expanded', String(!row.hidden));
  btn.textContent = row.hidden ? 'Questions' : 'Hide';
}

async function loadLearnerCoaching(uid) {
  const btn = $('#coach-btn');
  setBusy(btn, true, 'Writing…');
  $('#coach-body').innerHTML = loadingBlock('Preparing coaching advice…');
  try {
    const res = await api(`/reports/learner/${uid}/coaching`, { method: 'POST' });
    if (window._reportLearner !== uid) return;
    $('#coach-body').innerHTML = `<div class="rpt-md">${parseMd(res.advice)}</div>
      ${res.source === 'offline' ? '<p class="rpt-note">The AI service is offline, so this advice was assembled from the learner\'s scores and weak topics.</p>' : ''}`;
  } catch (e) {
    $('#coach-body').innerHTML = `<div class="info-box rose">${Icons.alert} ${escHtml(e.message)}</div>`;
  } finally {
    setBusy(btn, false);
  }
}
