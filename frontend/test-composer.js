// ═══════════════════════════════════════════════════════════
//  Admin: Test Management + 4-step Test Composer
//  1 Details · 2 Questions · 3 Audience & window · 4 Review & publish
// ═══════════════════════════════════════════════════════════

const salesLearners = () => (App.data.users || []).filter(u => u.role === 'sales' && u.active);

function parseIds(raw) {
  try { const v = JSON.parse(raw || '[]'); return Array.isArray(v) ? v : []; } catch (e) { return []; }
}

// Learners who can see a test (mirrors isAssessmentForUser)
function testLearners(t) {
  return salesLearners().filter(u => window.isAssessmentForUser(t, u));
}

function testAudienceLabel(t) {
  const ids = parseIds(t.assigned_to_users);
  if (t.channel === 'All') return 'Everyone';
  if (t.channel === 'Global') return `${ids.length} learner${ids.length === 1 ? '' : 's'}`;
  return `${escHtml(t.channel || 'HSBC')} channel${ids.length ? ` + ${ids.length}` : ''}`;
}

function testLiveState(t) {
  const now = new Date();
  if (t.is_locked) return 'Locked';
  if (t.active_window_start && now < new Date(t.active_window_start)) return 'Upcoming';
  if (t.active_window_end && now > new Date(t.active_window_end)) return 'Closed';
  return 'Live';
}

// ── Test Management list ──────────────────────────────────
window._testFilter = window._testFilter || 'All';

function renderTestManagement() {
  const tests = [...(App.data.assessments || [])].sort((a, b) => b.id - a.id);
  const filter = window._testFilter;
  const shown = tests.filter(t => filter === 'All' || (filter === 'Specific learners' ? ['Global', 'All'].includes(t.channel) : t.channel === filter));
  const stateBadge = { Live: 'badge-green', Locked: 'badge-gray', Upcoming: 'badge-blue', Closed: 'badge-gray' };

  $('#main-content').innerHTML = `
    <div class="tm-head">
      <div class="tm-filters" role="tablist" aria-label="Filter tests">
        ${['All', ...CHANNELS, 'Specific learners'].map(c => `<button class="chip ${c === filter ? 'active' : ''}" role="tab" aria-selected="${c === filter}" onclick="window._testFilter='${escHtml(c)}'; renderTestManagement()">${escHtml(c)}</button>`).join('')}
      </div>
      <button class="btn btn-primary" onclick="openTestComposer()">+ Create Test</button>
    </div>
    <div class="card">
      <div class="card-body" style="padding:0">
        ${shown.length ? `<div class="table-wrap"><table class="data-table">
          <thead><tr><th>Test</th><th>Audience</th><th>Questions</th><th>Time</th><th>Pass mark</th><th>Window</th><th>State</th><th>Attempts</th><th>Actions</th></tr></thead>
          <tbody>${shown.map(t => {
            const state = testLiveState(t);
            const reach = testLearners(t).length;
            return `<tr>
              <td class="td-bold">${escHtml(t.title)}<div class="tm-sub">${escHtml(t.policy_names && t.policy_names !== '—' ? t.policy_names : '')}</div></td>
              <td>${testAudienceLabel(t)}<div class="tm-sub">${reach} learner${reach === 1 ? '' : 's'} can see it</div></td>
              <td>${t.question_count || 0}</td>
              <td>${t.duration_minutes || 60} min</td>
              <td>${passPercentFor(t)}%</td>
              <td class="tm-window">${t.active_window_start || t.active_window_end ? `${t.active_window_start ? fmtDate(t.active_window_start) : 'Now'} → ${t.active_window_end ? fmtDate(t.active_window_end) : '∞'}` : '<span class="tm-sub">Always</span>'}</td>
              <td><span class="badge ${stateBadge[state]}">${state}</span></td>
              <td>${(App.data.attempts || []).filter(x => x.attempt_type === 'assessment' && x.assessment_id === t.id).length}</td>
              <td><div class="td-actions tm-actions">
                <button class="btn btn-secondary btn-sm" onclick="openAssignTest(${t.id})">Assign</button>
                <button class="btn btn-ghost btn-sm" onclick="openTestSettings(${t.id})">${Icons.settings} Settings</button>
                <button class="btn btn-ghost btn-sm btn-icon" title="Delete test" aria-label="Delete test" onclick="deleteAssessment(${t.id})">${Icons.trash}</button>
              </div></td>
            </tr>`;
          }).join('')}</tbody></table></div>`
        : `<div class="empty-state" style="padding:40px"><div class="empty-icon">${Icons.test}</div><div class="empty-title">No tests here yet</div>
            <button class="btn btn-primary" style="margin-top:12px" onclick="openTestComposer()">Create a test</button></div>`}
      </div>
    </div>`;
}

