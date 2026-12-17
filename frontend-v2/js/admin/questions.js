// Question Bank (admin): review generated questions — approve, reject, edit, move channel, delete.
import { S, api, esc, icon, status, channels, allQuestions, actions, drawer, confirmBox, busy, toast, empty } from '../core.js';

const PAGE = 40;
const STATUSES = [['Needs Review', 'Pending review'], ['Approved', 'Approved'], ['Rejected', 'Rejected'], ['All', 'All']];
export const TYPE_LABEL = { MCQ: 'MCQ', TrueFalse: 'True/False', FillBlank: 'Fill in the blank', Scenario: 'Scenario' };
const f = window.__v2qb ||= { status: 'Needs Review', ch: 'All', policy: 'All', type: 'All', q: '', limit: PAGE, sel: new Set() };

const statusOf = (q) => (q.review_status === 'Approved' || q.review_status === 'Rejected') ? q.review_status : 'Needs Review';
const typeOf = (q) => { const t = q.question_type || q.type; return q.format === 'TrueFalse' ? 'TrueFalse' : t === 'MCQ' ? 'MCQ' : t === 'FillBlank' ? 'FillBlank' : 'Scenario'; };

export function bankQuestions() {
  const pol = Object.fromEntries(S.data.policies.map(p => [p.id, p]));
  return allQuestions().filter(q => q.qid).map(q => {
    const p = pol[q._policy];
    return { ...q, _ch: q.channel || (p ? (p.channel || 'HSBC').split(',')[0].trim() : 'HSBC'), _product: q.policy_title || p?.title || 'General', _status: statusOf(q), _type: typeOf(q) };
  });
}

// Apply a change to cached question banks so the page updates without a full reload.
function patchLocal(qids, mutate) {
  const want = new Set(qids);
  for (const a of S.data.assets.filter(x => x.asset_type === 'question_bank')) {
    let qs; try { qs = JSON.parse(a.body || '[]'); } catch { continue; }
    if (!qs.some(q => want.has(q.qid))) continue;
    a.body = JSON.stringify(qs.flatMap(q => { if (!want.has(q.qid)) return [q]; const r = mutate(q); return r === null ? [] : [r || q]; }));
  }
}

export function openQuestionBank(filters = {}) { Object.assign(f, { limit: PAGE, sel: new Set() }, filters); location.hash = '#/admin/questions'; }

