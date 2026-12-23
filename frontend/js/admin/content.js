// Create Content: upload a source document, then generate videos and/or questions from it.
import { S, api, esc, icon, status, tag, meter, fmtDate, channels, actions, toast, busy, loadData, $ } from '../core.js';

const PRODUCT_TYPES = ['Term Insurance', 'Unit Linked Insurance Plans', 'Tax Saving Plan', 'Retirement Plans', 'Saving Plans', 'Child Insurance Plans', 'Insurance Riders', 'GIFT City', 'Online Life Insurance', 'Group Insurance Plans'];
const CATEGORIES = ['Product Training', 'Sales Pitch', 'Compliance Training', 'Onboarding', 'FAQ', 'Soft Skills'];

// survives page switches so a running generation keeps reporting
const st = window.__v2content ||= { docId: null, file: null, poll: null, run: null, runPolicy: null, qResult: null, qError: null, vError: null };

export async function render(root, ctx) {
  const docs = S.data.documents || [];
  if (!st.docId && docs.length) st.docId = docs[0].id;
  const doc = docs.find(d => String(d.id) === String(st.docId));
  const policyOf = (docId) => S.data.policies.find(p => String(p.document_id) === String(docId));
  const linked = doc ? policyOf(doc.id) : null;
  const activePolicies = S.data.policies.filter(p => !p.is_archived);

  ctx.actionsEl.innerHTML = `<a class="btn" href="#/admin/tests?compose=1">${icon('test', 16)}Create assessment</a>`;

  root.innerHTML = `
    <div class="split">
      <div class="stack">
        <section class="section">
          <div class="section-head"><div><h2>1. Upload a document</h2><p>A policy brochure or guideline (PDF, DOCX or TXT, up to 50 MB) becomes the source for AI content.</p></div></div>
          <form class="section-body" id="up-form" novalidate>
            <div class="form-grid">
              <div class="field"><label for="up-name">Training name <span class="req">*</span></label><input class="input" id="up-name" placeholder="For example: Canara Smart Life Protection"></div>
              <div class="field"><label for="up-type">Product type <span class="req">*</span></label><select class="select" id="up-type">${PRODUCT_TYPES.map(t => `<option>${t}</option>`).join('')}</select></div>
              <div class="field"><label for="up-cat">Category</label><select class="select" id="up-cat">${CATEGORIES.map(t => `<option>${t}</option>`).join('')}</select></div>
              <div class="field"><span class="label">Channels <span class="req">*</span></span>
                <div class="row" id="up-ch">${channels().map((c, i) => `<button type="button" class="chip ${i === 0 ? 'on' : ''}" aria-pressed="${i === 0}" data-ch="${esc(c)}">${esc(c)}</button>`).join('')}</div></div>
            </div>
            <div class="field"><label for="up-notes">Additional instructions for AI <span class="muted">(optional)</span></label>
              <textarea class="textarea" id="up-notes" rows="2" placeholder="For example: focus on dual-income couples and tax exemption under Section 80C"></textarea></div>
            <div class="field"><span class="label">Policy document <span class="req">*</span></span>
              <label class="dropzone" id="drop">${icon('upload')}
                <span class="file" id="drop-file">${st.file ? esc(st.file.name) : 'Drop the file here, or choose one'}</span>
                <span class="tiny muted">PDF, DOCX or TXT</span>
                <input type="file" id="up-file" accept=".pdf,.docx,.txt" hidden></label></div>
            <label class="check mt-16"><input type="checkbox" id="up-auto"> Plan and generate an animated video course from this document straight after upload</label>
            <div class="row mt-16"><button class="btn btn-primary" id="up-btn">${icon('upload', 16)}Upload document</button></div>
          </form>
        </section>

        <section class="section">
          <div class="section-head"><div><h2>2. Generate training content</h2><p>Pick a source document, then choose videos, questions or both.</p></div></div>
          <div class="section-body">
            ${docs.length ? `
            <div class="field"><label for="gen-doc">Source document</label>
              <select class="select" id="gen-doc">${docs.map(d => `<option value="${d.id}" ${String(d.id) === String(st.docId) ? 'selected' : ''}>${esc(d.filename)}${policyOf(d.id) ? ` — ${esc(policyOf(d.id).title)}` : ''}</option>`).join('')}</select>
              <span class="hint">${linked ? `Linked product: ${esc(linked.title)} · ${esc(linked.channel || 'HSBC')}` : 'This document is not linked to a product yet; content is filed under General.'}</span></div>
            <div class="options mt-16">
              <label class="option"><input type="checkbox" id="want-video" checked><div><div class="t">Animated course videos</div><div class="d">AI plans modules and renders short narrated videos with a lip-synced presenter.</div></div></label>
              <label class="option"><input type="checkbox" id="want-q"><div><div class="t">Questions</div><div class="d">MCQ, true/false and scenario questions with answers, sent to Question Validation.</div></div></label>
            </div>
            <div id="video-cfg" class="mt-24">
              <h3 class="strong" style="font-size:15px">Video settings</h3>
              <div class="form-grid mt-12">
                <div class="field"><label for="v-policy">Product / policy</label><select class="select" id="v-policy">${activePolicies.map(p => `<option value="${p.id}" ${linked && p.id === linked.id ? 'selected' : ''}>${esc(p.title)}</option>`).join('')}</select></div>
                <div class="field"><label for="v-voice">Narration voice</label><select class="select" id="v-voice"><option value="indian">Natural Indian voice</option><option value="default">Standard voice</option></select></div>
                <div class="field span-2"><span class="label">Channels <span class="req">*</span></span>
                  <div class="row" id="v-ch" role="group" aria-label="Channels for these videos"></div>
                  <span class="hint">Learners in the channels picked see these videos. Pick one or more; this sets the product's channels.</span></div>
                <div class="field"><label for="v-topic">Module topic</label><input class="input" id="v-topic" placeholder="For example: plan overview, benefits and objection handling"></div>
              </div>
              <div class="field"><label for="v-notes">Instructions for AI <span class="muted">(optional)</span></label><textarea class="textarea" id="v-notes" rows="2" placeholder="For example: emphasise death benefit options and eligibility rules"></textarea></div>
              <label class="check mt-12"><input type="checkbox" id="v-render" checked> Render the narrated preview video in the background</label>
            </div>
            <div id="q-cfg" class="mt-24" hidden>
              <h3 class="strong" style="font-size:15px">Question settings</h3>
              <div class="form-grid three mt-12">
                <div class="field"><label for="q-policy">Product</label><select class="select" id="q-policy"><option value="0">General (no specific product)</option>${activePolicies.map(p => `<option value="${p.id}" ${linked && p.id === linked.id ? 'selected' : ''}>${esc(p.title)}</option>`).join('')}</select></div>
                <div class="field"><label for="q-count">How many (1–30)</label><input class="input" id="q-count" type="number" min="1" max="30" value="10"></div>
                <div class="field"><label for="q-diff">Difficulty</label><select class="select" id="q-diff"><option>Easy</option><option selected>Medium</option><option>Hard</option></select></div>
                <div class="field span-2" style="grid-column:1 / -1"><span class="label">Channels <span class="req">*</span></span>
                  <div class="row" id="q-ch" role="group" aria-label="Channels for these questions"></div>
                  <span class="hint">The questions go into the question bank of each channel picked. Pick one or more.</span></div>
                <div class="field span-2"><span class="label">Question types</span><div class="row">
                  <label class="check is-required"><input type="checkbox" class="q-type" value="MCQ" checked disabled aria-describedby="q-type-hint"> Multiple choice</label>
                  <label class="check"><input type="checkbox" class="q-type" value="TrueFalse"> True / false</label>
                  <label class="check"><input type="checkbox" class="q-type" value="FillBlank"> Fill in the blank</label>
                  <label class="check is-required"><input type="checkbox" class="q-type" value="Scenario" checked disabled aria-describedby="q-type-hint"> Scenario-based</label></div>
                  <span class="hint" id="q-type-hint">Multiple choice and scenario-based are always included. Add true / false if you want it too.</span></div>
              </div>
              <div class="field"><label for="q-notes">Instructions for AI <span class="muted">(optional)</span></label><textarea class="textarea" id="q-notes" rows="2"></textarea></div>
            </div>
            <div class="row mt-24"><button class="btn btn-primary" id="gen-btn">${icon('spark', 16)}Generate content</button><span class="small muted">Video courses take about a minute per module.</span></div>
            ` : `<div class="callout">Upload a document first. Generation always starts from a source document.</div>`}
          </div>
        </section>
      </div>

      <div class="stack">
        <section class="section" id="progress-box">${progressHtml()}</section>
        <section class="section">
          <div class="section-head"><div><h2>Document library</h2><p>${docs.length} uploaded source${docs.length === 1 ? '' : 's'}.</p></div></div>
          <ul class="list">${docs.map(d => {
    const p = policyOf(d.id);
    const cur = String(d.id) === String(st.docId);
    return `<li class="${cur ? '' : 'is-clickable'}" data-doc="${d.id}">${icon('doc')}
              <div class="grow"><div class="title ellipsis" title="${esc(d.filename)}">${esc(d.filename)}</div>
              <div class="meta">${p ? esc(p.title) + ' · ' : ''}${fmtDate(d.created_at, false)} · ${Math.round((d.extracted_text || '').length / 1024 * 10) / 10} KB text</div></div>
              ${cur ? tag('Source', 'info') : status(d.status || 'Processed')}</li>`;
  }).join('') || '<li class="muted">No documents yet.</li>'}</ul>
        </section>
      </div>
    </div>`;

  // channel chips toggle
  root.querySelector('#up-ch').addEventListener('click', (e) => {
    const b = e.target.closest('[data-ch]'); if (!b) return;
    const on = b.getAttribute('aria-pressed') !== 'true';
    b.setAttribute('aria-pressed', on); b.classList.toggle('on', on);
  });
  // file picking + drag and drop
  const drop = root.querySelector('#drop'), fileIn = root.querySelector('#up-file');
  const setFile = (f) => { st.file = f; root.querySelector('#drop-file').textContent = f ? f.name : 'Drop the file here, or choose one'; };
  fileIn.addEventListener('change', () => setFile(fileIn.files[0]));
  ['dragover', 'dragenter'].forEach(t => drop.addEventListener(t, (e) => { e.preventDefault(); drop.classList.add('over'); }));
  ['dragleave', 'drop'].forEach(t => drop.addEventListener(t, (e) => { e.preventDefault(); drop.classList.remove('over'); }));
  drop.addEventListener('drop', (e) => setFile(e.dataTransfer.files[0]));

  root.querySelector('#up-form').addEventListener('submit', (e) => { e.preventDefault(); upload(e.submitter, ctx); });
  root.querySelectorAll('[data-doc]').forEach(li => li.addEventListener('click', () => { st.docId = li.dataset.doc; render(root, ctx); }));
  const genDoc = root.querySelector('#gen-doc');
  if (genDoc) {
    genDoc.addEventListener('change', () => { st.docId = genDoc.value; render(root, ctx); });
    const wv = root.querySelector('#want-video'), wq = root.querySelector('#want-q');
    const sync = () => { root.querySelector('#video-cfg').hidden = !wv.checked; root.querySelector('#q-cfg').hidden = !wq.checked; };
    wv.addEventListener('change', sync); wq.addEventListener('change', sync);
    // Video and question channels: chips (one or more), starting from the chosen product's own channels
    channelChips(root.querySelector('#v-ch'), root.querySelector('#v-policy'));
    channelChips(root.querySelector('#q-ch'), root.querySelector('#q-policy'));
    root.querySelector('#gen-btn').addEventListener('click', (e) => generate(e.currentTarget, root, ctx, doc, linked));
  }
  if (st.run && ['running', 'queued'].includes(st.run.status)) poll(st.runPolicy, root, ctx);
}