window.deleteAssessment = async function(id) {
  if (!(await window.confirmAsync('Delete test', 'Delete this test? Learners will no longer see it.'))) return;
  try {
    await api(`/assessments/${id}`, { method: 'DELETE' });
    await loadData();
    renderTestManagement();
    toast('Test deleted', 'success');
  } catch (e) { toast('Delete failed: ' + e.message, 'error'); }
};

// ── Audience picker (shared by composer and Assign dialog) ─
function audienceDefaults(test) {
  if (!test) return { mode: 'channel', channel: CHANNELS[0], team_id: null, user_ids: new Set() };
  const ids = parseIds(test.assigned_to_users);
  if (test.channel === 'All') return { mode: 'all', channel: CHANNELS[0], team_id: null, user_ids: new Set() };
  if (test.channel === 'Global') return { mode: 'staff', channel: CHANNELS[0], team_id: null, user_ids: new Set(ids) };
  return { mode: 'channel', channel: test.channel || CHANNELS[0], team_id: null, user_ids: new Set() };
}

function audienceReach(aud) {
  const learners = salesLearners();
  if (aud.mode === 'all') return learners.length;
  if (aud.mode === 'channel') return learners.filter(u => u.channel === aud.channel).length;
  if (aud.mode === 'team') return learners.filter(u => (u.team_ids || []).includes(aud.team_id)).length;
  return aud.user_ids.size;
}

function audiencePickerHtml(aud, prefix) {
  const teams = App.data.teams || [];
  const learners = salesLearners();
  const modes = [
    ['channel', '', 'Whole channel'], ['team', '', 'Sales Campaign'], ['staff', '', 'Specific learners'], ['all', '', 'Everyone'],
  ];
  return `
    <div class="aud-modes" role="radiogroup" aria-label="Who should take this test?">
      ${modes.map(([m, icon, label]) => `
        <button type="button" role="radio" aria-checked="${aud.mode === m}" class="aud-mode ${aud.mode === m ? 'active' : ''}" onclick="${prefix}SetAudience({ mode: '${m}' })">
          ${label}</button>`).join('')}
    </div>
    <div class="aud-detail">
      ${aud.mode === 'channel' ? `<label class="form-label" for="aud-channel">Channel</label>
        <select class="form-select" id="aud-channel" onchange="${prefix}SetAudience({ channel: this.value })">${channelOptions(aud.channel)}</select>` : ''}
      ${aud.mode === 'team' ? (teams.length ? `<label class="form-label" for="aud-team">Sales Campaign</label>
        <select class="form-select" id="aud-team" onchange="${prefix}SetAudience({ team_id: parseInt(this.value) || null })">
          <option value="">Choose a sales campaign…</option>${teams.map(t => `<option value="${t.id}" ${t.id === aud.team_id ? 'selected' : ''}>${escHtml(t.name)}</option>`).join('')}
        </select>` : '<p class="form-hint">No sales campaigns yet. Create them in Sales Management.</p>') : ''}
      ${aud.mode === 'staff' ? `
        <input class="form-input" placeholder="Search learners…" oninput="filterAudienceList(this.value)" aria-label="Search learners">
        <div class="aud-list" id="aud-list">${learners.map(u => `
          <label class="aud-person" data-name="${escHtml((u.name + ' ' + u.email + ' ' + u.channel).toLowerCase())}">
            <input type="checkbox" ${aud.user_ids.has(u.id) ? 'checked' : ''} onchange="${prefix}ToggleLearner(${u.id}, this.checked)">
            <span><strong>${escHtml(u.name)}</strong><span class="tm-sub">${escHtml(u.email)} · ${escHtml(u.channel)}</span></span>
          </label>`).join('')}</div>` : ''}
      ${aud.mode === 'all' ? '<p class="form-hint">Every active learner in every channel will see this test.</p>' : ''}
      <div class="aud-reach">Visible to <strong>${audienceReach(aud)}</strong> learner${audienceReach(aud) === 1 ? '' : 's'}</div>
    </div>`;
}

