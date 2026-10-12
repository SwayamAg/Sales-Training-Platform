// ═══════════════════════════════════════════════════════════
//  Admin: Question Bank — review & approval
//  Inline approve / reject / quick edit, bulk actions, filters
// ═══════════════════════════════════════════════════════════

const QB_PAGE = 40;
const QB_STATUSES = [
  { id: 'Needs Review', label: 'Pending Review', badge: 'badge-amber' },
  { id: 'Approved', label: 'Approved', badge: 'badge-green' },
  { id: 'Rejected', label: 'Rejected', badge: 'badge-rose' },
];

window._qb = window._qb || { status: 'Needs Review', channel: 'All', policy: 'All', type: 'All', search: '', limit: QB_PAGE, selected: new Set(), editing: null };

function openQuestionBank(filters = {}) {
  Object.assign(window._qb, { limit: QB_PAGE, selected: new Set(), editing: null }, filters);
  renderAdmin('questions');
}

const qbStatusOf = (q) => (q.review_status === 'Approved' || q.review_status === 'Rejected') ? q.review_status : 'Needs Review';
const qbTypeOf = (q) => q.format === 'TrueFalse' ? 'TrueFalse' : ((q.question_type || q.type) === 'MCQ' ? 'MCQ' : 'Scenario');
const QB_TYPE_LABEL = { MCQ: 'MCQ', TrueFalse: 'True/False', Scenario: 'Scenario' };

// Every question in every bank, with the channel it is shown under
function allBankQuestions() {
  const policies = Object.fromEntries((App.data.policies || []).map(p => [p.id, p]));
  const out = [];
  (App.data.assets || []).forEach(asset => {
    if (asset.asset_type !== 'question_bank') return;
    let qs = [];
    try { qs = JSON.parse(asset.body || '[]'); } catch (e) {}
    const policy = policies[asset.policy_id];
    qs.forEach(q => {
      if (!q.qid) return;
      out.push({
        ...q,
        _channel: q.channel || (policy ? (policy.channel || 'HSBC').split(',')[0].trim() : 'HSBC'),
        _policyId: asset.policy_id || 0,
        _product: q.policy_title || (policy ? policy.title : 'General'),
        _status: qbStatusOf(q),
        _type: qbTypeOf(q),
      });
    });
  });
  return out;
}

// Apply a change to questions in App.data without reloading the whole bootstrap
function updateLocalQuestions(qids, mutate) {
  const wanted = new Set(qids);
  (App.data.assets || []).forEach(asset => {
    if (asset.asset_type !== 'question_bank') return;
    let qs;
    try { qs = JSON.parse(asset.body || '[]'); } catch (e) { return; }
    let changed = false;
    const next = [];
    qs.forEach(q => {
      if (!wanted.has(q.qid)) { next.push(q); return; }
      changed = true;
      const result = mutate(q);
      if (result !== null) next.push(result || q);
    });
    if (changed) asset.body = JSON.stringify(next);
  });
}

function qbFiltered(all) {
  const f = window._qb;
  const search = f.search.trim().toLowerCase();
  return all.filter(q =>
    (f.status === 'All' || q._status === f.status) &&
    (f.channel === 'All' || q._channel === f.channel) &&
    (f.policy === 'All' || String(q._policyId) === String(f.policy)) &&
    (f.type === 'All' || q._type === f.type) &&
    (!search || (q.prompt || '').toLowerCase().includes(search) || (q.topic || '').toLowerCase().includes(search)));
}

