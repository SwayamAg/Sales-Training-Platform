// Leads (admin): the lead pool — category mix, filter, bulk upload CSV, assign selected,
// and assignment rules that hand unassigned leads to learners automatically.
import { S, api, esc, icon, status, money, userById, actions, drawer, busy, toast, loadData, empty, confirmBox, loading, tag, meter } from '../core.js';
import { openAssign, audiencePicker } from './assign.js';

const CATS = [['Ultra HNI', '#14243B'], ['Urban HNI', '#1467AC'], ['Urban HNI Salaries', '#5B9BD1'], ['Rural HNI', '#1D7A52'], ['Affluent', '#5B4BB7'], ['Emerging Affluent', '#F2B230'], ['Mass Market', '#9AA5B4']];
const PAGE = 60;
const f = window.__v2leads ||= { cat: 'all', q: '', who: 'all', sort: 'id', dir: -1, limit: PAGE, sel: new Set() };

export async function render(root, ctx) {
  ctx.actionsEl.innerHTML = `<button class="btn" data-act="perf">${icon('spark', 16)}Performance Matching</button><button class="btn" data-act="rules">${icon('settings', 16)}Assignment Rules</button><button class="btn" data-act="upload">${icon('upload', 16)}Bulk Upload CSV</button>`;
  const leads = S.data.leads || [];
  const total = leads.length || 1;
  const countOf = (c) => leads.filter(l => (l.wealth_segment || 'Unknown') === c).length;
  const other = leads.length - CATS.reduce((s, [c]) => s + countOf(c), 0);

  root.innerHTML = `
    <section class="section">
      <div class="mix">
        <div class="row between"><div><span class="strong" style="font-size:22px;font-variant-numeric:tabular-nums">${leads.length}</span> <span class="muted">leads in the pool</span></div>
          <span class="small muted">${leads.filter(l => l.user_id).length} assigned to staff</span></div>
        <div class="mix-bar mt-12" aria-hidden="true">${CATS.map(([c, col]) => countOf(c) ? `<span style="flex:${countOf(c) / total};background:${col}" title="${c}: ${countOf(c)}"></span>` : '').join('')}${other ? `<span style="flex:${other / total};background:#D5DBE3"></span>` : ''}</div>
        <div class="mix-keys" role="group" aria-label="Filter by category">
          <button data-cat="all" aria-pressed="${f.cat === 'all'}">All segments <b>${leads.length}</b></button>
          ${CATS.map(([c, col]) => `<button data-cat="${c}" aria-pressed="${f.cat === c}"><i style="background:${col}"></i>${c} <b>${countOf(c)}</b></button>`).join('')}
        </div>
      </div>
      <div class="toolbar" style="background:var(--surface)">
        <div class="search grow">${icon('search')}<input class="input" id="ld-q" placeholder="Search name, location or need" aria-label="Search leads" value="${esc(f.q)}"></div>
        <div class="seg" role="group" aria-label="Assignment">${[['all', 'All'], ['open', 'Unassigned'], ['taken', 'Assigned']].map(([v, l]) => `<button data-who="${v}" aria-pressed="${f.who === v}">${l}</button>`).join('')}</div>
      </div>
      <div id="ld-table"></div>
    </section>
    <div id="ld-sel"></div>`;

  const rerender = () => render(root, ctx);
  root.querySelectorAll('[data-cat]').forEach(b => b.addEventListener('click', () => { Object.assign(f, { cat: b.dataset.cat, limit: PAGE }); rerender(); }));
  root.querySelectorAll('[data-who]').forEach(b => b.addEventListener('click', () => { Object.assign(f, { who: b.dataset.who, limit: PAGE }); rerender(); }));
  let t; root.querySelector('#ld-q').addEventListener('input', (e) => { f.q = e.target.value; f.limit = PAGE; clearTimeout(t); t = setTimeout(table, 150); });

  function rows() {
    const s = f.q.trim().toLowerCase();
    const key = { id: l => l.id, name: l => l.name, age: l => l.age, income: l => l.annual_income || 0, cibil: l => l.cibil_score || 0 }[f.sort];
    return leads.filter(l => (f.cat === 'all' || l.wealth_segment === f.cat) && (f.who === 'all' || (f.who === 'open' ? !l.user_id : !!l.user_id))
      && (!s || `${l.name} ${l.location} ${l.inferred_need} ${l.profile_tag}`.toLowerCase().includes(s)))
      .sort((a, b) => { const x = key(a), y = key(b); return (x > y ? 1 : x < y ? -1 : 0) * f.dir; });
  }
  const th = (k, l, num) => `<th class="${num ? 'num' : ''}" aria-sort="${f.sort === k ? (f.dir > 0 ? 'ascending' : 'descending') : 'none'}"><button class="sort" data-sort="${k}">${l}${f.sort === k ? (f.dir > 0 ? ' ▲' : ' ▼') : ''}</button></th>`;

  function table() {
    const list = rows(); const shown = list.slice(0, f.limit);
    f.sel = new Set([...f.sel].filter(id => list.some(l => l.id === id)));
    const allOn = shown.length && shown.every(l => f.sel.has(l.id));
    root.querySelector('#ld-table').innerHTML = list.length ? `<div class="table-wrap scroll"><table class="tbl">
      <thead><tr><th style="width:40px"><input type="checkbox" id="ld-all" ${allOn ? 'checked' : ''} aria-label="Select all shown"></th>${th('name', 'Name')}${th('age', 'Age', 1)}<th>Category</th><th>Location</th>${th('income', 'Annual income', 1)}<th>Tier</th>${th('cibil', 'CIBIL', 1)}<th>Assigned to</th></tr></thead>
      <tbody>${shown.map(l => `<tr class="is-clickable" data-lead="${l.id}">
        <td><input type="checkbox" class="ld-cb" value="${l.id}" ${f.sel.has(l.id) ? 'checked' : ''} aria-label="Select ${esc(l.name)}"></td>
        <td><span class="strong">${esc(l.name)}</span><span class="sub">${esc(l.inferred_need || '')}</span></td>
        <td class="num">${l.age ?? '—'}</td><td><span class="chip">${esc(l.wealth_segment || 'Unknown')}</span></td><td>${esc(l.location || '—')}</td>
        <td class="num">${l.annual_income ? money(l.annual_income) : '—'}</td><td>${l.tier ? status(l.tier) : '—'}</td><td class="num">${l.cibil_score || '—'}</td>
        <td>${l.user_id ? esc(userById(l.user_id)?.name || 'Unknown') : '<span class="muted">Unassigned</span>'}</td></tr>`).join('')}</tbody></table></div>
      ${list.length > shown.length ? `<div style="padding:14px 20px"><button class="btn btn-block" data-act="more">Show ${Math.min(PAGE, list.length - shown.length)} more of ${list.length - shown.length}</button></div>` : ''}`
      : empty('No leads match', leads.length ? 'Change the category or search.' : 'Upload a CSV of leads to fill the pool.');
    root.querySelector('#ld-all')?.addEventListener('change', (e) => { shown.forEach(l => e.target.checked ? f.sel.add(l.id) : f.sel.delete(l.id)); table(); });
    root.querySelectorAll('.ld-cb').forEach(c => c.addEventListener('change', () => { c.checked ? f.sel.add(Number(c.value)) : f.sel.delete(Number(c.value)); selbar(); }));
    root.querySelectorAll('[data-sort]').forEach(b => b.addEventListener('click', () => { const k = b.dataset.sort; f.dir = f.sort === k ? -f.dir : 1; f.sort = k; table(); }));
    root.querySelectorAll('tr[data-lead]').forEach(tr => tr.addEventListener('click', (e) => { if (!e.target.closest('input,button')) openLead(leads.find(l => l.id === Number(tr.dataset.lead))); }));
    selbar();
  }
  function selbar() {
    const n = f.sel.size;
    root.querySelector('#ld-sel').innerHTML = n ? `<div class="selbar" role="region" aria-label="Selected leads"><span class="small"><b>${n}</b> lead${n === 1 ? '' : 's'} selected</span>
      <button class="btn btn-sm btn-primary" data-act="assign">Assign Selected</button><button class="btn btn-sm btn-icon" data-act="clear" aria-label="Clear selection" title="Clear selection">${icon('x', 14)}</button></div>` : '';
  }

  actions(root, {
    more: () => { f.limit += PAGE; table(); },
    clear: () => { f.sel.clear(); table(); },
    assign: () => openAssign({ title: `Assign ${f.sel.size} lead${f.sel.size === 1 ? '' : 's'}`, sub: 'Assigned leads appear in the learner\'s My Leads page.',
      onAssign: async (payload) => { await api('/admin/leads/bulk-assign', { method: 'POST', body: { lead_ids: [...f.sel], ...payload } });
        toast('Leads assigned', 'good'); f.sel.clear(); await loadData(); rerender(); } }),
  });
  actions(ctx.actionsEl, { upload: () => upload(rerender), rules: () => openRules(rerender), perf: () => openPerformance(rerender) });
  table();
}

