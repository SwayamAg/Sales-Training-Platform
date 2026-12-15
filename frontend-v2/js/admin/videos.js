// Training Videos (admin): products and their generated modules — approve, re-render, assign, archive.
// A product whose course is still generating, or whose videos are still rendering, says so (and the page
// refreshes itself until they finish) instead of showing "Needs Review".
import { S, api, esc, icon, status, tag, meter, fmtDate, channels, videoPackages, chapterNo, videoBody, videoState, parseJSON, md,
  actions, drawer, confirmBox, busy, toast, loadData, empty } from '../core.js';
import { openAssign } from './assign.js';

const PRODUCT_TYPES = ['Term Insurance', 'Unit Linked Insurance Plans', 'Tax Saving Plan', 'Retirement Plans', 'Saving Plans', 'Child Insurance Plans', 'Insurance Riders', 'GIFT City', 'Online Life Insurance', 'Group Insurance Plans'];
const CATEGORIES = ['Product Training', 'Sales Pitch', 'Compliance Training', 'Onboarding', 'FAQ', 'Soft Skills'];
const f = window.__v2videos ||= { q: '', type: '', ch: '', archived: false, timer: null };
const RUNNING = ['queued', 'running'];

export async function render(root, ctx) {
  ctx.actionsEl.innerHTML = `<a class="btn btn-primary" href="#/admin/content">${icon('plus', 16)}Add content</a>`;
  clearTimeout(f.timer);
  let runs = {};
  try { runs = await api('/admin/auto-generation'); } catch { /* the list still renders without it */ }
  if (ctx.stale()) return;
  const vids = videoPackages();
  const rows = S.data.policies
    .filter(p => !!p.is_archived === f.archived)
    .filter(p => !f.q || `${p.title} ${p.summary}`.toLowerCase().includes(f.q.toLowerCase()))
    .filter(p => !f.type || p.product_type === f.type)
    .filter(p => !f.ch || (p.channel || 'HSBC').split(',').map(s => s.trim()).includes(f.ch));
  const archivedCount = S.data.policies.filter(p => p.is_archived).length;

  root.innerHTML = `
    <section class="section">
      <div class="toolbar">
        <div class="search grow">${icon('search')}<input class="input" id="v-q" placeholder="Search products" value="${esc(f.q)}"></div>
        <select class="select" id="v-type"><option value="">All product types</option>${PRODUCT_TYPES.map(t => `<option ${t === f.type ? 'selected' : ''}>${t}</option>`).join('')}</select>
        <select class="select" id="v-ch"><option value="">All channels</option>${channels().map(c => `<option ${c === f.ch ? 'selected' : ''}>${esc(c)}</option>`).join('')}</select>
        <div class="seg" role="group" aria-label="Show"><button data-arch="0" aria-pressed="${!f.archived}">Active</button><button data-arch="1" aria-pressed="${f.archived}">Archived<span class="n">${archivedCount}</span></button></div>
      </div>
      ${rows.length ? `<div class="table-wrap"><table class="tbl">
        <thead><tr><th>Product</th><th>Channels</th><th>Modules approved</th><th>Status</th><th class="num">Actions</th></tr></thead>
        <tbody>${rows.map(p => {
          const pv = vids.filter(v => v.policy_id === p.id);
          const ok = pv.filter(v => v.status === 'Approved').length;
          const broken = pv.filter(v => videoState(v) === 'missing').length;
          const unrendered = pv.filter(v => videoState(v) === 'unrendered').length;
          const rendering = pv.filter(v => videoState(v) === 'rendering').length;
          const run = runs[p.id], generating = run && RUNNING.includes(run.status);
          const published = p.approval_status === 'Approved' || (pv.length && ok === pv.length);
          const state = generating ? `${tag('Generating', 'info')}<span class="sub">${esc(stageText(run))}</span>`
            : rendering ? `${tag('Rendering', 'info')}<span class="sub">${rendering} video${rendering > 1 ? 's' : ''} rendering</span>`
            : run?.status === 'failed' && !pv.length ? tag('Generation failed', 'bad')
            : status(published ? 'Published' : 'Needs Review');
          return `<tr class="is-clickable" data-open="${p.id}">
            <td><span class="strong">${esc(p.title)}</span><span class="sub">${esc(p.product_type || p.category || '')}</span></td>
            <td><div class="row" style="gap:4px">${(p.channel || 'HSBC').split(',').map(c => `<span class="chip channel">${esc(c.trim())}</span>`).join('')}</div></td>
            <td><div class="score"><b>${ok}/${pv.length}</b>${meter(pv.length ? (ok / pv.length) * 100 : 0, 'good')}</div>${broken ? `<span class="sub" style="color:var(--red)">${broken} render${broken > 1 ? 's' : ''} failed</span>` : ''}${unrendered ? `<span class="sub" style="color:var(--amber)">${unrendered} not rendered yet</span>` : ''}</td>
            <td>${state}</td>
            <td class="actions">
              <button class="btn btn-sm" data-act="assign" data-id="${p.id}">Assign</button>
              <button class="btn btn-sm btn-icon" data-act="edit" data-id="${p.id}" aria-label="Edit ${esc(p.title)}" title="Edit">${icon('edit', 16)}</button>
              <button class="btn btn-sm btn-icon" data-act="archive" data-id="${p.id}" aria-label="${p.is_archived ? 'Unarchive' : 'Archive'} ${esc(p.title)}" title="${p.is_archived ? 'Unarchive' : 'Archive'}">${icon('archive', 16)}</button>
              <button class="btn btn-sm btn-icon btn-danger" data-act="del" data-id="${p.id}" aria-label="Delete ${esc(p.title)}" title="Delete">${icon('trash', 16)}</button>
            </td></tr>`;
        }).join('')}</tbody></table></div>`
        : empty(f.archived ? 'No archived products' : 'No products match', f.archived ? 'Archived products are hidden from learners.' : 'Change the filters, or upload a document in Create Content.')}
    </section>`;

  const rerender = () => render(root, ctx);
  // Keep the list current while anything is generating or rendering (stops when the admin leaves the page)
  // FUTURE: polls every 6 s. A server-sent events stream (/admin/auto-generation/events) would push changes instead.
  const busyNow = Object.values(runs).some(r => RUNNING.includes(r.status)) || vids.some(v => videoState(v) === 'rendering');
  if (busyNow) f.timer = setTimeout(async () => { if (ctx.stale() || !root.isConnected) return; await loadData(); if (!ctx.stale()) rerender(); }, 6000);
  root.querySelector('#v-q').addEventListener('input', debounce((e) => { f.q = e.target.value; rerender().then(() => { const i = root.querySelector('#v-q'); i.focus(); i.setSelectionRange(i.value.length, i.value.length); }); }, 250));
  root.querySelector('#v-type').addEventListener('change', (e) => { f.type = e.target.value; rerender(); });
  root.querySelector('#v-ch').addEventListener('change', (e) => { f.ch = e.target.value; rerender(); });
  root.querySelectorAll('[data-arch]').forEach(b => b.addEventListener('click', () => { f.archived = b.dataset.arch === '1'; rerender(); }));
  root.querySelectorAll('[data-open]').forEach(tr => tr.addEventListener('click', (e) => { if (!e.target.closest('button')) openProduct(Number(tr.dataset.open), rerender); }));

  actions(root, {
    assign: (b) => {
      const p = S.data.policies.find(x => x.id === Number(b.dataset.id));
      openAssign({ title: `Assign ${p.title}`, sub: 'Learners you choose see this product in Training Videos.',
        alreadyAssigned: parseJSON(p.user_ids || '[]', []),
        onAssign: async (payload) => { await api(`/admin/policies/${p.id}/assign`, { method: 'PUT', body: { asset_id: p.id, ...payload } }); toast('Training assigned', 'good'); await loadData(); rerender(); } });
    },
    edit: (b) => editProduct(Number(b.dataset.id), rerender),
    archive: async (b) => {
      const p = S.data.policies.find(x => x.id === Number(b.dataset.id));
      const verb = p.is_archived ? 'Unarchive' : 'Archive';
      if (!(await confirmBox({ title: `${verb} ${p.title}?`, text: p.is_archived ? 'Learners will see it again.' : 'Learners will no longer see it. You can unarchive it later.', ok: verb }))) return;
      await busy(b, () => api(`/admin/policies/${p.id}/archive`, { method: 'PUT' }));
      toast(`${p.title} ${verb.toLowerCase()}d`, 'good'); await loadData(); rerender();
    },
    del: async (b) => {
      const p = S.data.policies.find(x => x.id === Number(b.dataset.id));
      if (!(await confirmBox({ title: `Delete ${p.title}?`, text: 'Its videos and question banks are deleted too. This cannot be undone.', ok: 'Delete product', danger: true }))) return;
      await busy(b, () => api(`/policies/${p.id}`, { method: 'DELETE' }));
      toast(`${p.title} deleted`, 'good'); await loadData(); rerender();
    },
  });
}