function renderQuestionBank() {
  const f = window._qb;
  const all = allBankQuestions();
  const scoped = all.filter(q => (f.channel === 'All' || q._channel === f.channel) &&
                                 (f.policy === 'All' || String(q._policyId) === String(f.policy)));
  const counts = Object.fromEntries(QB_STATUSES.map(s => [s.id, scoped.filter(q => q._status === s.id).length]));
  const products = [...new Map(all.map(q => [q._policyId, q._product])).entries()];

  $('#main-content').innerHTML = `
    <div class="qb-status-tabs" role="tablist" aria-label="Review status">
      ${QB_STATUSES.map(s => `
        <button role="tab" aria-selected="${f.status === s.id}" class="qb-status-tab ${f.status === s.id ? 'active' : ''}" onclick="qbSet({ status: '${s.id}' })">
          <span class="badge ${s.badge}">${counts[s.id]}</span> ${s.label}</button>`).join('')}
      <button role="tab" aria-selected="${f.status === 'All'}" class="qb-status-tab ${f.status === 'All' ? 'active' : ''}" onclick="qbSet({ status: 'All' })">
        <span class="badge badge-gray">${scoped.length}</span> All</button>
      <button class="btn btn-primary btn-sm qb-new" onclick="renderAdmin('upload')">+ Generate Questions</button>
    </div>

    <div class="card">
      <div class="qb-filters">
        <div class="qb-search">
          <span aria-hidden="true" style="color:var(--gray-400)">${Icons.search}</span>
          <input class="form-input" id="qb-search" style="padding-left:36px" placeholder="Search question text or topic…" value="${escHtml(f.search)}" oninput="qbSearch(this.value)" aria-label="Search questions">
        </div>
        <select class="form-select" aria-label="Channel" onchange="qbSet({ channel: this.value })">
          <option value="All">All channels</option>${CHANNELS.map(c => `<option ${c === f.channel ? 'selected' : ''}>${escHtml(c)}</option>`).join('')}
        </select>
        <select class="form-select" aria-label="Product" onchange="qbSet({ policy: this.value })">
          <option value="All">All products</option>${products.map(([id, title]) => `<option value="${id}" ${String(id) === String(f.policy) ? 'selected' : ''}>${escHtml(title)}</option>`).join('')}
        </select>
        <select class="form-select" aria-label="Question type" onchange="qbSet({ type: this.value })">
          <option value="All">All types</option>${Object.entries(QB_TYPE_LABEL).map(([v, l]) => `<option value="${v}" ${v === f.type ? 'selected' : ''}>${l}</option>`).join('')}
        </select>
      </div>
      <div class="qb-toolbar" id="qb-toolbar"></div>
      <div id="qb-list" class="qb-list"></div>
    </div>`;
  renderQbList();
}

function qbSet(changes) {
  Object.assign(window._qb, changes, { limit: QB_PAGE, selected: new Set(), editing: null });
  renderQuestionBank();
}

let _qbSearchTimer;
function qbSearch(value) {
  window._qb.search = value;
  window._qb.limit = QB_PAGE;
  clearTimeout(_qbSearchTimer);
  _qbSearchTimer = setTimeout(renderQbList, 150);
}

