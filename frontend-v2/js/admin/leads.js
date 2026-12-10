// Leads (admin): the lead pool — category mix, filter, bulk upload CSV, assign selected.
import { S, api, esc, icon, status, money, userById, actions, drawer, busy, toast, loadData, empty } from '../core.js';
import { openAssign } from './assign.js';

const CATS = [['Ultra HNI', '#14243B'], ['Urban HNI', '#1467AC'], ['Urban HNI Salaries', '#5B9BD1'], ['Rural HNI', '#1D7A52'], ['Emerging Affluent', '#F2B230'], ['Mass Market', '#9AA5B4']];
const PAGE = 60;
const f = window.__v2leads ||= { cat: 'all', q: '', who: 'all', sort: 'id', dir: -1, limit: PAGE, sel: new Set() };

export async function render(root, ctx) {
  ctx.actionsEl.innerHTML = `<button class="btn" data-act="upload">${icon('upload', 16)}Bulk Upload CSV</button>`;
  const leads = S.data.leads || [];
  const total = leads.length || 1;
  const countOf = (c) => leads.filter(l => (l.category || 'Unknown') === c).length;
  const other = leads.length - CATS.reduce((s, [c]) => s + countOf(c), 0);

  root.innerHTML = `
    <section class="section">
      <div class="mix">
        <div class="row between"><div><span class="strong" style="font-size:22px;font-variant-numeric:tabular-nums">${leads.length}</span> <span class="muted">leads in the pool</span></div>
          <span class="small muted">${leads.filter(l => l.assigned_to_id).length} assigned to staff</span></div>
        <div class="mix-bar mt-12" aria-hidden="true">${CATS.map(([c, col]) => countOf(c) ? `<span style="flex:${countOf(c) / total};background:${col}" title="${c}: ${countOf(c)}"></span>` : '').join('')}${other ? `<span style="flex:${other / total};background:#D5DBE3"></span>` : ''}</div>
        <div class="mix-keys" role="group" aria-label="Filter by category">
          <button data-cat="all" aria-pressed="${f.cat === 'all'}">All categories <b>${leads.length}</b></button>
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
    return leads.filter(l => (f.cat === 'all' || l.category === f.cat) && (f.who === 'all' || (f.who === 'open' ? !l.assigned_to_id : !!l.assigned_to_id))
      && (!s || `${l.name} ${l.location} ${l.inferred_need} ${l.segment}`.toLowerCase().includes(s)))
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
        <td class="num">${l.age ?? '—'}</td><td><span class="chip">${esc(l.category || 'Unknown')}</span></td><td>${esc(l.location || '—')}</td>
        <td class="num">${l.annual_income ? money(l.annual_income) : '—'}</td><td>${l.tier ? status(l.tier) : '—'}</td><td class="num">${l.cibil_score || '—'}</td>
        <td>${l.assigned_to_id ? esc(userById(l.assigned_to_id)?.name || 'Unknown') : '<span class="muted">Unassigned</span>'}</td></tr>`).join('')}</tbody></table></div>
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
  actions(ctx.actionsEl, { upload: () => upload(rerender) });
  table();
}

function openLead(l) {
  const fields = [['Phone', l.masked_phone], ['Age', l.age], ['Annual income', l.annual_income ? money(l.annual_income) : ''], ['Location', l.location], ['Segment', l.segment],
    ['Family', l.family_profile], ['Intent', l.intent], ['Likely need', l.inferred_need], ['Vehicle', l.vehicle_profile], ['Assets', l.asset_signal], ['Lead source', l.lead_source],
    ['Digital signal', l.digital_signal], ['EPFO status', l.epfo_status], ['GST registered', l.gst_registration], ['CIBIL score', l.cibil_score || ''], ['Confidence', l.confidence_level]]
    .filter(([, v]) => v !== undefined && v !== null && v !== '' && v !== 'Unknown');
  drawer({ title: l.name, sub: `${esc(l.category || 'Unknown')}${l.tier ? `, ${esc(l.tier)} tier` : ''}`, body: `
    <dl class="kv">${fields.map(([k, v]) => `<dt>${k}</dt><dd>${esc(v)}</dd>`).join('')}</dl>
    <div class="callout mt-24">${l.assigned_to_id ? `Assigned to <span class="strong">${esc(userById(l.assigned_to_id)?.name || 'Unknown')}</span>.` : 'Not assigned yet. Select it in the table and choose Assign Selected.'}</div>`,
    foot: `<button class="btn" data-close>Close</button>` });
}

function upload(after) {
  const h = drawer({ title: 'Bulk Upload CSV', sub: 'Each lead is categorised automatically after upload.', body: `
    <label class="dropzone" for="ld-file">${icon('upload', 28)}<span class="strong">Choose a CSV file</span><span class="small muted" id="ld-fname">or drop it here</span>
      <input type="file" id="ld-file" accept=".csv" class="sr-only"></label>
    <h3 class="strong mt-24" style="font-size:14px">Columns we read</h3>
    <p class="small muted mt-8">name, masked_phone, age, annual_income, location, family_profile, intent, vehicle_profile, lead_source, cibil_score. Missing columns are left blank.</p>`,
    foot: `<button class="btn" data-close>Cancel</button><button class="btn btn-primary" id="ld-go">Upload &amp; Categorize</button>` });
  const input = h.el.querySelector('#ld-file'), zone = h.el.querySelector('.dropzone');
  const show = () => { h.el.querySelector('#ld-fname').textContent = input.files[0]?.name || 'or drop it here'; zone.classList.toggle('has-file', !!input.files[0]); };
  input.addEventListener('change', show);
  zone.addEventListener('dragover', (e) => { e.preventDefault(); zone.classList.add('over'); });
  zone.addEventListener('dragleave', () => zone.classList.remove('over'));
  zone.addEventListener('drop', (e) => { e.preventDefault(); zone.classList.remove('over'); if (e.dataTransfer.files[0]) { input.files = e.dataTransfer.files; show(); } });
  h.el.querySelector('#ld-go').addEventListener('click', async (e) => {
    if (!input.files[0]) { toast('Choose a CSV file first.', 'warn'); return; }
    const form = new FormData(); form.append('file', input.files[0]);
    let res; try { res = await busy(e.currentTarget, () => api('/admin/leads/bulk-upload', { method: 'POST', form })); } catch { return; }
    await loadData(); h.close(); toast(`Added ${res.leads_added ?? 'all'} leads and categorised them`, 'good'); after();
  });
}