function filterAudienceList(query) {
  const q = query.toLowerCase();
  $$('#aud-list .aud-person').forEach(el => { el.style.display = el.dataset.name.includes(q) ? '' : 'none'; });
}

function audiencePayload(aud) {
  if (aud.mode === 'all') return { channel: 'All' };
  if (aud.mode === 'channel') return { channel: aud.channel };
  if (aud.mode === 'team') return { team_id: aud.team_id };
  return { user_ids: [...aud.user_ids] };
}

function audienceError(aud) {
  if (aud.mode === 'team' && !aud.team_id) return 'Choose a sales campaign';
  if (aud.mode === 'staff' && !aud.user_ids.size) return 'Select at least one learner';
  if (!audienceReach(aud)) return 'Nobody is in this audience yet';
  return '';
}

// ── Assign an existing test ───────────────────────────────
function openAssignTest(id) {
  const test = App.data.assessments.find(t => t.id === id);
  if (!test) return;
  window._assignTest = { id, aud: audienceDefaults(test) };
  renderAssignTest();
}

function renderAssignTest() {
  const { id, aud } = window._assignTest;
  const test = App.data.assessments.find(t => t.id === id);
  openModal(`
    <div class="modal-head"><div class="modal-title">Assign “${escHtml(test.title)}”</div><button class="modal-close" onclick="closeModal()" aria-label="Close">×</button></div>
    <div class="modal-body">${audiencePickerHtml(aud, 'assign')}</div>
    <div class="modal-foot">
      <button class="btn btn-secondary" onclick="closeModal()">Cancel</button>
      <button class="btn btn-primary" id="assign-save" onclick="saveAssignTest()">Save assignment</button>
    </div>`, { size: 'lg' });
}

function assignSetAudience(changes) { Object.assign(window._assignTest.aud, changes); renderAssignTest(); }
function assignToggleLearner(uid, on) {
  const ids = window._assignTest.aud.user_ids;
  on ? ids.add(uid) : ids.delete(uid);
  const reach = $('.aud-reach');
  if (reach) reach.innerHTML = `Visible to <strong>${ids.size}</strong> learner${ids.size === 1 ? '' : 's'}`;
}

async function saveAssignTest() {
  const { id, aud } = window._assignTest;
  const err = audienceError(aud);
  if (err) { toast(err, 'error'); return; }
  setBusy($('#assign-save'), true, 'Saving…');
  try {
    await api(`/assessments/${id}/assign`, { method: 'PUT', body: JSON.stringify(audiencePayload(aud)) });
    await loadData();
    closeModal();
    renderTestManagement();
    toast(`Assigned — ${audienceReach(aud)} learner${audienceReach(aud) === 1 ? '' : 's'} can now see this test`, 'success');
  } catch (e) {
    toast('Assignment failed: ' + e.message, 'error');
    setBusy($('#assign-save'), false);
  }
}

// ── Settings for an existing test ─────────────────────────
const toLocalInput = (dt) => {
  if (!dt) return '';
  const d = new Date(dt);
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
};