// Channel chips for a form: pre-selects the product's channels (redrawn when the product changes)
function channelChips(box, policySelect) {
  if (!box) return;
  const draw = () => {
    const pol = S.data.policies.find(p => String(p.id) === policySelect?.value);
    const mine = (pol?.channel || channels()[0] || '').split(',').map(c => c.trim()).filter(Boolean);
    box.innerHTML = channels().map(c => `<button type="button" class="chip ${mine.includes(c) ? 'on' : ''}" aria-pressed="${mine.includes(c)}" data-ch="${esc(c)}">${esc(c)}</button>`).join('');
  };
  draw();
  policySelect?.addEventListener('change', draw);
  box.addEventListener('click', (e) => {
    const b = e.target.closest('[data-ch]'); if (!b) return;
    const on = b.getAttribute('aria-pressed') !== 'true';
    b.setAttribute('aria-pressed', on); b.classList.toggle('on', on);
  });
}
const pickedChannels = (id) => [...document.querySelectorAll(`#${id} [aria-pressed="true"]`)].map(b => b.dataset.ch);

function progressHtml() {
  const r = st.run;
  const qPart = st.qResult ? `<div class="callout good mt-12">${st.qResult.added ?? 0} questions added to Question Validation${(st.qResult.channels || []).length > 1 ? `, one copy for each of ${esc(st.qResult.channels.join(', '))}` : ''}. <a href="#/admin/questions">Review them</a></div>` : '';
  const qErr = st.qError ? `<div class="callout bad mt-12">Questions were not generated: ${esc(st.qError)}</div>` : '';
  const vErr = st.vError ? `<div class="callout bad mt-12">Video generation could not start: ${esc(st.vError)}</div>` : '';
  if (!r && !qPart && !qErr && !vErr) {
    return `<div class="section-head"><div><h2>Generation progress</h2><p>Nothing is generating right now.</p></div></div>
      <div class="section-body small muted">Start a generation and its progress shows here, module by module.</div>`;
  }
  let body = '';
  if (r) {
    const det = r.detail || {};
    const stg = det.stage || det.course_status || (r.status === 'queued' ? 'Queued' : r.status);
    const p = r.status === 'done' ? 100 : Math.max(5, Math.min(100, det.progress_percent || (r.status === 'queued' ? 8 : 15)));
    const mods = det.modules || [];
    body = `<div class="row between"><span class="strong">${esc(r.status === 'done' ? 'Course ready' : r.status === 'failed' ? 'Course generation failed' : 'Generating the course')}</span>${status(r.status === 'done' ? 'Approved' : r.status === 'failed' ? 'Failed' : 'In progress')}</div>
      <div class="small muted mt-8">Stage: ${esc(stg || '—')}</div>
      <div class="mt-8">${meter(p, r.status === 'failed' ? 'bad' : '')}</div>
      ${det.message ? `<div class="small muted mt-8">${esc(det.message)}</div>` : ''}
      ${mods.length ? `<ul class="list mt-12" style="border:1px solid var(--line-2);border-radius:var(--r-control)">${mods.map((m, i) => `<li><span class="stage-n" style="width:22px;height:22px;border-radius:50%;display:grid;place-items:center;background:var(--marigold-wash);font-size:12px;font-weight:600">${i + 1}</span><span class="grow small">${esc(m.title || m.module_title || `Module ${i + 1}`)}</span>${renderTag(m.render_status)}</li>`).join('')}</ul>` : ''}
      ${(det.errors || []).length ? `<div class="callout bad mt-12">${esc(det.errors.join('; '))}</div>` : ''}
      ${r.status === 'done' ? `${mods.some(m => !['succeeded', 'failed', 'Queued'].includes(m.render_status)) ? '<div class="callout mt-12">The scripts are done. Videos keep rendering in the background; Training Videos shows each one as it finishes.</div>' : ''}<a class="btn btn-sm mt-12" href="#/admin/videos">Review in Training Videos</a>` : ''}`;
  }
  return `<div class="section-head"><div><h2>Generation progress</h2></div></div><div class="section-body">${body}${vErr}${qPart}${qErr}</div>`;
}