function renderQbList() {
  const f = window._qb;
  const rows = qbFiltered(allBankQuestions());
  const visible = rows.slice(0, f.limit);
  const visibleIds = visible.map(q => q.qid);
  f.selected = new Set([...f.selected].filter(id => rows.some(q => q.qid === id)));
  const n = f.selected.size;
  const allChecked = visible.length > 0 && visibleIds.every(id => f.selected.has(id));

  $('#qb-toolbar').innerHTML = `
    <label class="qb-select-all"><input type="checkbox" ${allChecked ? 'checked' : ''} onchange="qbSelectAll(this.checked)" aria-label="Select all shown"> Select all shown</label>
    <span class="qb-count">${n ? `<strong>${n}</strong> selected` : `${rows.length} question${rows.length === 1 ? '' : 's'}`}</span>
    <div class="qb-bulk">
      <button class="btn btn-success btn-sm" ${n ? '' : 'disabled'} onclick="qbBulkReview('Approved')">${Icons.check} Approve (${n})</button>
      <button class="btn btn-secondary btn-sm qb-reject" ${n ? '' : 'disabled'} onclick="qbBulkReview('Rejected')">${Icons.cross} Reject (${n})</button>
      <button class="btn btn-danger btn-sm" ${n ? '' : 'disabled'} onclick="qbBulkDelete()">${Icons.trash} Delete (${n})</button>
      <select class="form-select qb-move" ${n ? '' : 'disabled'} onchange="qbBulkChannel(this.value); this.value=''" aria-label="Change target channel">
        <option value="">Change channel…</option>${CHANNELS.map(c => `<option>${escHtml(c)}</option>`).join('')}
      </select>
    </div>`;

  if (!rows.length) {
    $('#qb-list').innerHTML = `<div class="empty-state" style="padding:40px"><div class="empty-icon">${Icons.questions}</div>
      <div class="empty-title">${f.status === 'Needs Review' ? 'Nothing waiting for review' : 'No questions match'}</div>
      <div class="empty-subtitle">Try another filter, or generate questions from Create Content.</div></div>`;
    return;
  }
  $('#qb-list').innerHTML = visible.map(q => f.editing === q.qid ? qbEditRow(q) : qbRow(q)).join('') +
    (rows.length > visible.length ? `<button class="btn btn-secondary qb-more" onclick="window._qb.limit += ${QB_PAGE}; renderQbList()">Show ${Math.min(QB_PAGE, rows.length - visible.length)} more of ${rows.length - visible.length}</button>` : '');
}

function qbRow(q) {
  const status = QB_STATUSES.find(s => s.id === q._status) || { badge: 'badge-gray', label: q._status };
  const correct = String(q.answer || q.correct_answer || '').trim().toLowerCase();
  const isSelected = window._qb.selected.has(q.qid);
  const body = q._type === 'Scenario'
    ? `${q.ideal_answer || q.answer ? `<div class="qb-ideal"><span class="qb-label">Ideal answer</span> ${escHtml(q.ideal_answer || q.answer)}</div>` : ''}
       ${(q.rubric || []).length ? `<div class="qb-rubric">${q.rubric.map(r => `<span class="chip chip-static">${escHtml(r)}</span>`).join('')}</div>` : ''}`
    : `<ol class="qb-options" type="A">${(q.options || []).map(o => `<li class="${String(o).trim().toLowerCase() === correct ? 'correct' : ''}">${escHtml(o)}${String(o).trim().toLowerCase() === correct ? ' <span class="qb-tick" aria-label="correct answer">✓</span>' : ''}</li>`).join('')}</ol>`;
  return `
    <div class="qb-row ${isSelected ? 'selected' : ''}" onclick="qbRowClick(event, '${q.qid}')" data-qid="${q.qid}" role="button" tabindex="0" aria-pressed="${isSelected}">
      <input type="checkbox" class="qb-check" ${isSelected ? 'checked' : ''} onclick="event.stopPropagation()" onchange="qbToggle('${q.qid}', this.checked)" aria-label="Select question">
      <div class="qb-main">
        <div class="qb-meta">
          <span class="q-type-tag ${q._type === 'Scenario' ? 'scenario' : 'mcq'}">${QB_TYPE_LABEL[q._type] || q._type}</span>
          ${q.difficulty ? `<span class="chip chip-static">${escHtml(q.difficulty)}</span>` : ''}
          <span class="chip chip-static">${escHtml(q._product)}</span>
          ${statusBadge(q._channel)}
          <span class="qb-marks">${q.marks || (q._type === 'Scenario' ? 2 : 1)} mark${(q.marks || 1) === 1 ? '' : 's'}</span>
        </div>
        <div class="qb-prompt">${escHtml(q.prompt || q.question || '—')}</div>
        ${body}
        ${q.explanation ? `<div class="qb-explanation"><span class="qb-label">Why</span> ${escHtml(q.explanation)}</div>` : ''}
      </div>
      <div class="qb-side" onclick="event.stopPropagation()">
        <span class="badge ${status.badge}">${status.label}</span>
        <div class="qb-actions">
          <button class="qb-act approve" title="Approve" aria-label="Approve" ${q._status === 'Approved' ? 'disabled' : ''} onclick="event.stopPropagation(); qbReview(['${q.qid}'], 'Approved')">${Icons.check}</button>
          <button class="qb-act reject" title="Reject" aria-label="Reject" ${q._status === 'Rejected' ? 'disabled' : ''} onclick="event.stopPropagation(); qbReview(['${q.qid}'], 'Rejected')">${Icons.cross}</button>
          <button class="qb-act edit" title="Quick edit" aria-label="Quick edit" onclick="event.stopPropagation(); qbEdit('${q.qid}')">${Icons.edit}</button>
        </div>
      </div>
    </div>`;
}