function openTestSettings(id) {
  const t = App.data.assessments.find(x => x.id === id);
  if (!t) return;
  openModal(`
    <div class="modal-head"><div class="modal-title">${Icons.settings} Test settings</div><button class="modal-close" onclick="closeModal()" aria-label="Close">×</button></div>
    <div class="modal-body">
      <div class="form-group"><label class="form-label" for="ts-title">Title</label><input class="form-input" id="ts-title" value="${escHtml(t.title)}"></div>
      <div class="form-row">
        <div class="form-group"><label class="form-label" for="ts-duration">Time limit (minutes)</label><input class="form-input" id="ts-duration" type="number" min="5" max="240" value="${t.duration_minutes || 60}"></div>
        <div class="form-group"><label class="form-label" for="ts-pass">Pass mark (%)</label><input class="form-input" id="ts-pass" type="number" min="1" max="100" value="${passPercentFor(t)}"></div>
      </div>
      <div class="form-row">
        <div class="form-group"><label class="form-label" for="ts-start">Available from</label><input class="form-input" id="ts-start" type="datetime-local" value="${toLocalInput(t.active_window_start)}"><p class="form-hint">Blank = immediately</p></div>
        <div class="form-group"><label class="form-label" for="ts-end">Available until</label><input class="form-input" id="ts-end" type="datetime-local" value="${toLocalInput(t.active_window_end)}"><p class="form-hint">Blank = no end</p></div>
      </div>
      <label class="cc-check"><input type="checkbox" id="ts-locked" ${t.is_locked ? 'checked' : ''}> Locked — learners can see the test but cannot start it</label>
    </div>
    <div class="modal-foot">
      <button class="btn btn-secondary" onclick="closeModal()">Cancel</button>
      <button class="btn btn-primary" id="ts-save" onclick="saveTestSettings(${id})">Save</button>
    </div>`, { size: 'lg' });
}

async function saveTestSettings(id) {
  const start = $('#ts-start').value, end = $('#ts-end').value;
  if (start && end && new Date(end) <= new Date(start)) { toast('The end must be after the start', 'error'); return; }
  setBusy($('#ts-save'), true, 'Saving…');
  try {
    await api(`/assessments/${id}/window`, {
      method: 'PUT',
      body: JSON.stringify({
        title: $('#ts-title').value.trim() || undefined,
        duration_minutes: parseInt($('#ts-duration').value) || 60,
        pass_percent: parseFloat($('#ts-pass').value) || 70,
        active_window_start: start ? new Date(start).toISOString() : null,
        active_window_end: end ? new Date(end).toISOString() : null,
        is_locked: $('#ts-locked').checked ? 1 : 0,
      }),
    });
    await loadData();
    closeModal();
    renderTestManagement();
    toast('Test updated', 'success');
  } catch (e) {
    toast('Save failed: ' + e.message, 'error');
    setBusy($('#ts-save'), false);
  }
}

// ── Composer ──────────────────────────────────────────────
const COMPOSER_STEPS = ['Details', 'Questions', 'Audience & window', 'Review & publish'];

function openTestComposer(opts = {}) {
  const policies = activePolicies();
  const policyId = policies[0] ? policies[0].id : 0;
  window._composer = {
    step: 1,
    title: '',
    policy_id: policyId,
    channel: firstChannelOf(policyId),
    duration: 30,
    pass_percent: 70,
    max_marks: '',
    qids: new Set(),
    search: '',
    type: 'All',
    scopeAll: false,
    showGenerate: !!opts.generate,
    start: '', end: '', locked: false,
    aud: { mode: 'channel', channel: firstChannelOf(policyId), team_id: null, user_ids: new Set() },
  };
  renderComposer();
}

function composerQuestions() {
  const c = window._composer;
  return allBankQuestions().filter(q => q._status === 'Approved' &&
    (c.scopeAll || ((!c.policy_id || q._policyId === c.policy_id) && q._channel === c.channel)));
}

function composerSelected() {
  const byId = new Map(allBankQuestions().map(q => [q.qid, q]));
  return [...window._composer.qids].map(id => byId.get(id)).filter(Boolean);
}