function openLead(l) {
  const fields = [['Phone', l.masked_phone], ['Age', l.age], ['Annual income', l.annual_income ? money(l.annual_income) : ''],
    ['GST turnover', l.gst_value ? `${money(l.gst_value)} a year` : ''], ['Vehicle value', l.vehicle_value ? money(l.vehicle_value) : ''],
    ['Loans & liabilities', l.liabilities ? money(l.liabilities) : ''],
    ['Assessed income', l.assessed_income != null && l.assessed_income !== l.annual_income ? `${money(l.assessed_income)} (sets the category)` : ''],
    ['Location', l.location], ['Profile', l.profile_tag],
    ['Occupation', l.occupation], ['Intent', l.intent], ['Likely need', l.inferred_need], ['Vehicle', l.vehicle_profile], ['Assets', l.asset_signal], ['Lead source', l.lead_source],
    ['Digital signal', l.digital_signal], ['EPFO status', l.epfo_status], ['GST registered', l.gst_registration], ['CIBIL score', l.cibil_score || ''], ['Confidence', l.confidence_level]]
    .filter(([, v]) => v !== undefined && v !== null && v !== '' && v !== 'Unknown');
  drawer({ title: l.name, sub: `${esc(l.wealth_segment || 'Unknown')}${l.tier ? `, ${esc(l.tier)} tier` : ''}`, body: `
    <dl class="kv">${fields.map(([k, v]) => `<dt>${k}</dt><dd>${esc(v)}</dd>`).join('')}</dl>
    <div class="callout mt-24">${l.user_id ? `Assigned to <span class="strong">${esc(userById(l.user_id)?.name || 'Unknown')}</span>.` : 'Not assigned yet. Select it in the table and choose Assign Selected.'}</div>`,
    foot: `<button class="btn" data-close>Close</button>` });
}

