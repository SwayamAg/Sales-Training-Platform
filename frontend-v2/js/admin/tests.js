// Test Management (admin): list, assign, settings, delete — and a 4-step composer at ?compose=1.
import { S, api, esc, icon, tag, fmtDate, channels, passPercentFor, testStateAdmin, isAssessmentForUser, parseJSON,
  actions, drawer, confirmBox, busy, toast, loadData, empty } from '../core.js';
import { audiencePicker, openAssign, learners } from './assign.js';
import { bankQuestions, TYPE_LABEL } from './questions.js';
import { go } from '../app.js';

const f = window.__v2tests ||= { filter: 'All' };
const marksOf = (q) => q.marks || (q._type === 'Scenario' ? 2 : 1);
const toLocal = (dt) => { if (!dt) return ''; const d = new Date(dt); return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16); };

function audienceLabel(t) {
  const ids = parseJSON(t.assigned_to_users || '[]', []);
  if (t.channel === 'All') return 'Everyone';
  if (t.channel === 'Global') return `${ids.length} selected learner${ids.length === 1 ? '' : 's'}`;
  return `${t.channel || 'HSBC'} channel${ids.length ? ` and ${ids.length} more` : ''}`;
}
function initialAudience(t) {
  if (t.channel === 'All') return { mode: 'all' };
  if (t.channel === 'Global') return { mode: 'staff', user_ids: parseJSON(t.assigned_to_users || '[]', []) };
  return { mode: 'channel', channel: t.channel || 'HSBC' };
}

export async function render(root, ctx) {
  if (ctx.query.compose) return composer(root, ctx);
  ctx.actionsEl.innerHTML = `<a class="btn btn-primary" href="#/admin/tests?compose=1">${icon('plus', 16)}Create test</a>`;
  const tests = [...S.data.assessments].sort((a, b) => b.id - a.id);
  const shown = tests.filter(t => f.filter === 'All' || (f.filter === 'Specific learners' ? ['Global', 'All'].includes(t.channel) : t.channel === f.filter));
  const attempts = S.data.attempts.filter(x => x.attempt_type === 'assessment');
  const pool = learners();

  root.innerHTML = `
    <section class="section">
      <div class="toolbar"><div class="seg" role="group" aria-label="Filter tests">${['All', ...channels(), 'Specific learners'].map(c =>
        `<button data-filter="${esc(c)}" aria-pressed="${c === f.filter}">${esc(c)}</button>`).join('')}</div></div>
      ${shown.length ? `<div class="table-wrap"><table class="tbl">
        <thead><tr><th>Test</th><th>Audience</th><th class="num">Questions</th><th class="num">Time</th><th class="num">Pass mark</th><th>Window</th><th>State</th><th class="num">Attempts</th><th class="num">Actions</th></tr></thead>
        <tbody>${shown.map(t => {
          const st = testStateAdmin(t);
          const reach = pool.filter(u => isAssessmentForUser(t, u)).length;
          const n = attempts.filter(x => x.assessment_id === t.id).length;
          return `<tr>
            <td><span class="strong">${esc(t.title)}</span>${t.policy_names && t.policy_names !== '—' ? `<span class="sub">${esc(t.policy_names)}</span>` : ''}</td>
            <td>${esc(audienceLabel(t))}<span class="sub">${reach} learner${reach === 1 ? '' : 's'} can see it</span></td>
            <td class="num">${t.question_count || 0}</td><td class="num">${t.duration_minutes || 60} min</td><td class="num">${passPercentFor(t)}%</td>
            <td class="small">${t.active_window_start || t.active_window_end ? `${t.active_window_start ? fmtDate(t.active_window_start) : 'Now'}<span class="sub">until ${t.active_window_end ? fmtDate(t.active_window_end) : 'no end date'}</span>` : '<span class="muted">Always open</span>'}</td>
            <td>${tag(st.label, st.tone)}</td>
            <td class="num">${n}</td>
            <td class="actions">
              <button class="btn btn-sm" data-act="assign" data-id="${t.id}">Assign</button>
              <button class="btn btn-sm btn-icon" data-act="settings" data-id="${t.id}" title="Settings" aria-label="Settings for ${esc(t.title)}">${icon('settings', 16)}</button>
              <button class="btn btn-sm btn-icon btn-danger" data-act="del" data-id="${t.id}" title="Delete" aria-label="Delete ${esc(t.title)}">${icon('trash', 16)}</button>
            </td></tr>`;
        }).join('')}</tbody></table></div>`
        : empty('No tests here yet', 'Build a test from approved questions.', `<a class="btn btn-primary mt-16" href="#/admin/tests?compose=1">Create a test</a>`)}
    </section>`;

  const rerender = () => render(root, ctx);
  root.querySelectorAll('[data-filter]').forEach(b => b.addEventListener('click', () => { f.filter = b.dataset.filter; rerender(); }));
  const byId = (b) => S.data.assessments.find(t => t.id === Number(b.dataset.id));
  actions(root, {
    assign: (b) => { const t = byId(b);
      openAssign({ title: `Assign ${t.title}`, sub: 'Only the audience you choose can see and take this test.', modes: ['channel', 'team', 'staff', 'all'],
        initial: initialAudience(t), ok: 'Save assignment',
        onAssign: async (payload, pick) => { await api(`/assessments/${t.id}/assign`, { method: 'PUT', body: payload }); await loadData();
          toast(`Assigned. ${pick.reach()} learner${pick.reach() === 1 ? '' : 's'} can now see this test`, 'good'); rerender(); } }); },
    settings: (b) => settings(byId(b), rerender),
    del: async (b) => { const t = byId(b);
      if (!(await confirmBox({ title: `Delete ${t.title}?`, text: 'Learners will no longer see it. Past results are kept in reports.', ok: 'Delete test', danger: true }))) return;
      await busy(b, () => api(`/assessments/${t.id}`, { method: 'DELETE' })); await loadData(); toast('Test deleted', 'good'); rerender(); },
  });
}