function renderComposer() {
  const c = window._composer;
  const selected = composerSelected();
  const marks = selected.reduce((s, q) => s + (q.marks || (q._type === 'Scenario' ? 2 : 1)), 0);
  openModal(`
    <div class="modal-head">
      <div class="modal-title">Create a test</div>
      <button class="modal-close" onclick="closeModal()" aria-label="Close">×</button>
    </div>
    <ol class="stepper" aria-label="Steps">
      ${COMPOSER_STEPS.map((label, i) => `<li class="${i + 1 === c.step ? 'current' : i + 1 < c.step ? 'done' : ''}" ${i + 1 === c.step ? 'aria-current="step"' : ''}>
        <span class="stepper-num">${i + 1 < c.step ? '✓' : i + 1}</span> ${label}</li>`).join('')}
    </ol>
    <div class="modal-body composer-body" id="composer-body">${[composerStep1, composerStep2, composerStep3, composerStep4][c.step - 1]()}</div>
    <div class="modal-foot composer-foot">
      <span class="composer-summary">${selected.length} question${selected.length === 1 ? '' : 's'} · ${marks} mark${marks === 1 ? '' : 's'}</span>
      ${c.step > 1 ? '<button class="btn btn-secondary" onclick="composerGo(-1)">Back</button>' : '<button class="btn btn-secondary" onclick="closeModal()">Cancel</button>'}
      ${c.step < 4 ? '<button class="btn btn-primary" onclick="composerGo(1)">Next</button>'
                   : '<button class="btn btn-primary" id="composer-publish" onclick="publishComposedTest()">Publish Assessment</button>'}
    </div>`, { size: 'full', disableBackdropClose: true });
}

function composerStep1() {
  const c = window._composer;
  return `
    <div class="composer-narrow">
      <div class="form-group"><label class="form-label" for="cp-title">Test title <span class="required">*</span></label>
        <input class="form-input" id="cp-title" value="${escHtml(c.title)}" placeholder="e.g. Promise4Wealth — Product Knowledge Check" oninput="window._composer.title=this.value"></div>
      <div class="form-row">
        <div class="form-group"><label class="form-label" for="cp-policy">Product / Policy</label>
          <select class="form-select" id="cp-policy" onchange="composerSetPolicy(parseInt(this.value))">${policyOptions(c.policy_id, { allowGeneral: true })}</select></div>
        <div class="form-group"><label class="form-label" for="cp-channel">Channel</label>
          <select class="form-select" id="cp-channel" onchange="window._composer.channel=this.value; window._composer.aud.channel=this.value">${channelOptions(c.channel)}</select>
          <p class="form-hint">Questions are picked from this channel's bank.</p></div>
      </div>
      <div class="form-row">
        <div class="form-group"><label class="form-label" for="cp-duration">Time limit (minutes)</label>
          <input class="form-input" id="cp-duration" type="number" min="5" max="240" value="${c.duration}" oninput="window._composer.duration=parseInt(this.value)||30"></div>
        <div class="form-group"><label class="form-label" for="cp-pass">Pass mark (%)</label>
          <input class="form-input" id="cp-pass" type="number" min="1" max="100" value="${c.pass_percent}" oninput="window._composer.pass_percent=parseFloat(this.value)||70"></div>
        <div class="form-group"><label class="form-label" for="cp-max">Max marks</label>
          <input class="form-input" id="cp-max" type="number" min="1" value="${c.max_marks}" placeholder="Auto" oninput="window._composer.max_marks=this.value">
          <p class="form-hint">Blank = total of question marks</p></div>
      </div>
    </div>`;
}

function composerSetPolicy(id) {
  Object.assign(window._composer, { policy_id: id || 0 });
  if (id) {
    window._composer.channel = firstChannelOf(id);
    window._composer.aud.channel = window._composer.channel;
    $('#cp-channel').value = window._composer.channel;
  }
}

