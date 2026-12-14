// Training Videos (learner): a library of products, then a course view with player, chapters and AI study notes.
import { S, api, esc, icon, tag, meter, md, authUrl, parseJSON, videoBody, videoState, loadData, toast, loading, empty, chapterNo } from '../core.js';

const st = window.__v2learn ||= { view: 'library', policy: null, video: null, tab: 'notes', q: '', plan: 'All', mine: false, notes: {} };
const PLAN_TYPES = ['Term Insurance', 'Unit Linked Insurance Plans', 'Tax Saving Plan', 'Retirement Plans', 'Saving Plans', 'Child Insurance Plans'];

function scope() {
  const ch = S.user.channel || 'HSBC';
  const policies = S.data.policies.filter(p => ((p.channel || '').includes(ch) || ch === 'Other') && !p.is_archived);
  // Remedial videos are offered after a failed test (Assessments), not listed as part of the course
  const videos = S.data.assets.filter(a => a.asset_type === 'video_package' && a.status === 'Approved' && videoBody(a).video_type !== 'remedial');
  const watched = new Set((S.data.user_progress || []).filter(p => p.user_id === S.user.id && p.progress_type === 'video_watched').map(p => p.asset_id));
  return { policies, videos, watched };
}
const assignedToMe = (p) => parseJSON(p.user_ids || '[]', []).includes?.(S.user.id);
export async function render(root, ctx) {
  const { policies, videos } = scope();
  if (!policies.length || !videos.length) {
    root.innerHTML = `<section class="section">${empty('No approved training videos yet', 'Your trainers are preparing content for your channel. Check back soon.')}</section>`; return;
  }
  if (st.view === 'course' && policies.some(p => p.id === st.policy)) return course(root, ctx);
  st.view = 'library'; library(root, ctx);
}

function library(root, ctx) {
  const { policies, videos, watched } = scope();
  const s = st.q.toLowerCase();
  const list = policies.filter(p => (!s || `${p.title} ${p.summary || ''}`.toLowerCase().includes(s)) && (st.plan === 'All' || p.product_type === st.plan || p.category === st.plan) && (!st.mine || assignedToMe(p)));
  root.innerHTML = `
    <section class="section">
      <div class="toolbar">
        <div class="search grow">${icon('search')}<input class="input" id="lv-q" placeholder="Search training" aria-label="Search training" value="${esc(st.q)}"></div>
        <select class="select" id="lv-plan" aria-label="Plan type"><option value="All">All plan types</option>${PLAN_TYPES.map(t => `<option ${t === st.plan ? 'selected' : ''}>${t}</option>`).join('')}</select>
        <label class="check small" style="align-items:center"><input type="checkbox" id="lv-mine" ${st.mine ? 'checked' : ''}> Assigned to me</label>
      </div>
      ${list.length ? `<ul class="list">${list.map(p => {
        const pv = videos.filter(v => v.policy_id === p.id); const done = pv.filter(v => watched.has(v.id)).length; const pc = pv.length ? Math.round(100 * done / pv.length) : 0;
        return `<li class="is-clickable" data-open="${p.id}" tabindex="0" role="button" aria-label="Open ${esc(p.title)}" style="align-items:flex-start;padding:16px 20px">
          <span class="thumb" style="width:132px;flex:0 0 132px">${icon('play', 26)}${pc === 100 ? '<span class="done-mark">Done</span>' : ''}</span>
          <div class="grow"><div class="row" style="gap:8px"><span class="title" style="font-size:16px">${esc(p.title)}</span>${assignedToMe(p) ? tag('Assigned', 'warn') : ''}</div>
            <p class="small muted mt-8" style="max-width:72ch;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden">${esc(p.summary || '')}</p>
            <div class="score mt-12" style="max-width:360px"><b class="small">${done}/${pv.length}</b>${meter(pc, pc === 100 ? 'good' : 'blue')}<span class="small muted">${pv.length} module${pv.length === 1 ? '' : 's'}</span></div></div>
          ${icon('chevR', 18)}</li>`; }).join('')}</ul>` : empty('No training matches', 'Change the search or filters.')}
    </section>`;
  const open = (id) => { Object.assign(st, { view: 'course', policy: id, video: null }); render(root, ctx); window.scrollTo({ top: 0 }); };
  root.querySelectorAll('[data-open]').forEach(li => { li.addEventListener('click', () => open(Number(li.dataset.open))); li.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); open(Number(li.dataset.open)); } }); });
  let t; root.querySelector('#lv-q').addEventListener('input', (e) => { st.q = e.target.value; clearTimeout(t); t = setTimeout(() => { library(root, ctx); const i = root.querySelector('#lv-q'); i.focus(); i.setSelectionRange(i.value.length, i.value.length); }, 200); });
  root.querySelector('#lv-plan').addEventListener('change', (e) => { st.plan = e.target.value; library(root, ctx); });
  root.querySelector('#lv-mine').addEventListener('change', (e) => { st.mine = e.target.checked; library(root, ctx); });
}