function qbRowClick(event, qid) {
  // If clicked inside interactive action elements or inputs, do not toggle row selection
  if (event.target.closest('.qb-check, .qb-side, .qb-actions, .qb-act, button, a, select, input, textarea, label')) return;
  const isSelected = window._qb.selected.has(qid);
  qbToggle(qid, !isSelected);
}

function qbEditRow(q) {
  const isChoice = q._type !== 'Scenario';
  const options = isChoice ? (q.options || []) : [];
  const correct = String(q.answer || '').trim().toLowerCase();
  return `
    <div class="qb-row editing" id="qb-edit" onclick="event.stopPropagation()">
      <div class="qb-main">
        <label class="form-label" for="qe-prompt">Question</label>
        <textarea class="form-input" id="qe-prompt" rows="3">${escHtml(q.prompt || '')}</textarea>
        ${isChoice ? `
          <span class="form-label" style="margin-top:12px">Options — select the correct one</span>
          <div class="mq-options">${options.map((o, i) => `
            <label class="mq-option"><input type="radio" name="qe-correct" value="${i}" ${String(o).trim().toLowerCase() === correct ? 'checked' : ''} aria-label="Option ${i + 1} correct">
              <input class="form-input qe-opt" value="${escHtml(o)}" ${q._type === 'TrueFalse' ? 'readonly' : ''}></label>`).join('')}</div>` : `
          <label class="form-label" for="qe-ideal" style="margin-top:12px">Ideal answer</label>
          <textarea class="form-input" id="qe-ideal" rows="2">${escHtml(q.ideal_answer || q.answer || '')}</textarea>
          <label class="form-label" for="qe-rubric" style="margin-top:12px">Keywords (comma separated)</label>
          <input class="form-input" id="qe-rubric" value="${escHtml((q.rubric || []).join(', '))}">`}
        <label class="form-label" for="qe-explanation" style="margin-top:12px">Explanation</label>
        <textarea class="form-input" id="qe-explanation" rows="2">${escHtml(q.explanation || '')}</textarea>
        <div class="form-row" style="margin-top:12px">
          <div class="form-group"><label class="form-label" for="qe-channel">Channel</label>
            <select class="form-select" id="qe-channel">${CHANNELS.map(c => `<option ${c === q._channel ? 'selected' : ''}>${escHtml(c)}</option>`).join('')}</select></div>
          <div class="form-group"><label class="form-label" for="qe-marks">Marks</label>
            <input class="form-input" id="qe-marks" type="number" min="1" max="10" value="${q.marks || 1}"></div>
          <div class="form-group"><label class="form-label" for="qe-difficulty">Difficulty</label>
            <select class="form-select" id="qe-difficulty">${['Easy', 'Medium', 'Hard'].map(d => `<option ${d === q.difficulty ? 'selected' : ''}>${d}</option>`).join('')}</select></div>
        </div>
        <div class="qb-edit-actions">
          <button class="btn btn-primary btn-sm" id="qe-save" onclick="qbSaveEdit('${q.qid}', '${q._type}')">Save</button>
          <button class="btn btn-success btn-sm" onclick="qbSaveEdit('${q.qid}', '${q._type}', 'Approved')">Save &amp; Approve</button>
          <button class="btn btn-ghost btn-sm" onclick="qbEdit(null)">Cancel</button>
        </div>
      </div>
    </div>`;
}

