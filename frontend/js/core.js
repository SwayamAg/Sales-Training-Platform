// Core: session, API, shared data, business rules and UI primitives for v2.
// Pages import from here; nothing here knows about a specific page.

export const S = {
  user: null,
  token: null,
  data: null,          // /api/bootstrap payload
  phases: null,        // learner phases (/users/{id}/phases)
};
const SESSION_KEY = 'chsl-v2-session';

// ── API ─────────────────────────────────────────────────
function errText(detail, status) {
  if (Array.isArray(detail)) return detail.map(d => `${(d.loc || []).slice(-1)[0] || 'field'}: ${d.msg}`).join('; ');
  return detail || `Request failed (${status})`;
}
export async function api(path, { method = 'GET', body, form, quiet401 } = {}) {
  const headers = {};
  if (S.token) headers.Authorization = `Bearer ${S.token}`;
  let payload;
  if (form) payload = form;
  else if (body !== undefined) { headers['Content-Type'] = 'application/json'; payload = JSON.stringify(body); }
  const res = await fetch(`/api${path}`, { method, headers, body: payload });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    if (res.status === 401 && S.user && !quiet401) {
      toast('Your session has ended. Sign in again.', 'warn');
      signOut();
    }
    throw new Error(errText(err.detail, res.status));
  }
  const type = res.headers.get('content-type') || '';
  return type.includes('json') ? res.json() : res.text();
}
export const authUrl = (path) => `${path}${path.includes('?') ? '&' : '?'}token=${encodeURIComponent(S.token || '')}`;

export async function loadData() {
  S.data = await api('/bootstrap');
  return S.data;
}
export async function loadPhases() {
  if (!S.user || S.user.role === 'admin') return null;
  try { S.phases = await api(`/users/${S.user.id}/phases`); } catch { S.phases = null; }
  return S.phases;
}
export function saveSession(res) {
  S.user = res.user; S.token = res.token;
  localStorage.setItem(SESSION_KEY, JSON.stringify(res));
}
export function restoreSession() {
  try {
    const s = JSON.parse(localStorage.getItem(SESSION_KEY) || 'null');
    if (s && s.token && s.user) { S.user = s.user; S.token = s.token; return true; }
  } catch {}
  return false;
}
export function signOut() {
  localStorage.removeItem(SESSION_KEY);
  S.user = null; S.token = null; S.data = null; S.phases = null;
  location.hash = '#/login';
}