function composerStep2() {
  const c = window._composer;
  const pool = composerQuestions();
  const search = c.search.toLowerCase();
  const shown = pool.filter(q => (c.type === 'All' || q._type === c.type) && (!search || (q.prompt || '').toLowerCase().includes(search)));
  return `
    <div class="composer-q">
      <div class="composer-q-tools">
        <div class="qb-search"><span aria-hidden="true" style="color:var(--gray-400)">${Icons.search}</span><input class="form-input" id="cp-search" style="padding-left:36px" placeholder="Search approved questions…" value="${escHtml(c.search)}" oninput="composerSearch(this.value)" aria-label="Search questions"></div>
        <select class="form-select" aria-label="Question type" onchange="window._composer.type=this.value; renderComposerList()">
          <option value="All">All types</option>${Object.entries(QB_TYPE_LABEL).map(([v, l]) => `<option value="${v}" ${v === c.type ? 'selected' : ''}>${l}</option>`).join('')}
        </select>
        <label class="cc-check"><input type="checkbox" ${c.scopeAll ? 'checked' : ''} onchange="window._composer.scopeAll=this.checked; renderComposer()"> All products &amp; channels</label>
        <div class="composer-auto">
          <button class="btn btn-secondary btn-sm" onclick="composerAutoSelect(10)">Auto-select 10</button>
          <button class="btn btn-secondary btn-sm" onclick="composerAutoSelect(20)">Auto-select 20</button>
          <button class="btn btn-ghost btn-sm" onclick="window._composer.qids.clear(); renderComposer()">Clear</button>
          <button class="btn btn-primary btn-sm" onclick="window._composer.showGenerate=!window._composer.showGenerate; renderComposer()">${Icons.sparkles} Generate fresh</button>
        </div>
      </div>
      ${c.showGenerate ? `
        <div class="composer-generate">
          <div class="form-row">
            <div class="form-group"><label class="form-label" for="cg-count">New questions</label><input class="form-input" id="cg-count" type="number" min="1" max="30" value="10"></div>
            <div class="form-group"><label class="form-label" for="cg-difficulty">Difficulty</label>
              <select class="form-select" id="cg-difficulty">${['Easy', 'Medium', 'Hard', 'Mixed'].map(d => `<option ${d === 'Medium' ? 'selected' : ''}>${d}</option>`).join('')}</select></div>
            <div class="form-group"><span class="form-label">Types</span><div class="cc-checks">
              <label class="cc-check"><input type="checkbox" class="cg-type" value="MCQ" checked> MCQ</label>
              <label class="cc-check"><input type="checkbox" class="cg-type" value="TrueFalse"> True/False</label>
              <label class="cc-check"><input type="checkbox" class="cg-type" value="Scenario"> Scenario</label></div></div>
          </div>
          <p class="form-hint">Generated for ${c.policy_id ? escHtml((App.data.policies.find(p => p.id === c.policy_id) || {}).title || '') : 'general concepts'} · ${escHtml(c.channel)}. They are approved and added to this test; you can still edit them in Question Validation.</p>
          <button class="btn btn-primary btn-sm" id="cg-btn" onclick="composerGenerate()">${Icons.sparkles} Generate &amp; add</button>
        </div>` : ''}
      <div class="composer-list" id="composer-list">${composerListHtml(shown)}</div>
    </div>`;
}

function composerListHtml(shown) {
  const c = window._composer;
  if (!shown.length) {
    return `<div class="empty-state" style="padding:40px"><div class="empty-title">No approved questions here</div>
      <div class="empty-subtitle">Approve questions in Question Validation, tick “All products &amp; channels”, or generate fresh ones.</div></div>`;
  }
  return shown.map(q => `
    <label class="composer-item ${c.qids.has(q.qid) ? 'selected' : ''}">
      <input type="checkbox" ${c.qids.has(q.qid) ? 'checked' : ''} onchange="composerToggle('${q.qid}', this.checked)">
      <span class="composer-item-body">
        <span class="qb-meta"><span class="q-type-tag ${q._type === 'Scenario' ? 'scenario' : 'mcq'}">${QB_TYPE_LABEL[q._type]}</span>
          ${q.difficulty ? `<span class="chip chip-static">${escHtml(q.difficulty)}</span>` : ''}
          <span class="qb-marks">${q.marks || (q._type === 'Scenario' ? 2 : 1)}m</span>
          ${c.scopeAll ? `<span class="chip chip-static">${escHtml(q._product)} · ${escHtml(q._channel)}</span>` : ''}</span>
        <span class="composer-item-prompt">${escHtml(q.prompt)}</span>
      </span>
    </label>`).join('');
}

function renderComposerList() {
  const c = window._composer;
  const search = c.search.toLowerCase();
  const shown = composerQuestions().filter(q => (c.type === 'All' || q._type === c.type) && (!search || (q.prompt || '').toLowerCase().includes(search)));
  $('#composer-list').innerHTML = composerListHtml(shown);
  updateComposerSummary();
}