function course(root, ctx) {
  const { policies, videos, watched } = scope();
  const p = policies.find(x => x.id === st.policy);
  const pv = videos.filter(v => v.policy_id === p.id).sort((a, b) => chapterNo(a) - chapterNo(b) || a.id - b.id);
  if (!pv.some(v => v.id === st.video)) st.video = (pv.find(v => !watched.has(v.id)) || pv[0])?.id ?? null;
  const v = pv.find(x => x.id === st.video);
  const done = pv.filter(x => watched.has(x.id)).length;
  const pc = pv.length ? Math.round(100 * done / pv.length) : 0;
  ctx.actionsEl.innerHTML = `<button class="btn" id="lv-back">${icon('chevL', 16)}All training</button>`;
  ctx.actionsEl.querySelector('#lv-back').addEventListener('click', () => { st.view = 'library'; ctx.actionsEl.innerHTML = ''; render(root, ctx); });

  root.innerHTML = `<div class="course">
    <aside class="section" style="align-self:start;position:sticky;top:84px">
      <div class="section-body" style="padding-bottom:14px">
        <label class="small strong" for="lv-pol">Product</label>
        <select class="select mt-8" id="lv-pol">${policies.map(x => `<option value="${x.id}" ${x.id === p.id ? 'selected' : ''}>${esc(x.title)}</option>`).join('')}</select>
        <div class="score mt-12"><b class="small">${pc}%</b>${meter(pc, pc === 100 ? 'good' : 'blue')}</div>
        <div class="small muted mt-8">${done} of ${pv.length} modules watched</div>
        <a class="btn btn-sm btn-block mt-12" href="${authUrl(`/api/policies/${p.id}/pdf`)}" target="_blank" rel="noopener">${icon('doc', 15)}View Original PDF</a>
      </div>
      ${pv.length ? `<ol class="chapters" style="border-top:1px solid var(--line-2)">${pv.map((x, i) => { const b = videoBody(x); const w = watched.has(x.id);
        return `<li><button data-v="${x.id}" aria-current="${x.id === st.video}"><span class="tick ${w ? 'done' : ''}" aria-hidden="true">${w ? icon('check', 12) : i + 1}</span>
          <span><span class="ct" style="display:block">${esc(b.module_title || x.title)}</span><span class="cm">${w ? 'Watched' : `${b.estimated_minutes || 4} min`}</span></span></button></li>`; }).join('')}</ol>`
        : '<p class="small muted" style="padding:14px 20px">No modules for this product yet.</p>'}
    </aside>
    <div>${v ? lesson(v, p) : `<section class="section">${empty('No modules yet', 'Choose another product.')}</section>`}</div>
  </div>`;

  root.querySelector('#lv-pol').addEventListener('change', (e) => { Object.assign(st, { policy: Number(e.target.value), video: null }); course(root, ctx); });
  root.querySelectorAll('[data-v]').forEach(b => b.addEventListener('click', () => { st.video = Number(b.dataset.v); course(root, ctx); root.querySelector('video')?.play().catch(() => {}); }));
  if (!v) return;
  root.querySelectorAll('[data-tab]').forEach(b => b.addEventListener('click', () => { st.tab = b.dataset.tab; root.querySelectorAll('[data-tab]').forEach(x => x.setAttribute('aria-selected', String(x === b))); tabBody(root, v); }));
  const vid = root.querySelector('video');
  if (vid) {
    vid.addEventListener('error', () => { root.querySelector('.player').innerHTML = unavailable(); }, true);
    vid.addEventListener('ended', async () => {
      try { await api('/progress', { method: 'POST', body: { user_id: S.user.id, asset_id: v.id, progress_type: 'video_watched' } }); await loadData(); } catch { return; }
      const i = pv.findIndex(x => x.id === v.id);
      if (i < pv.length - 1) { toast(`Module complete. Up next: ${videoBody(pv[i + 1]).module_title || pv[i + 1].title}`, 'good'); st.video = pv[i + 1].id; }
      else toast('You have finished this product. Choose another product or take your assessment.', 'good');
      course(root, ctx);
    });
  }
  tabBody(root, v);
}