function stageText(run) {
  const st = { queued: 'Queued', planning: 'Planning modules', scripting: 'Writing scripts', reviewing: 'Reviewing scripts' }[run.stage] || 'Starting';
  return `${st}${run.progress_percent ? ` · ${run.progress_percent}%` : ''}`;
}

function debounce(fn, ms) { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; }

function openProduct(id, after) {
  const p = S.data.policies.find(x => x.id === id);
  const draw = () => {
    const pv = videoPackages().filter(v => v.policy_id === id).sort((a, b) => chapterNo(a) - chapterNo(b) || a.id - b.id);
    return `
      ${p.summary ? `<p class="prose">${esc(p.summary)}</p>` : ''}
      <dl class="kv mt-16"><dt>Product type</dt><dd>${esc(p.product_type || '—')}</dd><dt>Category</dt><dd>${esc(p.category || '—')}</dd>
        <dt>Channels</dt><dd>${esc(p.channel || 'HSBC')}</dd><dt>Target customer</dt><dd>${targetList(p.target_customer)}</dd></dl>
      <div class="row between mt-24"><h3 class="strong" style="font-size:15px">Modules (${pv.length})</h3>${pv.filter(v => videoState(v) === 'rendering').length > 1 ? `<button class="btn btn-sm btn-danger" data-act="stop-all">${icon('x', 14)}Stop all ${pv.filter(v => videoState(v) === 'rendering').length} renders</button>` : ''}</div>
      ${pv.length ? `<ul class="list mt-8" style="border:1px solid var(--line);border-radius:var(--r-section)">${pv.map((v, i) => {
        const b = videoBody(v), s = videoState(v);
        return `<li style="align-items:flex-start;flex-direction:column;gap:10px">
          <div class="row between" style="width:100%"><div class="grow"><div class="title">${i + 1}. ${esc(b.module_title || v.title)}${b.video_type === 'remedial' ? ` ${tag('Remedial · shown after a failed test', '')}` : ''}</div>
            <div class="meta">${esc(v.chapter || '')}${b.duration_seconds ? ` · ${Math.round(b.duration_seconds / 6) / 10} min` : ''}</div></div>${s === 'rendering' ? tag('Rendering', 'info') : status(v.status === 'Approved' ? 'Approved' : 'Needs Review')}</div>
          ${s === 'ready' ? `<details style="width:100%"><summary class="btn btn-sm" style="list-style:none">${icon('play', 14)}Preview video</summary><div class="player mt-8"><video controls preload="none" src="${esc(b.preview_video_url)}"></video></div></details>`
            : s === 'rendering' ? `<div class="callout" style="width:100%">The video is rendering. This takes a few minutes per video; this page updates when it is ready.</div>`
            : s === 'unrendered' ? `<div class="callout warn" style="width:100%">${b.render_error && /stopped/i.test(b.render_error) ? 'Rendering was stopped. The script is kept; render it again when you are ready.' : 'The script is ready but the video has not been rendered yet. Render it so learners can watch this module.'}</div>`
            : `<div class="callout bad" style="width:100%"><div>${b.render_status === 'Preview Failed' ? 'The video render failed.' : 'The video file is missing.'} Learners cannot watch this module until it is rendered again.${b.render_error ? `<div class="tiny mt-8" style="opacity:.85">${esc(b.render_error)}</div>` : ''}</div></div>`}
          <details style="width:100%"><summary class="small strong" style="cursor:pointer;color:var(--blue)">Script and notes</summary>
            <div class="mt-8 small">${b.learning_objective ? `<p><span class="strong">Objective:</span> ${esc(b.learning_objective)}</p>` : ''}
            ${b.chapter_summary ? `<p class="mt-8">${esc(b.chapter_summary)}</p>` : ''}
            ${b.full_script ? `<div class="mt-8" style="max-height:280px;overflow:auto;padding:12px;background:var(--sunken);border-radius:var(--r-control)">${md(b.full_script)}</div>` : ''}</div></details>
          <div class="row">
            ${v.status !== 'Approved' ? `<button class="btn btn-sm btn-primary" data-act="approve" data-v="${v.id}">${icon('check', 14)}Approve</button>` : ''}
            ${s === 'rendering' ? `<button class="btn btn-sm btn-danger" data-act="stop" data-v="${v.id}">${icon('x', 14)}Stop render</button>` : ''}
            ${s === 'missing' || s === 'unrendered' ? `<button class="btn btn-sm" data-act="render" data-v="${v.id}">${icon('refresh', 14)}${s === 'unrendered' ? 'Render video' : 'Re-render'}</button>` : ''}
            <button class="btn btn-sm" data-act="assign-v" data-v="${v.id}">Assign this module</button>
            <button class="btn btn-sm btn-danger" data-act="del-v" data-v="${v.id}">Delete</button>
          </div></li>`;
      }).join('')}</ul>` : `<div class="callout mt-8">No modules yet. Generate a video course for this product in Create Content.</div>`}`;
  };
  const pending = () => videoPackages().filter(v => v.policy_id === id && v.status !== 'Approved');
  const h = drawer({ title: p.title, sub: `${esc(p.product_type || '')}`, wide: true, body: draw(),
    foot: `<button class="btn" data-close>Close</button>${pending().length ? `<button class="btn btn-primary" data-act="approve-all">Approve all ${pending().length} modules</button>` : ''}`,
    onClose: after });
  const redraw = async () => { await loadData(); if (h.el.isConnected) h.el.querySelector('.drawer-body').innerHTML = draw(); };
  // While one of its videos renders, refresh the drawer so the player appears when the render finishes.
  // A refresh replaces the drawer's HTML, so it waits while the admin has a preview open: it would close the player mid-play.
  const previewOpen = () => !!h.el.querySelector('.drawer-body details[open] video');
  const watch = () => setTimeout(async () => {
    if (!h.el.isConnected) return;
    if (!previewOpen() && videoPackages().some(v => v.policy_id === id && videoState(v) === 'rendering')) await redraw();
    watch();
  }, 6000);
  watch();
  actions(h.el, {
    approve: async (b) => { await busy(b, () => api(`/assets/${b.dataset.v}/approve`, { method: 'POST' })); toast('Module approved', 'good'); await redraw(); },
    'approve-all': async (b) => { await busy(b, () => Promise.all(pending().map(v => api(`/assets/${v.id}/approve`, { method: 'POST' })))); toast('All modules approved', 'good'); b.remove(); await redraw(); },
    render: async (b) => { await busy(b, () => api(`/assets/${b.dataset.v}/render-video`, { method: 'POST' })); toast('Video render started. It takes a few minutes; the list updates when it is ready.', 'good'); await redraw(); },
    stop: async (b) => {
      if (!(await confirmBox({ title: 'Stop this render?', text: 'The script is kept. Render video starts it again from the beginning.', ok: 'Stop render', danger: true }))) return;
      await busy(b, () => api(`/assets/${b.dataset.v}/stop-render`, { method: 'POST' })); toast('Render stopped', 'good'); await redraw();
    },
    'stop-all': async (b) => {
      const ids = videoPackages().filter(v => v.policy_id === id && videoState(v) === 'rendering').map(v => v.id);
      if (!(await confirmBox({ title: `Stop all ${ids.length} renders?`, text: 'The scripts are kept. Render video starts each one again from the beginning.', ok: 'Stop all', danger: true }))) return;
      const done = await busy(b, () => Promise.allSettled(ids.map(v => api(`/assets/${v}/stop-render`, { method: 'POST' }))));
      const ok = (done || []).filter(r => r.status === 'fulfilled').length;
      toast(ok === ids.length ? `${ok} renders stopped` : `${ok} of ${ids.length} renders stopped; the others had already finished`, ok ? 'good' : 'warn'); await redraw();
    },
    'del-v': async (b) => {
      if (!(await confirmBox({ title: 'Delete this module?', text: 'Learners lose access to it. This cannot be undone.', ok: 'Delete module', danger: true }))) return;
      await busy(b, () => api(`/assets/${b.dataset.v}`, { method: 'DELETE' })); toast('Module deleted', 'good'); await redraw();
    },
    'assign-v': (b) => openAssign({ title: 'Assign this module', onAssign: async (payload) => { await api('/admin/assets/assign', { method: 'POST', body: { asset_id: Number(b.dataset.v), ...payload } }); toast('Video assigned', 'good'); } }),
  });
}