function settings(t, after) {
  const h = drawer({ title: 'Test settings', sub: esc(t.title), body: `
    <div class="field"><label for="ts-title">Title</label><input class="input" id="ts-title" value="${esc(t.title)}"></div>
    <div class="form-grid">
      <div class="field"><label for="ts-dur">Time limit (minutes)</label><input class="input" id="ts-dur" type="number" min="5" max="240" value="${t.duration_minutes || 60}"></div>
      <div class="field"><label for="ts-pass">Pass mark (%)</label><input class="input" id="ts-pass" type="number" min="1" max="100" value="${passPercentFor(t)}"></div>
      <div class="field"><label for="ts-start">Opens</label><input class="input" id="ts-start" type="datetime-local" value="${toLocal(t.active_window_start)}"><p class="small muted">Leave blank to open now.</p></div>
      <div class="field"><label for="ts-end">Closes</label><input class="input" id="ts-end" type="datetime-local" value="${toLocal(t.active_window_end)}"><p class="small muted">Leave blank for no end date.</p></div>
    </div>
    <label class="check mt-8"><input type="checkbox" id="ts-lock" ${t.is_locked ? 'checked' : ''}><span><span class="strong">Locked</span><span class="small muted" style="display:block">Learners can see the test but cannot start it.</span></span></label>`,
    foot: `<button class="btn" data-close>Cancel</button><button class="btn btn-primary" id="ts-save">Save settings</button>` });
  const v = (s) => h.el.querySelector(s).value;
  h.el.querySelector('#ts-save').addEventListener('click', async (e) => {
    const start = v('#ts-start'), end = v('#ts-end');
    if (start && end && new Date(end) <= new Date(start)) { toast('The closing time must be after the opening time.', 'warn'); return; }
    try {
      await busy(e.currentTarget, () => api(`/assessments/${t.id}/window`, { method: 'PUT', body: {
        title: v('#ts-title').trim() || undefined, duration_minutes: parseInt(v('#ts-dur'), 10) || 60, pass_percent: parseFloat(v('#ts-pass')) || 70,
        active_window_start: start ? new Date(start).toISOString() : null, active_window_end: end ? new Date(end).toISOString() : null,
        is_locked: h.el.querySelector('#ts-lock').checked ? 1 : 0 } }));
    } catch { return; }
    await loadData(); h.close(); toast('Settings saved', 'good'); after();
  });
}