function upload(after) {
  const h = drawer({ title: 'Bulk Upload CSV', sub: 'Each lead is categorised automatically after upload. Active assignment rules then hand the new leads to learners.', body: `
    <label class="dropzone" for="ld-file">${icon('upload', 28)}<span class="strong">Choose a CSV file</span><span class="small muted" id="ld-fname">or drop it here</span>
      <input type="file" id="ld-file" accept=".csv" class="sr-only"></label>
    <div class="row between mt-24" style="gap:12px;flex-wrap:wrap"><h3 class="strong" style="font-size:14px">Columns we read</h3>
      <button class="btn btn-sm" id="ld-template">${icon('download', 15)}Download template</button></div>
    <p class="small muted mt-8">name, masked_phone, age, annual_income, gst_value, vehicle_value, liabilities, cibil_score, location, occupation, intent, vehicle_profile, lead_source, epfo_status, gst_registration, vahan_no, tier. Amounts are in rupees. Missing columns are left blank.</p>
    <p class="small muted mt-8">The category comes from the assessed income: annual income, plus 10% of GST turnover and 20% of vehicle value, minus 15% of loans and liabilities. Rural leads are Rural HNI from ₹20 L.</p>`,
    foot: `<button class="btn" data-close>Cancel</button><button class="btn btn-primary" id="ld-go">Upload &amp; Categorize</button>` });
  const input = h.el.querySelector('#ld-file'), zone = h.el.querySelector('.dropzone');
  h.el.querySelector('#ld-template').addEventListener('click', async (e) => {
    try {
      const t = await busy(e.currentTarget, () => api('/admin/leads/template'));
      const a = Object.assign(document.createElement('a'), { href: URL.createObjectURL(new Blob([t.csv], { type: 'text/csv' })), download: t.filename });
      document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 1000);
    } catch (err) { toast(`The template could not download: ${err.message}`, 'bad'); }
  });
  const show = () => { h.el.querySelector('#ld-fname').textContent = input.files[0]?.name || 'or drop it here'; zone.classList.toggle('has-file', !!input.files[0]); };
  input.addEventListener('change', show);
  zone.addEventListener('dragover', (e) => { e.preventDefault(); zone.classList.add('over'); });
  zone.addEventListener('dragleave', () => zone.classList.remove('over'));
  zone.addEventListener('drop', (e) => { e.preventDefault(); zone.classList.remove('over'); if (e.dataTransfer.files[0]) { input.files = e.dataTransfer.files; show(); } });
  h.el.querySelector('#ld-go').addEventListener('click', async (e) => {
    if (!input.files[0]) { toast('Choose a CSV file first.', 'warn'); return; }
    const form = new FormData(); form.append('file', input.files[0]);
    let res; try { res = await busy(e.currentTarget, () => api('/admin/leads/bulk-upload', { method: 'POST', form })); } catch { return; }
    const auto = res.auto_assigned;
    await loadData(); h.close();
    toast(`Added ${res.leads_added ?? 'all'} leads and categorised them${auto?.assigned ? `. Your rules assigned ${auto.assigned}` : ''}`, 'good');
    if (auto?.error) toast(`The rules did not run: ${auto.error}`, 'warn');
    after();
  });
}