// ── Text & format helpers ───────────────────────────────
export const esc = (v) => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
export const initials = (name) => String(name || '?').trim().split(/\s+/).slice(0, 2).map(p => p[0]).join('').toUpperCase() || '?';
export const pct = (v, digits = 0) => `${(Number(v) || 0).toFixed(digits)}%`;
export const clamp = (v, a = 0, b = 100) => Math.max(a, Math.min(b, Number(v) || 0));
export function fmtDate(dt, withTime = true) {
  if (!dt) return '—';
  const o = { day: 'numeric', month: 'short', year: 'numeric' };
  if (withTime) Object.assign(o, { hour: 'numeric', minute: '2-digit' });
  return new Date(dt).toLocaleString('en-IN', o);
}
export const fmtDuration = (s) => { s = Math.round(s || 0); return s >= 60 ? `${Math.floor(s / 60)}m ${s % 60}s` : `${s}s`; };
export const parseJSON = (s, fallback) => { try { const v = typeof s === 'string' ? JSON.parse(s) : s; return v ?? fallback; } catch { return fallback; } };
export function greeting() { const h = new Date().getHours(); return h < 12 ? 'Good morning' : h < 17 ? 'Good afternoon' : 'Good evening'; }
export function money(n) {
  n = Number(n) || 0;
  if (n >= 1e7) return `₹${(n / 1e7).toFixed(1)} Cr`;
  if (n >= 1e5) return `₹${(n / 1e5).toFixed(1)} L`;
  return `₹${n.toLocaleString('en-IN')}`;
}
// Minimal markdown: headings, bold, italics, bullet/numbered lists, paragraphs.
export function md(src) {
  const lines = esc(src || '').split(/\r?\n/);
  let out = '', list = null;
  const inline = (t) => t.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>').replace(/(^|[^*])\*(?!\s)(.+?)\*/g, '$1<em>$2</em>');
  const close = () => { if (list) { out += `</${list}>`; list = null; } };
  for (const raw of lines) {
    const l = raw.trim();
    if (!l) { close(); continue; }
    let m;
    if ((m = l.match(/^#{1,4}\s+(.*)/))) { close(); out += `<h4>${inline(m[1])}</h4>`; }
    else if ((m = l.match(/^[-*•]\s+(.*)/))) { if (list !== 'ul') { close(); out += '<ul>'; list = 'ul'; } out += `<li>${inline(m[1])}</li>`; }
    else if ((m = l.match(/^\d+[.)]\s+(.*)/))) { if (list !== 'ol') { close(); out += '<ol>'; list = 'ol'; } out += `<li>${inline(m[1])}</li>`; }
    else { close(); out += `<p>${inline(l)}</p>`; }
  }
  close();
  return `<div class="markdown">${out}</div>`;
}

// ── Business rules (same behaviour as v1) ───────────────
export const channels = () => S.data?.channels || ['HSBC'];
export const userById = (id) => (S.data?.users || []).find(u => u.id === id);
export const policyById = (id) => (S.data?.policies || []).find(p => p.id === id);
export const assessmentById = (id) => (S.data?.assessments || []).find(a => a.id === id);
export const passPercentFor = (a) => (a && a.pass_percent) || 70;
export function attemptPassed(at) {
  if (!at) return false;
  const a = at.attempt_type === 'assessment' ? assessmentById(at.assessment_id) : null;
  return (at.score_percent || 0) >= passPercentFor(a);
}
export function isAssessmentForUser(a, user) {
  if (!user || !a) return false;
  const uids = parseJSON(a.user_ids || '[]', []);
  if (Array.isArray(uids) && uids.includes(user.id)) return true;
  const ch = a.channel || 'HSBC';
  return ch === 'All' || ch === (user.channel || 'HSBC');
}
const inProgressKey = (id) => `chsl-inprogress-${S.user?.id}-${id}`;
export const isTestInProgress = (id) => { try { return !!localStorage.getItem(inProgressKey(id)); } catch { return false; } };
export const markTestInProgress = (id) => { try { localStorage.setItem(inProgressKey(id), String(Date.now())); } catch {} };
export const clearTestInProgress = (id) => { try { localStorage.removeItem(inProgressKey(id)); } catch {} };
export function bestAttempt(list) { return list.length ? list.reduce((b, x) => (x.score_percent > b.score_percent ? x : b)) : null; }
export function assessmentState(a, history) {
  const now = new Date();
  const start = a.active_window_start ? new Date(a.active_window_start) : null;
  const end = a.active_window_end ? new Date(a.active_window_end) : null;
  const best = bestAttempt(history);
  const passed = attemptPassed(best);
  if (a.is_locked) return { label: 'Locked', tone: '', canStart: false, best, note: 'Your trainer has locked this test for now.' };
  if (start && now < start) return { label: 'Upcoming', tone: 'info', canStart: false, best, note: `Opens ${fmtDate(a.active_window_start)}.` };
  if (end && now > end) return { label: best ? (passed ? 'Passed' : 'Not passed') : 'Closed', tone: best ? (passed ? 'good' : 'bad') : '', canStart: false, best, note: 'The test window has closed.' };
  if (isTestInProgress(a.id)) return { label: 'In progress', tone: 'warn', canStart: true, best, note: 'You started this test but did not submit it. Starting again begins a fresh attempt.' };
  if (best) return { label: passed ? 'Passed' : 'Not passed', tone: passed ? 'good' : 'bad', canStart: true, best, note: passed ? 'You passed. You can retake it to improve your score.' : `You need ${passPercentFor(a)}% to pass. Review your weak topics and try again.` };
  return { label: 'Ready to start', tone: 'info', canStart: true, best, note: '' };
}
export function testStateAdmin(a) {
  const now = new Date();
  if (a.is_locked) return { label: 'Locked', tone: '' };
  if (a.active_window_start && now < new Date(a.active_window_start)) return { label: 'Upcoming', tone: 'info' };
  if (a.active_window_end && now > new Date(a.active_window_end)) return { label: 'Closed', tone: '' };
  return { label: 'Live', tone: 'good' };
}
export function myAssessments() {
  return (S.data?.assessments || []).filter(a => isAssessmentForUser(a, S.user) && (a.status || 'Approved') === 'Approved');
}
export function myAttempts(type = 'assessment') {
  return (S.data?.attempts || []).filter(a => a.user_id === S.user?.id && a.attempt_type === type);
}
export function leadPracticeUnlocked() {
  if (S.user?.role === 'admin') return true;
  const p = S.phases;
  if (p?.phase3 && typeof p.phase3.unlocked === 'boolean') return p.phase3.unlocked;
  if (p?.phase2 && typeof p.phase2.complete === 'boolean') return p.phase2.complete;
  return myAttempts().some(attemptPassed);
}
// every question in the bank, flattened from question_bank assets
export function allQuestions() {
  const out = [];
  for (const a of (S.data?.assets || []).filter(x => x.asset_type === 'question_bank')) {
    for (const q of parseJSON(a.body || '[]', [])) out.push({ ...q, _asset: a.id, _policy: a.policy_id });
  }
  return out;
}
export function videoPackages() { return (S.data?.assets || []).filter(a => a.asset_type === 'video_package'); }
// Modules are ordered by the chapter number in their chapter label or title.
export const chapterNo = (v) => parseInt(String(v.chapter || v.title).match(/\d+/)?.[0] || '0', 10);
export function videoBody(asset) { return parseJSON(asset.body || '{}', {}); }

// ── Icons (24px stroke set) ─────────────────────────────
const P = {
  home: '<path d="M3 11 12 4l9 7"/><path d="M5 10v10h14V10"/>',
  upload: '<path d="M12 16V4"/><path d="m7 9 5-5 5 5"/><path d="M4 16v4h16v-4"/>',
  video: '<rect x="2" y="5" width="14" height="14" rx="2"/><path d="m16 10 6-3v10l-6-3"/>',
  question: '<circle cx="12" cy="12" r="9"/><path d="M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.6.3-1 .8-1 1.5V14"/><path d="M12 17.5h.01"/>',
  test: '<path d="M6 3h9l4 4v14H6z"/><path d="M15 3v4h4"/><path d="M9 12h7M9 16h5"/>',
  leads: '<circle cx="9" cy="8" r="4"/><path d="M2 21a7 7 0 0 1 14 0"/><path d="M19 8v6M16 11h6"/>',
  chart: '<path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/>',
  users: '<circle cx="9" cy="8" r="4"/><path d="M2 21a7 7 0 0 1 14 0"/><path d="M16 4a4 4 0 0 1 0 8M22 21a7 7 0 0 0-4-6.3"/>',
  mic: '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/>',
  target: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1"/>',
  lock: '<rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>',
  play: '<path d="M7 4v16l13-8z"/>',
  check: '<path d="m5 12 5 5 9-10"/>',
  x: '<path d="M6 6l12 12M18 6 6 18"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-4-4"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  edit: '<path d="M4 20h4L19 9l-4-4L4 16z"/><path d="m13.5 6.5 4 4"/>',
  trash: '<path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13"/>',
  chat: '<path d="M4 5h16v11H9l-5 4z"/>',
  send: '<path d="M4 12 20 4l-6 16-3-7z"/>',
  phone: '<path d="M5 4h4l2 5-3 2a11 11 0 0 0 5 5l2-3 5 2v4a2 2 0 0 1-2 2A17 17 0 0 1 3 6a2 2 0 0 1 2-2z"/>',
  phoneOff: '<path d="M5 4h4l2 5-3 2a11 11 0 0 0 5 5l2-3 5 2v4a2 2 0 0 1-2 2A17 17 0 0 1 3 6a2 2 0 0 1 2-2z"/><path d="M3 3l18 18"/>',
  refresh: '<path d="M20 11a8 8 0 1 0-2.3 5.7"/><path d="M20 4v7h-7"/>',
  doc: '<path d="M6 3h9l4 4v14H6z"/><path d="M15 3v4h4"/>',
  spark: '<path d="M12 3v4M12 17v4M3 12h4M17 12h4M6 6l2.5 2.5M15.5 15.5 18 18M6 18l2.5-2.5M15.5 8.5 18 6"/>',
  settings: '<circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9l2.1 2.1M17 17l2.1 2.1M4.9 19.1 7 17M17 7l2.1-2.1"/>',
  archive: '<rect x="3" y="4" width="18" height="5" rx="1"/><path d="M5 9v11h14V9M10 13h4"/>',
  download: '<path d="M12 4v12M7 11l5 5 5-5M4 20h16"/>',
  calendar: '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4M16 3v4"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  chevL: '<path d="m15 6-6 6 6 6"/>',
  chevR: '<path d="m9 6 6 6-6 6"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7.5h.01"/>',
  flag: '<path d="M5 21V4h12l-2 4 2 4H5"/>',
};
export const icon = (name, size = 18) => `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${P[name] || ''}</svg>`;

// ── UI primitives ───────────────────────────────────────
export const $ = (sel, root = document) => root.querySelector(sel);
export const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
export function tag(label, tone = '') { return `<span class="tag ${tone}">${esc(label)}</span>`; }
const TONES = { Approved: 'good', Published: 'good', Processed: 'good', Active: 'good', Pass: 'good', Passed: 'good', Live: 'good', High: 'good',
  'Needs Review': 'warn', 'Pending Review': 'warn', Pending: 'warn', Medium: 'warn', 'In progress': 'warn', 'Script Ready': 'info', 'Preview Ready': 'good',
  Fail: 'bad', Failed: 'bad', Rejected: 'bad', Low: 'bad', Inactive: 'bad', 'Not passed': 'bad', Upcoming: 'info' };
export const status = (label) => tag(label, TONES[label] || '');
export const avatar = (name, cls = '') => `<span class="avatar ${cls}" aria-hidden="true">${esc(initials(name))}</span>`;
export const meter = (value, tone = '') => `<div class="meter ${tone}" role="progressbar" aria-valuenow="${Math.round(clamp(value))}" aria-valuemin="0" aria-valuemax="100"><span style="width:${clamp(value)}%"></span></div>`;
export const empty = (title, text = '', action = '') => `<div class="empty"><h3>${esc(title)}</h3>${text ? `<p>${esc(text)}</p>` : ''}${action}</div>`;
export const loading = (text = 'Loading…') => `<div class="loading">${esc(text)}</div>`;

export function toast(msg, tone = '', ms = 3800) {
  let box = $('.toasts');
  if (!box) { box = document.createElement('div'); box.className = 'toasts'; box.setAttribute('role', 'status'); document.body.append(box); }
  const t = document.createElement('div');
  t.className = `toast ${tone}`; t.textContent = msg;
  box.append(t);
  setTimeout(() => t.remove(), ms);
}

let overlayStack = [];
function trapEscape(e) { if (e.key === 'Escape' && overlayStack.length) overlayStack[overlayStack.length - 1].close(); }
document.addEventListener('keydown', trapEscape);
// A drawer or dialog belongs to the page that opened it: leaving the page (Back, a link, a redirect) closes it.
window.addEventListener('hashchange', () => { [...overlayStack].reverse().forEach(h => h.close()); });

export function mountOverlay(el, { onClose } = {}) {
  const scrim = document.createElement('div');
  scrim.className = 'scrim';
  document.body.append(scrim, el);
  const handle = {
    el,
    close() {
      el.remove(); scrim.remove();
      overlayStack = overlayStack.filter(h => h !== handle);
      onClose && onClose();
    },
  };
  scrim.addEventListener('click', () => handle.close());
  el.addEventListener('click', (e) => { if (e.target.closest('[data-close]')) handle.close(); });
  overlayStack.push(handle);
  setTimeout(() => (el.querySelector('[autofocus]') || el.querySelector('input,select,textarea,button:not(.close-x)'))?.focus(), 30);
  return handle;
}

// Right-side drawer for details and longer forms.
export function drawer({ title, sub = '', body = '', foot = '', wide = false, onClose }) {
  const el = document.createElement('aside');
  el.className = `drawer${wide ? ' wide' : ''}`;
  el.setAttribute('role', 'dialog'); el.setAttribute('aria-modal', 'true'); el.setAttribute('aria-label', title);
  el.innerHTML = `
    <div class="drawer-head"><div><h2>${esc(title)}</h2>${sub ? `<p>${sub}</p>` : ''}</div>
      <button class="close-x" data-close aria-label="Close">${icon('x')}</button></div>
    <div class="drawer-body">${body}</div>
    ${foot ? `<div class="drawer-foot">${foot}</div>` : ''}`;
  return mountOverlay(el, { onClose });
}

// Small centred dialog; resolves true/false.
export function confirmBox({ title, text = '', ok = 'Confirm', danger = false }) {
  return new Promise((resolve) => {
    const el = document.createElement('div');
    el.className = 'dialog'; el.setAttribute('role', 'alertdialog'); el.setAttribute('aria-modal', 'true');
    el.innerHTML = `<h2>${esc(title)}</h2>${text ? `<p>${esc(text)}</p>` : ''}
      <div class="row"><button class="btn" data-close>Cancel</button>
      <button class="btn ${danger ? 'btn-danger solid' : 'btn-primary'}" data-ok autofocus>${esc(ok)}</button></div>`;
    let answered = false;
    const h = mountOverlay(el, { onClose: () => { if (!answered) resolve(false); } });
    el.querySelector('[data-ok]').addEventListener('click', () => { answered = true; h.close(); resolve(true); });
  });
}
export function promptBox({ title, label, value = '', ok = 'Save' }) {
  return new Promise((resolve) => {
    const el = document.createElement('div');
    el.className = 'dialog'; el.setAttribute('role', 'dialog'); el.setAttribute('aria-modal', 'true');
    el.innerHTML = `<h2>${esc(title)}</h2><div class="field mt-16"><label for="pb-in">${esc(label)}</label><input class="input" id="pb-in" value="${esc(value)}" autofocus></div>
      <div class="row"><button class="btn" data-close>Cancel</button><button class="btn btn-primary" data-ok>${esc(ok)}</button></div>`;
    let answered = false;
    const h = mountOverlay(el, { onClose: () => { if (!answered) resolve(null); } });
    const go = () => { answered = true; const v = el.querySelector('input').value.trim(); h.close(); resolve(v); };
    el.querySelector('[data-ok]').addEventListener('click', go);
    el.querySelector('input').addEventListener('keydown', (e) => { if (e.key === 'Enter') go(); });
  });
}

// Run an async action with a busy button and a toast on failure.
export async function busy(btn, fn) {
  if (btn) { btn.classList.add('is-busy'); btn.disabled = true; }
  try { return await fn(); }
  catch (e) { toast(e.message || String(e), 'bad', 5200); if (e && typeof e === 'object') e._shown = true; throw e; }
  finally { if (btn) { btn.classList.remove('is-busy'); btn.disabled = false; } }
}

// Delegate clicks on [data-act] inside a root to a map of handlers.
// Binds once per element; calling again (a re-render) swaps in the new handlers.
export function actions(root, map) {
  root.__acts = map;
  if (root.__actsBound) return;
  root.__actsBound = true;
  root.addEventListener('click', (e) => {
    const el = e.target.closest('[data-act]');
    if (!el || !root.contains(el)) return;
    const fn = root.__acts[el.dataset.act];
    if (!fn) return;
    e.preventDefault();
    Promise.resolve().then(() => fn(el, e)).catch((err) => { if (!err?._shown) toast(err?.message || String(err), 'bad', 5200); });
  });
}

export function channelSelect(id, selected = '', { all = false, allLabel = 'All channels' } = {}) {
  return `<select class="select" id="${id}">${all ? `<option value="">${esc(allLabel)}</option>` : ''}${channels().map(c => `<option ${c === selected ? 'selected' : ''}>${esc(c)}</option>`).join('')}</select>`;
}

// 'ready' | 'rendering' | 'missing' — a render still "Processing" after 30 minutes has stalled.
export function videoState(asset) {
  const b = videoBody(asset);
  if (b.preview_video_url && !asset.video_missing) return 'ready';
  // The gateway marks a lost or failed render "Preview Failed", so Processing can be trusted whatever its age
  if (b.render_status === 'Processing') return 'rendering';
  if (!b.render_status || ['Script Ready', 'Not Rendered', 'Queued'].includes(b.render_status)) return 'unrendered';
  return 'missing';
}