// ── Composer ────────────────────────────────────────────
const STEPS = [['Details', 'Title, product, timing'], ['Questions', 'Pick from approved'], ['Audience', 'Who and when'], ['Review', 'Check and publish']];
const firstChannelOf = (pid) => (S.data.policies.find(p => p.id === pid)?.channel || channels()[0] || 'HSBC').split(',')[0].trim();

function composer(root, ctx) {
  document.querySelector('.page-head h1').textContent = 'Create a test';
  document.querySelector('.page-head p').textContent = 'Four steps: describe the test, choose questions, pick the audience, then publish.';
  ctx.actionsEl.innerHTML = `<a class="btn" href="#/admin/tests">Cancel</a>`;
  const policies = S.data.policies.filter(p => !p.is_archived);
  const c = { step: 1, title: '', policy_id: policies[0]?.id || 0, duration: 30, pass: 70, max: '', qids: new Set(), q: '', type: 'All', scopeAll: false, gen: false,
    start: '', end: '', locked: false, aud: null, audInit: null };
  c.channel = firstChannelOf(c.policy_id);

  const bank = () => bankQuestions().filter(q => q._status === 'Approved');
  const pool = () => bank().filter(q => c.scopeAll || ((!c.policy_id || q._policy === c.policy_id) && q._ch === c.channel));
  const selected = () => { const m = new Map(bankQuestions().map(q => [q.qid, q])); return [...c.qids].map(id => m.get(id)).filter(Boolean); };

  root.innerHTML = `<div class="composer">
    <ol class="vsteps" aria-label="Steps"></ol>
    <section class="section"><div class="section-body" id="cp-body"></div>
      <div class="row between" style="padding:14px 20px;border-top:1px solid var(--line-2);background:var(--sunken);position:sticky;bottom:0;z-index:5;border-radius:0 0 var(--r-section) var(--r-section)" id="cp-foot"></div></section>
    <aside class="ticket" aria-label="Test summary"></aside></div>`;
  const body = root.querySelector('#cp-body');

  function error(step) {
    if (step === 1) { if (!c.title.trim()) return 'Enter a test title.'; if (c.pass < 1 || c.pass > 100) return 'The pass mark must be between 1 and 100.'; }
    if (step === 2 && !c.qids.size) return 'Select at least one question.';
    if (step === 3) { const e = c.aud?.error(); if (e) return e; if (c.start && c.end && new Date(c.end) <= new Date(c.start)) return 'The closing time must be after the opening time.'; }
    return '';
  }

  function ticket() {
    const sel = selected(); const marks = sel.reduce((s, q) => s + marksOf(q), 0); const max = parseInt(c.max, 10) || marks;
    const pol = S.data.policies.find(p => p.id === c.policy_id);
    root.querySelector('.ticket').innerHTML = `<div class="ticket-top"><div class="t">${esc(c.title.trim() || 'Untitled test')}</div><div class="s">${esc(pol ? pol.title : 'General')}${c.step > 1 ? `. Questions from ${c.scopeAll ? 'all channels' : esc(c.channel)}` : ''}</div></div>
      <div style="padding:14px 18px 4px"><div class="big">${sel.length}</div><div class="small muted">question${sel.length === 1 ? '' : 's'} selected</div></div>
      <dl><dt>Total marks</dt><dd>${max}</dd><dt>Pass at</dt><dd>${c.pass}% (${Math.ceil(max * c.pass / 100)} marks)</dd><dt>Time limit</dt><dd>${c.duration} min</dd>
        <dt>Objective</dt><dd>${sel.filter(q => q._type !== 'Scenario').length}</dd><dt>Scenario</dt><dd>${sel.filter(q => q._type === 'Scenario').length}</dd>
        ${c.aud ? `<dt>Audience</dt><dd>${esc(c.aud.label())}</dd>` : ''}</dl>
      <div style="padding:0 18px 16px">${c.step < 4 ? `<button class="btn btn-primary" style="width:100%;justify-content:center" data-act="next">Next: ${STEPS[c.step][0]}</button>`
        : `<button class="btn btn-primary" style="width:100%;justify-content:center" data-act="publish">${icon('check', 16)}Publish Assessment</button>`}</div>`;
  }

  function steps() {
    root.querySelector('.vsteps').innerHTML = STEPS.map(([t, d], i) => { const n = i + 1;
      return `<li class="${n < c.step ? 'is-done' : ''}" ${n === c.step ? 'aria-current="step"' : ''}><span class="n">${n < c.step ? icon('check', 14) : n}</span>
        ${n < c.step ? `<button data-act="goto" data-n="${n}">${t}<span class="d">${d}</span></button>` : `<span>${t}<span class="d">${d}</span></span>`}</li>`; }).join('');
    root.querySelector('#cp-foot').innerHTML = `${c.step > 1 ? '<button class="btn" data-act="back">Back</button>' : '<a class="btn" href="#/admin/tests">Cancel</a>'}
      ${c.step < 4 ? `<button class="btn btn-primary" data-act="next">Next: ${STEPS[c.step][0]}</button>` : `<button class="btn btn-primary" data-act="publish">${icon('check', 16)}Publish Assessment</button>`}`;
  }

  function draw() {
    steps(); ticket();
    if (c.step === 1) {
      body.innerHTML = `<div style="max-width:640px">
        <div class="field"><label for="cp-title">Test title <span class="req">*</span></label><input class="input" id="cp-title" value="${esc(c.title)}" placeholder="For example, Promise4Wealth product knowledge check"></div>
        <div class="form-grid">
          <div class="field"><label for="cp-pol">Product</label><select class="select" id="cp-pol"><option value="0">General (no product)</option>${policies.map(p => `<option value="${p.id}" ${p.id === c.policy_id ? 'selected' : ''}>${esc(p.title)}</option>`).join('')}</select></div>
          <div class="field"><label for="cp-dur">Time limit (minutes)</label><input class="input" id="cp-dur" type="number" min="5" max="240" value="${c.duration}"></div>
          <div class="field"><label for="cp-pass">Pass mark (%)</label><input class="input" id="cp-pass" type="number" min="1" max="100" value="${c.pass}"></div>
          <div class="field"><label for="cp-max">Maximum marks</label><input class="input" id="cp-max" type="number" min="1" value="${esc(c.max)}" placeholder="Automatic"><p class="small muted">Leave blank to use the total of question marks.</p></div>
        </div><p class="small muted">You choose which channel's questions to use in the next step, and who takes the test after that.</p></div>`;
      const on = (id, ev, fn) => body.querySelector(id).addEventListener(ev, (e) => { fn(e.target.value); ticket(); });
      on('#cp-title', 'input', v => { c.title = v; });
      on('#cp-pol', 'change', v => { c.policy_id = Number(v); if (c.policy_id) c.channel = firstChannelOf(c.policy_id); });
      on('#cp-dur', 'input', v => { c.duration = parseInt(v, 10) || 30; });
      on('#cp-pass', 'input', v => { c.pass = parseFloat(v) || 70; });
      on('#cp-max', 'input', v => { c.max = v; });
    } else if (c.step === 2) {
      const pol = S.data.policies.find(p => p.id === c.policy_id);
      body.innerHTML = `
        <div class="row between" style="gap:12px;flex-wrap:wrap">
          <div class="search grow" style="min-width:220px">${icon('search')}<input class="input" id="cp-q" placeholder="Search approved questions" aria-label="Search questions" value="${esc(c.q)}"></div>
          <select class="select" id="cp-type" aria-label="Question type" style="width:auto"><option value="All">All types</option>${Object.entries(TYPE_LABEL).map(([v, l]) => `<option value="${v}" ${v === c.type ? 'selected' : ''}>${l}</option>`).join('')}</select>
          <label class="row small" style="gap:8px;align-items:center"><span class="strong" style="white-space:nowrap">Questions from</span>
            <select class="select" id="cp-from" style="width:auto">${channels().map(x => `<option value="${esc(x)}" ${!c.scopeAll && x === c.channel ? 'selected' : ''}>${esc(x)} channel${pol ? `, ${esc(pol.title)}` : ''}</option>`).join('')}
              <option value="*" ${c.scopeAll ? 'selected' : ''}>All channels and products</option></select></label>
        </div>
        <div class="row mt-12" style="gap:8px;flex-wrap:wrap">
          <button class="btn btn-sm" data-act="auto" data-n="10">Add 10 at random</button><button class="btn btn-sm" data-act="auto" data-n="20">Add 20 at random</button>
          <button class="btn btn-sm btn-quiet" data-act="clear">Clear selection</button><span class="grow"></span>
          <button class="btn btn-sm ${c.gen ? 'btn-dark' : ''}" data-act="gen-toggle" aria-expanded="${c.gen}">${icon('spark', 14)}Generate new questions</button>
        </div>
        ${c.gen ? `<div class="callout mt-12" style="display:block">
          <div class="form-grid" style="grid-template-columns:120px 160px 1fr;align-items:end">
            <div class="field" style="margin:0"><label for="cg-n">How many</label><input class="input" id="cg-n" type="number" min="1" max="30" value="10"></div>
            <div class="field" style="margin:0"><label for="cg-d">Difficulty</label><select class="select" id="cg-d">${['Easy', 'Medium', 'Hard', 'Mixed'].map(d => `<option ${d === 'Medium' ? 'selected' : ''}>${d}</option>`).join('')}</select></div>
            <div class="field" style="margin:0"><span class="label">Types</span><div class="row">${Object.entries(TYPE_LABEL).map(([v, l], i) => `<label class="check"><input type="checkbox" class="cg-t" value="${v}" ${i ? '' : 'checked'}> ${l}</label>`).join('')}</div></div>
          </div>
          <p class="small muted mt-8">They are written for ${esc(pol ? pol.title : 'general concepts')} in ${esc(c.channel)}, approved, and added to this test. You can still edit them in Question Bank.</p>
          <button class="btn btn-primary btn-sm mt-8" data-act="gen">${icon('spark', 14)}Generate and add</button></div>` : ''}
        <div class="mt-16" style="border:1px solid var(--line);border-radius:var(--r-section);max-height:56vh;overflow:auto" id="cp-list"></div>`;
      const list = () => {
        const s = c.q.toLowerCase();
        const rows = pool().filter(q => (c.type === 'All' || q._type === c.type) && (!s || (q.prompt || '').toLowerCase().includes(s)));
        body.querySelector('#cp-list').innerHTML = rows.length ? rows.map(q => `<label class="pick ${c.qids.has(q.qid) ? 'is-on' : ''}"><input type="checkbox" value="${esc(q.qid)}" ${c.qids.has(q.qid) ? 'checked' : ''}>
          <span><span class="qmeta row small muted" style="gap:6px"><span class="chip">${TYPE_LABEL[q._type]}</span>${q.difficulty ? `<span class="chip">${esc(q.difficulty)}</span>` : ''}<span>${marksOf(q)} mark${marksOf(q) === 1 ? '' : 's'}</span>${c.scopeAll ? `<span>${esc(q._product)}, ${esc(q._ch)}</span>` : ''}</span>
          <span style="display:block;margin-top:4px">${esc(q.prompt)}</span></span></label>`).join('')
          : empty('No approved questions here', 'Approve questions in Question Bank, include all products and channels, or generate new ones.');
        body.querySelectorAll('#cp-list input').forEach(cb => cb.addEventListener('change', () => { cb.checked ? c.qids.add(cb.value) : c.qids.delete(cb.value); cb.closest('.pick').classList.toggle('is-on', cb.checked); ticket(); }));
      };
      let t; body.querySelector('#cp-q').addEventListener('input', (e) => { c.q = e.target.value; clearTimeout(t); t = setTimeout(list, 150); });
      body.querySelector('#cp-type').addEventListener('change', (e) => { c.type = e.target.value; list(); });
      body.querySelector('#cp-from').addEventListener('change', (e) => { const v = e.target.value; c.scopeAll = v === '*'; if (!c.scopeAll) c.channel = v; list(); ticket(); });
      list();
    } else if (c.step === 3) {
      body.innerHTML = `<div style="max-width:640px"><h3 class="strong" style="font-size:16px">Who should take it?</h3>
        <p class="small muted" style="margin-top:4px">This is separate from where the questions came from. It starts on the ${esc(c.channel)} channel; choose another channel, a sales campaign, individual staff or everyone.</p><div id="cp-aud" class="mt-12"></div>
        <h3 class="strong mt-24" style="font-size:16px">When is it open?</h3>
        <div class="form-grid mt-12"><div class="field"><label for="cp-start">Opens</label><input class="input" id="cp-start" type="datetime-local" value="${c.start}"><p class="small muted">Leave blank to open now.</p></div>
          <div class="field"><label for="cp-end">Closes</label><input class="input" id="cp-end" type="datetime-local" value="${c.end}"><p class="small muted">Leave blank for no end date.</p></div></div>
        <label class="check"><input type="checkbox" id="cp-lock" ${c.locked ? 'checked' : ''}><span><span class="strong">Publish locked</span><span class="small muted" style="display:block">Learners see it but cannot start until you unlock it in Settings.</span></span></label></div>`;
      const init = c.aud ? { ...c.aud.state, user_ids: [...c.aud.state.user_ids] } : { mode: 'channel', channel: c.channel };
      c.aud = audiencePicker(body.querySelector('#cp-aud'), { modes: ['channel', 'team', 'staff', 'all'], initial: init });
      body.querySelector('#cp-aud').addEventListener('click', () => setTimeout(ticket));
      body.querySelector('#cp-aud').addEventListener('change', () => ticket());
      body.querySelector('#cp-start').addEventListener('change', (e) => { c.start = e.target.value; });
      body.querySelector('#cp-end').addEventListener('change', (e) => { c.end = e.target.value; });
      body.querySelector('#cp-lock').addEventListener('change', (e) => { c.locked = e.target.checked; });
    } else {
      const sel = selected(); const marks = sel.reduce((s, q) => s + marksOf(q), 0); const max = parseInt(c.max, 10) || marks;
      const pol = S.data.policies.find(p => p.id === c.policy_id);
      body.innerHTML = `<div style="max-width:680px">
        <dl class="kv"><dt>Title</dt><dd>${esc(c.title)}</dd><dt>Product</dt><dd>${esc(pol ? pol.title : 'General')}</dd>
          <dt>Questions</dt><dd>${sel.length}: ${sel.filter(q => q._type !== 'Scenario').length} objective, ${sel.filter(q => q._type === 'Scenario').length} scenario</dd>
          <dt>Marks</dt><dd>${max} in total. Learners pass at ${c.pass}% (${Math.ceil(max * c.pass / 100)} marks)</dd>
          <dt>Time limit</dt><dd>${c.duration} minutes</dd>
          <dt>Audience</dt><dd>${esc(c.aud.label())}. ${c.aud.reach()} learner${c.aud.reach() === 1 ? '' : 's'}</dd>
          <dt>Open</dt><dd>${c.start || c.end ? `${c.start ? fmtDate(c.start) : 'Now'} until ${c.end ? fmtDate(c.end) : 'no end date'}` : 'Always'}</dd>
          <dt>On publish</dt><dd>${c.locked ? tag('Locked') : tag('Live', 'good')}</dd></dl>
        <h3 class="strong mt-24" style="font-size:15px">Questions in order</h3>
        <ol class="mt-8" style="padding-left:22px;display:grid;gap:6px;font-size:14px">${sel.map(q => `<li>${esc(q.prompt)} <span class="muted small">(${marksOf(q)})</span></li>`).join('')}</ol></div>`;
    }
    body.querySelector('input,select')?.focus({ preventScroll: true });
  }

  actions(root, {
    next: () => { const e = error(c.step); if (e) { toast(e, 'warn'); return; } c.step++; draw(); window.scrollTo({ top: 0 }); },
    back: () => { c.step--; draw(); },
    goto: (b) => { c.step = Number(b.dataset.n); draw(); },
    clear: () => { c.qids.clear(); draw(); },
    'gen-toggle': () => { c.gen = !c.gen; draw(); },
    auto: (b) => {
      const n = Number(b.dataset.n);
      const left = pool().filter(q => !c.qids.has(q.qid));
      if (!left.length) { toast('There are no more approved questions to add.', 'warn'); return; }
      const shuffle = (a) => a.map(v => [Math.random(), v]).sort((x, y) => x[0] - y[0]).map(x => x[1]);
      const scen = shuffle(left.filter(q => q._type === 'Scenario')), obj = shuffle(left.filter(q => q._type !== 'Scenario'));
      const ws = Math.min(scen.length, Math.round(n * 0.3));
      const picks = [...scen.slice(0, ws), ...obj.slice(0, n - ws)];
      if (picks.length < n) picks.push(...scen.slice(ws, ws + (n - picks.length)));
      picks.forEach(q => c.qids.add(q.qid));
      toast(`Added ${picks.length} question${picks.length === 1 ? '' : 's'}${picks.length < n ? ', all that were available' : ''}`, 'good'); draw();
    },
    gen: async (b) => {
      const types = [...body.querySelectorAll('.cg-t:checked')].map(x => x.value);
      if (!types.length) { toast('Choose at least one question type.', 'warn'); return; }
      await busy(b, async () => {
        const res = await api('/questions/generate-batch', { method: 'POST', body: { policy_id: c.policy_id || 0, channel: c.channel,
          count: parseInt(body.querySelector('#cg-n').value, 10) || 10, types, difficulty: body.querySelector('#cg-d').value } });
        const qids = (res.questions || []).map(q => q.qid);
        await api('/question-bank/bulk-update', { method: 'POST', body: { qids, review_status: 'Approved' } });
        await loadData();
        qids.forEach(id => c.qids.add(id));
        c.gen = false;
        toast(`${qids.length} new questions added to this test`, 'good');
      });
      draw();
    },
    publish: async (b) => {
      for (const s of [1, 2, 3]) { const e = error(s); if (e) { c.step = s; draw(); toast(e, 'warn'); return; } }
      const aud = c.aud.payload();
      await busy(b, () => api('/tests/compose', { method: 'POST', body: {
        title: c.title.trim(), policy_id: c.policy_id || null, channel: aud.channel || 'Global', team_id: aud.team_id || null,
        assigned_users: aud.user_ids || null, qids: [...c.qids], duration_minutes: c.duration, pass_percent: c.pass,
        max_marks: parseInt(c.max, 10) || null, active_window_start: c.start ? new Date(c.start).toISOString() : null,
        active_window_end: c.end ? new Date(c.end).toISOString() : null, is_locked: c.locked ? 1 : 0 } }));
      await loadData();
      toast(`Published. ${c.aud.reach()} learner${c.aud.reach() === 1 ? '' : 's'} can see ${c.title.trim()}`, 'good');
      go('admin/tests');
    },
  });
  draw();
}