function renderTag(s) {
  if (!s) return '';
  if (s === 'succeeded') return tag('Video ready', 'good');
  if (s === 'failed') return tag('Render failed', 'bad');
  if (s === 'Queued') return tag('Script only', '');
  return tag('Rendering', 'info');
}

async function poll(policyId, root, ctx) {
  clearTimeout(st.poll);
  st.runPolicy = policyId;
  const tick = async () => {
    try {
      st.run = await api(`/admin/auto-generation/${policyId}`); /* SAM*/
    } catch { st.poll = setTimeout(tick, 3500); return; }
    const box = document.getElementById('progress-box');
    if (box) box.innerHTML = progressHtml();
    if (['running', 'queued'].includes(st.run.status)) st.poll = setTimeout(tick, 2500);
    else {
      if (st.run.status === 'done') toast(`Course ready: ${(st.run.detail?.modules || []).length} videos generated`, 'good');
      if (st.run.status === 'failed') toast('Course generation failed', 'bad');
      await loadData();
    }
  };
  tick();
}

async function upload(btn, ctx) {
  const name = $('#up-name').value.trim();
  const chans = [...document.querySelectorAll('#up-ch [aria-pressed="true"]')].map(b => b.dataset.ch);
  if (!name) { toast('Enter a training name.', 'warn'); $('#up-name').focus(); return; }
  if (!chans.length) { toast('Choose at least one channel.', 'warn'); return; }
  if (!st.file) { toast('Choose a document to upload.', 'warn'); return; }
  const fd = new FormData();
  fd.append('file', st.file);
  fd.append('content_name', name);
  fd.append('product_type', $('#up-type').value);
  fd.append('category', $('#up-cat').value);
  fd.append('channel', chans.join(', '));
  const auto = $('#up-auto').checked;
  fd.append('auto_generate', auto ? 'true' : 'false');
  const notes = $('#up-notes').value.trim();
  if (notes) fd.append('additional_prompt', notes);
  const res = await busy(btn, () => api('/documents/upload', { method: 'POST', form: fd }));
  toast(`"${res.filename || st.file.name}" uploaded and processed`, 'good');
  st.file = null; st.docId = res.document_id;
  await loadData();
  const root = document.getElementById('page-body');
  await render(root, ctx);
  if (auto && res.policy_id) { st.run = { status: 'queued', detail: {} }; poll(res.policy_id, root, ctx); } /*SAM*/
}