export async function render(root, ctx) {
  if (ctx.query.policy) { Object.assign(f, { policy: ctx.query.policy, status: ctx.query.status || 'All', limit: PAGE, sel: new Set() }); delete ctx.query.policy; }
  ctx.actionsEl.innerHTML = `<a class="btn btn-primary" href="#/admin/content">${icon('spark', 16)}Generate questions</a>`;
  const all = bankQuestions();
  const scoped = all.filter(q => (f.ch === 'All' || q._ch === f.ch) && (f.policy === 'All' || String(q._policy) === String(f.policy)));
  const count = (s) => s === 'All' ? scoped.length : scoped.filter(q => q._status === s).length;
  const products = [...new Map(all.map(q => [q._policy, q._product])).entries()];

  root.innerHTML = `
    <section class="section">
      <div class="toolbar">
        <div class="seg" role="group" aria-label="Review status">${STATUSES.map(([id, l]) => `<button data-status="${id}" aria-pressed="${f.status === id}">${l}<span class="n">${count(id)}</span></button>`).join('')}</div>
      </div>
      <div class="toolbar" style="background:var(--surface)">
        <div class="search grow">${icon('search')}<input class="input" id="qb-q" placeholder="Search question text or topic" aria-label="Search questions" value="${esc(f.q)}"></div>
        <select class="select" id="qb-ch" aria-label="Channel"><option value="All">All channels</option>${channels().map(c => `<option ${c === f.ch ? 'selected' : ''}>${esc(c)}</option>`).join('')}</select>
        <select class="select" id="qb-pol" aria-label="Product"><option value="All">All products</option>${products.map(([id, t]) => `<option value="${id}" ${String(id) === String(f.policy) ? 'selected' : ''}>${esc(t)}</option>`).join('')}</select>
        <select class="select" id="qb-type" aria-label="Question type"><option value="All">All types</option>${Object.entries(TYPE_LABEL).map(([v, l]) => `<option value="${v}" ${v === f.type ? 'selected' : ''}>${l}</option>`).join('')}</select>
      </div>
      <div id="qb-list"></div>
    </section>
    <div id="qb-sel"></div>`;

  const rerender = () => render(root, ctx);
  const reset = (ch) => { Object.assign(f, ch, { limit: PAGE, sel: new Set() }); rerender(); };
  root.querySelectorAll('[data-status]').forEach(b => b.addEventListener('click', () => reset({ status: b.dataset.status })));
  root.querySelector('#qb-ch').addEventListener('change', e => reset({ ch: e.target.value }));
  root.querySelector('#qb-pol').addEventListener('change', e => reset({ policy: e.target.value }));
  root.querySelector('#qb-type').addEventListener('change', e => reset({ type: e.target.value }));
  let t; root.querySelector('#qb-q').addEventListener('input', e => { f.q = e.target.value; f.limit = PAGE; clearTimeout(t); t = setTimeout(drawList, 150); });

  function filtered() {
    const s = f.q.trim().toLowerCase();
    return scoped.filter(q => (f.status === 'All' || q._status === f.status) && (f.type === 'All' || q._type === f.type)
      && (!s || `${q.prompt || ''} ${q.topic || ''}`.toLowerCase().includes(s)));
  }

  function drawList() {
    const list = filtered();
    const shown = list.slice(0, f.limit);
    f.sel = new Set([...f.sel].filter(id => list.some(q => q.qid === id)));
    const allOn = shown.length && shown.every(q => f.sel.has(q.qid));
    root.querySelector('#qb-list').innerHTML = list.length ? `
      <div class="row between" style="padding:10px 20px;border-bottom:1px solid var(--line-2)">
        <span class="row" style="gap:12px"><label class="check small"><input type="checkbox" id="qb-all" ${allOn ? 'checked' : ''}> Select all shown</label>
          ${list.length > shown.length && f.sel.size < list.length ? `<button class="btn btn-sm btn-quiet" id="qb-every">Select all ${list.length}</button>` : ''}</span>
        <span class="small muted">${list.length} question${list.length === 1 ? '' : 's'}</span></div>
      ${shown.map(item).join('')}
      ${list.length > shown.length ? `<div style="padding:14px 20px"><button class="btn btn-block" data-act="more">Show ${Math.min(PAGE, list.length - shown.length)} more of ${list.length - shown.length}</button></div>` : ''}`
      : empty(f.status === 'Needs Review' ? 'Nothing waiting for review' : 'No questions match', 'Change the filters, or generate questions in Create Content.');
    const allBox = root.querySelector('#qb-all');
    if (allBox) allBox.addEventListener('change', () => { shown.forEach(q => allBox.checked ? f.sel.add(q.qid) : f.sel.delete(q.qid)); drawList(); });
    root.querySelector('#qb-every')?.addEventListener('click', () => { list.forEach(q => f.sel.add(q.qid)); drawList(); });
    root.querySelectorAll('.qitem > input').forEach(c => c.addEventListener('change', () => { c.checked ? f.sel.add(c.dataset.q) : f.sel.delete(c.dataset.q); drawList(); }));
    drawSel();
  }

  function drawSel() {
    const n = f.sel.size;
    // Only offer a status the selection does not already have: no "Reject all" on rejected questions
    const statusBy = Object.fromEntries(bankQuestions().map(q => [q.qid, q._status]));
    const toApprove = [...f.sel].filter(id => statusBy[id] !== 'Approved').length;
    const toReject = [...f.sel].filter(id => statusBy[id] !== 'Rejected').length;
    const label = (verb, k) => `${verb}${k === 1 ? '' : k === n ? ` all ${k}` : ` ${k}`}`;
    root.querySelector('#qb-sel').innerHTML = n ? `<div class="selbar" role="region" aria-label="Selected questions">
      <span class="small"><b>${n}</b> selected</span>
      ${toApprove ? `<button class="btn btn-sm btn-primary" data-act="bulk" data-s="Approved">${icon('check', 14)}${label('Approve', toApprove)}</button>` : ''}
      ${toReject ? `<button class="btn btn-sm" data-act="bulk" data-s="Rejected">${icon('x', 14)}${label('Reject', toReject)}</button>` : ''}
      <select class="select" id="qb-move" aria-label="Change channel"><option value="">Change channel…</option>${channels().map(c => `<option>${esc(c)}</option>`).join('')}</select>
      <button class="btn btn-sm btn-danger" data-act="bulk-del">${icon('trash', 14)}Delete</button>
      <button class="btn btn-sm btn-icon" data-act="clear" aria-label="Clear selection" title="Clear selection">${icon('x', 14)}</button></div>` : '';
    const mv = root.querySelector('#qb-move');
    if (mv) mv.addEventListener('change', async () => {
      const channel = mv.value; if (!channel) return; const qids = [...f.sel];
      try { await api('/question-bank/bulk-update', { method: 'POST', body: { qids, channel } }); patchLocal(qids, q => ({ ...q, channel })); toast(`${qids.length} moved to ${channel}`, 'good'); rerender(); }
      catch (e) { toast(`Could not move the questions: ${e.message}`, 'bad'); }
    });
  }

  async function review(qids, s, btn) {
    await busy(btn, () => api('/question-bank/review', { method: 'POST', body: { items: qids.map(qid => ({ qid, review_status: s })) } }));
    patchLocal(qids, q => ({ ...q, review_status: s })); qids.forEach(id => f.sel.delete(id));
    toast(`${qids.length} question${qids.length === 1 ? '' : 's'} ${s === 'Approved' ? 'approved' : 'rejected'}`, 'good'); rerender();
  }

  actions(root, {
    more: () => { f.limit += PAGE; drawList(); },
    approve: (b) => review([b.dataset.q], 'Approved', b),
    reject: (b) => review([b.dataset.q], 'Rejected', b),
    bulk: (b) => { const statusBy = Object.fromEntries(bankQuestions().map(q => [q.qid, q._status]));
      review([...f.sel].filter(id => statusBy[id] !== b.dataset.s), b.dataset.s, b); },
    clear: () => { f.sel.clear(); drawList(); },
    'bulk-del': async (b) => {
      const qids = [...f.sel];
      if (!(await confirmBox({ title: `Delete ${qids.length} question${qids.length === 1 ? '' : 's'}?`, text: 'Tests already published keep their own copy.', ok: 'Delete', danger: true }))) return;
      await busy(b, () => api('/question-bank/delete-bulk', { method: 'POST', body: { qids } }));
      patchLocal(qids, () => null); f.sel.clear(); toast(`${qids.length} deleted`, 'good'); rerender();
    },
    edit: (b) => editQuestion(all.find(q => q.qid === b.dataset.q), rerender),
  });
  drawList();
}