// ── Assignment rules ────────────────────────────────────────────────────────
const plural = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`;
const audienceOf = (r) => r.channel ? `${r.channel} channel`
  : r.team_id ? ((S.data.teams || []).find(t => t.id === r.team_id)?.name || 'A sales campaign')
  : plural(r.user_ids.length, 'selected learner');
const whichLeads = (r) => r.wealth_segments.length ? r.wealth_segments.join(', ') : 'Any lead';

function reportHtml(rep) {
  const verb = rep.dry_run ? 'would be' : 'were';
  const lines = rep.rules.filter(r => r.matched || r.learners === 0).map(r => `<li><span class="strong">${esc(r.name)}</span>: ${plural(r.matched, 'lead')} matched, ${r.assigned} ${verb} assigned`
    + `${r.full ? `. ${r.full} stay unassigned because its learners hold their limit` : ''}${r.learners === 0 ? '. Nobody is in this audience' : ''}.</li>`).join('');
  return `<div class="callout ${rep.dry_run ? '' : 'good'}" role="status"><div><p><span class="strong">${rep.assigned} of ${plural(rep.pool, 'unassigned lead')} ${verb} assigned${rep.dry_run ? ' if you apply the rules now' : ''}.</span></p>
    ${lines ? `<ul class="plain-list mt-8">${lines}</ul>` : ''}${rep.unmatched ? `<p class="mt-8">${plural(rep.unmatched, 'lead')} match no active rule and stay unassigned.</p>` : ''}</div></div>`;
}

function openRules(after) {
  const h = drawer({ title: 'Assignment Rules', wide: true,
    sub: 'Rules hand out unassigned leads, top rule first. Each lead goes to the first rule it matches, and to that rule\'s learner who holds the fewest leads. New uploads are handed out the same way.',
    body: loading('Loading rules…'),
    foot: `<button class="btn" data-close>Close</button><button class="btn" data-r="preview">Preview</button><button class="btn btn-primary" data-r="apply">Apply Rules Now</button>` });
  const body = h.el.querySelector('.drawer-body');
  let data = { rules: [], wealth_segments: [] }, report = null;

  const draw = () => {
    const rules = data.rules, open = (S.data.leads || []).filter(l => !l.user_id).length;
    body.innerHTML = `${report ? reportHtml(report) : ''}
      <div class="row between ${report ? 'mt-24' : ''}"><p class="small muted">${plural(open, 'lead')} unassigned right now.</p>
        <button class="btn btn-sm" data-r="add">${icon('plus', 14)}Add Rule</button></div>
      ${rules.length ? `<ol class="plain-list rule-list mt-12">${rules.map((r, i) => `<li class="rule${r.active ? '' : ' is-off'}">
        <div class="grow"><div class="strong">${esc(r.name)}${r.active ? '' : ' <span class="chip">Off</span>'}</div>
          <div class="small muted mt-4">Leads: ${esc(whichLeads(r))}</div>
          <div class="small muted">Goes to: ${esc(audienceOf(r))}${r.max_per_learner ? `, until a learner holds ${r.max_per_learner} leads` : ''}</div></div>
        <div class="row" style="gap:6px;flex-wrap:wrap;justify-content:flex-end">
          <button class="btn btn-sm btn-icon" data-r="up" data-id="${r.id}" aria-label="Move ${esc(r.name)} up" ${i ? '' : 'disabled'}>↑</button>
          <button class="btn btn-sm btn-icon" data-r="down" data-id="${r.id}" aria-label="Move ${esc(r.name)} down" ${i < rules.length - 1 ? '' : 'disabled'}>↓</button>
          <button class="btn btn-sm" data-r="toggle" data-id="${r.id}">${r.active ? 'Switch Off' : 'Switch On'}</button>
          <button class="btn btn-sm" data-r="edit" data-id="${r.id}">${icon('edit', 14)}Edit</button>
          <button class="btn btn-sm btn-icon" data-r="delete" data-id="${r.id}" aria-label="Delete ${esc(r.name)}" title="Delete">${icon('trash', 14)}</button></div></li>`).join('')}</ol>`
      : `<div class="mt-12">${empty('No rules yet', 'Add a rule, for example: Ultra HNI leads go to the HSBC channel.')}</div>`}`;
  };
  const load = async () => { try { data = await api('/admin/leads/rules'); } catch { body.innerHTML = empty('Rules could not be loaded', 'Check that the training server is running, then open this again.'); return; } draw(); };
  const byId = (id) => data.rules.find(r => r.id === Number(id));
  const run = async (btn, dry) => {
    try { report = await busy(btn, () => api('/admin/leads/rules/apply', { method: 'POST', body: { dry_run: dry } })); } catch { return; }
    if (!dry) { await loadData(); after(); toast(`Rules assigned ${plural(report.assigned, 'lead')}`, 'good'); }
    draw();
  };

  h.el.addEventListener('click', async (e) => {
    const b = e.target.closest('[data-r]'); if (!b) return;
    const r = byId(b.dataset.id), act = b.dataset.r;
    if (act === 'add' || act === 'edit') ruleForm(act === 'edit' ? r : null, data, () => { report = null; load(); });
    else if (act === 'preview') run(b, true);
    else if (act === 'apply') {
      if (!data.rules.some(x => x.active)) { toast('Switch on or add a rule first.', 'warn'); return; }
      if (await confirmBox({ title: 'Apply the rules now?', text: 'Every unassigned lead that matches a rule is handed to a learner. Leads already assigned are not moved.', ok: 'Apply Rules' })) run(b, false);
    } else if (act === 'toggle') {
      try { await busy(b, () => api(`/admin/leads/rules/${r.id}`, { method: 'PUT', body: { ...r, active: !r.active } })); } catch { return; }
      report = null; load();
    } else if (act === 'up' || act === 'down') {
      const ids = data.rules.map(x => x.id), i = ids.indexOf(r.id), j = act === 'up' ? i - 1 : i + 1;
      [ids[i], ids[j]] = [ids[j], ids[i]];
      try { data = { ...data, ...(await busy(b, () => api('/admin/leads/rules/order', { method: 'POST', body: { ids } }))) }; } catch { return; }
      report = null; draw();
    } else if (act === 'delete') {
      if (!await confirmBox({ title: `Delete the rule "${r.name}"?`, text: 'Leads it already assigned stay with their learners.', ok: 'Delete Rule', danger: true })) return;
      try { await api(`/admin/leads/rules/${r.id}`, { method: 'DELETE' }); } catch { return; }
      toast('Rule deleted', 'good'); report = null; load();
    }
  });
  load();
}

function ruleForm(rule, data, done) {
  const r = rule || { name: '', active: true, wealth_segments: [], channel: null, team_id: null, user_ids: [], max_per_learner: 0 };
  const boxes = (name, values, chosen, label = (v) => v) => `<div style="display:flex;flex-wrap:wrap;gap:8px 20px">${values.map(v =>
    `<label class="check"><input type="checkbox" name="${name}" value="${esc(v)}" ${chosen.includes(v) ? 'checked' : ''}>${esc(label(v))}</label>`).join('')}</div>`;
  const h = drawer({ title: rule ? 'Edit Rule' : 'Add Rule', wide: true, sub: 'Choose which leads this rule takes and who receives them.', body: `
    <div class="field"><label class="label" for="rf-name">Rule name</label><input class="input" id="rf-name" maxlength="80" value="${esc(r.name)}" placeholder="For example: Ultra HNI to the HSBC channel"></div>
    <h3 class="strong mt-24" style="font-size:14px">Which leads</h3>
    <p class="small muted mt-4">Tick the wealth segments this rule takes. Leave them all empty to take any lead.</p>
    <div class="field mt-12"><span class="label">Wealth segment</span>${boxes('rf-cat', data.wealth_segments, r.wealth_segments)}</div>
    <h3 class="strong mt-24" style="font-size:14px">Who gets them</h3>
    <div id="rf-aud" class="mt-8"></div>
    <div class="field mt-24"><label class="label" for="rf-cap">Stop giving a learner leads once they hold</label>
      <div class="row" style="gap:8px"><input class="input" id="rf-cap" type="number" min="0" max="10000" step="1" value="${r.max_per_learner || 0}" style="width:110px"><span class="small muted">leads (0 for no limit)</span></div></div>
    <label class="check mt-16"><input type="checkbox" id="rf-on" ${r.active ? 'checked' : ''}>Rule is on</label>`,
    foot: `<button class="btn" data-close>Cancel</button><button class="btn btn-primary" id="rf-save">${rule ? 'Save Rule' : 'Add Rule'}</button>` });
  const mode = r.channel ? 'channel' : r.team_id ? 'team' : r.user_ids.length ? 'staff' : 'channel';
  const pick = audiencePicker(h.el.querySelector('#rf-aud'), { modes: ['channel', 'team', 'staff'],
    initial: { mode, channel: r.channel || undefined, team_id: r.team_id ?? undefined, user_ids: r.user_ids } });
  h.el.querySelector('#rf-save').addEventListener('click', async (e) => {
    const name = h.el.querySelector('#rf-name').value.trim();
    if (!name) { toast('Give the rule a name.', 'warn'); h.el.querySelector('#rf-name').focus(); return; }
    const err = pick.error(); if (err) { toast(err, 'warn'); return; }
    const ticked = (n) => [...h.el.querySelectorAll(`[name="${n}"]:checked`)].map(c => c.value);
    const body = { name, active: h.el.querySelector('#rf-on').checked, wealth_segments: ticked('rf-cat'),
      max_per_learner: Math.max(0, parseInt(h.el.querySelector('#rf-cap').value, 10) || 0), ...pick.payload() };
    try { await busy(e.currentTarget, () => api(rule ? `/admin/leads/rules/${rule.id}` : '/admin/leads/rules', { method: rule ? 'PUT' : 'POST', body })); } catch { return; }
    toast(rule ? 'Rule saved' : 'Rule added', 'good'); h.close(); done();
  });
}


// ── Performance matching ────────────────────────────────────────────────────
// Each learner's results set a tier (how many leads, which segments) and strengths pick the kind of lead.
const SKILL_COLS = [['product_knowledge', 'Product'], ['judgement', 'Judgement'], ['persuasion', 'Persuasion'], ['empathy', 'Empathy']];
const LV = { Strong: 'good', Developing: '', Weak: 'bad', 'No data': '' };  // the analytics pages' meter tones
const CT = { Clean: 'good', Warning: 'warn', Hold: 'bad' };
function openPerformance(after) {
  const h = drawer({ title: 'Performance Matching', wide: true,
    sub: 'Leads go to learners by their results: latest attempt at each test (MCQ, True/False, scenario) and last 3 scored roleplay calls. Admin rules run first; matching hands out what they leave. It also runs by itself after every graded test, scored call and upload.',
    body: loading('Reading every learner\'s results…'),
    foot: '<button class="btn" data-close>Close</button><button class="btn btn-primary" data-p="apply">Assign Now</button>' });
  const body = h.el.querySelector('.drawer-body');
  const num = (v) => v == null ? '—' : v.toFixed(1).replace(/\.0$/, '');
  const draw = (rep) => {
    const rows = [...rep.learners].sort((a, b) => (b.eligible - a.eligible) || ((b.average || 0) - (a.average || 0)));
    body.innerHTML = `<div class="callout ${rep.dry_run ? '' : 'good'}" role="status"><div><span class="strong">${rep.assigned} of ${rep.pool} pool lead${rep.pool === 1 ? '' : 's'} ${rep.dry_run ? 'would be' : 'were'} assigned by performance${rep.dry_run ? ' if you assign now' : ''}.</span>
      ${rep.rules?.assigned ? ` Admin rules ${rep.dry_run ? 'would take' : 'took'} ${rep.rules.assigned} first.` : ''}</div></div>
      <div class="table-wrap mt-16"><table class="tbl"><thead><tr><th style="min-width:180px">Learner</th><th>Tier</th><th style="min-width:230px">Skills (out of 10)</th><th>Compliance</th><th class="num">Open / cap</th><th>${rep.dry_run ? 'Would get' : 'Got'}</th></tr></thead>
      <tbody>${rows.map(r => `<tr><td><span class="strong">${esc(r.name || `User ${r.user_id}`)}</span>${r.eligible ? '' : `<span class="sub">${esc(r.blockers.join('; '))}</span>`}</td>
        <td>${r.tier ? tag(r.tier, r.tier === 'Platinum' || r.tier === 'Gold' ? 'good' : r.tier === 'Silver' ? 'info' : '') : tag('No leads', 'bad')}</td>
        <td><div style="display:grid;gap:6px">${SKILL_COLS.map(([k, l]) => `<div class="score" title="${esc(l)}: ${esc(r.levels[k])}"><span class="small muted" style="width:76px">${l}</span><b>${num(r.skills[k])}</b>${meter(r.skills[k] == null ? 0 : r.skills[k] * 10, LV[r.levels[k]])}</div>`).join('')}</div></td>
        <td>${tag(r.compliance, CT[r.compliance])}</td><td class="num">${r.eligible ? `${r.open_leads} / ${r.cap}` : `${r.open_leads} / —`}</td>
        <td>${r.new_leads.length ? `<details><summary class="small" style="cursor:pointer">${r.new_leads.length} lead${r.new_leads.length === 1 ? '' : 's'}</summary><ul class="small mt-8" style="padding-left:16px;display:grid;gap:4px">${r.new_leads.map(l => `<li><span class="strong">${esc(l.name)}</span> (${esc(l.wealth_segment)})<div class="muted">${esc(l.reason)}</div></li>`).join('')}</ul></details>` : '<span class="muted small">—</span>'}</td></tr>`).join('')}</tbody></table></div>
      <p class="small muted mt-16">Skills are out of 10 (Strong 7+, Developing 5–7, Weak under 5). Tiers: Starter 5 leads (Mass Market, Emerging Affluent), Silver 10 (+ Affluent, average 5.5+),
        Gold 15 (+ HNI segments, average 7+, no weak skill, clean compliance), Platinum 20 (+ Ultra HNI, average 8+, product knowledge and judgement 8+, clean).
        A lead counts as open until the learner completes a scored practice call on it. Customers aged 60+ go only to learners with clean compliance and empathy 6+.</p>`;
  };
  const load = async () => { try { draw(await api('/admin/leads/performance')); } catch (e) { body.innerHTML = `<div class="callout bad">The results could not be read: ${esc(e.message)}</div>`; } };
  h.el.querySelector('[data-p="apply"]').addEventListener('click', async (e) => {
    const btn = e.currentTarget;  // gone from the event once the dialog is awaited
    if (!await confirmBox({ title: 'Assign leads by performance now?', text: 'Unassigned leads are handed to learners by their results. Leads already assigned are not moved.', ok: 'Assign Now' })) return;
    let rep; try { rep = await busy(btn, () => api('/admin/leads/performance/apply', { method: 'POST' })); } catch { return; }
    draw(rep); await loadData(); after(); toast(`Assigned ${rep.assigned} lead${rep.assigned === 1 ? '' : 's'} by performance`, 'good');
  });
  load();
}