let _composerSearchTimer;
function composerSearch(value) {
  window._composer.search = value;
  clearTimeout(_composerSearchTimer);
  _composerSearchTimer = setTimeout(renderComposerList, 150);
}

function updateComposerSummary() {
  const selected = composerSelected();
  const marks = selected.reduce((s, q) => s + (q.marks || (q._type === 'Scenario' ? 2 : 1)), 0);
  const el = $('.composer-summary');
  if (el) el.textContent = `${selected.length} question${selected.length === 1 ? '' : 's'} · ${marks} mark${marks === 1 ? '' : 's'}`;
}

function composerToggle(qid, on) {
  on ? window._composer.qids.add(qid) : window._composer.qids.delete(qid);
  renderComposerList();
}

// Random pick that keeps a mix of question types
function composerAutoSelect(n) {
  const c = window._composer;
  const pool = composerQuestions().filter(q => !c.qids.has(q.qid));
  if (!pool.length) { toast('No more approved questions to add', 'warning'); return; }
  const shuffle = arr => arr.map(v => [Math.random(), v]).sort((a, b) => a[0] - b[0]).map(x => x[1]);
  const scen = shuffle(pool.filter(q => q._type === 'Scenario'));
  const choice = shuffle(pool.filter(q => q._type !== 'Scenario'));
  const wantScen = Math.min(scen.length, Math.round(n * 0.3));
  const picks = [...scen.slice(0, wantScen), ...choice.slice(0, n - wantScen)];
  if (picks.length < n) picks.push(...scen.slice(wantScen, wantScen + (n - picks.length)));
  picks.forEach(q => c.qids.add(q.qid));
  toast(`Added ${picks.length} question${picks.length === 1 ? '' : 's'}${picks.length < n ? ' (all that were available)' : ''}`, 'success');
  renderComposer();
}

async function composerGenerate() {
  const c = window._composer;
  const types = [...$$('.cg-type:checked')].map(cb => cb.value);
  if (!types.length) { toast('Pick at least one type', 'error'); return; }
  const btn = $('#cg-btn');
  setBusy(btn, true, 'Generating…');
  try {
    const res = await api('/questions/generate-batch', {
      method: 'POST',
      body: JSON.stringify({ policy_id: c.policy_id || 0, channel: c.channel, count: parseInt($('#cg-count').value) || 10,
                             types, difficulty: $('#cg-difficulty').value }),
    });
    const qids = res.questions.map(q => q.qid);
    await api('/question-bank/bulk-update', { method: 'POST', body: JSON.stringify({ qids, review_status: 'Approved' }) });
    await loadData();
    qids.forEach(id => c.qids.add(id));
    c.showGenerate = false;
    toast(`${qids.length} new questions added to this test`, 'success');
    renderComposer();
  } catch (e) {
    toast(e.message, 'error');
    setBusy(btn, false);
  }
}

function composerStep3() {
  const c = window._composer;
  return `
    <div class="composer-narrow">
      <h3 class="composer-h">Who should take it?</h3>
      ${audiencePickerHtml(c.aud, 'composer')}
      <h3 class="composer-h">When is it available?</h3>
      <div class="form-row">
        <div class="form-group"><label class="form-label" for="cp-start">Available from</label>
          <input class="form-input" id="cp-start" type="datetime-local" value="${c.start}" onchange="window._composer.start=this.value"><p class="form-hint">Blank = immediately</p></div>
        <div class="form-group"><label class="form-label" for="cp-end">Available until</label>
          <input class="form-input" id="cp-end" type="datetime-local" value="${c.end}" onchange="window._composer.end=this.value"><p class="form-hint">Blank = no end date</p></div>
      </div>
      <label class="cc-check"><input type="checkbox" ${c.locked ? 'checked' : ''} onchange="window._composer.locked=this.checked"> Publish locked — learners see it but can't start until you unlock it</label>
    </div>`;
}

function composerSetAudience(changes) { Object.assign(window._composer.aud, changes); renderComposer(); }
function composerToggleLearner(uid, on) {
  const ids = window._composer.aud.user_ids;
  on ? ids.add(uid) : ids.delete(uid);
  const reach = $('.aud-reach');
  if (reach) reach.innerHTML = `Visible to <strong>${ids.size}</strong> learner${ids.size === 1 ? '' : 's'}`;
}