function item(q) {
  const on = f.sel.has(q.qid);
  const correct = String(q.answer || q.correct_answer || '').trim().toLowerCase();
  const marks = q.marks || (q._type === 'Scenario' ? 2 : 1);
  const body = q._type === 'FillBlank'
    ? `<p class="qwhy"><span class="strong" style="color:var(--ink-2)">Answer:</span> ${esc(q.answer || '')}</p>`
    : q._type === 'Scenario'
    ? `${q.ideal_answer || q.answer ? `<p class="qwhy"><span class="strong" style="color:var(--ink-2)">Ideal answer:</span> ${esc(q.ideal_answer || q.answer)}</p>` : ''}
       ${(q.rubric || []).length ? `<div class="row mt-8" style="gap:4px">${q.rubric.map(r => `<span class="chip">${esc(r)}</span>`).join('')}</div>` : ''}`
    : `<ol class="qopts">${(q.options || []).map((o, i) => { const ok = String(o).trim().toLowerCase() === correct;
        return `<li class="${ok ? 'is-correct' : ''}"><b>${String.fromCharCode(65 + i)}</b><span>${esc(o)}${ok ? '<span class="sr-only"> (correct answer)</span>' : ''}</span>${ok ? icon('check', 16) : ''}</li>`; }).join('')}</ol>`;
  return `<div class="qitem ${on ? 'is-on' : ''}">
    <input type="checkbox" data-q="${esc(q.qid)}" ${on ? 'checked' : ''} aria-label="Select question">
    <div>
      <div class="qmeta"><span class="chip">${TYPE_LABEL[q._type]}</span>${q.difficulty ? `<span class="chip">${esc(q.difficulty)}</span>` : ''}
        <span>${esc(q._product)}</span><span aria-hidden="true">/</span><span>${esc(q._ch)}</span><span aria-hidden="true">/</span><span>${marks} mark${marks === 1 ? '' : 's'}</span></div>
      <div class="qtext">${esc(q.prompt || q.question || '—')}</div>
      ${body}
      ${q.explanation ? `<p class="qwhy"><span class="strong" style="color:var(--ink-2)">Why:</span> ${esc(q.explanation)}</p>` : ''}
    </div>
    <div class="qside">${status(q._status === 'Needs Review' ? 'Needs Review' : q._status)}
      <div class="row">
        ${q._status !== 'Approved' ? `<button class="btn btn-sm" data-act="approve" data-q="${esc(q.qid)}" title="Approve" aria-label="Approve">${icon('check', 15)}</button>` : ''}
        ${q._status !== 'Rejected' ? `<button class="btn btn-sm" data-act="reject" data-q="${esc(q.qid)}" title="Reject" aria-label="Reject">${icon('x', 15)}</button>` : ''}
        <button class="btn btn-sm" data-act="edit" data-q="${esc(q.qid)}" title="Edit" aria-label="Edit">${icon('edit', 15)}</button>
      </div></div>
  </div>`;
}