function qbToggle(qid, on) {
  on ? window._qb.selected.add(qid) : window._qb.selected.delete(qid);
  renderQbList();
}

function qbSelectAll(on) {
  const f = window._qb;
  qbFiltered(allBankQuestions()).slice(0, f.limit).forEach(q => on ? f.selected.add(q.qid) : f.selected.delete(q.qid));
  renderQbList();
}

function qbEdit(qid) {
  window._qb.editing = qid;
  renderQbList();
  if (qid) { const el = $('#qb-edit'); if (el) el.scrollIntoView({ block: 'nearest' }); }
}

async function qbReview(qids, status) {
  try {
    await api('/question-bank/review', { method: 'POST', body: JSON.stringify({ items: qids.map(qid => ({ qid, review_status: status })) }) });
    updateLocalQuestions(qids, q => ({ ...q, review_status: status }));
    qids.forEach(id => window._qb.selected.delete(id));
    toast(`${qids.length} question${qids.length === 1 ? '' : 's'} ${status === 'Approved' ? 'approved' : 'rejected'}`, 'success');
    renderQuestionBank();
  } catch (e) { toast('Update failed: ' + e.message, 'error'); }
}

function qbBulkReview(status) { qbReview([...window._qb.selected], status); }

async function qbBulkDelete() {
  const qids = [...window._qb.selected];
  if (!qids.length) return;
  if (!(await window.confirmAsync('Delete questions', `Delete ${qids.length} question${qids.length === 1 ? '' : 's'}? Tests already published keep their own copy.`))) return;
  try {
    await api('/question-bank/delete-bulk', { method: 'POST', body: JSON.stringify({ qids }) });
    updateLocalQuestions(qids, () => null);
    window._qb.selected.clear();
    toast(`${qids.length} deleted`, 'success');
    renderQuestionBank();
  } catch (e) { toast('Delete failed: ' + e.message, 'error'); }
}

async function qbBulkChannel(channel) {
  const qids = [...window._qb.selected];
  if (!channel || !qids.length) return;
  try {
    await api('/question-bank/bulk-update', { method: 'POST', body: JSON.stringify({ qids, channel }) });
    updateLocalQuestions(qids, q => ({ ...q, channel }));
    toast(`${qids.length} moved to ${channel}`, 'success');
    renderQuestionBank();
  } catch (e) { toast('Update failed: ' + e.message, 'error'); }
}

async function qbSaveEdit(qid, type, approve) {
  const changes = {
    prompt: $('#qe-prompt').value.trim(),
    explanation: $('#qe-explanation').value.trim(),
    channel: $('#qe-channel').value,
    marks: parseInt($('#qe-marks').value) || 1,
    difficulty: $('#qe-difficulty').value,
  };
  if (!changes.prompt) { toast('The question cannot be empty', 'error'); return; }
  if (type === 'Scenario') {
    changes.ideal_answer = $('#qe-ideal').value.trim();
    changes.answer = changes.ideal_answer;
    changes.rubric = $('#qe-rubric').value.split(',').map(s => s.trim()).filter(Boolean);
  } else {
    changes.options = [...$$('.qe-opt')].map(i => i.value.trim()).filter(Boolean);
    const picked = $('input[name="qe-correct"]:checked');
    if (!picked) { toast('Mark the correct option', 'error'); return; }
    changes.answer = [...$$('.qe-opt')][parseInt(picked.value)].value.trim();
  }
  if (approve) changes.review_status = approve;
  try {
    const res = await api(`/questions/${encodeURIComponent(qid)}`, { method: 'PUT', body: JSON.stringify(changes) });
    updateLocalQuestions([qid], () => res.question);
    window._qb.editing = null;
    toast(approve ? 'Saved and approved' : 'Question saved', 'success');
    renderQuestionBank();
  } catch (e) { toast('Save failed: ' + e.message, 'error'); }
}