function editProduct(id, after) {
  const p = S.data.policies.find(x => x.id === id);
  const chosen = (p.channel || 'HSBC').split(',').map(s => s.trim());
  const h = drawer({
    title: `Edit ${p.title}`,
    body: `<form id="ep">
      <div class="field"><label for="ep-title">Title <span class="req">*</span></label><input class="input" id="ep-title" value="${esc(p.title)}"></div>
      <div class="form-grid mt-16">
        <div class="field"><label for="ep-type">Product type</label><select class="select" id="ep-type">${PRODUCT_TYPES.map(t => `<option ${t === p.product_type ? 'selected' : ''}>${t}</option>`).join('')}</select></div>
        <div class="field"><label for="ep-cat">Category</label><select class="select" id="ep-cat">${CATEGORIES.map(t => `<option ${t === p.category ? 'selected' : ''}>${t}</option>`).join('')}</select></div>
      </div>
      <div class="field mt-16"><span class="label">Channels</span><div class="row">${channels().map(c => `<label class="check"><input type="checkbox" class="ep-ch" value="${esc(c)}" ${chosen.includes(c) ? 'checked' : ''}> ${esc(c)}</label>`).join('')}</div></div>
      <div class="field"><label for="ep-sum">Summary</label><textarea class="textarea" id="ep-sum" rows="4">${esc(p.summary || '')}</textarea></div>
      <div class="field"><label for="ep-target">Target customer</label><textarea class="textarea" id="ep-target" rows="2">${esc(p.target_customer || '')}</textarea></div>
    </form>`,
    foot: `<button class="btn" data-close>Cancel</button><button class="btn btn-primary" id="ep-save">Save changes</button>`,
  });
  h.el.querySelector('#ep-save').addEventListener('click', async (e) => {
    const title = h.el.querySelector('#ep-title').value.trim();
    if (!title) { toast('Enter a title.', 'warn'); return; }
    const body = { title, product_type: h.el.querySelector('#ep-type').value, category: h.el.querySelector('#ep-cat').value,
      channel: [...h.el.querySelectorAll('.ep-ch:checked')].map(c => c.value).join(', '),
      summary: h.el.querySelector('#ep-sum').value.trim(), target_customer: h.el.querySelector('#ep-target').value.trim() };
    await busy(e.currentTarget, () => api(`/policies/${p.id}`, { method: 'PUT', body }));
    toast('Changes saved', 'good'); h.close(); await loadData(); after();
  });
}

// target_customer is stored either as plain text or as a JSON array of descriptions.
function targetList(v) {
  if (!v) return '—';
  if (typeof v === 'string' && v.trim().startsWith('[')) { try { v = JSON.parse(v); } catch { /* show as text */ } }
  return Array.isArray(v) ? `<ul class="plain-list">${v.map(x => `<li>${esc(x)}</li>`).join('')}</ul>` : esc(v);
}