async function generate(btn, root, ctx, doc, linked) {
  //  SAM
  const wantV = $('#want-video').checked, wantQ = $('#want-q').checked;
  if (!wantV && !wantQ) { toast('Choose videos, questions or both.', 'warn'); return; }
  // Check everything before starting anything, so a form mistake never leaves half a generation running
  const policyId = wantV ? parseInt($('#v-policy')?.value || linked?.id || 0, 10) : 0;
  const vChans = pickedChannels('v-ch'), qChans = pickedChannels('q-ch');
  // Multiple choice and scenario-based are mandatory (their boxes are locked on); true/false is optional
  const types = [...new Set(['MCQ', 'Scenario', ...[...document.querySelectorAll('.q-type:checked')].map(c => c.value)])];
  if (wantV && !policyId) { toast('Pick the product these videos are for. Upload its document first if it is not listed.', 'warn'); return; }
  if (wantV && !vChans.length) { toast('Choose at least one channel for the videos.', 'warn'); return; }
  if (wantQ && !qChans.length) { toast('Choose at least one channel for the questions.', 'warn'); return; }
  if (wantQ && !types.length) { toast('Choose at least one question type.', 'warn'); return; }
  if (wantV && st.run && ['running', 'queued'].includes(st.run.status) && String(st.runPolicy) === String(policyId)) {
    toast('Videos are already generating for this product. Wait for that run to finish.', 'warn'); return;
  }
  const tasks = [];
  st.qResult = st.qError = st.vError = null;
  if (wantV) {
    const channel = vChans.join(', ');
    const pol = S.data.policies.find(p => p.id === policyId);
    const same = (a, b) => a.split(',').map(x => x.trim()).filter(Boolean).sort().join() === b.split(',').map(x => x.trim()).filter(Boolean).sort().join();
    const body = {
      modules: 6, channel, topic: $('#v-topic').value.trim(), instructions: $('#v-notes').value.trim(),
      voice: $('#v-voice').value, render_video: $('#v-render').checked
    };
    tasks.push((pol && !same(pol.channel || '', channel) ? api(`/policies/${policyId}`, { method: 'PUT', body: { channel } }) : Promise.resolve())
      .then(() => api(`/admin/policies/${policyId}/regenerate-modules`, { method: 'POST', body }))
      .then(() => { toast('Video course generation started', 'good'); st.run = { status: 'queued', detail: {} }; poll(policyId, root, ctx); })
      .catch(e => { st.vError = e.message; }));
  }
  if (wantQ) {
    tasks.push(api('/questions/generate-batch', {
      method: 'POST', body: {
        policy_id: parseInt($('#q-policy').value, 10), document_id: doc.id, channels: qChans,
        count: Math.max(1, Math.min(30, parseInt($('#q-count').value, 10) || 10)), types, difficulty: $('#q-diff').value, instructions: $('#q-notes').value.trim(),
      }
    }).then(r => { st.qResult = r; toast(qChans.length > 1 ? `${r.added} questions generated for ${qChans.length} channels` : `${r.added} questions generated`, 'good'); }).catch(e => { st.qError = e.message; }));
  }
  await busy(btn, () => Promise.all(tasks));
  await loadData();
  const box = document.getElementById('progress-box');
  if (box) box.innerHTML = progressHtml();
}