function editQuestion(q, after) {
  const blank = q._type === 'FillBlank', choice = q._type !== 'Scenario' && !blank;
  const correct = String(q.answer || '').trim().toLowerCase();
  const h = drawer({
    title: 'Edit question', sub: `${TYPE_LABEL[q._type]} · ${esc(q._product)}`,
    body: `
      <div class="field"><label for="qe-prompt">Question</label><textarea class="textarea" id="qe-prompt" rows="3">${esc(q.prompt || '')}</textarea></div>
      ${choice ? `<div class="field"><span class="label">Options</span><p class="small muted" style="margin:0 0 8px">Select the correct option.</p>
        ${(q.options || []).map((o, i) => `<label class="row" style="margin-bottom:6px"><input type="radio" name="qe-correct" value="${i}" ${String(o).trim().toLowerCase() === correct ? 'checked' : ''} aria-label="Option ${String.fromCharCode(65 + i)} is correct" style="accent-color:var(--green)">
          <input class="input qe-opt grow" value="${esc(o)}" ${q._type === 'TrueFalse' ? 'readonly' : ''} aria-label="Option ${String.fromCharCode(65 + i)}"></label>`).join('')}</div>`
      : blank ? `<div class="field"><label for="qe-blank">Missing word or figure</label><input class="input" id="qe-blank" value="${esc(q.answer || '')}"><p class="small muted">The question must contain one blank written as _____.</p></div>`
      : `<div class="field"><label for="qe-ideal">Ideal answer</label><textarea class="textarea" id="qe-ideal" rows="3">${esc(q.ideal_answer || q.answer || '')}</textarea></div>
         <div class="field"><label for="qe-rubric">Keywords</label><input class="input" id="qe-rubric" value="${esc((q.rubric || []).join(', '))}"><p class="small muted">Separate keywords with commas.</p></div>`}
      <div class="field"><label for="qe-exp">Explanation</label><textarea class="textarea" id="qe-exp" rows="2">${esc(q.explanation || '')}</textarea></div>
      <div class="form-grid" style="grid-template-columns:repeat(3,1fr)">
        <div class="field"><label for="qe-ch">Channel</label><select class="select" id="qe-ch">${channels().map(c => `<option ${c === q._ch ? 'selected' : ''}>${esc(c)}</option>`).join('')}</select></div>
        <div class="field"><label for="qe-marks">Marks</label><input class="input" id="qe-marks" type="number" min="1" max="10" value="${q.marks || 1}"></div>
        <div class="field"><label for="qe-diff">Difficulty</label><select class="select" id="qe-diff">${['Easy', 'Medium', 'Hard'].map(d => `<option ${d === q.difficulty ? 'selected' : ''}>${d}</option>`).join('')}</select></div>
      </div>`,
    foot: `<button class="btn" data-close>Cancel</button><button class="btn" data-save>Save</button><button class="btn btn-primary" data-save="Approved">Save and approve</button>`,
  });
  const $h = (s) => h.el.querySelector(s);
  h.el.querySelectorAll('[data-save]').forEach(btn => btn.addEventListener('click', async () => {
    const ch = { prompt: $h('#qe-prompt').value.trim(), explanation: $h('#qe-exp').value.trim(), channel: $h('#qe-ch').value,
      marks: parseInt($h('#qe-marks').value, 10) || 1, difficulty: $h('#qe-diff').value };
    if (!ch.prompt) { toast('Enter the question text.', 'warn'); return; }
    if (choice) {
      const opts = [...h.el.querySelectorAll('.qe-opt')];
      const picked = h.el.querySelector('input[name="qe-correct"]:checked');
      if (!picked) { toast('Select the correct option.', 'warn'); return; }
      ch.options = opts.map(i => i.value.trim()).filter(Boolean);
      ch.answer = opts[Number(picked.value)].value.trim();
    } else if (blank) {
      ch.answer = $h('#qe-blank').value.trim();
      if (!ch.answer) { toast('Enter the missing word or figure.', 'warn'); return; }
      if ((ch.prompt.match(/_{3,}/g) || []).length !== 1) { toast('The question needs exactly one blank (_____).', 'warn'); return; }
    } else {
      ch.ideal_answer = $h('#qe-ideal').value.trim(); ch.answer = ch.ideal_answer;
      ch.rubric = $h('#qe-rubric').value.split(',').map(s => s.trim()).filter(Boolean);
    }
    if (btn.dataset.save) ch.review_status = btn.dataset.save;
    const res = await busy(btn, () => api(`/questions/${encodeURIComponent(q.qid)}`, { method: 'PUT', body: ch }));
    if (!res) return;
    patchLocal([q.qid], () => res.question || { ...q, ...ch });
    toast(btn.dataset.save ? 'Saved and approved' : 'Question saved', 'good'); h.close(); after();
  }));
}