function composerStep4() {
  const c = window._composer;
  const selected = composerSelected();
  const marks = selected.reduce((s, q) => s + (q.marks || (q._type === 'Scenario' ? 2 : 1)), 0);
  const maxMarks = parseInt(c.max_marks) || marks;
  const policy = (App.data.policies || []).find(p => p.id === c.policy_id);
  const audience = { all: 'Everyone', channel: `${c.aud.channel} channel`, team: ((App.data.teams || []).find(t => t.id === c.aud.team_id) || {}).name || 'Sales Campaign', staff: `${c.aud.user_ids.size} selected learner(s)` }[c.aud.mode];
  const rows = [
    ['Title', escHtml(c.title)],
    ['Product', escHtml(policy ? policy.title : 'General')],
    ['Questions', `${selected.length} (${selected.filter(q => q._type !== 'Scenario').length} objective, ${selected.filter(q => q._type === 'Scenario').length} scenario)`],
    ['Marks', `${maxMarks} total · pass at ${c.pass_percent}% (${Math.ceil(maxMarks * c.pass_percent / 100)} marks)`],
    ['Time limit', `${c.duration} minutes`],
    ['Audience', `${escHtml(audience)} — ${audienceReach(c.aud)} learner(s)`],
    ['Window', c.start || c.end ? `${c.start ? fmtDate(c.start) : 'Now'} → ${c.end ? fmtDate(c.end) : 'no end'}` : 'Always available'],
    ['Status on publish', c.locked ? 'Locked' : 'Live'],
  ];
  return `
    <div class="composer-narrow">
      <dl class="review-list">${rows.map(([k, v]) => `<dt>${k}</dt><dd>${v}</dd>`).join('')}</dl>
      <details class="cc-details"><summary>Question list</summary>
        <ol class="review-questions">${selected.map(q => `<li>${escHtml(q.prompt)}</li>`).join('')}</ol></details>
    </div>`;
}

function composerError(step) {
  const c = window._composer;
  if (step === 1) {
    if (!c.title.trim()) return 'Give the test a title';
    if (c.pass_percent < 1 || c.pass_percent > 100) return 'Pass mark must be between 1 and 100';
  }
  if (step === 2 && !c.qids.size) return 'Select at least one question';
  if (step === 3) {
    const err = audienceError(c.aud);
    if (err) return err;
    if (c.start && c.end && new Date(c.end) <= new Date(c.start)) return 'The end must be after the start';
  }
  return '';
}

function composerGo(delta) {
  const c = window._composer;
  if (delta > 0) {
    const err = composerError(c.step);
    if (err) { toast(err, 'error'); return; }
  }
  c.step = Math.max(1, Math.min(4, c.step + delta));
  renderComposer();
}

async function publishComposedTest() {
  const c = window._composer;
  for (const step of [1, 2, 3]) {
    const err = composerError(step);
    if (err) { c.step = step; renderComposer(); toast(err, 'error'); return; }
  }
  const aud = audiencePayload(c.aud);
  const payload = {
    title: c.title.trim(),
    policy_id: c.policy_id || null,
    channel: aud.channel || 'Global',
    team_id: aud.team_id || null,
    assigned_users: aud.user_ids || null,
    qids: [...c.qids],
    duration_minutes: c.duration,
    pass_percent: c.pass_percent,
    max_marks: parseInt(c.max_marks) || null,
    active_window_start: c.start ? new Date(c.start).toISOString() : null,
    active_window_end: c.end ? new Date(c.end).toISOString() : null,
    is_locked: c.locked ? 1 : 0,
  };
  setBusy($('#composer-publish'), true, 'Publishing…');
  try {
    await api('/tests/compose', { method: 'POST', body: JSON.stringify(payload) });
    await loadData();
    closeModal();
    toast(`Published — ${audienceReach(c.aud)} learner(s) can see “${c.title.trim()}”`, 'success');
    renderAdmin('tests');
  } catch (e) {
    toast('Publish failed: ' + e.message, 'error');
    setBusy($('#composer-publish'), false);
  }
}