const unavailable = () => `<div class="no-video">${icon('video', 28)}<p class="mt-8">This video is not available right now, so it does not count against your progress. Let your trainer know.</p></div>`;

function lesson(v, p) {
  const b = videoBody(v); const s = videoState(v);
  return `<div class="player">${s === 'ready' ? `<video controls preload="metadata" src="${esc(b.preview_video_url)}"></video>`
      : s === 'rendering' ? `<div class="no-video">${icon('clock', 28)}<p class="mt-8">This module is still being prepared. Check back in a minute.</p></div>` : unavailable()}</div>
    <section class="section mt-16">
      <div class="section-body"><div class="small muted">${esc(v.chapter || 'Overview')}</div><h2 style="font-size:20px;font-weight:600;margin-top:4px">${esc(b.module_title || v.title)}</h2>
        ${b.learning_objective ? `<p class="mt-8" style="max-width:72ch">${esc(b.learning_objective)}</p>` : p.summary ? `<p class="mt-8 muted" style="max-width:72ch">${esc(p.summary)}</p>` : ''}</div>
      <div class="tabs" role="tablist" style="padding:0 20px;margin-bottom:0">${[['notes', 'AI Study Notes'], ['script', 'Script'], ['objections', 'Objections']].map(([id, l]) => `<button role="tab" data-tab="${id}" aria-selected="${st.tab === id}">${l}</button>`).join('')}</div>
      <div class="section-body" id="lv-tab" role="tabpanel"></div>
    </section>`;
}

async function tabBody(root, v) {
  const box = root.querySelector('#lv-tab'); if (!box) return;
  const b = videoBody(v);
  if (st.tab === 'script') { box.innerHTML = b.full_script ? `<div class="markdown" style="max-width:76ch">${md(b.full_script)}</div>` : '<p class="muted">No script is available for this module.</p>'; return; }
  let notes = st.notes[v.id];
  if (!notes) {
    box.innerHTML = loading('Writing study notes for this module…');
    try { const res = await api('/learning/study-notes', { method: 'POST', body: { asset_id: v.id, topic_title: v.title } }); notes = parseJSON(res.notes || {}, {}); st.notes[v.id] = notes; }
    catch (e) { box.innerHTML = `<div class="callout bad">The study notes could not load: ${esc(e.message)}</div>`; return; }
    if (st.video !== v.id || !root.contains(box)) return;
  }
  const str = (x) => typeof x === 'string' ? x : x ? JSON.stringify(x) : '';
  if (st.tab === 'notes') {
    const feats = Array.isArray(notes.key_features) ? notes.key_features : notes.key_features ? [notes.key_features] : [];
    const pitch = str(notes.quick_pitch), target = str(notes.target_customer);
    box.innerHTML = (pitch || feats.length || target) ? `<div style="display:grid;gap:18px;max-width:76ch">
      ${pitch ? `<div><h3 class="strong" style="font-size:14px">Elevator pitch</h3><div class="markdown mt-8">${md(pitch)}</div></div>` : ''}
      ${feats.length ? `<div><h3 class="strong" style="font-size:14px">Key product features</h3><ul class="markdown mt-8" style="padding-left:20px">${feats.map(x => `<li>${md(str(x))}</li>`).join('')}</ul></div>` : ''}
      ${target ? `<div><h3 class="strong" style="font-size:14px">Who to offer it to, and why</h3><div class="markdown mt-8">${md(target)}</div></div>` : ''}</div>`
      : '<p class="muted">No study notes are available for this module yet.</p>';
  } else {
    const objs = Array.isArray(notes.objections) ? notes.objections : notes.objections ? [notes.objections] : [];
    box.innerHTML = objs.length ? `<div style="display:grid;gap:12px;max-width:76ch">${objs.map(o => `<div style="border:1px solid var(--line);border-radius:var(--r-control);padding:14px">
      <div class="strong">“${esc(o?.objection || str(o))}”</div>${o?.rebuttal ? `<div class="markdown mt-8" style="padding-left:12px;border-left:3px solid var(--green)">${md(o.rebuttal)}</div>` : ''}</div>`).join('')}</div>`
      : '<p class="muted">No customer objections are recorded for this module.</p>';
  }
}
