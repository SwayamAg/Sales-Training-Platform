// ═══════════════════════════════════════════════════════════
//  CANARA HSBC LIFE — SALES TRAINING PLATFORM
//  Frontend Application — v3.0
//  Pure HTML/CSS/JS — No framework required
// ═══════════════════════════════════════════════════════════

const BACKEND_URL = ((window.APP_CONFIG && window.APP_CONFIG.BACKEND_URL) || 'http://127.0.0.1:8000').replace(/\/$/, '');
const API = `${BACKEND_URL}/api`;
// Backend-hosted media (generated videos, PDFs) is returned as root-relative paths
const backendUrl = (path) => (path && path.startsWith('/') ? `${BACKEND_URL}${path}` : path);
let CHANNELS = [];

// ── Application State ────────────────────────────────────

window.isQuestionForChannel = function(q, asset, targetChannel) {
  if (!targetChannel || targetChannel === 'All') return true;
  if ((q.channel || 'HSBC') === targetChannel) return true;
  if (asset && asset.policy_id) {
    const policy = App.data.policies.find(p => p.id === asset.policy_id);
    if (policy && policy.channel) {
      const pChans = policy.channel.split(',').map(c => c.trim());
      if (pChans.includes(targetChannel)) return true;
    }
  }
  return false;
};

// A test is visible to a learner when it is assigned to them by id, targets their
// channel, or targets everyone ('All'). 'Global' tests are only for assigned learners.
window.isAssessmentForUser = function(a, user) {
  if (!user || !a) return false;
  let uids = [];
  try { uids = JSON.parse(a.assigned_to_users || '[]') || []; } catch (e) {}
  if (Array.isArray(uids) && uids.includes(user.id)) return true;
  const testChan = a.channel || 'HSBC';
  if (testChan === 'All') return true;
  return testChan === (user.channel || 'HSBC');
};

window.confirmAsync = function(title, message) {
  return new Promise(resolve => {
    const overlay = document.createElement('div');
    overlay.className = 'confirm-modal-overlay';
    overlay.innerHTML = `
      <div class="confirm-modal-content">
        <div class="confirm-icon">${Icons.warning}</div>
        <h3>${title}</h3>
        <p>${message}</p>
        <div class="confirm-actions">
          <button class="btn btn-secondary" id="confirm-cancel">Cancel</button>
          <button class="btn btn-danger" id="confirm-ok">Confirm</button>
        </div>
      </div>
    `;
    document.body.appendChild(overlay);

    // trigger animation
    requestAnimationFrame(() => overlay.classList.add('show'));

    const close = (result) => {
      overlay.classList.remove('show');
      setTimeout(() => {
        if(overlay.parentNode) overlay.parentNode.removeChild(overlay);
        resolve(result);
      }, 200);
    };

    overlay.querySelector('#confirm-cancel').onclick = () => close(false);
    overlay.querySelector('#confirm-ok').onclick = () => close(true);
  });
};


window.findVideoAssetForRec = function(rec, policyId = null, weakTopics = []) {
  const assets = (App.data && App.data.assets ? App.data.assets : []).filter(a => a.asset_type === 'video_package');
  if (rec && typeof rec === 'object') {
    if (rec.id) {
      const byId = assets.find(a => a.id === rec.id);
      if (byId) return byId;
    }
    if (rec.title) {
      const byTitle = assets.find(a => a.title && a.title.toLowerCase().includes(rec.title.toLowerCase()));
      if (byTitle) return byTitle;
    }
  } else if (typeof rec === 'string' && rec.trim()) {
    const byStr = assets.find(a => a.title && a.title.toLowerCase().includes(rec.trim().toLowerCase()));
    if (byStr) return byStr;
  }
  const remedialAssets = assets.filter(a => {
    if (policyId && a.policy_id !== policyId) return false;
    let body = {};
    try { body = JSON.parse(a.body || '{}'); } catch (e) {}
    return body.video_type === 'remedial' || (a.title || '').toLowerCase().includes('remedial');
  });
  for (const topic of weakTopics || []) {
    const tok = String(topic || '').toLowerCase();
    const match = remedialAssets.find(a => (a.title || '').toLowerCase().includes(tok) || (a.chapter || '').toLowerCase().includes(tok));
    if (match) return match;
  }
  return remedialAssets[0] || (policyId ? assets.find(a => a.policy_id === policyId) : null) || null;
};

window.playRemedialInline = function(videoTitle, assetId = null) {
  const rec = assetId ? { id: assetId, title: videoTitle } : videoTitle;
  const video = window.findVideoAssetForRec(rec);
  const host = $('#remedial-inline-player');
  if (!host || !video) {
    window.openRecommendedVideo(videoTitle || '');
    return;
  }
  let body = {};
  try { body = JSON.parse(video.body || '{}'); } catch (e) {}
  const videoUrl = body.preview_video_url ? backendUrl(body.preview_video_url) : '';
  host.style.display = 'block';
  host.innerHTML = `
    <div style="background:var(--gray-50);border:1px solid var(--blue-200,#bfdbfe);border-radius:var(--r-md);padding:16px">
      <div style="display:flex;justify-content:space-between;align-items:center;gap:12px;margin-bottom:12px">
        <div>
          <div style="font-size:11px;font-weight:700;text-transform:uppercase;letter-spacing:0.05em;color:var(--blue)">Remedial Video</div>
          <div style="font-size:15px;font-weight:700;color:var(--gray-900)">${escHtml(video.title)}</div>
        </div>
        <div style="display:flex;gap:8px;align-items:center">
          <button class="btn btn-ghost" style="font-size:12px;padding:6px 10px" onclick="window.openRecommendedVideo('${escQ(video.title)}')">Open in Library</button>
          <button class="btn btn-secondary" style="font-size:12px;padding:6px 10px" onclick="$('#remedial-inline-player').style.display='none';$('#remedial-inline-player').innerHTML=''">Close</button>
        </div>
      </div>
      ${videoUrl
        ? `<video controls autoplay style="width:100%;max-height:420px;border-radius:var(--r-sm);background:#000" src="${escHtml(videoUrl)}"></video>`
        : `<div class="info-box amber">Preview video is not rendered yet. ${body.full_script ? `<div style="margin-top:8px;font-size:13px;color:var(--gray-700)">${escHtml(body.full_script)}</div>` : ''}</div>`}
    </div>`;
  host.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
};

window.openRemedialVideoModal = function(assetId) {
  const video = (App.data && App.data.assets ? App.data.assets : []).find(a => a.id === assetId);
  if (!video) {
    renderSales('learning');
    return;
  }
  let body = {};
  try { body = JSON.parse(video.body || '{}'); } catch (e) {}
  const videoUrl = body.preview_video_url ? backendUrl(body.preview_video_url) : '';
  openModal(`
    <div class="modal-head"><div class="modal-title">${escHtml(video.title)}</div><button class="modal-close" onclick="closeModal()">×</button></div>
    <div class="modal-body">
      ${videoUrl
        ? `<video controls autoplay style="width:100%;max-height:460px;border-radius:var(--r-sm);background:#000" src="${escHtml(videoUrl)}"></video>`
        : `<div class="info-box amber">Preview video is not rendered yet.</div>`}
    </div>
    <div class="modal-foot">
      <button class="btn btn-ghost" onclick="closeModal(); window.openRecommendedVideo('${escQ(video.title)}')">Open in Library</button>
      <button class="btn btn-secondary" onclick="closeModal()">Close</button>
    </div>`);
};

window.openRecommendedVideo = function(videoTitle) {
  const video = App.data.assets.find(a => a.asset_type === 'video_package' && a.title && a.title.toLowerCase().includes(videoTitle.toLowerCase()));
  if (video) {
    App.learningConsole = App.learningConsole || {};
    App.learningConsole.view = 'console';
    App.learningConsole.activePolicyId = video.policy_id;
    App.learningConsole.activeVideoId = video.id;
    renderSales('learning');
  } else {
    toast('Opening Training Library...', 'info');
    renderSales('learning');
  }
};

const App = {
  user: null,
  token: null,
  data: null,
  adminSection: 'dashboard',
  salesSection: 'dashboard',
  chatOpen: false,
  chatMessages: [],
  quiz: null,        // active quiz state
  proctorWarnings: 0,
  proctorInterval: null,
};

// ── DOM Helpers ──────────────────────────────────────────
const $ = (s) => document.querySelector(s);
const $$ = (s) => document.querySelectorAll(s);
const el = (tag, cls, html) => {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (html !== undefined) e.innerHTML = html;
  return e;
};

// ── API Calls ────────────────────────────────────────────
async function api(endpoint, opts = {}) {
  const headers = { 'Content-Type': 'application/json' };
  if (App.token) headers['Authorization'] = `Bearer ${App.token}`;
  if (opts.headers) Object.assign(headers, opts.headers);
  const res = await fetch(`${API}${endpoint}`, { ...opts, headers });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: `HTTP ${res.status}` }));
    if (res.status === 401 && App.user && endpoint !== '/auth/login') {
      toast('Your session has expired. Please sign in again.', 'warning');
      logout();
    }
    throw new Error(apiErrorMessage(err.detail) || `API Error ${res.status}`);
  }
  return res.json();
}

// FastAPI validation errors arrive as a list of {loc, msg}
function apiErrorMessage(detail) {
  if (Array.isArray(detail)) return detail.map(d => `${(d.loc || []).slice(-1)[0] || 'field'}: ${d.msg}`).join('; ');
  return detail;
}

// Token-bearing URL for plain links (e.g. "View PDF") that cannot send headers
function authUrl(path) {
  return `${BACKEND_URL}${path}${path.includes('?') ? '&' : '?'}token=${encodeURIComponent(App.token || '')}`;
}

async function apiForm(endpoint, formData) {
  const headers = {};
  if (App.token) headers['Authorization'] = `Bearer ${App.token}`;
  const res = await fetch(`${API}${endpoint}`, { method: 'POST', headers, body: formData });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: `HTTP ${res.status}` }));
    throw new Error(apiErrorMessage(err.detail) || `Upload Error ${res.status}`);
  }
  return res.json();
}

// ── Toast Notifications ──────────────────────────────────
function toast(msg, type = 'info', duration = 3500) {
  const icons = { success: '✓', error: '✕', info: 'ℹ', warning: '⚠' };
  const t = el('div', `toast ${type}`);
  t.innerHTML = `<span style="font-size:16px">${icons[type]||'•'}</span> ${msg}`;
  document.body.appendChild(t);
  setTimeout(() => t.remove(), duration);
}

// ── Modals ───────────────────────────────────────────────
function openModal(html, options = {}) {
  closeModal();
  const overlay = el('div', 'modal-overlay');
  overlay.id = 'modal-overlay';
  const sizeClass = options.size ? `modal-${options.size}` : '';
  overlay.innerHTML = `<div class="modal ${sizeClass}" ${options.size === 'full' ? 'style="max-width:98vw; width:100%; height:98vh; max-height:98vh; border-radius:12px; display:flex; flex-direction:column;"' : ''}>${html}</div>`;
  overlay.addEventListener('click', (e) => { 
    if (e.target === overlay && !options.disableBackdropClose) closeModal(); 
  });
  document.body.appendChild(overlay);
}
function closeModal() {
  const m = $('#modal-overlay');
  if (m) m.remove();
}

// ── Auth ─────────────────────────────────────────────────
async function login(email, password) {
  try {
    const btn = $('#login-btn');
    if (btn) btn.classList.add('loading');
    const res = await api('/auth/login', {
      method: 'POST', body: JSON.stringify({ email, password })
    });
    App.user = res.user;
    App.token = res.token;
    localStorage.setItem('chsl-session', JSON.stringify(res));
    await loadData();
    App.user.role === 'admin' ? renderAdmin() : renderSales();
  } catch (e) {
    const errDiv = $('#login-error');
    if (errDiv) errDiv.textContent = e.message || 'Login failed. Check credentials.';
    const btn = $('#login-btn');
    if (btn) btn.classList.remove('loading');
  }
}

function logout() {
  App.user = null; App.token = null; App.data = null;
  clearProctor();
  localStorage.removeItem('chsl-session');
  renderLogin();
}

async function loadData() {
  App.data = await api('/bootstrap');
  CHANNELS = App.data.channels || ['HSBC'];
}

// ── SVG Icons ────────────────────────────────────────────
const Icons = {
  dashboard: `<svg width="18" height="18" class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="7" height="7"></rect><rect x="14" y="3" width="7" height="7"></rect><rect x="14" y="14" width="7" height="7"></rect><rect x="3" y="14" width="7" height="7"></rect></svg>`,
  upload: `<svg width="18" height="18" class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"></path><polyline points="17 8 12 3 7 8"></polyline><line x1="12" y1="3" x2="12" y2="15"></line></svg>`,
  video: `<svg width="18" height="18" class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="23 7 16 12 23 17 23 7"></polygon><rect x="1" y="5" width="15" height="14" rx="2" ry="2"></rect></svg>`,
  test: `<svg width="18" height="18" class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path><polyline points="14 2 14 8 20 8"></polyline><line x1="16" y1="13" x2="8" y2="13"></line><line x1="16" y1="17" x2="8" y2="17"></line></svg>`,
  questions: `<svg width="18" height="18" class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"></circle><path d="M9.09 9a3 3 0 0 1 5.83 1c0 2-3 3-3 3"></path><line x1="12" y1="17" x2="12.01" y2="17"></line></svg>`,
  reports: `<svg width="18" height="18" class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="18" y1="20" x2="18" y2="10"></line><line x1="12" y1="20" x2="12" y2="4"></line><line x1="6" y1="20" x2="6" y2="14"></line></svg>`,
  leads: `<svg width="18" height="18" class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M16 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"></path><circle cx="8.5" cy="7" r="4"></circle><line x1="20" y1="8" x2="20" y2="14"></line><line x1="23" y1="11" x2="17" y2="11"></line></svg>`,
  users: `<svg width="18" height="18" class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"></path><circle cx="9" cy="7" r="4"></circle><path d="M23 21v-2a4 4 0 0 0-3-3.87"></path><path d="M16 3.13a4 4 0 0 1 0 7.75"></path></svg>`,
  book: `<svg width="18" height="18" class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"></path><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"></path></svg>`,
  target: `<svg width="18" height="18" class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"></circle><circle cx="12" cy="12" r="6"></circle><circle cx="12" cy="12" r="2"></circle></svg>`,
  check: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"></polyline></svg>`,
  lock: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="11" width="18" height="11" rx="2" ry="2"></rect><path d="M7 11V7a5 5 0 0 1 10 0v4"></path></svg>`,
  chat: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"></path></svg>`,
  send: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="22" y1="2" x2="11" y2="13"></line><polygon points="22 2 15 22 11 13 2 9 22 2"></polygon></svg>`,
  clock: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"></circle><polyline points="12 6 12 12 16 14"></polyline></svg>`,
  eye: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"></path><circle cx="12" cy="12" r="3"></circle></svg>`,
  edit: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7"></path><path d="M18.5 2.5a2.121 2.121 0 1 1 3 3L12 15l-4 1 1-4z"></path></svg>`,
  trash: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="3 6 5 6 21 6"></polyline><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"></path><line x1="10" y1="11" x2="10" y2="17"></line><line x1="14" y1="11" x2="14" y2="17"></line></svg>`,
  add: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="12" y1="5" x2="12" y2="19"></line><line x1="5" y1="12" x2="19" y2="12"></line></svg>`,
  notes: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path><polyline points="14 2 14 8 20 8"></polyline><line x1="16" y1="13" x2="8" y2="13"></line><line x1="16" y1="17" x2="8" y2="17"></line><line x1="10" y1="9" x2="8" y2="9"></line></svg>`,
  info: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"></circle><line x1="12" y1="16" x2="12" y2="12"></line><line x1="12" y1="8" x2="12.01" y2="8"></line></svg>`,
  star: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"></polygon></svg>`,
  settings: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="3"></circle><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1 0 2.83 2 2 0 0 1-2.83 0l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-2 2 2 2 0 0 1-2-2v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83 0 2 2 0 0 1 0-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1-2-2 2 2 0 0 1 2-2h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 0-2.83 2 2 0 0 1 2.83 0l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 2-2 2 2 0 0 1 2 2v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 0 2 2 0 0 1 0 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 2 2 2 2 0 0 1-2 2h-.09a1.65 1.65 0 0 0-1.51 1z"></path></svg>`,
  play: `<svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor"><polygon points="5 3 19 12 5 21 5 3"></polygon></svg>`,
  sparkles: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3v1m0 16v1m9-9h-1M4 12H3m15.364-6.364l-.707.707M6.343 17.657l-.707.707m0-12.728l.707.707m11.314 11.314l.707.707M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8z"></path></svg>`,
  trophy: `<svg width="18" height="18" class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M6 9H4.5a2.5 2.5 0 0 1 0-5H6M18 9h1.5a2.5 2.5 0 0 0 0-5H18M4 22h16M10 14.66V17c0 .55-.45 1-1 1H4v2h16v-2h-5c-.55 0-1-.45-1-1v-2.34M12 2a4 4 0 0 0-4 4v7h8V6a4 4 0 0 0-4-4z"></path></svg>`,
  bulb: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 18h6M10 22h4M12 2a7 7 0 0 0-7 7c0 2.38 1.19 4.47 3 5.74V17c0 .55.45 1 1 1h6c.55 0 1-.45 1-1v-2.26c1.81-1.27 3-3.36 3-5.74a7 7 0 0 0-7-7z"></path></svg>`,
  map: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="3 6 9 3 15 6 21 3 21 18 15 21 9 18 3 21"></polygon><line x1="9" y1="3" x2="9" y2="18"></line><line x1="15" y1="6" x2="15" y2="21"></line></svg>`,
  cross: `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><line x1="18" y1="6" x2="6" y2="18"></line><line x1="6" y1="6" x2="18" y2="18"></line></svg>`,
  alert: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"></circle><line x1="12" y1="8" x2="12" y2="12"></line><line x1="12" y1="16" x2="12.01" y2="16"></line></svg>`,
  refresh: `<svg width="18" height="18" class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21.5 2v6h-6M21.34 15.57a10 10 0 1 1-.57-8.38l5.67-5.67"></path></svg>`,
  emptyFolder: `<svg width="32" height="32" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"></path></svg>`,
  mic: `<svg width="18" height="18" class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z"></path><path d="M19 10v2a7 7 0 0 1-14 0v-2"></path><line x1="12" y1="19" x2="12" y2="22"></line><line x1="8" y1="22" x2="16" y2="22"></line></svg>`,
  document: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path><polyline points="14 2 14 8 20 8"></polyline><line x1="16" y1="13" x2="8" y2="13"></line><line x1="16" y1="17" x2="8" y2="17"></line><line x1="10" y1="9" x2="8" y2="9"></line></svg>`,
  search: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="11" cy="11" r="8"></circle><line x1="21" y1="21" x2="16.65" y2="16.65"></line></svg>`,
  arrowRight: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="5" y1="12" x2="19" y2="12"></line><polyline points="12 5 19 12 12 19"></polyline></svg>`,
  warning: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"></path><line x1="12" y1="9" x2="12" y2="13"></line><line x1="12" y1="17" x2="12.01" y2="17"></line></svg>`,
  checkCircle: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"></path><polyline points="22 4 12 14.01 9 11.01"></polyline></svg>`,
  crossCircle: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"></circle><line x1="15" y1="9" x2="9" y2="15"></line><line x1="9" y1="9" x2="15" y2="15"></line></svg>`,
};

// ── Videos ───────────────────────────────────────────────
// The backend flags approved videos whose preview file is missing (video_missing)
function videoAvailable(asset) {
  return !asset.video_missing;
}

// 'ready' | 'rendering' | 'missing'. A render still "Processing" after 30 minutes has stalled.
function videoRenderState(asset) {
  let body = {};
  try { body = JSON.parse(asset.body || '{}'); } catch (e) {}
  if (body.preview_video_url && videoAvailable(asset)) return 'ready';
  const age = Date.now() - new Date(asset.created_at).getTime();
  if (body.render_status === 'Processing' && age < 30 * 60 * 1000) return 'rendering';
  return 'missing';
}

async function rerenderVideo(assetId, btn) {
  setBusy(btn, true, 'Rendering…');
  try {
    await api(`/assets/${assetId}/render-video`, { method: 'POST' });
    await loadData();
    toast('Preview render started; it will be ready in under a minute', 'success');
    renderVideoApproval();
  } catch (e) {
    toast('Render failed: ' + e.message, 'error');
    setBusy(btn, false);
  }
}

// ── Pass marks ───────────────────────────────────────────
function passPercentFor(assessment) {
  return (assessment && assessment.pass_percent) || 70;
}

// Whether an attempt met its own test's pass mark (practice calls use 70%)
function attemptPassed(attempt) {
  if (!attempt) return false;
  const assessment = attempt.attempt_type === 'assessment'
    ? (App.data?.assessments || []).find(x => x.id === attempt.assessment_id) : null;
  return (attempt.score_percent || 0) >= passPercentFor(assessment);
}

// ── Badge helper ─────────────────────────────────────────
function statusBadge(status, text) {
  const map = {
    'Approved': 'badge-green', 'Needs Review': 'badge-amber', 'Processed': 'badge-green',
    'Pending': 'badge-rose', 'Active': 'badge-green', 'Pass': 'badge-green', 'Passed': 'badge-green',
    'Fail': 'badge-rose', 'Locked': 'badge-gray', 'High': 'badge-green',
    'Medium': 'badge-amber', 'Low': 'badge-rose', 'admin': 'badge-violet',
    'sales': 'badge-blue', 'HSBC': 'badge-blue', 'Canara': 'badge-navy',
    'Direct Distribution': 'badge-violet', 'Agency': 'badge-amber',
    'Rejected': 'badge-rose', 'Pending Review': 'badge-amber', 'Available': 'badge-blue',
    'In Progress': 'badge-violet', 'Upcoming': 'badge-gray', 'Closed': 'badge-gray',
  };
  return `<span class="badge ${map[status] || 'badge-gray'}">${text || status}</span>`;
}

function isLeadPracticeUnlocked(phases = null) {
  if (App.user && App.user.role === 'admin') return true;
  const p = phases || App.phases || null;
  if (p && p.phase3 && typeof p.phase3.unlocked === 'boolean') return p.phase3.unlocked;
  if (p && p.phase2 && typeof p.phase2.complete === 'boolean') return p.phase2.complete;
  const attempts = (App.data?.attempts || []).filter(a => a.user_id === App.user?.id && a.attempt_type === 'assessment');
  return attempts.some(a => attemptPassed(a));
}

// ── Sidebar Builder ───────────────────────────────────────
function buildSidebar(items, section, onNav, footerUser, phases = null) {
  const logoHtml = `
    <div class="sidebar-header">
      <div class="sidebar-logo">
        <img src="/logo.png" alt="CHSL" class="sidebar-logo-img" onerror="this.style.display='none';this.nextElementSibling.style.display='flex'">
        <div class="sidebar-logo-icon" style="display:none">CHSL</div>
        <div class="sidebar-logo-text">
          <h1>Canara HSBC Life</h1>
          <p>${footerUser.role === 'admin' ? 'Admin Portal' : 'Training Portal'}</p>
        </div>
      </div>
    </div>`;

  let navHtml = '<nav class="sidebar-nav">';
  let lastGroup = null;
  const leadsLocked = footerUser.role !== 'admin' && !isLeadPracticeUnlocked(phases);
  items.forEach(item => {
    if (item.group !== lastGroup) {
      if (lastGroup !== null) navHtml += '</div>';
      navHtml += `<div class="sidebar-section"><div class="sidebar-section-label">${item.group}</div>`;
      lastGroup = item.group;
    }
    
    const isLocked = item.id === 'leads' && leadsLocked;
    const badgeHtml = isLocked
      ? `<span class="nav-badge" style="background:rgba(148,163,184,0.18);color:var(--gray-400);display:inline-flex;align-items:center;padding:2px 6px;" title="Pass an assessment test to unlock">${Icons.lock}</span>`
      : (item.badge ? `<span class="nav-badge">${item.badge}</span>` : '');
    
    const isWorkflowItem = item.group === 'Training modules';
    navHtml += `
      <div class="nav-item ${section === item.id ? 'active' : ''} ${isWorkflowItem ? 'workflow-item' : ''}" 
           onclick="${onNav}('${item.id}')"
           title="${isLocked ? 'Pass an assessment test to unlock Lead Practice' : ''}"
           style="cursor:pointer${isLocked ? ';opacity:0.65' : ''}">
        ${item.icon} <span>${item.label}</span>${badgeHtml}
      </div>`;
  });
  if (lastGroup !== null) navHtml += '</div>';
  navHtml += '</nav>';

  const initial = footerUser.name ? footerUser.name.charAt(0).toUpperCase() : '?';
  const footerHtml = `
    <div class="sidebar-footer">
      <div class="user-pill">
        <div class="user-avatar">${initial}</div>
        <div style="min-width:0">
          <div class="user-info-name">${footerUser.name}</div>
          <div class="user-info-role">${footerUser.role === 'admin' ? 'Administrator' : 'Sales Learner'}</div>
        </div>
      </div>
      <button class="logout-btn" onclick="logout()">Sign Out</button>
    </div>`;

  return logoHtml + navHtml + footerHtml;
}

// ── Admin Layout ─────────────────────────────────────────
function renderAdmin(section) {
  if (section) App.adminSection = section;
  const pendingVideos = App.data.assets.filter(a => a.asset_type === 'video_package' && a.status !== 'Approved').length;

  const navItems = [
    { group: 'Main', id: 'dashboard', label: 'Admin Dashboard', icon: Icons.dashboard },
    { group: 'Training modules', id: 'upload', label: 'Create Content', icon: Icons.upload },
    { group: 'Training modules', id: 'videos', label: 'Training Videos', icon: Icons.video, badge: pendingVideos || '' },
    { group: 'Training modules', id: 'questions', label: 'Question Validation', icon: Icons.questions },
    { group: 'Training modules', id: 'tests', label: 'Test Management', icon: Icons.test },
    { group: 'Training modules', id: 'leads', label: 'Leads', icon: Icons.leads },
    { group: 'Analytics', id: 'reports', label: 'Reports', icon: Icons.reports },
    { group: 'Analytics', id: 'users', label: 'User Management', icon: Icons.users },
    { group: 'Analytics', id: 'teams', label: 'Sales Management', icon: Icons.users },
  ];

  const pageTitles = {
    dashboard: ['Admin Dashboard', 'Platform overview & quick actions'],
    upload: ['Create Content', 'Upload documents, generate modules, write questions and build tests'],
    videos: ['Training Videos', 'Review and publish AI-generated training videos'],
    tests: ['Test Management', 'Create and configure assessments'],
    questions: ['Question Validation', 'Review AI-generated questions by channel'],
    reports: ['Reports & Analytics', 'Learner performance and channel analytics'],
    leads: ['Lead Management', 'View and manage enriched lead pool'],
    users: ['User Management', 'Onboard and manage sales team members'],
    teams: ['Sales Management', 'Create and manage sales campaigns'],
  };

  const [title, subtitle] = pageTitles[App.adminSection] || ['Dashboard', ''];

  $('#app').innerHTML = `
    <div class="app-container">
      <aside class="sidebar">${buildSidebar(navItems, App.adminSection, 'renderAdmin', App.user)}</aside>
      <div class="main-content">
        <div class="topbar">
          <div class="topbar-left">
            <h2>${title}</h2>
            <p>${subtitle}</p>
          </div>
          <div class="topbar-right">
            <button class="btn btn-ghost btn-sm" onclick="loadData().then(()=>renderAdmin())">↺ Refresh</button>
          </div>
        </div>
        <div class="content-area" id="main-content"></div>
      </div>
    </div>`;

  const sections = {
    dashboard: renderAdminDashboard,
    upload: () => renderCreateContent(),
videos: renderVideoApproval,
    tests: renderTestManagement,
    questions: renderQuestionBank,
    reports: renderReports,
    leads: renderLeads,
    users: renderUserManagement,
    teams: window.renderTeamsManagement || function(){ $('#main-content').innerHTML='Please reload app.js'; },
  };
  (sections[App.adminSection] || renderAdminDashboard)();
  renderChatFab();
}

// ── Admin: Dashboard ──────────────────────────────────────
function renderAdminDashboard() {
  const d = App.data;
  const learners = d.users.filter(u => u.role === 'sales').length;
  const totalPolicies = d.policies.length;
  const totalVideos = d.assets.filter(a => a.asset_type === 'video_package').length;
  const pendingVideos = d.assets.filter(a => a.asset_type === 'video_package' && a.status !== 'Approved').length;
  const totalAttempts = d.attempts.length;
  let totalQ = 0;
  let pendingQ = 0;
  d.assets.filter(a => a.asset_type === 'question_bank').forEach(a => {
    try {
      const body = a.body || '[]';
      if (body === '[]' || body.trim() === '') {
        pendingQ++;
      } else {
        const qs = JSON.parse(body);
        qs.forEach(q => { if (q.review_status === 'Approved') totalQ++; });
      }
    } catch(e) {}
  });

  const channelData = {};
  CHANNELS.forEach(c => { channelData[c] = { videos: 0, approved: 0, q: 0 }; });
  d.assets.filter(a => a.asset_type === 'video_package').forEach(a => {
    const policy = d.policies.find(p => p.id === a.policy_id);
    const chStr = policy ? (policy.channel || 'HSBC') : 'HSBC';
    const channels = chStr.split(/[,;]/).map(c => c.trim()).filter(Boolean);
    if (channels.length === 0) channels.push('HSBC');
    channels.forEach(ch => {
      if (channelData[ch]) { channelData[ch].videos++; if (a.status === 'Approved') channelData[ch].approved++; }
    });
  });
  d.assets.filter(a => a.asset_type === 'question_bank').forEach(a => {
    try {
      const qs = JSON.parse(a.body || '[]');
      qs.forEach(q => {
        if (q.review_status === 'Approved') {
          const chStr = q.channel || 'HSBC';
          const channels = chStr.split(/[,;]/).map(c => c.trim()).filter(Boolean);
          if (channels.length === 0) channels.push('HSBC');
          channels.forEach(ch => {
            if (channelData[ch]) channelData[ch].q++;
          });
        }
      });
    } catch(e) {}
  });

  const recentAttempts = d.attempts.slice(0, 5).map(a => {
    const user = d.users.find(u => u.id === a.user_id);
    const assessment = d.assessments.find(x => x.id === a.assessment_id);
    return `<tr>
      <td class="td-bold">${user ? user.name : 'Unknown'}</td>
      <td>${assessment ? assessment.title : 'Lead Practice'}</td>
      <td><strong>${(a.score_percent || 0).toFixed(1)}%</strong></td>
      <td>${statusBadge(attemptPassed(a) ? 'Pass' : 'Fail')}</td>
    </tr>`;
  }).join('');

  $('#main-content').innerHTML = `
    <div class="stats-grid">
      <div class="stat-card" onclick="renderAdmin('users')" style="cursor:pointer;transition:transform 0.2s" onmouseover="this.style.transform='translateY(-4px)'" onmouseout="this.style.transform='none'">
        <div class="stat-icon-wrap blue">${Icons.users}</div>
        <div class="stat-value">${learners}</div>
        <div class="stat-label">Active Learners</div>
      </div>
      <div class="stat-card" onclick="renderAdmin('policies')" style="cursor:pointer;transition:transform 0.2s" onmouseover="this.style.transform='translateY(-4px)'" onmouseout="this.style.transform='none'">
        <div class="stat-icon-wrap blue">${Icons.book}</div>
        <div class="stat-value">${totalPolicies}</div>
        <div class="stat-label">Docs Uploaded</div>
      </div>
      <div class="stat-card ${pendingVideos > 0 ? 'warning' : 'success'}" onclick="renderAdmin('videos')" style="cursor:pointer;transition:transform 0.2s" onmouseover="this.style.transform='translateY(-4px)'" onmouseout="this.style.transform='none'">
        <div class="stat-icon-wrap ${pendingVideos > 0 ? 'amber' : 'green'}">${Icons.video}</div>
        <div class="stat-value">${totalVideos}</div>
        <div class="stat-label">Videos (${pendingVideos} pending)</div>
      </div>
      <div class="stat-card ${pendingQ > 0 ? 'warning' : ''}" onclick="renderAdmin('questions')" style="cursor:pointer;transition:transform 0.2s" onmouseover="this.style.transform='translateY(-4px)'" onmouseout="this.style.transform='none'">
        <div class="stat-icon-wrap ${pendingQ > 0 ? 'amber' : 'violet'}">${Icons.questions}</div>
        <div class="stat-value">${totalQ}</div>
        <div class="stat-label">${pendingQ > 0 ? 'Questions (Generating...)' : 'Questions in Bank'}</div>
      </div>
      <div class="stat-card" onclick="renderAdmin('reports')" style="cursor:pointer;transition:transform 0.2s" onmouseover="this.style.transform='translateY(-4px)'" onmouseout="this.style.transform='none'">
        <div class="stat-icon-wrap blue">${Icons.reports}</div>
        <div class="stat-value">${totalAttempts}</div>
        <div class="stat-label">Test Attempts</div>
      </div>
    </div>

    <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(340px,1fr));gap:20px;margin-bottom:24px">
      <div class="card">
        <div class="card-header" style="display:flex;justify-content:space-between;align-items:center">
          <div class="card-title">Channel Overview</div>
          <button class="btn btn-ghost btn-sm" onclick="openChannelManager()" style="padding:4px 8px;font-size:11px">Manage Channels</button>
        </div>
        <div class="card-body">
          ${CHANNELS.map(ch => `
            <div style="display:flex;justify-content:space-between;align-items:center;padding:10px 0;border-bottom:1px solid var(--gray-100)">
              <div style="display:flex;align-items:center;gap:10px">
                ${statusBadge(ch)}
                <span style="font-size:13px;color:var(--gray-600)">${channelData[ch].videos} videos, ${channelData[ch].q} questions</span>
              </div>
              <span style="font-size:12px;color:${channelData[ch].approved === channelData[ch].videos && channelData[ch].videos > 0 ? 'var(--emerald)' : 'var(--amber)'}">
                ${channelData[ch].approved}/${channelData[ch].videos} approved
              </span>
            </div>`).join('')}
        </div>
      </div>

      <div class="card">
        <div class="card-header"><div class="card-title">Quick Start Guide</div></div>
        <div class="card-body" style="font-size:13.5px;color:var(--gray-600);line-height:1.8">
          <div style="display:flex;flex-direction:column;gap:10px">
            ${[
              ['1', 'Upload PDF', "Go to 'Upload PDF' — upload policy document with channel tag"],
              ['2', 'Review Questions', "Check 'Question Validation' — approve AI-generated questions"],
              ['3', 'Approve Videos', "Go to 'Video Approval' — review and publish videos"],
              ['4', 'Create Test', "Use 'Test Management' — configure active window & duration"],
              ['5', 'Monitor Progress', "Check 'Reports' — track learner performance by channel"],
            ].map(([n, title, desc]) => `
              <div style="display:flex;gap:12px;align-items:flex-start">
                <div style="width:24px;height:24px;border-radius:50%;background:var(--blue);color:white;display:flex;align-items:center;justify-content:center;font-size:11px;font-weight:800;flex-shrink:0">${n}</div>
                <div><strong>${title}:</strong> ${desc}</div>
              </div>`).join('')}
          </div>
        </div>
      </div>
    </div>

    <div class="card">
      <div class="card-header"><div class="card-title">Recent Assessment Attempts</div></div>
      <div class="card-body" style="padding:0">
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>Learner</th><th>Assessment</th><th>Score</th><th>Result</th></tr></thead>
            <tbody>${recentAttempts || '<tr><td colspan="4" style="text-align:center;padding:32px;color:var(--gray-400)">No attempts yet</td></tr>'}</tbody>
          </table>
        </div>
      </div>
    </div>`;
}

// ── Admin: Create Content ─────────────────────────────────
function renderUpload() {
  renderCreateContent();
}

// ── Admin: Training Content (Video Approval Rebuild) ──────
window._activePolicyRuns = window._activePolicyRuns || {};
window._checkedPolicyGen = window._checkedPolicyGen || {};
let _vidPollTimer = null;

async function checkPolicyVideoProgress(policyId) {
  try {
    const res = await api(`/admin/auto-generation/${policyId}`);
    if (res) {
      window._activePolicyRuns[policyId] = res;
      if (res.status === 'running' || res.status === 'queued') {
        clearTimeout(_vidPollTimer);
        _vidPollTimer = setTimeout(() => {
          if (App.adminSection === 'videos') {
            checkPolicyVideoProgress(policyId);
          }
        }, 2500);
      } else if (res.status === 'done') {
        await loadData();
      }
      if (App.adminSection === 'videos') {
        renderVideoApproval();
      }
    }
  } catch (e) {}
}

function renderVideoApproval() {
  const query = (window._vidSearchQuery || '').toLowerCase();
  const activePlan = window._vidPlanFilter || 'All';
  const activeChannel = window._vidChannelFilter || 'All';

  let policies = App.data.policies;
  
  const allChannelsSet = new Set();
  App.data.policies.forEach(p => {
    (p.channel || 'HSBC').split(',').map(c => c.trim()).filter(Boolean).forEach(c => allChannelsSet.add(c));
  });
  const allChannels = Array.from(allChannelsSet).sort();
  
  if (query) {
    policies = policies.filter(p => p.title.toLowerCase().includes(query) || (p.summary || '').toLowerCase().includes(query));
  }
  if (activePlan !== 'All') {
    policies = policies.filter(p => (p.product_type === activePlan || p.category === activePlan));
  }
  if (activeChannel !== 'All') {
    policies = policies.filter(p => (p.channel || '').includes(activeChannel));
  }

  const videos = App.data.assets.filter(a => a.asset_type === 'video_package');
  let hasPending = false;
  
  if (!policies.length) {
    $('#main-content').innerHTML = `<div class="card"><div class="card-body"><div class="empty-state">
      <div class="empty-icon">${Icons.video}</div>
      <div class="empty-title">No training content yet</div>
      <div class="empty-subtitle">Upload a PDF to generate training materials</div>
      <button class="btn btn-primary" onclick="renderAdmin('upload')">${Icons.add} Add Content</button>
    </div></div></div>`;
    return;
  }

  const cardHtml = policies.map(p => {
    const pVids = videos.filter(v => v.policy_id === p.id);
    const pPending = pVids.filter(v => v.status !== 'Approved').length;
    
    const channels = (p.channel || 'HSBC').split(',').map(c => c.trim()).filter(Boolean);
    const categoryLabel = p.category || p.product_type || 'Fundamentals';
    

    const allApproved = pVids.length > 0 && pVids.every(v => v.status === 'Approved');
    const isPublished = p.approval_status === 'Approved' || allApproved;
    const statusText = isPublished ? 'Published' : 'Needs Review';
    const statusClass = isPublished ? 'badge-green' : 'badge-amber';
    const dimStyle = isPublished ? 'opacity:0.6; filter:grayscale(0.3); transition:0.2s;' : 'transition:0.2s;';
    
    return `
      <div class="card" style="display:flex;flex-direction:column;justify-content:space-between;${dimStyle}" onmouseover="if('${isPublished}'==='true'){this.style.opacity='1';this.style.filter='grayscale(0)'}" onmouseout="if('${isPublished}'==='true'){this.style.opacity='0.6';this.style.filter='grayscale(0.3)'}">
        <div class="card-body" style="padding:20px">
          <!-- Top Tag / Status Row -->
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:14px">
            <span class="badge" style="border:1.5px solid var(--gray-300);background:transparent;color:var(--gray-600);padding:3px 10px">${categoryLabel}</span>
            <span class="badge ${statusClass}">${statusText}</span>
          </div>
          
          <!-- Content Title & Description -->
          <h3 style="font-size:16px;font-weight:700;color:var(--gray-900);line-height:1.35;margin-bottom:8px">${p.title}</h3>
          <p style="font-size:12.5px;color:var(--gray-500);line-height:1.5;margin-bottom:16px;display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden" title="${p.summary || ''}">${p.summary || 'No summary available.'}</p>
          
          <!-- Channel Pills -->
          <div style="display:flex;flex-wrap:wrap;gap:6px;margin-bottom:20px">
            ${channels.map(ch => `<span class="badge badge-blue" style="border:1px solid var(--blue-mid);background:transparent">${ch}</span>`).join('')}
          </div>
          
          <!-- Collapsible Videos Link -->
          <div style="border-top:1px solid var(--gray-100);margin-bottom:12px;padding-top:12px">
            <button class="btn btn-ghost btn-sm" onclick="togglePolicyVidsCollapse(${p.id})" style="padding:0;color:var(--blue);font-weight:600;display:inline-flex;align-items:center;gap:6px">
              ${Icons.video} Videos: ${pVids.length} (${pPending} pending) <span id="vids-arrow-${p.id}">▼</span>
            </button>
            
            <div id="vids-collapse-${p.id}" style="display:none;margin-top:14px;border-top:1px dashed var(--gray-200);padding-top:12px">
              ${(() => {
                const pRun = window._activePolicyRuns[p.id] || (window._ccState && window._ccState.activeGenPolicyId === p.id ? window._ccState.autoGenStatus : null);
                const isGenRunning = pRun && (pRun.status === 'running' || pRun.status === 'queued');
                const pDetail = pRun?.detail || {};
                const pPct = pDetail.progress_percent || (pRun?.status === 'queued' ? 10 : 25);
                const pMsg = pDetail.message || 'Generating video scripts and voice on GPU...';

                if (pVids.length === 0) {
                  if (isGenRunning) {
                    return `
                      <div style="background:#eff6ff;border:1.5px solid var(--blue-200);border-radius:var(--r-md);padding:14px;margin-top:4px">
                        <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:8px">
                          <div style="font-weight:700;color:var(--navy);font-size:12.5px;display:flex;align-items:center;gap:8px">
                            <span class="spinner spinner-sm"></span> Generating Course Videos on GPU...
                          </div>
                          <span style="font-weight:800;color:var(--blue);font-size:13px">${pPct}%</span>
                        </div>
                        <div style="background:var(--gray-200);border-radius:999px;height:7px;overflow:hidden;margin-bottom:8px">
                          <div style="background:linear-gradient(90deg, #005ea8, #0099ff);height:100%;width:${pPct}%;transition:width 0.4s ease"></div>
                        </div>
                        <div style="font-size:11.5px;color:var(--gray-600);margin-bottom:8px">${escHtml(pMsg)}</div>
                        <button class="btn btn-primary btn-xs" onclick="renderAdmin('upload')">View in Create Content →</button>
                      </div>
                    `;
                  }
                  if (!window._checkedPolicyGen[p.id]) {
                    window._checkedPolicyGen[p.id] = true;
                    checkPolicyVideoProgress(p.id);
                  }
                  return '<div style="font-size:12px;color:var(--gray-400);text-align:center">No videos generated for this policy.</div>';
                }
                return `<div style="display:flex;flex-direction:column;gap:12px">
                  ${pVids.map(v => {
                    let body = {};
                    try { body = JSON.parse(v.body || '{}'); } catch(e) {}
                    const state = videoRenderState(v);
                    const videoHtml = state === 'ready'
                          ? `<video style="width:100%;max-height:150px;border-radius:var(--r-sm);object-fit:cover;background:#000" controls><source src="${backendUrl(body.preview_video_url)}" type="video/mp4"></video>`
                          : state === 'rendering'
                          ? `<div style="padding:20px 0;background:var(--gray-100);border-radius:var(--r-sm);text-align:center;font-size:12px;color:var(--gray-400);display:flex;align-items:center;justify-content:center;gap:6px"><div class="spinner spinner-sm"></div> Rendering Preview...</div>`
                          : `<div class="video-missing">${Icons.alert} ${body.render_status === 'Preview Failed' ? 'Preview render failed' : 'Video file missing'} — learners can't watch this yet.
                               <button class="btn btn-secondary btn-sm" onclick="rerenderVideo(${v.id}, this)">Re-render</button></div>`;
                    if (state === 'rendering') hasPending = true;
                    return `
                      <div style="border:1px solid var(--gray-200);border-radius:var(--r-md);padding:10px;background:var(--gray-50)">
                        <div style="font-weight:600;font-size:13px;color:var(--gray-800);margin-bottom:8px">${v.title}</div>
                        ${videoHtml}
                        <div style="display:flex;justify-content:space-between;align-items:center;margin-top:8px">
                          <span>${statusBadge(v.status)}</span>
                          <div style="display:flex;gap:6px">
                            ${v.status !== 'Approved' ? `<button class="btn btn-success btn-sm" style="padding:3px 8px;font-size:11px;display:inline-flex;align-items:center;gap:4px" onclick="approveSingleVideo(${v.id}, ${p.id})">${Icons.check} Approve</button>` : ''}
                            <button class="btn btn-danger btn-sm" style="padding:3px 8px;font-size:11px;display:inline-flex;align-items:center;justify-content:center" onclick="deleteSingleVideo(${v.id}, ${p.id})">${Icons.cross}</button>
                          </div>
                        </div>
                      </div>`;
                  }).join('')}
                 </div>`;
              })()}
            </div>
          </div>
        </div>
        
        <!-- Action Row -->
        <div class="card-footer" style="background:var(--gray-50);border-top:1px solid var(--gray-200);display:flex;justify-content:space-between;align-items:center;padding:12px 20px;gap:10px; flex-wrap: wrap;">
          ${isPublished ? `<button class="btn btn-primary btn-sm" style="flex:1;justify-content:center" onclick="openAdvancedAssignModal('policy', ${p.id})">Assign</button>` : ''}
          <button class="btn btn-secondary btn-sm" style="flex:1;justify-content:center" onclick="showEditPolicy(${p.id})">${Icons.edit} Edit</button>
          <button class="btn btn-secondary btn-sm" style="flex:1;justify-content:center" onclick="archivePolicy(${p.id}, ${p.is_archived})">${p.is_archived ? 'Unarchive' : 'Archive'}</button>
          <button class="btn btn-secondary btn-sm" style="color:var(--rose);border-color:var(--rose-light);padding:5px 10px;flex-shrink:0" onclick="deletePolicy(${p.id})">${Icons.trash}</button>
        </div>
      </div>`;
  }).join('');

  $('#main-content').innerHTML = `
    <!-- Top Row with Title & Button -->
    <div style="display:flex;justify-content:space-between;align-items:flex-start;margin-bottom:20px">
      <div>
        <h2 style="font-size:20px;font-weight:800;color:var(--gray-900)">Training Content</h2>
        <p style="font-size:13px;color:var(--gray-500)">Upload, tag, and manage training materials</p>
      </div>
      <button class="btn btn-primary" onclick="renderAdmin('upload')">${Icons.add} Add Content</button>
    </div>
    
    ${(() => {
      const activeRunningEntries = Object.entries(window._activePolicyRuns).filter(([_, r]) => r && (r.status === 'running' || r.status === 'queued'));
      if (!activeRunningEntries.length) return '';
      const [rPolicyId, rData] = activeRunningEntries[0];
      const rPolicy = App.data.policies.find(p => String(p.id) === String(rPolicyId));
      const rDetail = rData.detail || {};
      const rPct = rDetail.progress_percent || (rData.status === 'queued' ? 10 : 25);
      const rMsg = rDetail.message || 'Analyzing document and generating animated course scripts on GPU...';
      return `
        <div class="card" style="background:linear-gradient(180deg, #f0f7ff 0%, #ffffff 100%);border:1.5px solid var(--blue-200);padding:16px 20px;border-radius:12px;margin-bottom:20px;box-shadow:0 2px 10px rgba(0,94,168,0.06)">
          <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:8px">
            <div style="font-weight:700;color:var(--navy);font-size:14px;display:flex;align-items:center;gap:8px">
              <span class="spinner spinner-sm" style="border-top-color:var(--blue)"></span>
              AI Generating Animated Course Videos for <strong>${escHtml(rPolicy?.title || rDetail.plan_title || 'Course')}</strong>
              <span class="badge badge-blue" style="font-size:10.5px">LIVE GPU PIPELINE</span>
            </div>
            <span style="font-size:18px;font-weight:800;color:var(--blue)">${rPct}%</span>
          </div>
          <div style="background:var(--gray-200);border-radius:999px;height:8px;overflow:hidden;margin-bottom:8px">
            <div style="background:linear-gradient(90deg, #005ea8, #0099ff);height:100%;width:${rPct}%;transition:width 0.4s ease"></div>
          </div>
          <div style="display:flex;justify-content:space-between;align-items:center;font-size:12px;color:var(--gray-600)">
            <span>${escHtml(rMsg)}</span>
            <button class="btn btn-primary btn-xs" onclick="renderAdmin('upload')">Open Detailed Progress in Create Content →</button>
          </div>
        </div>
      `;
    })()}
    
    <!-- Filter Bar -->
    <div style="display:flex;gap:12px;margin-bottom:16px">
      <div style="flex:1;position:relative">
        <span style="position:absolute;left:12px;top:50%;transform:translateY(-50%);color:var(--gray-400)">${Icons.questions}</span>
        <input type="text" class="form-input" placeholder="Search policies..." style="padding-left:36px" value="${window._vidSearchQuery || ''}" oninput="window._vidSearchQuery=this.value; renderVideoApproval()">
      </div>
      <select class="form-select" style="width:200px" onchange="window._vidPlanFilter=this.value; renderVideoApproval()">
        <option value="All" ${activePlan==='All'?'selected':''}>All Plan Types</option>
        ${['Term Insurance','Unit Linked Insurance Plans','Tax Saving Plan','Retirement Plans','Saving Plans','Child Insurance Plans','Insurance Riders','GIFT City','Online Life Insurance','Group Insurance Plans'].map(t => `<option value="${t}" ${activePlan===t?'selected':''}>${t}</option>`).join('')}
      </select>
    </div>

    <!-- Channel Pills -->
    <div style="display:flex;gap:8px;margin-bottom:24px;flex-wrap:wrap">
      <button class="btn btn-sm ${activeChannel === 'All' ? 'btn-primary' : 'btn-secondary'}" style="border-radius:20px;padding:6px 16px" onclick="window._vidChannelFilter='All'; renderVideoApproval()">All Channels</button>
      ${allChannels.map(ch => `<button class="btn btn-sm ${activeChannel === ch ? 'btn-primary' : 'btn-secondary'}" style="border-radius:20px;padding:6px 16px" onclick="window._vidChannelFilter='${ch}'; renderVideoApproval()">${ch}</button>`).join('')}
    </div>

    <!-- Cards Grid -->
    <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:20px">
      ${cardHtml || '<div style="color:var(--gray-500);grid-column:1/-1">No products found matching your criteria.</div>'}
    </div>`;

  if (hasPending && !window._pollInterval) {
    window._pollInterval = setInterval(async () => {
      const p = await api('/bootstrap');
      const vids = p.assets.filter(a => a.asset_type === 'video_package');
      const stillPending = vids.some(v => videoRenderState(v) === 'rendering');
      if (!stillPending || App.adminSection !== 'videos') {
        clearInterval(window._pollInterval);
        window._pollInterval = null;
      }
      App.data = p;
      if (App.adminSection === 'videos') renderVideoApproval();
    }, 4000);
  } else if (!hasPending && window._pollInterval) {
    clearInterval(window._pollInterval);
    window._pollInterval = null;
  }
}

window.togglePolicyVidsCollapse = function(policyId) {
  const block = $(`#vids-collapse-${policyId}`);
  const arrow = $(`#vids-arrow-${policyId}`);
  if (!block) return;
  
  if (block.style.display === 'none') {
    // Close all other accordions first
    document.querySelectorAll('[id^="vids-collapse-"]').forEach(el => {
      if (el.id !== `vids-collapse-${policyId}`) {
        el.style.display = 'none';
        const otherId = el.id.split('-').pop();
        const otherArrow = $(`#vids-arrow-${otherId}`);
        if (otherArrow) otherArrow.innerText = '▼';
      }
    });

    block.style.display = 'block';
    arrow.innerText = '▲';
  } else {
    block.style.display = 'none';
    arrow.innerText = '▼';
  }
};

async function approveSingleVideo(id, policyId) {
  try {
    await api(`/assets/${id}/approve`, { method: 'POST' });
    await loadData();
    renderVideoApproval();
    togglePolicyVidsCollapse(policyId);
    toast('Video approved!', 'success');
  } catch(e) { toast('Failed: ' + e.message, 'error'); }
}

async function deleteSingleVideo(id, policyId) {
  if (!(await window.confirmAsync('Confirm Action', 'Delete this video?'))) return;
  try {
    await api(`/assets/${id}`, { method: 'DELETE' });
    await loadData();
    renderVideoApproval();
    togglePolicyVidsCollapse(policyId);
    toast('Deleted', 'success');
  } catch(e) { toast('Failed: ' + e.message, 'error'); }
}

async function deletePolicy(policyId) {
  if (!(await window.confirmAsync('Confirm Action', 'Are you sure you want to delete this policy? This will delete all generated videos, trainer scripts, question banks and related assessments!'))) return;
  try {
    await api(`/policies/${policyId}`, { method: 'DELETE' });
    await loadData();
    renderVideoApproval();
    toast('Policy deleted successfully', 'success');
  } catch(e) { toast('Failed: ' + e.message, 'error'); }
}

function showEditPolicy(policyId) {
  const p = App.data.policies.find(x => x.id === policyId);
  if (!p) return;
  
  openModal(`
    <div class="modal-head">
      <div class="modal-title">${Icons.edit} Edit Policy Content</div>
      <button class="modal-close" onclick="closeModal()">×</button>
    </div>
    <div class="modal-body">
      <div class="form-group">
        <label class="form-label">Product Title <span class="required">*</span></label>
        <input class="form-input" id="ep-title" value="${p.title || ''}">
      </div>
      <div class="form-row">
        <div class="form-group">
          <label class="form-label">Product Type</label>
          <input class="form-input" id="ep-type" value="${p.product_type || ''}">
        </div>
        <div class="form-group">
          <label class="form-label">Category</label>
          <select class="form-input" id="ep-cat">
            ${['Product Training', 'Sales Skill Training', 'Compliance', 'Soft Skills'].map(c => `<option value="${c}" ${(p.category || 'Product Training') === c ? 'selected' : ''}>${c}</option>`).join('')}
          </select>
        </div>
      </div>
      <div class="form-group">
        <label class="form-label">Channels</label>
        <details style="border:1px solid var(--gray-300); border-radius:8px; background:white; position:relative">
          <summary style="padding:10px 12px; cursor:pointer; font-size:15px; outline:none; display:flex; justify-content:space-between; align-items:center">
            <span>Select Channels...</span>
            <span style="font-size:12px">▼</span>
          </summary>
          <div style="padding:8px 12px; border-top:1px solid var(--gray-200); max-height:140px; overflow-y:auto">
            ${['HSBC', 'Canara', 'Direct Distribution', 'Agency'].map(ch => {
              const isChecked = (p.channel || '').includes(ch) ? 'checked' : '';
              return `<label style="display:flex;align-items:center;gap:8px;margin-bottom:8px;font-size:14px;cursor:pointer">
                        <input type="checkbox" class="ep-channel-cb" value="${ch}" ${isChecked} style="width:16px;height:16px;accent-color:var(--blue)"> ${ch}
                      </label>`;
            }).join('')}
          </div>
        </details>
      </div>
      <div class="form-group">
        <label class="form-label">Summary / Description</label>
        <textarea class="form-textarea" id="ep-summary" style="height:100px">${p.summary || ''}</textarea>
      </div>
      <div class="form-group">
        <label class="form-label">Target Customer</label>
        <textarea class="form-textarea" id="ep-target" style="height:80px">${p.target_customer || ''}</textarea>
      </div>
    </div>
    <div class="modal-foot">
      <button class="btn btn-secondary" onclick="closeModal()">Cancel</button>
      <button class="btn btn-primary" id="save-policy-btn" onclick="savePolicyDetails(${policyId})">Save Changes</button>
    </div>`, { size: 'lg' });
}

async function savePolicyDetails(policyId) {
  const title = $('#ep-title').value.trim();
  const product_type = $('#ep-type').value.trim();
  const category = $('#ep-cat').value.trim();
  const cbNodes = document.querySelectorAll('.ep-channel-cb:checked');
  const channel = Array.from(cbNodes).map(cb => cb.value).join(', ');
  const summary = $('#ep-summary').value.trim();
  const target_customer = $('#ep-target').value.trim();
  
  if (!title) { toast('Title is required', 'error'); return; }
  
  const btn = $('#save-policy-btn');
  btn.classList.add('loading');
  try {
    await api(`/policies/${policyId}`, {
      method: 'PUT',
      body: JSON.stringify({ title, product_type, category, channel, summary, target_customer })
    });
    await loadData();
    closeModal();
    renderVideoApproval();
    toast('Policy updated successfully', 'success');
  } catch(e) {
    toast('Update failed: ' + e.message, 'error');
  }
  btn.classList.remove('loading');
}

function showPolicyNotes(policyId) {
  const p = App.data.policies.find(x => x.id === policyId);
  if (!p) return;
  
  const scripts = App.data.assets.filter(a => a.policy_id === policyId && a.asset_type === 'trainer_script');
  
  openModal(`
    <div class="modal-head">
      <div class="modal-title">${Icons.notes} Generated Training Notes — ${p.title}</div>
      <button class="modal-close" onclick="closeModal()">×</button>
    </div>
    <div class="modal-body" style="max-height:70vh;overflow-y:auto">
      ${scripts.length === 0
        ? '<div style="color:var(--gray-400);text-align:center;padding:40px">No trainer script or curriculum generated yet.</div>'
        : scripts.map((s, idx) => `
          <div style="margin-bottom:24px;border-bottom:1px solid var(--gray-200);padding-bottom:16px">
            <h3 style="font-size:15px;color:var(--gray-800);margin-bottom:8px;font-weight:700">${s.title}</h3>
            <div style="font-size:13px;line-height:1.6;color:var(--gray-600);white-space:pre-wrap;background:var(--gray-50);padding:14px;border-radius:var(--r-md);border:1px solid var(--gray-200)">${s.body}</div>
          </div>
        `).join('')}
    </div>
    <div class="modal-foot">
      <button class="btn btn-secondary" onclick="closeModal()">Close</button>
    </div>`, { size: 'lg' });
}

// Test management and the test composer live in test-composer.js

// The question bank approval view lives in question-bank.js

// ── Admin: Reports ────────────────────────────────────────
window.adminFilters = window.adminFilters || { search: '', channel: 'All', status: 'All', sort: 'Highest Score' };

function renderReportsOverview() {
  const users = App.data.users.filter(u => u.role === 'sales');
  const attempts = App.data.attempts.filter(a => a.attempt_type === 'assessment');

  const allStaff = users.map(u => {
    const ua = attempts.filter(a => a.user_id === u.id);
    const best = ua.length ? Math.max(...ua.map(a => a.score_percent || 0)) : 0;
    const avg = ua.length ? (ua.reduce((s, a) => s + (a.score_percent || 0), 0) / ua.length).toFixed(1) : 0;
    const passedCount = ua.filter(a => attemptPassed(a)).length;
    
    const status = ua.length === 0 ? 'Pending' : (passedCount > 0 ? 'Passed' : 'Needs Review');
    const passRate = ua.length ? ((passedCount / ua.length) * 100).toFixed(0) : 0;
    const failRate = ua.length > 0 ? (100 - passRate).toFixed(0) : 0;
    
    // Phase logic
    const channelPolicyIds = new Set(App.data.policies.filter(p => (p.channel || 'HSBC').split(',').map(c => c.trim()).includes(u.channel)).map(p => p.id));
    const requiredIds = new Set(App.data.assets.filter(a => a.asset_type === 'video_package' && a.status === 'Approved' && channelPolicyIds.has(a.policy_id) && videoAvailable(a)).map(a => a.id));
    const reqVideos = requiredIds.size;
    const watched = (App.data.user_progress || []).filter(p => p.user_id === u.id && p.progress_type === 'video_watched' && requiredIds.has(p.asset_id)).length;
    const p1 = reqVideos > 0 ? watched >= reqVideos : true;
    const p2 = p1 && passedCount > 0;
    const phase = !p1 ? 1 : (!p2 ? 2 : 3);
    
    return { ...u, ua: ua.length, best, avg: parseFloat(avg), passed: passedCount, passRate: parseFloat(passRate), failRate: parseFloat(failRate), status, phase };
  });

  const channelStats = {};
  CHANNELS.forEach(ch => {
    const chUsers = users.filter(u => u.channel === ch);
    const chAttempts = attempts.filter(a => chUsers.some(u => u.id === a.user_id));
    channelStats[ch] = {
      users: chUsers.length,
      attempts: chAttempts.length,
      passed: chAttempts.filter(a => attemptPassed(a)).length,
      avgScore: chAttempts.length ? (chAttempts.reduce((s, a) => s + (a.score_percent || 0), 0) / chAttempts.length).toFixed(1) : 0,
    };
  });

  // Calculate Insight Aggregates
  const totalScoreSum = allStaff.reduce((s, u) => s + u.avg, 0);
  const avgPlatformScore = allStaff.length ? (totalScoreSum / allStaff.length).toFixed(1) : 0;
  
  const totalFailRateSum = allStaff.reduce((s, u) => s + u.failRate, 0);
  const avgFailRate = allStaff.length ? (totalFailRateSum / allStaff.length).toFixed(1) : 0;
  
  const totalTestsCompleted = attempts.length;
  const pendingStaff = allStaff.filter(u => u.status === 'Pending').length;
  
  const highRisk = [...allStaff].filter(u => u.ua > 0).sort((a, b) => b.failRate - a.failRate || a.avg - b.avg).slice(0, 3);
  const topPerformers = [...allStaff].filter(u => u.ua > 0).sort((a, b) => b.avg - a.avg || b.best - a.best).slice(0, 3);

  $('#reports-body').innerHTML = `
    <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:14px;margin-bottom:20px">
      ${CHANNELS.map(ch => `
        <div class="card" style="padding:18px;cursor:pointer;transition:all var(--t-fast)" onmouseover="this.style.borderColor='var(--blue)';this.style.boxShadow='var(--shadow-md)'" onmouseout="this.style.borderColor='var(--gray-200)';this.style.boxShadow='var(--shadow-sm)'" onclick="window.adminFilters.channel='${ch}'; document.getElementById('report-channel').value='${ch}'; window.updateReportTable()">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px">
            <span style="font-size:12px;font-weight:700;color:var(--gray-500);text-transform:uppercase;letter-spacing:0.04em">${ch} Channel</span>
            ${statusBadge(ch)}
          </div>
          <div style="font-size:24px;font-weight:800;color:var(--gray-900);line-height:1">${channelStats[ch].users} <span style="font-size:13px;font-weight:500;color:var(--gray-500)">learners</span></div>
          <div style="margin-top:14px;font-size:12.5px">
            <div style="display:flex;justify-content:space-between;margin-bottom:6px">
              <span><span style="color:var(--emerald);font-weight:700">${channelStats[ch].passed}</span>/${channelStats[ch].users} passed</span>
              <span style="color:var(--gray-500);font-weight:600">${channelStats[ch].avgScore}% avg</span>
            </div>
            <div style="height:6px;background:var(--gray-100);border-radius:3px;overflow:hidden">
              <div style="height:100%;background:var(--blue);width:${channelStats[ch].users ? (channelStats[ch].passed/channelStats[ch].users)*100 : 0}%"></div>
            </div>
          </div>
        </div>`).join('')}
    </div>

    <!-- Filters Section -->
    <div class="card" style="margin-bottom:20px;padding:16px 20px">
      <div style="display:flex;flex-wrap:wrap;gap:12px;align-items:center">
        <div style="flex:1;min-width:240px">
          <input type="text" id="report-search" placeholder="Search learner by name or email…" value="${window.adminFilters.search}" class="form-input" style="width:100%" oninput="window.adminFilters.search=this.value; window.updateReportTable()">
        </div>
        <div style="width:170px">
          <select id="report-channel" class="form-select" style="width:100%;cursor:pointer" onchange="window.adminFilters.channel=this.value; window.updateReportTable()">
            <option value="All">All Channels</option>
            ${CHANNELS.map(ch => `<option value="${ch}" ${window.adminFilters.channel === ch ? 'selected' : ''}>${ch}</option>`).join('')}
          </select>
        </div>
        <div style="width:170px">
          <select id="report-status" class="form-select" style="width:100%;cursor:pointer" onchange="window.adminFilters.status=this.value; window.updateReportTable()">
            <option value="All">All Statuses</option>
            <option value="Passed" ${window.adminFilters.status === 'Passed' ? 'selected' : ''}>Passed</option>
            <option value="Needs Review" ${window.adminFilters.status === 'Needs Review' ? 'selected' : ''}>Needs Review</option>
            <option value="Pending" ${window.adminFilters.status === 'Pending' ? 'selected' : ''}>Pending</option>
          </select>
        </div>
        <div style="width:190px">
          <select id="report-sort" class="form-select" style="width:100%;cursor:pointer" onchange="window.adminFilters.sort=this.value; window.updateReportTable()">
            <option value="Highest Score" ${window.adminFilters.sort === 'Highest Score' ? 'selected' : ''}>Sort: Highest Score</option>
            <option value="Lowest Score" ${window.adminFilters.sort === 'Lowest Score' ? 'selected' : ''}>Sort: Lowest Score</option>
            <option value="Worst Fail Rate" ${window.adminFilters.sort === 'Worst Fail Rate' ? 'selected' : ''}>Sort: Worst Fail Rate</option>
          </select>
        </div>
      </div>
    </div>

    <!-- Staff Performance Table -->
    <div class="card" style="margin-bottom:24px">
      <div class="card-header" style="padding:18px 24px;border-bottom:1px solid var(--gray-200);display:flex;justify-content:space-between;align-items:center">
        <div>
          <div class="card-title" style="display:flex;align-items:center;gap:8px;font-size:16px;font-weight:700">
            <span style="color:var(--blue)">${Icons.reports}</span> Sales Staff Performance
          </div>
          <div class="card-subtitle">Comprehensive training progress, pass rates, and evaluation metrics</div>
        </div>
      </div>
      <div class="table-wrap" style="border:none">
        <table class="data-table">
          <thead>
            <tr>
              <th>Learner</th>
              <th>Channel</th>
              <th>Branch</th>
              <th style="text-align:center">Attempts</th>
              <th style="text-align:right">Fail Rate</th>
              <th style="text-align:right">Avg Score</th>
              <th style="text-align:center">Violations</th>
              <th>Status</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody id="report-table-body"></tbody>
        </table>
      </div>
    </div>
    
    <!-- Insight Summary Cards -->
    <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:20px;margin-bottom:24px">
      <div class="card" style="padding:20px">
        <div class="card-title" style="margin-bottom:14px;font-size:15px;font-weight:700;display:flex;align-items:center;gap:8px;color:var(--emerald-800)">
          <span style="width:8px;height:8px;border-radius:50%;background:var(--emerald);display:inline-block"></span> Top Performers
        </div>
        ${topPerformers.length ? topPerformers.map(u => `
          <div style="display:flex;justify-content:space-between;align-items:center;padding:10px 0;border-bottom:1px solid var(--gray-100)">
            <div>
              <div style="font-size:13.5px;font-weight:600;color:var(--gray-900)">${escHtml(u.name)}</div>
              <div style="font-size:12px;color:var(--gray-500)">${u.ua} tests completed · ${u.channel}</div>
            </div>
            <div style="font-size:14px;font-weight:800;color:var(--emerald-700);background:var(--emerald-50);padding:3px 8px;border-radius:var(--r-sm);border:1px solid var(--emerald-200)">
              ${u.avg}%
            </div>
          </div>
        `).join('') : '<div style="color:var(--gray-500);font-size:13px;padding:16px 0;text-align:center">No graded attempts recorded yet.</div>'}
      </div>
      
      <div class="card" style="padding:20px">
        <div class="card-title" style="margin-bottom:14px;font-size:15px;font-weight:700;display:flex;align-items:center;gap:8px;color:var(--rose-800)">
          <span style="width:8px;height:8px;border-radius:50%;background:var(--rose);display:inline-block"></span> High-Risk Learners
        </div>
        ${highRisk.length ? highRisk.map(u => `
          <div style="display:flex;justify-content:space-between;align-items:center;padding:10px 0;border-bottom:1px solid var(--gray-100)">
            <div>
              <div style="font-size:13.5px;font-weight:600;color:var(--gray-900)">${escHtml(u.name)}</div>
              <div style="font-size:12px;color:var(--gray-500)">Avg score: ${u.avg}% · ${u.channel}</div>
            </div>
            <div style="font-size:13px;font-weight:800;color:var(--rose-700);background:var(--rose-50);padding:3px 8px;border-radius:var(--r-sm);border:1px solid var(--rose-200)">
              ${u.failRate}% Fail
            </div>
          </div>
        `).join('') : '<div style="color:var(--gray-500);font-size:13px;padding:16px 0;text-align:center">No high-risk learners identified.</div>'}
      </div>
      
      <div class="card" style="padding:20px;cursor:pointer;transition:border-color var(--t-fast)" onclick="showPlatformAggregatesModal()" onmouseover="this.style.borderColor='var(--blue)'" onmouseout="this.style.borderColor='var(--gray-200)'">
        <div class="card-title" style="margin-bottom:14px;font-size:15px;font-weight:700;display:flex;align-items:center;justify-content:space-between">
          <span style="display:flex;align-items:center;gap:8px;color:var(--gray-900)">
            <span style="color:var(--blue)">${Icons.analytics}</span> Platform Aggregates
          </span>
          <span style="font-size:12px;color:var(--blue);font-weight:600">Details &rarr;</span>
        </div>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px">
          <div style="background:var(--gray-50);border:1px solid var(--gray-200);padding:12px;border-radius:var(--r-md);text-align:center">
            <div style="font-size:22px;font-weight:800;color:var(--gray-900)">${avgPlatformScore}%</div>
            <div style="font-size:11px;color:var(--gray-500);text-transform:uppercase;font-weight:700;letter-spacing:0.04em;margin-top:2px">Platform Avg</div>
          </div>
          <div style="background:var(--gray-50);border:1px solid var(--gray-200);padding:12px;border-radius:var(--r-md);text-align:center">
            <div style="font-size:22px;font-weight:800;color:var(--rose)">${avgFailRate}%</div>
            <div style="font-size:11px;color:var(--gray-500);text-transform:uppercase;font-weight:700;letter-spacing:0.04em;margin-top:2px">Fail Rate</div>
          </div>
          <div style="background:var(--gray-50);border:1px solid var(--gray-200);padding:12px;border-radius:var(--r-md);text-align:center">
            <div style="font-size:22px;font-weight:800;color:var(--emerald)">${totalTestsCompleted}</div>
            <div style="font-size:11px;color:var(--gray-500);text-transform:uppercase;font-weight:700;letter-spacing:0.04em;margin-top:2px">Tests Done</div>
          </div>
          <div style="background:var(--gray-50);border:1px solid var(--gray-200);padding:12px;border-radius:var(--r-md);text-align:center">
            <div style="font-size:22px;font-weight:800;color:var(--amber)">${pendingStaff}</div>
            <div style="font-size:11px;color:var(--gray-500);text-transform:uppercase;font-weight:700;letter-spacing:0.04em;margin-top:2px">Pending</div>
          </div>
        </div>
      </div>
    </div>

    <!-- Analytics Charts -->
    <div style="display:grid;grid-template-columns:1.6fr 1fr;gap:20px">
      <!-- Phase Distribution -->
      <div class="card" style="padding:24px">
        <div class="card-title" style="margin-bottom:6px;font-size:16px;font-weight:700;display:flex;align-items:center;gap:8px">
          <span style="color:var(--blue)">${Icons.target}</span> Learner Phase Distribution
        </div>
        <div class="card-subtitle" style="margin-bottom:18px">Tracking progression through knowledge acquisition and live practice</div>
        <div style="display:flex;flex-direction:column;gap:12px">
          ${[
            { p: 1, name: 'Phase 1: Knowledge Acquisition', desc: 'Watching video modules & completing coursework', color: 'var(--blue)', bg: 'var(--blue-50)' },
            { p: 2, name: 'Phase 2: AI Assessments', desc: 'Taking proctored AI product & roleplay assessments', color: 'var(--amber)', bg: 'var(--amber-50)' },
            { p: 3, name: 'Phase 3: Lead Practice', desc: 'Cleared for simulated real-time customer calls', color: 'var(--emerald)', bg: 'var(--emerald-50)' }
          ].map(ph => {
            const count = allStaff.filter(u => u.phase === ph.p).length;
            const pct = allStaff.length ? (count / allStaff.length) * 100 : 0;
            return `
            <div onclick="showPhaseModal(${ph.p})" style="cursor:pointer;background:var(--gray-50);border:1px solid var(--gray-200);border-radius:var(--r-md);padding:14px 16px;transition:all var(--t-fast)" onmouseover="this.style.background='white';this.style.borderColor='${ph.color}'" onmouseout="this.style.background='var(--gray-50)';this.style.borderColor='var(--gray-200)'">
              <div style="display:flex;justify-content:space-between;margin-bottom:10px;align-items:flex-start">
                <div>
                  <strong style="font-size:14px;color:var(--gray-900);display:block;margin-bottom:2px">${ph.name}</strong>
                  <span style="font-size:12px;color:var(--gray-500)">${ph.desc}</span>
                </div>
                <span class="badge" style="background:${ph.bg};color:${ph.color};font-weight:700">${count} Learners</span>
              </div>
              <div style="width:100%;height:8px;background:var(--gray-200);border-radius:4px;overflow:hidden">
                <div style="width:${pct}%;height:100%;background:${ph.color};border-radius:4px;transition:width 0.6s ease"></div>
              </div>
            </div>`;
          }).join('')}
        </div>
      </div>

      <!-- Assessment Outcomes -->
      <div class="card" style="padding:24px;display:flex;flex-direction:column;align-items:center">
        <div class="card-title" style="margin-bottom:6px;font-size:16px;font-weight:700;align-self:flex-start;display:flex;align-items:center;gap:8px">
          <span style="color:var(--blue)">${Icons.check}</span> Assessment Outcomes
        </div>
        <div class="card-subtitle" style="margin-bottom:16px;align-self:flex-start">Overall learner pass vs fail distribution</div>
        ${(() => {
          const pass = allStaff.filter(u => u.status === 'Passed').length;
          const fail = allStaff.filter(u => u.status === 'Needs Review').length;
          const pend = allStaff.filter(u => u.status === 'Pending').length;
          const total = allStaff.length || 1;
          const pp = (pass/total)*100, fp = (fail/total)*100, pndp = (pend/total)*100;
          
          const pndOffset = 100;
          const failOffset = 100 - pndp;
          const passOffset = 100 - pndp - fp;
          
          return `
          <div style="position:relative;width:180px;height:180px;margin:8px 0 20px 0">
            <svg viewBox="0 0 42 42" style="width:100%;height:100%;transform:rotate(-90deg);overflow:visible">
              <circle cx="21" cy="21" r="15.91549430918954" fill="transparent" stroke="var(--gray-100)" stroke-width="6"></circle>
              <circle cx="21" cy="21" r="15.91549430918954" fill="transparent" stroke="var(--amber)" stroke-width="6" stroke-dasharray="${pndp} ${100-pndp}" stroke-dashoffset="${pndOffset}" stroke-linecap="butt"></circle>
              <circle cx="21" cy="21" r="15.91549430918954" fill="transparent" stroke="var(--rose)" stroke-width="6" stroke-dasharray="${fp} ${100-fp}" stroke-dashoffset="${failOffset}" stroke-linecap="butt"></circle>
              <circle cx="21" cy="21" r="15.91549430918954" fill="transparent" stroke="var(--emerald)" stroke-width="6" stroke-dasharray="${pp} ${100-pp}" stroke-dashoffset="${passOffset}" stroke-linecap="butt"></circle>
            </svg>
            <div style="position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center">
              <div style="font-size:36px;font-weight:800;color:var(--gray-900);line-height:1">${total}</div>
              <div style="font-size:11px;color:var(--gray-500);text-transform:uppercase;font-weight:700;letter-spacing:0.04em;margin-top:4px">Total Staff</div>
            </div>
          </div>
          <div style="width:100%;display:flex;flex-direction:column;gap:10px">
            <div style="display:flex;justify-content:space-between;align-items:center;background:var(--emerald-50);padding:8px 14px;border-radius:var(--r-md);border:1px solid var(--emerald-200)">
              <div style="display:flex;align-items:center;gap:8px">
                <div style="width:10px;height:10px;border-radius:50%;background:var(--emerald)"></div>
                <span style="color:var(--emerald-900);font-weight:700;font-size:13px">Passed</span>
              </div>
              <div style="font-size:13px;font-weight:700;color:var(--emerald-900)">${pass} <span style="font-weight:500;font-size:12px;color:var(--emerald-700)">(${pp.toFixed(0)}%)</span></div>
            </div>
            <div style="display:flex;justify-content:space-between;align-items:center;background:var(--rose-50);padding:8px 14px;border-radius:var(--r-md);border:1px solid var(--rose-200)">
              <div style="display:flex;align-items:center;gap:8px">
                <div style="width:10px;height:10px;border-radius:50%;background:var(--rose)"></div>
                <span style="color:var(--rose-900);font-weight:700;font-size:13px">Needs Review</span>
              </div>
              <div style="font-size:13px;font-weight:700;color:var(--rose-900)">${fail} <span style="font-weight:500;font-size:12px;color:var(--rose-700)">(${fp.toFixed(0)}%)</span></div>
            </div>
            <div style="display:flex;justify-content:space-between;align-items:center;background:var(--amber-50);padding:8px 14px;border-radius:var(--r-md);border:1px solid var(--amber-200)">
              <div style="display:flex;align-items:center;gap:8px">
                <div style="width:10px;height:10px;border-radius:50%;background:var(--amber)"></div>
                <span style="color:var(--amber-900);font-weight:700;font-size:13px">Pending</span>
              </div>
              <div style="font-size:13px;font-weight:700;color:var(--amber-900)">${pend} <span style="font-weight:500;font-size:12px;color:var(--amber-700)">(${pndp.toFixed(0)}%)</span></div>
            </div>
          </div>`;
        })()}
      </div>
    </div>
  `;

  window._adminStaffData = allStaff;
  window.updateReportTable();
}

window.updateReportTable = function() {
    let data = [...(window._adminStaffData || [])];
    const f = window.adminFilters;
    
    if (f.search) data = data.filter(u => u.name.toLowerCase().includes(f.search.toLowerCase()));
    if (f.channel !== 'All') data = data.filter(u => u.channel === f.channel);
    if (f.status !== 'All') data = data.filter(u => u.status === f.status);
    
    if (f.sort === 'Highest Score') {
        data.sort((a, b) => b.avg - a.avg);
    } else if (f.sort === 'Lowest Score') {
        data.sort((a, b) => a.avg - b.avg);
    } else if (f.sort === 'Worst Fail Rate') {
        data.sort((a, b) => b.failRate - a.failRate || a.avg - b.avg);
    }
    
    const tbody = $('#report-table-body');
    if (!tbody) return;
    
    if (data.length === 0) {
        tbody.innerHTML = '<tr><td colspan="8"><div class="empty-state" style="padding:30px"><div class="empty-subtitle">No matching learners found</div></div></td></tr>';
        return;
    }
    
    tbody.innerHTML = data.map(u => {
        const scoreColor = u.avg >= 80 ? 'var(--emerald)' : (u.avg >= 60 ? 'var(--amber)' : 'var(--rose)');
        const failColor = u.failRate > 30 ? 'var(--rose)' : 'var(--gray-400)';
        
        return `
        <tr style="transition:all 0.2s;cursor:default" onmouseover="this.style.background='#f8fafc'" onmouseout="this.style.background='transparent'">
          <td>
            <div style="font-weight:600;color:#0f172a;font-size:14px;">${u.name}</div>
          </td>
          <td>${statusBadge(u.channel)}</td>
          <td style="font-size:13px;color:#64748b">${u.branch || '—'}</td>
          <td style="font-weight:600;color:#334155;text-align:center;font-size:14px">${u.ua}</td>
          <td style="text-align:right"><span style="font-weight:600;color:${failColor};font-size:13px;background:${failColor === 'var(--rose)' ? 'rgba(244,63,94,0.1)' : 'transparent'};padding:4px 8px;border-radius:6px">${u.failRate}%</span></td>
          <td style="text-align:right"><span style="font-weight:600;color:${scoreColor};font-size:13px;background:${scoreColor === 'var(--emerald)' ? 'rgba(16,185,129,0.1)' : (scoreColor === 'var(--amber)' ? 'rgba(245,158,11,0.1)' : 'rgba(244,63,94,0.1)')};padding:4px 8px;border-radius:6px">${u.avg}%</span></td>
          <td style="text-align:center"><span style="${u.cheat_count > 0 ? 'color:#e11d48;font-weight:700;background:#ffe4e6;padding:4px 8px;border-radius:8px;font-size:12.5px' : 'color:#94a3b8;font-size:13px;font-weight:500'}">${u.cheat_count || 0}</span></td>
          <td>${statusBadge(u.status)}</td>
          <td>
            <button class="btn ${u.status === 'Pending' ? 'btn-ghost' : 'btn-primary'}" style="padding:6px 14px;font-size:12.5px;font-weight:600;border-radius:16px;box-shadow:${u.status === 'Pending' ? 'none' : '0 2px 6px rgba(59,130,246,0.2)'}" ${u.status === 'Pending' ? 'disabled' : ''} onclick="showUserReport(${u.id})">View AI Report</button>
          </td>
        </tr>
    `}).join('');
}

window.showPhaseModal = function(phaseNum) {
    const data = window._adminStaffData || [];
    const inPhase = data.filter(u => u.phase === phaseNum);
    const phaseNames = { 1: 'Phase 1: Knowledge Acquisition', 2: 'Phase 2: AI Assessments', 3: 'Phase 3: Lead Practice' };
    
    openModal(`
      <div class="modal-head"><div class="modal-title">${phaseNames[phaseNum]}</div><button class="modal-close" onclick="closeModal()">×</button></div>
      <div class="modal-body" style="padding:0">
        <div style="padding:16px;background:var(--gray-50);border-bottom:1px solid var(--gray-200);font-size:13px;color:var(--gray-600)">
          ${inPhase.length} Learner${inPhase.length !== 1 ? 's' : ''} currently in this phase.
        </div>
        <div style="max-height:60vh;overflow-y:auto">
          ${inPhase.length === 0 ? '<div style="padding:32px;text-align:center;color:var(--gray-500)">No learners in this phase.</div>' : ''}
          ${inPhase.map(u => `
            <div style="display:flex;align-items:center;padding:12px 16px;border-bottom:1px solid var(--gray-100)">
               <div style="width:36px;height:36px;border-radius:50%;background:var(--blue-50);color:var(--blue-600);display:flex;align-items:center;justify-content:center;font-weight:800;font-size:14px;margin-right:12px">${u.name.charAt(0)}</div>
               <div style="flex:1"><strong style="display:block;font-size:14px;color:var(--gray-800)">${u.name}</strong><span style="font-size:12px;color:var(--gray-500)">${u.channel}</span></div>
               <div style="text-align:right">
                 ${statusBadge(u.status)}
               </div>
            </div>
          `).join('')}
        </div>
      </div>
    `);
}

window.showPlatformAggregatesModal = function() {
    const data = window._adminStaffData || [];
    const total = data.length;
    if (!total) return;
    
    const passed = data.filter(u => u.status === 'Passed').length;
    const review = data.filter(u => u.status === 'Needs Review').length;
    const pending = data.filter(u => u.status === 'Pending').length;
    
    const passedPct = (passed / total) * 100;
    const reviewPct = (review / total) * 100;
    const pendingPct = (pending / total) * 100;
    
    // Calculate stroke-dashoffsets for pie segments
    const passedOffset = 100;
    const reviewOffset = 100 - passedPct;
    const pendingOffset = reviewOffset - reviewPct;
    
    const html = `
      <div style="padding:30px;text-align:center">
        <h2 style="margin:0 0 20px 0;font-size:20px;color:var(--gray-900)">Platform Status Distribution</h2>
        <div style="position:relative;width:200px;height:200px;margin:0 auto 24px auto">
          <svg width="100%" height="100%" viewBox="0 0 42 42" style="transform:rotate(-90deg);overflow:visible;filter:drop-shadow(0px 8px 16px rgba(0,0,0,0.12))">
             <circle cx="21" cy="21" r="15.91549430918954" fill="transparent" stroke="#f87171" opacity="0.9" stroke-width="8" stroke-dasharray="${pendingPct} ${100-pendingPct}" stroke-dashoffset="${pendingOffset}" style="transition:all 1s ease-out"></circle>
             <circle cx="21" cy="21" r="15.91549430918954" fill="transparent" stroke="#fbbf24" opacity="0.9" stroke-width="8" stroke-dasharray="${reviewPct} ${100-reviewPct}" stroke-dashoffset="${reviewOffset}" style="transition:all 1s ease-out"></circle>
             <circle cx="21" cy="21" r="15.91549430918954" fill="transparent" stroke="#34d399" opacity="0.9" stroke-width="8" stroke-dasharray="${passedPct} ${100-passedPct}" stroke-dashoffset="${passedOffset}" style="transition:all 1s ease-out"></circle>
          </svg>
          <div style="position:absolute;top:0;left:0;right:0;bottom:0;display:flex;flex-direction:column;align-items:center;justify-content:center">
             <div style="font-size:36px;font-weight:800;color:var(--gray-900);line-height:1">${total}</div>
             <div style="font-size:11px;color:var(--gray-500);font-weight:700;text-transform:uppercase;margin-top:6px;letter-spacing:0.5px">Total Learners</div>
          </div>
        </div>
        
        <div style="display:flex;flex-direction:column;gap:12px;text-align:left">
           <div style="display:flex;justify-content:space-between;align-items:center;padding:12px 16px;background:var(--emerald-50);border-radius:var(--r-md)">
              <div style="display:flex;align-items:center;gap:10px"><div style="width:12px;height:12px;border-radius:50%;background:var(--emerald);box-shadow:0 0 0 3px white"></div><strong style="color:var(--emerald-800);font-size:14px">Passed</strong></div>
              <div style="font-weight:800;color:var(--emerald-900);font-size:16px">${passed} <span style="color:var(--emerald-600);font-size:13px;margin-left:6px;font-weight:600">(${passedPct.toFixed(1)}%)</span></div>
           </div>
           <div style="display:flex;justify-content:space-between;align-items:center;padding:12px 16px;background:var(--amber-50);border-radius:var(--r-md)">
              <div style="display:flex;align-items:center;gap:10px"><div style="width:12px;height:12px;border-radius:50%;background:var(--amber);box-shadow:0 0 0 3px white"></div><strong style="color:var(--amber-800);font-size:14px">Needs Review</strong></div>
              <div style="font-weight:800;color:var(--amber-900);font-size:16px">${review} <span style="color:var(--amber-600);font-size:13px;margin-left:6px;font-weight:600">(${reviewPct.toFixed(1)}%)</span></div>
           </div>
           <div style="display:flex;justify-content:space-between;align-items:center;padding:12px 16px;background:var(--rose-50);border-radius:var(--r-md)">
              <div style="display:flex;align-items:center;gap:10px"><div style="width:12px;height:12px;border-radius:50%;background:var(--rose);box-shadow:0 0 0 3px white"></div><strong style="color:var(--rose-800);font-size:14px">Pending</strong></div>
              <div style="font-weight:800;color:var(--rose-900);font-size:16px">${pending} <span style="color:var(--rose-600);font-size:13px;margin-left:6px;font-weight:600">(${pendingPct.toFixed(1)}%)</span></div>
           </div>
        </div>
        <div style="margin-top:24px"><button class="btn btn-outline" style="width:100%" onclick="closeModal()">Close</button></div>
      </div>
    `;
    openModal(html, {size: 'md'});
}

// Learner reports open the deep dive in reports.js
window.showUserReport = function(userId) { openLearnerReport(userId); };

window.assignLead = async function(leadId) {
  const userId = $(`#assign-user-${leadId}`).value;
  if (!userId) { toast('Please select a user to assign', 'error'); return; }
  try {
    await api('/leads/assign', { method: 'POST', body: JSON.stringify({ lead_id: leadId, user_id: parseInt(userId) }) });
    toast('Lead assigned successfully!', 'success');
    await loadData();
    renderLeads();
  } catch (e) {
    toast('Failed to assign lead: ' + e.message, 'error');
  }
};

// ── Admin: Leads ──────────────────────────────────────────
function renderLeads() {
  const leads = App.data.leads || [];
  const tierColor = { High: 'badge-green', Medium: 'badge-amber', Low: 'badge-rose' };

  $('#main-content').innerHTML = `
    <div class="stats-grid" style="margin-bottom:24px">
      <div class="stat-card" onclick="setLeadFilter('all')" style="cursor:pointer"><div class="stat-icon-wrap blue">${Icons.leads}</div><div class="stat-value">${leads.length}</div><div class="stat-label">Total Leads</div></div>
      <div class="stat-card success" onclick="setLeadFilter('Ultra HNI')" style="cursor:pointer"><div class="stat-icon-wrap green">${Icons.leads}</div><div class="stat-value">${leads.filter(l=>l.category==='Ultra HNI').length}</div><div class="stat-label">Ultra HNI</div></div>
      <div class="stat-card warning" onclick="setLeadFilter('Urban HNI')" style="cursor:pointer"><div class="stat-icon-wrap amber">${Icons.leads}</div><div class="stat-value">${leads.filter(l=>l.category && l.category.includes('Urban')).length}</div><div class="stat-label">Urban HNI</div></div>
      <div class="stat-card danger" onclick="setLeadFilter('Rural HNI')" style="cursor:pointer"><div class="stat-icon-wrap rose">${Icons.leads}</div><div class="stat-value">${leads.filter(l=>l.category==='Rural HNI').length}</div><div class="stat-label">Rural HNI</div></div>
    </div>
    <div class="card">
      <div class="card-header" style="display:flex;justify-content:space-between;align-items:center">
        <div>
          <div class="card-title">Lead Pool</div>
          <div class="card-subtitle">Select leads to assign to sales campaigns/staff</div>
        </div>
        <div style="display:flex;gap:12px">
          <button class="btn btn-secondary" onclick="openBulkUploadCSV()">Bulk Upload CSV</button>
          <button class="btn btn-primary" onclick="openAdvancedAssignModal('leads')">Assign Selected</button>
        </div>
      </div>
      <div class="card-body" style="padding:0">
        <div style="padding:12px 16px;background:var(--gray-50);border-bottom:1px solid var(--gray-200);display:flex;gap:12px">
          <select class="form-select" id="lead-filter-category" onchange="filterLeadsTable()">
            <option value="all">All Categories</option>
            <option value="Ultra HNI">Ultra HNI</option>
            <option value="Urban HNI">Urban HNI</option>
            <option value="Urban HNI Salaries">Urban HNI Salaries</option>
            <option value="Rural HNI">Rural HNI</option>
            <option value="Emerging Affluent">Emerging Affluent</option>
            <option value="Mass Market">Mass Market</option>
          </select>
        </div>
        <div class="table-wrap">
          <table class="data-table" id="leads-data-table">
            <thead><tr>
              <th style="width:40px"><input type="checkbox" onchange="toggleAllLeads(this)"></th>
              <th>Name</th><th>Age</th><th>Category</th><th>Location</th><th>Tier</th><th>CIBIL</th><th>Assigned To</th>
            </tr></thead>
            <tbody>
              ${leads.length === 0
                ? '<tr><td colspan="8"><div class="empty-state" style="padding:30px">No leads found</div></td></tr>'
                : leads.map(l => {
                  const assignedUserName = l.assigned_to_id ? (App.data.users.find(u => u.id === l.assigned_to_id)?.name || 'Unknown') : '—';
                  return `<tr data-category="${l.category || ''}">
                    <td><input type="checkbox" class="lead-select-checkbox" value="${l.id}"></td>
                    <td class="td-bold">${l.name}</td>
                    <td>${l.age}</td>
                    <td><span class="badge badge-gray">${l.category || 'Unknown'}</span></td>
                    <td>${l.location}</td>
                    <td><span class="badge ${tierColor[l.tier] || 'badge-gray'}">${l.tier || '—'}</span></td>
                    <td>${l.cibil_score}</td>
                    <td>${assignedUserName}</td>
                  </tr>`;
                }).join('')}
            </tbody>
          </table>
        </div>
      </div>
    </div>`;
}

window.filterLeadsTable = function() {
  const cat = $('#lead-filter-category').value;
  document.querySelectorAll('#leads-data-table tbody tr[data-category]').forEach(tr => {
    if (cat === 'all' || tr.dataset.category === cat) {
      tr.style.display = '';
    } else {
      tr.style.display = 'none';
      tr.querySelector('input').checked = false; // uncheck hidden rows
    }
  });
};

window.setLeadFilter = function(cat) {
  const select = $('#lead-filter-category');
  if (select) {
    select.value = cat;
    window.filterLeadsTable();
  }
};

window.toggleAllLeads = function(cb) {
  document.querySelectorAll('#leads-data-table tbody tr[data-category]').forEach(tr => {
    if (tr.style.display !== 'none') {
      tr.querySelector('input').checked = cb.checked;
    }
  });
};

window.openBulkUploadCSV = function() {
  openModal(`
    <div class="modal-head"><div class="modal-title">Bulk Upload Leads (CSV)</div><button class="modal-close" onclick="closeModal()">×</button></div>
    <div class="modal-body">
      <p style="color:var(--gray-600);margin-bottom:16px;font-size:14px">Upload a CSV file containing columns like name, masked_phone, age, annual_income, location, family_profile, etc.</p>
      <input type="file" id="bulk-csv-file" accept=".csv" class="form-input">
    </div>
    <div class="modal-foot">
      <button class="btn btn-secondary" onclick="closeModal()">Cancel</button>
      <button class="btn btn-primary" onclick="submitBulkUploadCSV()">Upload & Categorize</button>
    </div>
  `);
};

window.submitBulkUploadCSV = async function() {
  const fileInput = $('#bulk-csv-file');
  if (!fileInput.files.length) return toast('Please select a CSV file', 'error');
  
  const btn = document.querySelector('#modal-overlay .btn-primary');
  if (btn) {
      btn.innerHTML = `<span style="display:inline-block;width:14px;height:14px;border:2px solid white;border-top-color:transparent;border-radius:50%;animation:spin 0.8s linear infinite;margin-right:8px;vertical-align:middle"></span><span style="vertical-align:middle">Categorizing...</span>`;
      btn.disabled = true;
  }
  
  const formData = new FormData();
  formData.append('file', fileInput.files[0]);
  
  try {
    const res = await apiForm('/admin/leads/bulk-upload', formData);
    await loadData();
    closeModal();
    renderLeads();
    toast(`Successfully categorized and added ${res.leads_added || 'all'} leads!`, 'success');
  } catch(e) {
    if (btn) {
        btn.innerHTML = 'Upload & Categorize';
        btn.disabled = false;
    }
    toast('Upload Error: ' + e.message, 'error');
  }
};


// ── Admin: User Management ────────────────────────────────
function renderUserManagement() {
  const users = App.data.users;
  $('#main-content').innerHTML = `
    <div class="card">
      <div class="card-header">
        <div class="card-title">Team Members</div>
        <button class="btn btn-primary" onclick="openAddUser()">+ Add Member</button>
      </div>
      <div class="card-body" style="padding:0">
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>Name</th><th>Email</th><th>Enrollment ID</th><th>Role</th><th>Channel</th><th>Branch</th><th>Status</th><th>Actions</th></tr></thead>
            <tbody>
              ${users.map(u => `<tr>
                <td class="td-bold"><div style="display:flex;align-items:center;gap:8px"><div class="user-avatar" style="width:28px;height:28px;font-size:11px;flex-shrink:0">${u.name.charAt(0)}</div>${u.name}</div></td>
                <td style="font-size:12.5px">${u.email}</td>
                <td style="font-size:12px;color:var(--gray-500)">${u.enrollment_id || '—'}</td>
                <td>${statusBadge(u.role)}</td>
                <td>${statusBadge(u.channel || 'HSBC')}</td>
                <td style="font-size:12.5px">${u.branch}</td>
                <td>${statusBadge(u.active ? 'Active' : 'Pending')}</td>
                <td><div class="td-actions">
                  ${u.role === 'sales' ? `<button class="btn btn-ghost btn-sm" onclick="openLearnerReport(${u.id})">Report</button>` : ''}
                  <button class="btn btn-secondary btn-sm" onclick="openEditUser(${u.id})">Edit</button>
                  ${u.active ? `<button class="btn btn-danger btn-sm" onclick="deactivateUser(${u.id})">Deactivate</button>` : `<button class="btn btn-success btn-sm" onclick="activateUser(${u.id})">Activate</button>`}
                </div></td>
              </tr>`).join('')}
            </tbody>
          </table>
        </div>
      </div>
    </div>`;
}

function userFormModal(title, vals = {}, onSave) {
  openModal(`
    <div class="modal-head"><div class="modal-title">${title}</div><button class="modal-close" onclick="closeModal()">×</button></div>
    <div class="modal-body">
      <div class="form-row">
        <div class="form-group"><label class="form-label">Full Name <span class="required">*</span></label><input class="form-input" id="uf-name" value="${vals.name||''}"></div>
        <div class="form-group"><label class="form-label">Email <span class="required">*</span></label><input class="form-input" id="uf-email" type="email" value="${vals.email||''}"></div>
      </div>
      <div class="form-row">
        <div class="form-group"><label class="form-label">Enrollment ID</label><input class="form-input" id="uf-enroll" value="${vals.enrollment_id||''}"></div>
        <div class="form-group"><label class="form-label">${vals.id ? 'New Password (leave blank to keep)' : 'Password'}</label><input class="form-input" id="uf-pass" type="password" placeholder="${vals.id ? 'Leave blank to keep' : 'training123'}"></div>
      </div>
      <div class="form-row">
        <div class="form-group"><label class="form-label">Role</label><select class="form-select" id="uf-role"><option value="sales" ${vals.role==='sales'?'selected':''}>Sales</option><option value="admin" ${vals.role==='admin'?'selected':''}>Admin</option></select></div>
        <div class="form-group"><label class="form-label">Channel</label><select class="form-select" id="uf-ch">${CHANNELS.map(c=>`<option value="${c}" ${vals.channel===c?'selected':''}>${c}</option>`).join('')}</select></div>
      </div>
      <div class="form-group"><label class="form-label">Branch</label><input class="form-input" id="uf-branch" value="${vals.branch||'Unassigned'}"></div>
    </div>
    <div class="modal-foot">
      <button class="btn btn-secondary" onclick="closeModal()">Cancel</button>
      <button class="btn btn-primary" onclick="${onSave}">Save</button>
    </div>`);
}

function openAddUser() {
  userFormModal('Add Team Member', {}, 'saveNewUser()');
}
function openEditUser(id) {
  const u = App.data.users.find(x => x.id === id);
  if (!u) return;
  userFormModal(`Edit: ${u.name}`, u, `saveEditUser(${id})`);
}

async function saveNewUser() {
  const name = $('#uf-name').value.trim();
  const email = $('#uf-email').value.trim();
  if (!name || !email) { toast('Name and email required', 'error'); return; }
  try {
    await api('/users', { method: 'POST', body: JSON.stringify({ name, email, enrollment_id: $('#uf-enroll').value, password: $('#uf-pass').value || 'training123', role: $('#uf-role').value, channel: $('#uf-ch').value, branch: $('#uf-branch').value }) });
    await loadData(); closeModal(); renderUserManagement(); toast('User added!', 'success');
  } catch(e) { toast('Failed: ' + e.message, 'error'); }
}
async function saveEditUser(id) {
  const payload = { name: $('#uf-name').value.trim(), email: $('#uf-email').value.trim(), enrollment_id: $('#uf-enroll').value, role: $('#uf-role').value, channel: $('#uf-ch').value, branch: $('#uf-branch').value };
  const pass = $('#uf-pass').value;
  if (pass) payload.password = pass;
  try {
    await api(`/users/${id}`, { method: 'PUT', body: JSON.stringify(payload) });
    await loadData(); closeModal(); renderUserManagement(); toast('User updated!', 'success');
  } catch(e) { toast('Failed: ' + e.message, 'error'); }
}
async function deactivateUser(id) {
  if (!(await window.confirmAsync('Confirm Action', 'Deactivate this user?'))) return;
  try { await api(`/users/${id}`, { method: 'DELETE' }); await loadData(); renderUserManagement(); toast('User deactivated', 'success'); }
  catch(e) { toast('Failed: ' + e.message, 'error'); }
}
async function activateUser(id) {
  try { await api(`/users/${id}/activate`, { method: 'POST' }); await loadData(); renderUserManagement(); toast('User activated', 'success'); }
  catch(e) { toast('Failed: ' + e.message, 'error'); }
}

// ══════════════════════════════════════════════════════════
//  SALES (LEARNER) PORTAL
// ══════════════════════════════════════════════════════════

async function renderSales(section) {
  if (section) App.salesSection = section;

  let phases = { phase1: { unlocked: true, complete: false }, phase2: { unlocked: false, complete: false }, phase3: { unlocked: false, complete: false }, overall_progress: 0 };
  try {
    phases = await api(`/users/${App.user.id}/phases`);
  } catch(e) {}
  App.phases = phases;

  const navItems = [
    { group: 'My Journey', id: 'dashboard', label: 'My Dashboard', icon: Icons.dashboard },
    { group: 'My Journey', id: 'learning', label: 'Training Videos', icon: Icons.video },
    { group: 'My Journey', id: 'assessments', label: 'Assessments', icon: Icons.test },
    { group: 'My Journey', id: 'roleplay', label: 'Roleplay', icon: Icons.mic },
    { group: 'Leads', id: 'leads', label: 'Lead Practice', icon: Icons.target },
    { group: 'My Progress', id: 'insights', label: 'My Insights', icon: Icons.reports }
  ];

  const pageTitles = {
    dashboard: ['My Learning Dashboard', 'Track your training journey'],
    learning: ['Training Videos', 'Watch approved training content'],
    assessments: ['Assessments', 'Take timed assessments and get AI feedback'],
    leads: ['Lead Practice', 'Practice your sales strategy on real lead profiles'],
    insights: ['My Insights', 'Deep analytics, test history, and daily motivation'],
  };
  const [title, subtitle] = pageTitles[App.salesSection] || ['Dashboard', ''];

  $('#app').innerHTML = `
    <div class="app-container">
      <aside class="sidebar">${buildSidebar(navItems, App.salesSection, 'renderSales', App.user, phases)}</aside>
      <div class="main-content">
        <div class="topbar">
          <div class="topbar-left"><h2>${title}</h2><p>${subtitle}</p></div>
          <div class="topbar-right">
            <div class="user-pill" style="background:var(--gray-100);border-radius:var(--r-full);padding:6px 14px;gap:8px">
              <div class="user-avatar" style="width:28px;height:28px;font-size:12px">${App.user.name.charAt(0)}</div>
              <span style="font-size:13px;font-weight:600;color:var(--gray-700)">${App.user.name}</span>
              ${statusBadge(App.user.channel || 'HSBC')}
            </div>
          </div>
        </div>
        <div class="content-area" id="main-content"></div>
      </div>
    </div>`;

  const sections = {
    dashboard: () => renderSalesDashboard(phases),
    learning: renderLearning,
    assessments: renderAssessments,
    leads: () => renderLeadPractice(phases),
    roleplay: renderRoleplayPortal,
    insights: () => renderSalesInsights(phases),
  };
  (sections[App.salesSection] || (() => renderSalesDashboard(phases)))();
  renderChatFab();
}

// ── Sales: Dashboard ──────────────────────────────────────
// ── Learner dashboard: calendar of test deadlines ──────────
const localDateKey = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;

function buildTrainingCalendar(offset = window._calendarOffset || 0) {
  const today = new Date();
  const month = new Date(today.getFullYear(), today.getMonth() + offset, 1);
  const myTests = App.data.assessments.filter(a => window.isAssessmentForUser(a, App.user) && a.active_window_end);
  const byDay = {};
  myTests.forEach(a => {
    const key = localDateKey(new Date(a.active_window_end));
    (byDay[key] = byDay[key] || []).push(a.title);
  });
  const cells = ['S', 'M', 'T', 'W', 'T', 'F', 'S'].map(d => `<div class="calendar-day-label">${d}</div>`);
  for (let i = 0; i < month.getDay(); i++) cells.push('<div class="calendar-day empty"></div>');
  const days = new Date(month.getFullYear(), month.getMonth() + 1, 0).getDate();
  for (let day = 1; day <= days; day++) {
    const key = localDateKey(new Date(month.getFullYear(), month.getMonth(), day));
    const due = byDay[key];
    const classes = ['calendar-day', key === localDateKey(today) ? 'today' : '', due ? 'deadline' : ''].join(' ').trim();
    cells.push(`<div class="${classes}" ${due ? `title="Closes: ${escHtml(due.join(', '))}"` : ''}>${day}${due ? '<div class="indicator"></div>' : ''}</div>`);
  }
  const upcoming = myTests
    .filter(a => new Date(a.active_window_end) >= today)
    .sort((a, b) => new Date(a.active_window_end) - new Date(b.active_window_end))
    .map(a => ({ date: new Date(a.active_window_end).toLocaleDateString('en-IN', { day: 'numeric', month: 'short' }), title: escHtml(a.title) }));
  return {
    title: month.toLocaleDateString('en-IN', { month: 'long', year: 'numeric' }),
    gridHtml: cells.join(''),
    upcoming,
  };
}

function shiftCalendar(delta) {
  window._calendarOffset = (window._calendarOffset || 0) + delta;
  const cal = buildTrainingCalendar();
  $('#cal-title').textContent = cal.title;
  $('#cal-grid').innerHTML = cal.gridHtml;
}

// Assigned tests with their live status (same rules as the Assessments page)
function myTestsCardHtml() {
  const mine = (App.data.assessments || [])
    .filter(a => window.isAssessmentForUser(a, App.user) && (a.status || 'Approved') === 'Approved')
    .sort((a, b) => {
      // Sort: available first, then by id desc
      const at_a = (App.data.attempts || []).filter(x => x.user_id === App.user.id && x.assessment_id === a.id);
      const at_b = (App.data.attempts || []).filter(x => x.user_id === App.user.id && x.assessment_id === b.id);
      const st_a = assessmentState(a, at_a);
      const st_b = assessmentState(b, at_b);
      if (st_a.canStart && !st_b.canStart) return -1;
      if (!st_a.canStart && st_b.canStart) return 1;
      return b.id - a.id;
    });
  const attempts = (App.data.attempts || []).filter(x => x.user_id === App.user.id && x.attempt_type === 'assessment');

  let bodyContent = '';
  if (!mine.length) {
    bodyContent = `
      <div class="dash-test-empty">
        <div class="dash-test-empty-title">No tests assigned yet.</div>
        <div class="dash-test-empty-sub">When assessments are assigned to your channel or profile, they will appear here.</div>
      </div>
    `;
  } else {
    const rows = mine.slice(0, 6).map(a => {
      const at = attempts.filter(x => x.assessment_id === a.id);
      const st = assessmentState(a, at);
      const best = at.length ? at.reduce((b, x) => x.score_percent > b.score_percent ? x : b) : null;
      const passed = best && attemptPassed(best);

      let actionHtml = '';
      if (st.canStart && !passed) {
        actionHtml = `<button class="btn btn-primary btn-sm" onclick="event.stopPropagation(); renderSales('assessments')" style="white-space:nowrap;flex-shrink:0">${at.length > 0 ? 'Retry Test' : 'Take Test'}</button>`;
      } else if (passed) {
        actionHtml = `<div style="text-align:right;flex-shrink:0"><span class="badge badge-green">${best.score_percent.toFixed(0)}% Passed</span></div>`;
      } else if (st.label === 'Upcoming') {
        actionHtml = `<span class="badge badge-amber" style="white-space:nowrap;flex-shrink:0">Opens ${a.active_window_start ? fmtDate(a.active_window_start) : 'soon'}</span>`;
      } else {
        actionHtml = statusBadge(st.label);
      }

      return `
        <div class="dash-test-row" onclick="renderSales('assessments')">
          <div class="dash-test-col main">
            <div class="dash-test-name">${escHtml(a.title)}</div>
            <div class="dash-test-meta">
              <span class="chip chip-static">${a.policy_title ? escHtml(a.policy_title) : 'General'}</span>
              <span>${a.question_count || 0} Questions</span>
              <span>·</span>
              <span>${a.duration_minutes || 60} mins</span>
              <span>·</span>
              <span>Pass mark: ${passPercentFor(a)}%</span>
            </div>
          </div>
          <div class="dash-test-col due">
            <div class="dash-test-meta-label">Due Date</div>
            <div class="dash-test-meta-val">${a.active_window_end ? fmtDate(a.active_window_end) : 'No deadline'}</div>
          </div>
          <div class="dash-test-col status">
            <div class="dash-test-meta-label">Status</div>
            <div>${statusBadge(st.label)}</div>
          </div>
          <div class="dash-test-col action">
            ${actionHtml}
          </div>
        </div>
      `;
    }).join('');

    bodyContent = `<div class="dash-test-list">${rows}</div>`;
  }

  return `<div class="card">
    <div class="card-header">
      <div>
        <div class="card-title">My Tests</div>
        <div class="card-subtitle">Assigned tests and evaluation status</div>
      </div>
      ${mine.length > 6 ? `<button class="btn btn-ghost btn-sm" onclick="renderSales('assessments')">All (${mine.length}) →</button>` : ''}
    </div>
    <div class="card-body" style="padding:0">
      ${bodyContent}
    </div>
  </div>`;
}


async function renderSalesDashboard(phases = null) {
  if (!phases) {
    phases = { phase1: { unlocked: true, complete: false, watched: 0, total: 0 }, phase2: { unlocked: false, complete: false, best_score: 0 }, phase3: { unlocked: false, complete: false }, overall_progress: 0 };
    try { phases = await api(`/users/${App.user.id}/phases`); } catch(e) {}
  }

  const attempts = App.data.attempts.filter(a => a.user_id === App.user.id && a.attempt_type === 'assessment');

  // ── Phase steps data ──────────────────────────────────────
  const leadsUnlocked = isLeadPracticeUnlocked(phases);
  const phaseData = [
    { label: 'Phase 1', sub: 'Watch Videos', icon: Icons.video, done: phases.phase1.complete, active: true, locked: false, detail: `${phases.phase1.watched}/${phases.phase1.total} watched` },
    { label: 'Phase 2', sub: 'Assessments', icon: Icons.test, done: phases.phase2.complete, active: true, locked: false, detail: phases.phase2.complete ? 'Passed' : `Best: ${(phases.phase2.best_score || 0).toFixed(0)}%` },
    { label: 'Phase 3', sub: 'Lead Practice', icon: Icons.target, done: phases.phase3.complete, active: leadsUnlocked, locked: !leadsUnlocked, detail: leadsUnlocked ? 'Sales Simulation' : 'Pass a test to unlock' },
  ];

  // ── Active Learning Hub: data-driven "next action" ────────
  const myVideos = App.data.assets.filter(a => a.asset_type === 'video_package' && a.status === 'Approved');
  const watchedIds = new Set(App.data.user_progress.filter(p => p.user_id === App.user.id && p.progress_type === 'video_watched').map(p => p.asset_id));
  const nextVideo = myVideos.find(v => !watchedIds.has(v.id));

  const myAssessments = App.data.assessments
    .filter(a => window.isAssessmentForUser(a, App.user) && (a.status || 'Approved') === 'Approved');

  // First: find an assessment that can be started and is not yet passed
  const nextAssessment = myAssessments.find(a => {
    const at = attempts.filter(x => x.assessment_id === a.id);
    const best = at.length ? at.reduce((b, x) => x.score_percent > b.score_percent ? x : b) : null;
    const st = assessmentState(a, at);
    return st.canStart && !attemptPassed(best);
  }) || myAssessments.find(a => assessmentState(a, attempts.filter(x => x.assessment_id === a.id)).canStart);

  // Determine hub content based on current phase
  let hubPhaseLabel, hubActivityTitle, hubActivitySub, hubCtaLabel, hubCtaAction, hubCtaIcon, hubBadgeClass;

  if (!phases.phase1.complete && nextVideo) {
    // Still in Phase 1 — point to next unwatched video
    let videoChapter = '';
    try { videoChapter = JSON.parse(nextVideo.body || '{}').chapter || ''; } catch(e) {}
    hubPhaseLabel = 'Phase 1: Training Videos';
    hubActivityTitle = nextVideo.title || 'Training Video';
    hubActivitySub = videoChapter;
    hubCtaLabel = 'Continue Watching';
    hubCtaAction = "renderSales('learning')";
    hubCtaIcon = Icons.play;
    hubBadgeClass = 'badge-blue';
  } else if (!phases.phase2.complete) {
    // Phase 2 — point to specific assessment if available
    hubPhaseLabel = 'Phase 2: Assessments';
    hubActivityTitle = nextAssessment ? nextAssessment.title : 'Assessments';
    hubActivitySub = nextAssessment
      ? `${nextAssessment.question_count || 0} questions · ${nextAssessment.duration_minutes || 60} min`
      : 'Complete your assessments to advance';
    hubCtaLabel = nextAssessment ? 'Start Assessment' : 'Go to Assessments';
    hubCtaAction = "renderSales('assessments')";
    hubCtaIcon = Icons.test;
    hubBadgeClass = 'badge-amber';
  } else {
    // Phase 3 — lead practice
    hubPhaseLabel = 'Phase 3: Lead Practice';
    hubActivityTitle = 'Sales Simulation';
    hubActivitySub = 'Practice your pitch with real lead profiles';
    hubCtaLabel = 'Practice a Lead Conversation';
    hubCtaAction = "renderSales('leads')";
    hubCtaIcon = Icons.target;
    hubBadgeClass = 'badge-green';
  }

  const progressDesc = phases.phase2.complete
    ? 'You have completed both videos and assessments. Practice with real lead profiles to finish your training.'
    : (!phases.phase1.complete
      ? `You have watched <strong>${phases.phase1.watched} of ${phases.phase1.total}</strong> training video${phases.phase1.total !== 1 ? 's' : ''}. Keep going to unlock assessments.`
      : (nextAssessment
        ? `Phase 1 complete. Your next step is <strong>${escHtml(nextAssessment.title)}</strong>.`
        : 'Phase 1 complete. Take your assigned assessments to advance to Phase 3.'));

  // ── Calendar ──────────────────────────────────────────────
  const calendar = buildTrainingCalendar();
  const deadlineListHtml = calendar.upcoming.slice(0, 4).map(d => `
    <div class="deadline-item">
      <div class="deadline-date">${d.date}</div>
      <div class="deadline-title">${d.title}</div>
    </div>`).join('');

  $('#main-content').innerHTML = `
    <div style="display:flex;flex-direction:column;gap:20px">

      <!-- Training Journey -->
      <div class="card">
        <div class="card-header">
          <div>
            <div class="card-title">Your Training Journey</div>
            <div class="card-subtitle">Channel: ${App.user.channel || 'HSBC'}</div>
          </div>
          <div style="font-size:13.5px;font-weight:700;color:var(--blue)">${phases.overall_progress || 0}% complete</div>
        </div>
        <div class="card-body">
          <div class="phase-track">
            ${phaseData.map(p => `
              <div class="phase-step ${p.done ? 'done' : ''}">
                <div class="phase-dot ${p.done ? 'done' : p.active ? 'active' : 'locked'}">${p.done ? Icons.check : p.locked ? Icons.lock : p.icon}</div>
                <div class="phase-label ${p.active ? 'active' : ''}">${p.label}</div>
                <div class="phase-sublabel">${p.sub}</div>
                <div class="phase-sublabel" style="color:${p.done ? 'var(--emerald-dark)' : 'var(--gray-400)'}">${p.detail}</div>
              </div>`).join('')}
          </div>
          <div style="margin-top:16px">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px">
              <span style="font-size:12.5px;font-weight:600;color:var(--gray-700)">Overall Progress</span>
              <span style="font-size:13px;font-weight:700;color:var(--blue)">${phases.overall_progress || 0}%</span>
            </div>
            <div class="progress-bar-wrap"><div class="progress-bar" style="width:${phases.overall_progress || 0}%"></div></div>
          </div>
        </div>
      </div>

      <!-- Training Calendar + Active Learning Hub -->
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:20px">

        <!-- Training Calendar -->
        <div class="card">
          <div class="card-header"><div class="card-title">Training Calendar</div></div>
          <div class="card-body calendar-card">
            <div class="calendar-header">
              <button class="cal-nav" onclick="shiftCalendar(-1)" aria-label="Previous month">&lt;</button>
              <span id="cal-title">${calendar.title}</span>
              <button class="cal-nav" onclick="shiftCalendar(1)" aria-label="Next month">&gt;</button>
            </div>
            <div class="calendar-grid" id="cal-grid">${calendar.gridHtml}</div>
            <div class="calendar-legend">
              <div class="legend-item"><div class="legend-dot today"></div> Today</div>
              <div class="legend-item"><div class="legend-dot deadline"></div> Assessment Deadline</div>
            </div>
            <div class="deadline-list">
              ${deadlineListHtml || '<div style="text-align:center;color:var(--gray-400);font-size:12px;padding:8px 0">No upcoming assessment deadlines</div>'}
            </div>
          </div>
        </div>

        <!-- Active Learning Hub -->
        <div class="card">
          <div class="card-header">
            <div>
              <div class="card-title">Active Learning</div>
              <div class="card-subtitle">Continue where you left off</div>
            </div>
            <span class="badge ${hubBadgeClass}">${hubPhaseLabel}</span>
          </div>
          <div class="card-body" style="display:flex;flex-direction:column;gap:14px">
            <div style="background:var(--gray-50);border:1px solid var(--gray-200);border-radius:var(--r-md);padding:14px">
              <div style="display:flex;align-items:flex-start;gap:12px">
                <div style="width:36px;height:36px;border-radius:var(--r-md);display:flex;align-items:center;justify-content:center;flex-shrink:0;color:var(--navy);background:var(--chsl-blue)">
                  ${hubCtaIcon}
                </div>
                <div style="flex:1;min-width:0">
                  <div style="font-size:14px;font-weight:600;color:var(--navy);overflow:hidden;text-overflow:ellipsis;white-space:nowrap" title="${escHtml(hubActivityTitle)}">${escHtml(hubActivityTitle)}</div>
                  ${hubActivitySub ? `<div style="font-size:12px;color:var(--gray-500);margin-top:2px">${escHtml(hubActivitySub)}</div>` : ''}
                </div>
              </div>
            </div>
            <div style="font-size:12.5px;color:var(--gray-600);line-height:1.5">${progressDesc}</div>
            <button class="btn btn-primary" style="width:100%;display:flex;align-items:center;justify-content:center;gap:8px;padding:10px 16px;font-size:13.5px;font-weight:600;border-radius:var(--r-md)" onclick="${hubCtaAction}">
              ${hubCtaIcon} ${hubCtaLabel}
            </button>
          </div>
        </div>
      </div>

      <!-- My Tests -->
      ${myTestsCardHtml()}

    </div>`;
}


// ── Sales: Insights Dashboard ───────────────────────────────
window.generateMotivation = function(type) {
  const data = window.InsightsData || { motivations: [], tips: [], words: [] };
  const motivations = data.motivations || [];
  const tips = data.tips || [];
  const words = data.words || [];
  
  const target = $('#insight-dynamic-box');
  if (!target) return;
  
  target.style.animation = 'none';
  setTimeout(() => { target.style.animation = 'fadeIn 0.3s ease-out'; }, 10);
  
  if (type === 'motivation') {
    const item = motivations.length ? motivations[Math.floor(Math.random()*motivations.length)] : "Consistent practice creates customer trust and sales mastery.";
    target.innerHTML = `<div style="font-size:13.5px;font-weight:600;color:var(--navy);font-style:italic;line-height:1.5">"${escHtml(item)}"</div>`;
  } else if (type === 'tip') {
    const item = tips.length ? tips[Math.floor(Math.random()*tips.length)] : "Always lead with suitability before proposing specific coverage.";
    target.innerHTML = `<div style="font-size:13px;color:var(--gray-800);line-height:1.5"><strong style="color:var(--blue)">Sales Tip:</strong> ${escHtml(item)}</div>`;
  } else if (type === 'word') {
    const item = words.length ? words[Math.floor(Math.random()*words.length)] : "Underwriting — the process of evaluating the risk of insuring a client.";
    target.innerHTML = `<div style="font-size:13px;color:var(--gray-800);line-height:1.5"><strong style="color:var(--navy)">Term of the Day:</strong> ${escHtml(item)}</div>`;
  }
};

function renderSalesInsights(phases) {
  const attempts = App.data.attempts.filter(a => a.user_id === App.user.id && a.attempt_type === 'assessment');
  const bestScore = attempts.length ? Math.max(...attempts.map(a => a.score_percent || 0)) : 0;
  
  const u = App.user;
  const pers = Math.round(u.persuasion_score || 0);
  const emp = Math.round(u.empathy_score || 0);
  const pk = Math.round(u.product_knowledge_score || 0);

  const getScoreColor = (score) => score >= 80 ? 'var(--emerald)' : score >= 60 ? 'var(--amber)' : 'var(--rose)';
  
  let actualStatus = 'Pending';
  if (attempts.length > 0) actualStatus = attempts.some(attemptPassed) ? 'Passed' : 'Needs Review';
  
  const traits = [
    { name: "Persuasion", score: pers, strength: "Strong ability to close and present value propositions.", weakness: "Needs to work on closing statements and confidence." },
    { name: "Empathy", score: emp, strength: "Excellent active listening when discussing family needs.", weakness: "Can sometimes rush past customer emotional concerns." },
    { name: "Product Knowledge", score: pk, strength: "Deep understanding of policy terms, coverage and conditions.", weakness: "Needs revision on optional riders and tax disclosures." }
  ];
  traits.sort((a,b) => b.score - a.score);
  
  const topStrengths = bestScore > 0 ? traits.slice(0, 1).map(t => `<li style="font-size:13px;margin-bottom:8px;padding-left:22px;position:relative;line-height:1.5;color:var(--emerald-900);font-weight:600"><span style="position:absolute;left:0;color:var(--emerald);font-weight:900;font-size:13px;top:0">✓</span>${escHtml(t.strength)}</li>`).join('') : '<li style="font-size:13px;color:var(--gray-600);padding-left:4px">Complete assessments to unlock your strengths.</li>';
  const bottomWeaknesses = bestScore > 0 ? traits.slice(-1).map(t => `<li style="font-size:13px;margin-bottom:8px;padding-left:22px;position:relative;line-height:1.5;color:var(--rose-900);font-weight:600"><span style="position:absolute;left:0;color:var(--rose);font-weight:900;font-size:13px;top:0">✕</span>${escHtml(t.weakness)}</li>`).join('') : '<li style="font-size:13px;color:var(--gray-600);padding-left:4px">Complete assessments to see areas for improvement.</li>';

  const profileMatch = (pk > 80 && pers > 70) ? "Urban & HNI (High-Net-Worth)" : (emp > 75) ? "Families & Rural Protection" : "Standard Protection & Savings";
  const profileDesc = (profileMatch === "Urban & HNI (High-Net-Worth)") ? "Your strong product knowledge and formal tone resonate well with analytical buyers." : (profileMatch === "Families & Rural Protection") ? "Your high empathy and rapport building make you well-suited for sensitive family protection pitches." : "You have a balanced profile suitable for standard term and savings plans.";

  let aiAdvice = "";
  if (actualStatus === 'Needs Review') {
    aiAdvice = "Your recent test scores indicate areas for deeper product review. Revisit the core video modules and practice scenario roleplays to reinforce policy knowledge.";
  } else if (actualStatus === 'Pending') {
    aiAdvice = "You haven't completed an assessment yet. Watch the mandatory video lessons and complete your first test to establish your baseline!";
  } else {
    aiAdvice = "Excellent work. You are cleared for live conversations! To boost your conversion rate, focus on pitching optional riders and handling advanced objections.";
  }

  const adviceHtml = `
  <div class="card" style="margin-bottom:20px;padding:20px 24px;border-left:4px solid var(--blue)">
    <div style="display:flex;align-items:center;justify-content:space-between;gap:20px;flex-wrap:wrap">
      <div style="display:flex;align-items:flex-start;gap:14px;flex:1;min-width:280px">
        <div style="width:36px;height:36px;border-radius:var(--r-md);background:var(--blue-50);border:1px solid var(--blue-200);color:var(--blue);display:flex;align-items:center;justify-content:center;flex-shrink:0">
          ${Icons.bulb}
        </div>
        <div>
          <div style="font-size:12px;text-transform:uppercase;letter-spacing:0.06em;color:var(--blue);font-weight:700;margin-bottom:3px">Curated Action Plan</div>
          <div style="font-size:13.5px;line-height:1.5;color:var(--gray-700)">${aiAdvice}</div>
        </div>
      </div>
      <button class="btn btn-secondary" style="flex-shrink:0" onclick="renderSales('learning')">Go to Learning &rarr;</button>
    </div>
  </div>`;

  const historyHtml = attempts.length > 0 ? attempts.sort((a,b) => new Date(b.created_at) - new Date(a.created_at)).map(a => {
    const isPass = attemptPassed(a);
    return `
    <div style="display:flex;justify-content:space-between;align-items:center;padding:12px 16px;border-bottom:1px solid var(--gray-100)">
      <div>
        <div style="font-weight:600;color:var(--gray-900);font-size:13.5px;display:flex;align-items:center;gap:6px">
          <span style="color:var(--blue);width:14px;height:14px;display:inline-flex">${Icons.reports}</span>
          ${escHtml((App.data.assessments.find(x => x.id === a.assessment_id) || {}).title || 'Assessment')}
        </div>
        <div style="font-size:12px;color:var(--gray-500);margin-top:2px">${fmtDate(a.created_at)}</div>
      </div>
      <div style="display:flex;align-items:center;gap:12px">
        <div style="font-weight:800;font-size:15px;color:${getScoreColor(a.score_percent)}">${(a.score_percent || 0).toFixed(0)}%</div>
        <span class="badge ${isPass ? 'badge-green' : 'badge-rose'}">${isPass ? 'Passed' : 'Failed'}</span>
      </div>
    </div>`;
  }).join('') : '<div style="padding:24px;text-align:center;color:var(--gray-500);font-size:13.5px">No assessment history recorded yet. Complete an assessment to see your progress.</div>';

  const chronoAttempts = [...attempts].reverse();
  let graphHtml = '';
  if (chronoAttempts.length > 1) {
    const w = 900, h = 220;
    const xStep = w / (chronoAttempts.length - 1);
    
    const points = chronoAttempts.map((a, i) => {
      const x = i * xStep;
      const y = h - ((a.score_percent / 100) * h);
      return `${x},${y}`;
    });
    const polylinePoints = points.join(' ');
    
    const circles = chronoAttempts.map((a, i) => {
      const x = i * xStep;
      const y = h - ((a.score_percent / 100) * h);
      const color = getScoreColor(a.score_percent);
      return `<circle cx="${x}" cy="${y}" r="5" fill="${color}" stroke="white" stroke-width="2.5" />
              <text x="${x}" y="${y - 12}" font-size="12" font-weight="700" fill="var(--gray-800)" text-anchor="middle">${a.score_percent.toFixed(0)}%</text>`;
    }).join('');
    
    const labels = chronoAttempts.map((a, i) => {
      const x = i * xStep;
      const d = new Date(a.created_at);
      const label = d.getDate() + '/' + (d.getMonth()+1);
      return `<text x="${x}" y="${h + 22}" font-size="11" font-weight="600" fill="var(--gray-400)" text-anchor="middle">${label}</text>`;
    }).join('');
    
    const areaPoints = `0,${h} ${polylinePoints} ${w},${h}`;
    
    graphHtml = `
    <div class="card" style="margin-top:20px;padding:24px;overflow-x:auto">
      <div class="card-title" style="margin-bottom:6px;font-size:15px;font-weight:700">Score Progression Trend</div>
      <div class="card-subtitle" style="margin-bottom:24px">Assessment scores achieved over time</div>
      <div style="min-width:700px;height:220px;position:relative">
        <svg width="100%" height="100%" viewBox="-30 -30 960 290" style="overflow:visible">
          <line x1="0" y1="0" x2="900" y2="0" stroke="var(--gray-200)" stroke-width="1" stroke-dasharray="4" />
          <line x1="0" y1="110" x2="900" y2="110" stroke="var(--gray-200)" stroke-width="1" stroke-dasharray="4" />
          <line x1="0" y1="220" x2="900" y2="220" stroke="var(--gray-200)" stroke-width="1" />
          
          <text x="-12" y="4" font-size="11" font-weight="600" fill="var(--gray-400)" text-anchor="end">100%</text>
          <text x="-12" y="114" font-size="11" font-weight="600" fill="var(--gray-400)" text-anchor="end">50%</text>
          <text x="-12" y="224" font-size="11" font-weight="600" fill="var(--gray-400)" text-anchor="end">0%</text>

          <polyline points="${areaPoints}" fill="rgba(83,165,219,0.08)" />
          <polyline points="${polylinePoints}" fill="none" stroke="var(--blue)" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" />
          ${circles}
          ${labels}
        </svg>
      </div>
    </div>`;
  } else if (chronoAttempts.length === 1) {
    graphHtml = `<div class="card" style="margin-top:20px;padding:20px;text-align:center;color:var(--gray-500);font-size:13.5px;background:var(--gray-50);border:1px dashed var(--gray-300)">Complete one more assessment to unlock your Score Progression Trend chart.</div>`;
  }

  $('#main-content').innerHTML = `
    <!-- Header Welcome Card -->
    <div class="card" style="margin-bottom:20px;padding:24px">
      <div style="display:flex;justify-content:space-between;align-items:center;gap:24px;flex-wrap:wrap">
        <div style="flex:1;min-width:280px">
          <div style="font-size:20px;font-weight:800;color:var(--gray-900);margin-bottom:4px">Welcome back, ${escHtml(u.name)}</div>
          <p style="font-size:13.5px;color:var(--gray-500);line-height:1.5;margin:0;max-width:540px">
            Track your AI evaluation scores, core competencies, and targeted coaching tips to elevate your customer conversations.
          </p>
        </div>
        <div style="background:var(--gray-50);border:1px solid var(--gray-200);border-radius:var(--r-md);padding:16px 20px;width:380px;display:flex;flex-direction:column;gap:12px">
          <div id="insight-dynamic-box" style="min-height:48px;display:flex;align-items:center;justify-content:center;text-align:center">
            <div style="font-size:13.5px;font-weight:600;color:var(--gray-700)">Click a prompt below for daily inspiration</div>
          </div>
          <div style="display:flex;gap:8px;justify-content:center">
            <button class="btn btn-secondary btn-sm" style="flex:1;font-size:11.5px;font-weight:700" onclick="generateMotivation('motivation')">Level Up</button>
            <button class="btn btn-secondary btn-sm" style="flex:1;font-size:11.5px;font-weight:700" onclick="generateMotivation('tip')">Quick Tip</button>
            <button class="btn btn-secondary btn-sm" style="flex:1;font-size:11.5px;font-weight:700" onclick="generateMotivation('word')">Word of the Day</button>
          </div>
        </div>
      </div>
    </div>
    
    <!-- KPI Metric Tiles -->
    <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:14px;margin-bottom:20px">
      <div class="card" style="padding:18px">
        <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:10px">
          <span style="font-size:12px;font-weight:700;color:var(--gray-500);text-transform:uppercase;letter-spacing:0.04em">Total Attempts</span>
          <div style="width:28px;height:28px;border-radius:var(--r-md);background:var(--blue-50);color:var(--blue);display:flex;align-items:center;justify-content:center">
            ${Icons.test}
          </div>
        </div>
        <div style="font-size:26px;font-weight:800;color:var(--gray-900);line-height:1">${attempts.length}</div>
        <div style="font-size:12px;color:var(--gray-500);margin-top:4px">Completed assessments</div>
      </div>

      <div class="card" style="padding:18px">
        <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:10px">
          <span style="font-size:12px;font-weight:700;color:var(--gray-500);text-transform:uppercase;letter-spacing:0.04em">Highest Score</span>
          <div style="width:28px;height:28px;border-radius:var(--r-md);background:var(--emerald-50);color:var(--emerald);display:flex;align-items:center;justify-content:center">
            ${Icons.trophy}
          </div>
        </div>
        <div style="font-size:26px;font-weight:800;color:${getScoreColor(bestScore)};line-height:1">${bestScore}%</div>
        <div style="font-size:12px;color:var(--gray-500);margin-top:4px">Personal best result</div>
      </div>

      <div class="card" style="padding:18px">
        <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:10px">
          <span style="font-size:12px;font-weight:700;color:var(--gray-500);text-transform:uppercase;letter-spacing:0.04em">Current Stage</span>
          <div style="width:28px;height:28px;border-radius:var(--r-md);background:var(--amber-50);color:var(--amber);display:flex;align-items:center;justify-content:center">
            ${Icons.target}
          </div>
        </div>
        <div style="font-size:18px;font-weight:800;color:var(--gray-900);line-height:1.2">${!phases.phase1.complete ? 'Watch Videos' : (!phases.phase2.complete ? 'Clear Tests' : 'Live Practice')}</div>
        <div style="font-size:12px;color:var(--gray-500);margin-top:4px">Next recommended milestone</div>
      </div>
    </div>

    <!-- Core Capabilities & Strengths / Weaknesses -->
    <div style="display:grid;grid-template-columns:1.4fr 1fr;gap:20px;margin-bottom:20px">
      <div class="card" style="padding:22px">
        <div class="card-title" style="margin-bottom:4px;font-size:15px;font-weight:700">AI Core Capabilities</div>
        <div class="card-subtitle" style="margin-bottom:18px">Measured across policy evaluations and client conversations</div>
        <div>
          ${[
            { label: 'Persuasion Rate', score: pers, desc: '<strong>Definition:</strong> Evaluates persuasive framing and progression toward closing.' },
            { label: 'Empathy Score', score: emp, desc: '<strong>Definition:</strong> Evaluates active listening cues and emotionally supportive responses.' },
            { label: 'Product Knowledge', score: pk, desc: '<strong>Definition:</strong> Evaluates accuracy and depth of policy features, riders, and disclosures.' }
          ].map(s => `
          <div style="margin-bottom:16px">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px">
              <div style="display:flex;align-items:center;gap:6px;font-size:13px;font-weight:600;color:var(--gray-800)">
                <span>${s.label}</span>
                <div class="info-hover-wrap" style="color:var(--gray-400);display:inline-flex;align-items:center">
                  ${Icons.info}
                  <div class="info-tooltip-box">${s.desc}</div>
                </div>
              </div>
              <span style="font-size:13px;font-weight:800;color:${getScoreColor(s.score)}">${s.score}%</span>
            </div>
            <div style="width:100%;height:8px;background:var(--gray-100);border-radius:4px;overflow:hidden">
              <div style="width:${s.score}%;height:100%;background:${getScoreColor(s.score)};border-radius:4px"></div>
            </div>
          </div>`).join('')}
        </div>
      </div>
      
      <div style="display:flex;flex-direction:column;gap:14px">
        <div class="card" style="padding:18px;border-left:4px solid var(--emerald)">
          <div style="color:var(--emerald-900);font-size:14px;font-weight:700;margin-bottom:10px;display:flex;align-items:center;gap:6px">
            <span style="color:var(--emerald)">${Icons.check}</span> Core Strengths
          </div>
          <ul style="list-style-type:none;padding:0;margin:0">
            ${topStrengths}
          </ul>
        </div>
        <div class="card" style="padding:18px;border-left:4px solid var(--rose)">
          <div style="color:var(--rose-900);font-size:14px;font-weight:700;margin-bottom:10px;display:flex;align-items:center;gap:6px">
            <span style="color:var(--rose)">${Icons.cross}</span> Areas to Improve
          </div>
          <ul style="list-style-type:none;padding:0;margin:0">
            ${bottomWeaknesses}
          </ul>
        </div>
      </div>
    </div>

    ${adviceHtml}

    <!-- Profile Match & Test History -->
    <div style="display:grid;grid-template-columns:1fr 1fr;gap:20px">
      <div class="card" style="padding:22px">
        <div class="card-title" style="margin-bottom:4px;font-size:15px;font-weight:700">Ideal Customer Profile Match</div>
        <div class="card-subtitle" style="margin-bottom:16px">Recommended customer archetype based on communication strengths</div>
        <div style="display:flex;align-items:flex-start;gap:14px;background:var(--gray-50);border:1px solid var(--gray-200);border-radius:var(--r-md);padding:16px">
          <div style="width:32px;height:32px;border-radius:var(--r-md);background:var(--blue-50);border:1px solid var(--blue-200);color:var(--blue);display:flex;align-items:center;justify-content:center;flex-shrink:0">
            ${Icons.target}
          </div>
          <div style="font-size:13.5px;color:var(--gray-700);line-height:1.55">
            Based on your test evaluations, you perform best with <strong>${escHtml(profileMatch)}</strong> clients. ${escHtml(profileDesc)}
          </div>
        </div>
      </div>
      
      <div class="card" style="padding:22px;display:flex;flex-direction:column">
        <div class="card-title" style="margin-bottom:4px;font-size:15px;font-weight:700">Test History</div>
        <div class="card-subtitle" style="margin-bottom:12px">Past assessment scores and verification status</div>
        <div style="padding:0;overflow-y:auto;max-height:220px;border:1px solid var(--gray-200);border-radius:var(--r-md)">
          ${historyHtml}
        </div>
      </div>
    </div>
    
    ${graphHtml}
  `;
  setTimeout(() => generateMotivation('motivation'), 100);
}

// ── Sales: Training Videos (Coursera-style learning console) ──────────
function renderLearning() {
  const channel = App.user.channel || 'HSBC';
  const myProgress = App.data.user_progress.filter(p => p.user_id === App.user.id && p.progress_type === 'video_watched');
  const watchedIds = new Set(myProgress.map(p => p.asset_id));

  if (!App.learningConsole) {
    App.learningConsole = {
      view: 'library', // 'library' | 'course'
      activePolicyId: null,
      activeVideoId: null,
      activeTab: 'notes',
      notesCache: {},
    };
  }

  const policies = App.data.policies.filter(p => ((p.channel || '').includes(channel) || channel === 'Other') && !p.is_archived);
  const allVideos = App.data.assets.filter(a => a.asset_type === 'video_package' && a.status === 'Approved');

  if (!policies.length || !allVideos.length) {
    $('#main-content').innerHTML = `
      <div class="card">
        <div class="card-body">
          <div class="empty-state">
            <div class="empty-icon">${Icons.video}</div>
            <div class="empty-title">No approved training videos yet</div>
            <div class="empty-subtitle">Your administrators are reviewing and preparing training content. Check back soon!</div>
          </div>
        </div>
      </div>`;
    return;
  }

  const container = $('#main-content');
  if (App.learningConsole.view === 'library') {
    const query = (window._lrnSearchQuery || '').toLowerCase();
    const activePlan = window._lrnPlanFilter || 'All';
    let filteredPolicies = policies;
    if (query) {
      filteredPolicies = filteredPolicies.filter(p => p.title.toLowerCase().includes(query) || (p.summary || '').toLowerCase().includes(query));
    }
    if (activePlan !== 'All') {
      filteredPolicies = filteredPolicies.filter(p => (p.product_type === activePlan || p.category === activePlan));
    }
    if (window._lrnAssignedOnly) {
      filteredPolicies = filteredPolicies.filter(p => {
        try {
          const arr = p.assigned_to_users ? JSON.parse(p.assigned_to_users) : [];
          return arr.includes(App.user.id);
        } catch(e) { return false; }
      });
    }

    const libraryCards = filteredPolicies.map(p => {
      const pVids = allVideos.filter(v => v.policy_id === p.id);
      const pWatched = pVids.filter(v => watchedIds.has(v.id)).length;
      const pct = pVids.length ? Math.round((pWatched / pVids.length) * 100) : 0;
      return `
        <div class="card" style="cursor:pointer;transition:0.2s;opacity:${pVids.length === 0 ? 0.6 : 1}" onclick="App.learningConsole.activePolicyId=${p.id}; App.learningConsole.view='course'; renderLearning()" onmouseover="this.style.transform='translateY(-2px)';this.style.boxShadow='var(--shadow-md)'" onmouseout="this.style.transform='none';this.style.boxShadow='var(--shadow-card)'">
          <div class="card-body" style="padding:24px">
            <div style="display:flex;justify-content:space-between;align-items:flex-start;">
              <h3 style="font-size:18px;font-weight:700;color:var(--gray-900);margin-bottom:8px">${p.title}</h3>
              ${(function(){
                try {
                  const arr = p.assigned_to_users ? JSON.parse(p.assigned_to_users) : [];
                  if (arr.includes(App.user.id)) return '<span class="badge" style="background:#FEF3C7;color:#92400E;font-size:10px;padding:4px 8px;border-radius:12px;font-weight:600">Assigned</span>';
                } catch(e){}
                return '';
              })()}
            </div>
            <p style="font-size:13px;color:var(--gray-500);line-height:1.5;margin-bottom:16px;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden">${p.summary}</p>
            <div style="display:flex;justify-content:space-between;align-items:center;font-size:12px;color:var(--gray-600);margin-bottom:8px">
              <span>${pVids.length} Modules</span>
              <span style="font-weight:600;color:${pct === 100 ? 'var(--emerald)' : 'var(--blue)'}">${pct}% Completed</span>
            </div>
            <div style="height:6px;background:var(--gray-100);border-radius:3px;overflow:hidden">
              <div style="height:100%;width:${pct}%;background:${pct === 100 ? 'var(--emerald)' : 'var(--blue)'};border-radius:3px"></div>
            </div>
            <div style="margin-top:12px;font-size:10px;text-transform:uppercase;color:var(--gray-400);letter-spacing:0.5px">Published: ${p.created_at ? fmtDate(p.created_at) : 'N/A'}</div>
          </div>
        </div>`;
    }).join('');

    container.innerHTML = `
      <div style="margin-bottom:32px">
        <h2 style="font-size:24px;font-weight:800;color:var(--navy-800);margin-bottom:8px">Training Content Library</h2>
        <p style="color:var(--gray-500);font-size:14px">Browse and complete your mandatory training modules</p>
      </div>
      <div style="display:flex;gap:12px;margin-bottom:24px">
        <div style="flex:1;position:relative">
          <span style="position:absolute;left:12px;top:50%;transform:translateY(-50%);color:var(--gray-400)">${Icons.questions}</span>
          <input type="text" class="form-input" placeholder="Search training content..." style="padding-left:36px" value="${window._lrnSearchQuery || ''}" oninput="window._lrnSearchQuery=this.value; renderLearning()">
        </div>
        <button class="btn" onclick="window._lrnAssignedOnly = !window._lrnAssignedOnly; renderLearning()" style="white-space:nowrap; font-weight: 800; border: none; box-shadow: 0 4px 10px rgba(245, 158, 11, 0.3); color: white; background: ${window._lrnAssignedOnly ? '#d97706' : '#f59e0b'}">${window._lrnAssignedOnly ? '✓ Assigned to Me' : 'Assigned to Me'}</button>
        <select class="form-select" style="width:200px" onchange="window._lrnPlanFilter=this.value; renderLearning()">
          <option value="All" ${activePlan==='All'?'selected':''}>All Content</option>
          ${['Term Insurance','Unit Linked Insurance Plans','Tax Saving Plan','Retirement Plans','Saving Plans','Child Insurance Plans','Insurance Riders','GIFT City','Online Life Insurance','Group Insurance Plans'].map(t => `<option value="${t}" ${activePlan===t?'selected':''}>${t}</option>`).join('')}
        </select>
      </div>
      <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(320px,1fr));gap:24px">
        ${libraryCards || '<div style="color:var(--gray-500);grid-column:1/-1">No training content found matching your search.</div>'}
      </div>
    `;
    return;
  }

  // Course View
  const activePolicy = policies.find(p => p.id === App.learningConsole.activePolicyId);
  const activePolicyVids = allVideos.filter(v => v.policy_id === activePolicy.id);

  const policyWatchedCount = activePolicyVids.filter(v => watchedIds.has(v.id)).length;
  const policyPct = activePolicyVids.length ? Math.round((policyWatchedCount / activePolicyVids.length) * 100) : 0;

  const policyOptionsHtml = policies.map(p => {
    const pVids = allVideos.filter(v => v.policy_id === p.id);
    const pWatched = pVids.filter(v => watchedIds.has(v.id)).length;
    const completedText = pVids.length ? `(${pWatched}/${pVids.length} watched)` : '(No videos)';
    return `<option value="${p.id}" ${p.id === activePolicy.id ? 'selected' : ''}>${p.title} ${completedText}</option>`;
  }).join('');

  const chaptersMap = {};
  activePolicyVids.forEach(v => {
    const ch = v.chapter || 'Chapter 1: Policy Overview';
    (chaptersMap[ch] = chaptersMap[ch] || []).push(v);
  });

  let playlistHtml = '';
  if (!activePolicyVids.length) {
    playlistHtml = `<div style="padding:20px;text-align:center;font-size:12.5px;color:var(--gray-400)">No videos for this policy.</div>`;
  } else {
    for (const chapterTitle of Object.keys(chaptersMap).sort((a,b) => a.localeCompare(b, undefined, {numeric: true}))) {
      const chapterVids = chaptersMap[chapterTitle].sort((a,b) => a.id - b.id);
      playlistHtml += `<div class="playlist-chapter-header">${chapterTitle}</div>`;
      chapterVids.forEach(v => {
        const isWatched = watchedIds.has(v.id);
        const isActive = v.id === App.learningConsole.activeVideoId;
        const statusHtml = `<div class="playlist-item-status ${isWatched ? 'watched' : ''}"><div class="status-circle"></div></div>`;
        
        let body = {};
        try { body = JSON.parse(v.body || '{}'); } catch(e) {}
        const durationText = body.estimated_minutes ? `${body.estimated_minutes} min` : '4 min';

        playlistHtml += `
          <div class="playlist-item ${isActive ? 'active' : ''}" onclick="selectConsoleVideo(${v.id}, true)">
            ${statusHtml}
            <div class="playlist-item-info">
              <div class="playlist-item-title" title="${v.title}">${v.title}</div>
              <div class="playlist-item-duration">${Icons.clock} ${durationText}</div>
            </div>
          </div>`;
      });
    }
  }

  $('#main-content').innerHTML = `
    <div class="learning-console">
      <div style="grid-column:1/-1;display:flex;align-items:center;gap:12px;margin-bottom:8px">
        <button class="btn btn-ghost btn-sm" onclick="App.learningConsole.view='library'; renderLearning()" style="padding:6px 12px;color:var(--gray-600);border:1px solid var(--gray-300)">← Back to Library</button>
      </div>
      <div class="console-main">
        <div class="video-player-container">
          <video id="console-video" class="console-video" controls style="display:none"></video>
          <div id="video-placeholder" class="video-placeholder" onclick="startConsoleVideo()">
            <div class="play-prompt">
              <div class="play-icon-large">▶</div>
              <h3 id="placeholder-title">Select a video to start training</h3>
              <p id="placeholder-subtitle" style="font-size:12.5px;color:var(--gray-400);margin-top:6px"></p>
            </div>
          </div>
        </div>

        <div class="lesson-details">
          <div class="lesson-header">
            <h2 id="active-video-title">Select a lesson</h2>
            <p id="active-video-chapter" class="text-muted" style="font-size:12px;margin-top:2px"></p>
            <p id="active-policy-desc" style="font-size:13px;color:var(--gray-600);margin-top:10px;line-height:1.55"></p>
          </div>

          <div class="tab-bar mb-3" style="display:flex;background:var(--gray-100);padding:4px;border-radius:10px;gap:4px">
            <button class="tab ${App.learningConsole.activeTab === 'notes' ? 'active' : ''}" style="flex:1;border-radius:8px;border:none;font-size:13px;font-weight:600;padding:8px;transition:0.2s;background:${App.learningConsole.activeTab === 'notes' ? 'var(--blue)' : 'transparent'};color:${App.learningConsole.activeTab === 'notes' ? 'white' : 'inherit'}" onclick="switchConsoleTab('notes')">AI Study Notes</button>
            <button class="tab ${App.learningConsole.activeTab === 'script' ? 'active' : ''}" style="flex:1;border-radius:8px;border:none;font-size:13px;font-weight:600;padding:8px;transition:0.2s;background:${App.learningConsole.activeTab === 'script' ? 'var(--blue)' : 'transparent'};color:${App.learningConsole.activeTab === 'script' ? 'white' : 'inherit'}" onclick="switchConsoleTab('script')">Trainer Script</button>
            <button class="tab ${App.learningConsole.activeTab === 'objections' ? 'active' : ''}" style="flex:1;border-radius:8px;border:none;font-size:13px;font-weight:600;padding:8px;transition:0.2s;background:${App.learningConsole.activeTab === 'objections' ? 'var(--blue)' : 'transparent'};color:${App.learningConsole.activeTab === 'objections' ? 'white' : 'inherit'}" onclick="switchConsoleTab('objections')">Objection Guide</button>
          </div>

          <div id="console-tab-content" class="tab-pane-content"></div>
        </div>
      </div>

      <div class="console-sidebar">
        <div class="sidebar-policy-selector">
          <label class="form-label">Training Topic / Policy</label>
          <select class="form-select" onchange="selectConsolePolicy(this.value)" style="font-size:13px;font-weight:600">
            ${policyOptionsHtml}
          </select>
          <div style="display:flex;justify-content:space-between;align-items:center;margin-top:12px;font-size:12px">
            <span style="font-weight:500;color:var(--gray-500)">Topic Progress</span>
            <span style="font-weight:700;color:var(--blue)">${policyPct}%</span>
          </div>
          <div class="progress-track mt-1"><div class="progress-fill" style="width:${policyPct}%"></div></div>
          ${App.learningConsole.activePolicyId ? `<a href="${authUrl(`/api/policies/${App.learningConsole.activePolicyId}/pdf`)}" target="_blank" rel="noopener" class="btn btn-secondary btn-sm btn-full" style="margin-top:16px;text-decoration:none">${Icons.document || '📄'} View Original PDF</a>` : ''}
        </div>
        <div class="console-playlist">
          ${playlistHtml}
        </div>
      </div>
    </div>`;

  const vid = $('#console-video');
  if (vid) {
    vid.addEventListener('error', () => {
      const note = document.createElement('div');
      note.className = 'info-box amber';
      note.style.marginTop = '12px';
      note.textContent = "This video isn't available right now, so it won't count against your progress. Please let your trainer know.";
      if (!vid.parentElement.querySelector('.info-box.amber')) vid.parentElement.appendChild(note);
    }, true);
    vid.addEventListener('ended', async () => {
      const currentId = App.learningConsole.activeVideoId;
      await markConsoleVideoWatched(currentId);
      advanceToNextVideo(currentId);
    });
  }

  if (App.learningConsole.activeVideoId) {
    selectConsoleVideo(App.learningConsole.activeVideoId, false);
  }
}

window.selectConsolePolicy = function(policyId) {
  App.learningConsole.activePolicyId = parseInt(policyId);
  App.learningConsole.activeVideoId = null;
  renderLearning();
};

window.selectConsoleVideo = async function(assetId, autoplay = true) {
  const v = App.data.assets.find(x => x.id === assetId);
  if (!v) return;

  App.learningConsole.activeVideoId = assetId;

  $$('.playlist-item').forEach(el => el.classList.remove('active'));
  const activePlaylistItem = Array.from($$('.playlist-item')).find(el => el.getAttribute('onclick') && el.getAttribute('onclick').includes(assetId));
  if (activePlaylistItem) activePlaylistItem.classList.add('active');

  let body = {};
  try { body = JSON.parse(v.body || '{}'); } catch(e) {}
  
  const p = App.data.policies.find(x => x.id === v.policy_id);

  $('#active-video-title').textContent = v.title;
  $('#active-video-chapter').textContent = v.chapter || 'Overview';
  $('#active-policy-desc').textContent = p ? p.summary : '';

  const vid = $('#console-video');
  const ph = $('#video-placeholder');

  if (body.preview_video_url) {
    vid.src = backendUrl(body.preview_video_url);
    if (autoplay) {
      ph.style.display = 'none';
      vid.style.display = 'block';
      vid.play().catch(() => {});
    } else {
      vid.style.display = 'none';
      ph.style.display = 'flex';
      $('#placeholder-title').textContent = 'Click to Play';
      $('#placeholder-subtitle').textContent = v.title;
    }
  } else {
    vid.style.display = 'none';
    ph.style.display = 'flex';
    $('#placeholder-title').textContent = 'Video Processing...';
    $('#placeholder-subtitle').textContent = 'This module is currently generating its preview.';
  }

  await loadConsoleTabContent(v, body);
};

window.startConsoleVideo = function() {
  const vid = $('#console-video');
  const ph = $('#video-placeholder');
  if (vid.src) {
    ph.style.display = 'none';
    vid.style.display = 'block';
    vid.play().catch(() => {});
  }
};

window.switchConsoleTab = function(tabName) {
  App.learningConsole.activeTab = tabName;
  
  const tabs = $$('.lesson-details .tab');
  if (tabs.length === 3) {
    const isNotes = tabName === 'notes';
    const isScript = tabName === 'script';
    const isObj = tabName === 'objections';
    
    tabs[0].className = `tab ${isNotes ? 'active' : ''}`;
    tabs[0].style.background = isNotes ? 'var(--blue)' : 'transparent';
    tabs[0].style.color = isNotes ? 'white' : 'inherit';
    
    tabs[1].className = `tab ${isScript ? 'active' : ''}`;
    tabs[1].style.background = isScript ? 'var(--blue)' : 'transparent';
    tabs[1].style.color = isScript ? 'white' : 'inherit';
    
    tabs[2].className = `tab ${isObj ? 'active' : ''}`;
    tabs[2].style.background = isObj ? 'var(--blue)' : 'transparent';
    tabs[2].style.color = isObj ? 'white' : 'inherit';
  }

  const v = App.data.assets.find(x => x.id === App.learningConsole.activeVideoId);
  if (v) {
    let body = {};
    try { body = JSON.parse(v.body || '{}'); } catch(e) {}
    loadConsoleTabContent(v, body);
  }
};

async function loadConsoleTabContent(v, body) {
  const container = $('#console-tab-content');
  if (!container) return;

  const tab = App.learningConsole.activeTab;

  if (tab === 'script') {
    const scriptText = body.full_script || v.body || 'No script available.';
    container.innerHTML = `<div style="white-space:pre-wrap;line-height:1.7;font-size:13.5px;color:var(--gray-700)">${escHtml(scriptText)}</div>`;
    return;
  }

  const assetId = v.id;
  let notes = App.learningConsole.notesCache[assetId];
  if (!notes) {
    container.innerHTML = `
      <div style="text-align:center;padding:40px">
        <div class="spinner" style="margin:0 auto"></div>
        <p style="margin-top:12px;color:var(--gray-500);font-size:12.5px">Generating AI analysis notes...</p>
      </div>`;
    try {
      const res = await api('/learning/study-notes', { method: 'POST', body: JSON.stringify({ asset_id: assetId, topic_title: v.title }) });
      notes = res.notes || {};
      App.learningConsole.notesCache[assetId] = notes;
    } catch(e) {
      container.innerHTML = `<div class="info-box red" style="display:flex;align-items:center;gap:8px">${Icons.alert} Could not load AI notes: ${e.message}</div>`;
      return;
    }
  }

  if (tab === 'notes') {
    if (!notes || typeof notes !== 'object') {
      try { notes = typeof notes === 'string' ? JSON.parse(notes) : {}; } catch(e) { notes = {}; }
    }
    const features = Array.isArray(notes.key_features) ? notes.key_features : (notes.key_features ? [notes.key_features] : []);
    const targetC = typeof notes.target_customer === 'string' ? notes.target_customer : JSON.stringify(notes.target_customer || '');
    const pitch = typeof notes.quick_pitch === 'string' ? notes.quick_pitch : JSON.stringify(notes.quick_pitch || '');

    container.innerHTML = `
      <div style="display:flex;flex-direction:column;gap:16px">
        ${pitch && pitch !== '""' ? `<div class="info-box green"><div><div style="font-weight:700;margin-bottom:4px">Elevator Pitch</div>${parseMd(pitch)}</div></div>` : ''}
        ${features.length > 0 ? `
          <div class="info-box blue">
            <div>
              <div style="font-weight:700;margin-bottom:6px">Key Product Features</div>
              <ul style="list-style:disc;padding-left:16px;line-height:1.7;font-size:13px;display:flex;flex-direction:column;gap:4px">
                ${features.map(f => `<li>${parseMd(typeof f === 'string' ? f : JSON.stringify(f))}</li>`).join('')}
              </ul>
            </div>
          </div>` : ''}
        ${targetC && targetC !== '""' ? `<div class="info-box amber"><div><div style="font-weight:700;margin-bottom:4px">AI Suggestions: Target Customers & Why</div>${parseMd(targetC)}</div></div>` : ''}
        ${features.length === 0 ? `<div class="info-box red" style="font-family:monospace;word-break:break-all;font-size:11px">DEBUG: AI returned empty features. Raw data: ${escHtml(JSON.stringify(notes))}</div>` : ''}
      </div>`;
  } else if (tab === 'objections') {
    const objs = Array.isArray(notes.objections) ? notes.objections : (notes.objections ? [notes.objections] : []);
    if (objs.length > 0) {
      container.innerHTML = `
        <div style="display:flex;flex-direction:column;gap:10px">
          ${objs.map(o => {
            const objectionText = o && o.objection ? o.objection : JSON.stringify(o);
            const rebuttalText = o && o.rebuttal ? o.rebuttal : '';
            return `
            <div style="border:1.5px solid var(--gray-200);border-radius:var(--r-md);padding:14px;background:var(--gray-50)">
              <div style="font-weight:700;color:var(--rose);margin-bottom:6px;font-size:13px">Objection: "${parseMd(objectionText)}"</div>
              ${rebuttalText ? `<div style="color:var(--gray-700);font-size:13px;line-height:1.5;padding-left:10px;border-left:2px solid var(--emerald)">
                <strong>Compliant Rebuttal:</strong> ${parseMd(rebuttalText)}
              </div>` : ''}
            </div>`
          }).join('')}
        </div>`;
    } else {
      container.innerHTML = `<div style="text-align:center;color:var(--gray-400);font-size:13px;padding:30px">No structured objections recorded.</div>`;
    }
  }
}

async function markConsoleVideoWatched(assetId) {
  try {
    await api('/progress', { method: 'POST', body: JSON.stringify({ user_id: App.user.id, asset_id: assetId, progress_type: 'video_watched' }) });
    
    // Visually mark as watched in DOM immediately for smooth transition
    const playlistItem = Array.from($$('.playlist-item')).find(el => new RegExp(`\\b${assetId}\\b`).test(el.getAttribute('onclick') || ''));
    if (playlistItem) {
      const statusDiv = playlistItem.querySelector('.playlist-item-status');
      if (statusDiv && !statusDiv.classList.contains('watched')) {
        statusDiv.classList.add('watched');
      }
    }

    await loadData();
    toast('Lesson completed! ✓', 'success');
  } catch(e) {}
}

function advanceToNextVideo(currentId) {
  const channel = App.user.channel || 'HSBC';
  const policies = App.data.policies.filter(p => (p.channel || '').includes(channel) || channel === 'Other');
  const allVideos = App.data.assets.filter(a => a.asset_type === 'video_package' && a.status === 'Approved');
  
  const activePolicy = policies.find(p => p.id === App.learningConsole.activePolicyId);
  if (!activePolicy) return;

  const activePolicyVids = allVideos.filter(v => v.policy_id === activePolicy.id).sort((a,b) => a.id - b.id);
  const currentIndex = activePolicyVids.findIndex(v => v.id === currentId);

  if (currentIndex >= 0 && currentIndex < activePolicyVids.length - 1) {
    const nextVideo = activePolicyVids[currentIndex + 1];
    toast(`Up Next: ${nextVideo.title}`, 'info');
    setTimeout(() => {
      selectConsoleVideo(nextVideo.id, true);
    }, 1500);
  } else {
    const nextPolicy = policies.find(p => p.id !== activePolicy.id);
    if (nextPolicy) {
      toast(`Policy completed! Select "${nextPolicy.title}" from the dropdown to continue.`, 'success');
    } else {
      toast(`All training modules completed! You are ready to take assessments.`, 'success');
    }
  }
}

// ── Sales: Assessments ────────────────────────────────────
// Keys for the "a test was started but not submitted" marker (survives a reload)
const inProgressKey = (assessmentId) => `chsl-inprogress-${App.user.id}-${assessmentId}`;

function isTestInProgress(assessmentId) {
  try { return !!localStorage.getItem(inProgressKey(assessmentId)); } catch (e) { return false; }
}

// Learner-facing state of one test: drives the badge, the note and the button
function assessmentState(a, attemptHistory) {
  const now = new Date();
  const start = a.active_window_start ? new Date(a.active_window_start) : null;
  const end = a.active_window_end ? new Date(a.active_window_end) : null;
  const best = attemptHistory.length ? attemptHistory.reduce((b, x) => x.score_percent > b.score_percent ? x : b) : null;
  if (a.is_locked) return { label: 'Locked', canStart: false, best, note: 'Your administrator has locked this test for now.' };
  if (start && now < start) return { label: 'Upcoming', canStart: false, best, note: `Opens on ${fmtDate(a.active_window_start)}.` };
  if (end && now > end) return { label: best ? (attemptPassed(best) ? 'Pass' : 'Fail') : 'Closed', canStart: false, best, note: 'The test window has closed.' };
  if (isTestInProgress(a.id)) return { label: 'In Progress', canStart: true, best, note: 'You started this test but did not submit it. Starting again begins a fresh attempt.' };
  if (best) return { label: attemptPassed(best) ? 'Pass' : 'Fail', canStart: true, best,
    note: attemptPassed(best) ? 'You have passed this test. You may retake it to improve your score.' : `You need ${passPercentFor(a)}% to pass. Review your weak topics and try again.` };
  return { label: 'Available', canStart: true, best, note: '' };
}

function renderAssessments() {
  const myAttempts = App.data.attempts.filter(a => a.user_id === App.user.id && a.attempt_type === 'assessment');
  const assessments = App.data.assessments
    .filter(a => window.isAssessmentForUser(a, App.user) && (a.status || 'Approved') === 'Approved')
    .sort((a, b) => b.id - a.id);

  if (!assessments.length) {
    $('#main-content').innerHTML = `<div class="card"><div class="card-body"><div class="empty-state"><div class="empty-icon">${Icons.test}</div><div class="empty-title">No assessments yet</div><div class="empty-subtitle">Your administrator hasn't assigned any assessments to you yet.</div></div></div></div>`;
    return;
  }

  const labels = { Available: 'Available to Start', Pass: 'Completed: Pass', Fail: 'Completed: Fail' };
  $('#main-content').innerHTML = `
    <div style="display:flex;flex-direction:column;gap:16px">
      ${assessments.map(a => {
        const attemptHistory = myAttempts.filter(x => x.assessment_id === a.id);
        const st = assessmentState(a, attemptHistory);
        const windowText = a.active_window_start || a.active_window_end
          ? `${a.active_window_start ? fmtDate(a.active_window_start) : 'Now'} → ${a.active_window_end ? fmtDate(a.active_window_end) : 'no end'}`
          : 'Always available';
        const noteTone = st.label === 'Pass' ? 'green' : ['Locked', 'Upcoming', 'Closed'].includes(st.label) ? 'amber' : 'blue';

        return `
          <div class="card">
            <div class="card-header">
              <div>
                <div class="card-title">${escHtml(a.title)}</div>
                <div class="card-subtitle">${a.question_count || 0} questions · ${a.duration_minutes || 60} min · ${a.max_marks || 50} marks · pass at ${passPercentFor(a)}%</div>
              </div>
              <div style="text-align:right">
                ${statusBadge(st.label, labels[st.label])}
                ${st.best ? `<div style="font-size:20px;font-weight:800;color:${attemptPassed(st.best) ? 'var(--emerald)' : 'var(--rose)'};margin-top:4px">${st.best.score_percent.toFixed(0)}%</div>` : ''}
              </div>
            </div>
            <div class="card-body">
              <div style="display:flex;gap:20px;flex-wrap:wrap;margin-bottom:12px;font-size:12.5px;color:var(--gray-500)">
                <span style="display:inline-flex;align-items:center;gap:4px">${Icons.clock} ${windowText}</span>
                <span>Attempts: ${attemptHistory.length}</span>
              </div>
              ${st.note ? `<div class="info-box ${noteTone}" style="display:flex;align-items:center;gap:6px">${st.canStart ? Icons.info : Icons.lock} ${st.note}</div>` : ''}
            </div>
            <div class="card-footer" style="display:flex;gap:10px;flex-wrap:wrap;align-items:center">
              ${st.canStart
                ? `<button class="btn btn-primary" style="display:inline-flex;align-items:center;gap:6px" onclick="openAssessmentInstructions(${a.id})">${Icons.play} ${st.label === 'Available' ? 'Start Assessment' : st.label === 'In Progress' ? 'Restart Assessment' : 'Retake Assessment'}</button>`
                : `<button class="btn btn-secondary" disabled>${Icons.lock} Not Available</button>`}
              ${(() => {
                if (st.label !== 'Fail') return '';
                let bestFb = {};
                try { bestFb = typeof st.best?.ai_feedback === 'string' ? JSON.parse(st.best.ai_feedback) : (st.best?.ai_feedback || {}); } catch (e) {}
                const rec = (bestFb.recommended_revision_videos || [])[0] || null;
                const remAsset = window.findVideoAssetForRec(rec, a.policy_id, bestFb.weak_topics || []);
                return remAsset ? `<button class="btn btn-navy" style="display:inline-flex;align-items:center;gap:6px" onclick="window.openRemedialVideoModal(${remAsset.id})">${Icons.video} Watch Remedial Video</button>` : '';
              })()}
              ${attemptHistory.length > 0 ? `<button class="btn btn-ghost" onclick="showAttemptHistory(${a.id})">View History</button>` : ''}
            </div>
          </div>`;
      }).join('')}
    </div>`;
}

window.openAssessmentInstructions = function(id) {
  const assessment = App.data.assessments.find(a => a.id === id);
  if (!assessment) return;
  
  openModal(`
    <div class="modal-head"><div class="modal-title">Assessment Instructions</div><button class="modal-close" onclick="closeModal()">×</button></div>
    <div class="modal-body" style="font-size:14.5px;color:var(--gray-700);line-height:1.6">
      <h3 style="margin:0 0 12px 0;color:var(--gray-900)">${assessment.title}</h3>
      <p style="margin:0 0 16px 0">Please read the following instructions carefully before beginning your test.</p>
      
      <div style="background:var(--rose-50);border:1px solid var(--rose-200);border-radius:var(--r-md);padding:16px;margin-bottom:20px">
        <h4 style="margin:0 0 8px 0;color:var(--rose-900);display:flex;align-items:center;gap:6px"><span style="width:16px;height:16px;display:inline-flex;color:var(--rose)">${Icons.alert}</span> Strict Anti-Cheat Proctoring Active</h4>
        <ul style="margin:0;padding-left:20px;color:var(--rose-800)">
          <li>You <b>MUST</b> remain in fullscreen mode.</li>
          <li>You are <b>NOT</b> allowed to switch browser tabs or open other applications.</li>
          <li>Right-clicking, copying, and pasting are completely disabled.</li>
        </ul>
        <p style="margin:12px 0 0 0;font-weight:600;color:var(--rose-900)">If you violate these rules, you will receive ONE warning. A second violation will instantly auto-submit your test.</p>
      </div>

      <h4 style="margin:0 0 8px 0;color:var(--gray-900)">How your result is calculated:</h4>
      <ul style="margin:0;padding-left:20px">
        <li>Your answers are analyzed by our advanced AI grading system.</li>
        <li>You will be graded on Product Knowledge, Persuasion, and Empathy.</li>
        <li>You must score at least <b>${passPercentFor(assessment)}%</b> (${Math.ceil((assessment.max_marks || 50) * passPercentFor(assessment) / 100)} of ${assessment.max_marks || 50} marks) to pass.</li>
      </ul>
    </div>
    <div class="modal-foot">
      <button class="btn btn-secondary" onclick="closeModal()">Back</button>
      <button class="btn btn-primary" onclick="closeModal(); startAssessment(${id})">Start Test</button>
    </div>
  `);
};

async function startAssessment(assessmentId) {
  const assessment = App.data.assessments.find(a => a.id === assessmentId);
  if (!assessment) { toast('Assessment not found', 'error'); return; }

  toast('Loading questions…', 'info');
  let questionsData;
  try {
    questionsData = await api(`/assessments/${assessmentId}/questions?user_id=${App.user ? App.user.id : 0}`);
  } catch(e) {
    toast('Failed to load questions: ' + e.message, 'error');
    return;
  }

  const questions = questionsData.questions || [];
  if (!questions.length) {
    toast('This assessment has no questions yet', 'error');
    return;
  }

  App.quiz = {
    assessmentId,
    title: assessment.title,
    questions,
    answers: {},
    currentQ: 0,
    totalSeconds: (assessment.duration_minutes || 60) * 60,
    remainingSeconds: (assessment.duration_minutes || 60) * 60,
    timerInterval: null,
    maxMarks: assessment.max_marks || 50,
  };
  App.proctorWarnings = 0;
  App.quiz.startedAt = Date.now();
  try { localStorage.setItem(inProgressKey(assessmentId), String(App.quiz.startedAt)); } catch (e) {}
  startProctor();
  renderQuiz();
  renderChatFab();
}

function renderQuiz() {
  const quiz = App.quiz;
  const q = quiz.questions[quiz.currentQ];
  const totalQ = quiz.questions.length;
  const pct = Math.round(((quiz.currentQ + 1) / totalQ) * 100);
  const isLastQ = quiz.currentQ === totalQ - 1;
  const isScenario = (q.question_type || q.type || '') !== 'MCQ';
  const letters = ['A', 'B', 'C', 'D', 'E', 'F'];

  const quizHtml = `
    <div class="quiz-container">
      <div class="proctor-banner">
        <span style="width:16px;height:16px;display:inline-flex;color:var(--rose)">${Icons.alert}</span>
        <span>Strict Proctoring Active: Exiting fullscreen, switching tabs, or losing window focus will auto-submit your test.</span>
      </div>
      <div class="quiz-header">
        <div class="quiz-title">${escHtml(quiz.title)}</div>
        <div class="quiz-timer" id="quiz-timer">
          <span style="width:16px;height:16px;display:inline-flex;color:currentColor">${Icons.clock}</span>
          <span id="timer-display">${fmtTime(quiz.remainingSeconds)}</span>
        </div>
      </div>
      <div class="quiz-progress-bar"><div class="quiz-progress-fill" style="width:${pct}%"></div></div>
      <div class="quiz-body">
        <div class="quiz-q-num">
          <span>Question ${quiz.currentQ + 1} of ${totalQ}</span>
          <span class="quiz-q-marks">${q.marks || (isScenario ? 5 : 2)} marks</span>
        </div>
        <div class="quiz-q-prompt">${escHtml(q.prompt || q.question || 'No question text')}</div>
        ${isScenario
          ? `<div style="margin-bottom:10px;font-size:12.5px;color:var(--gray-500)">Scenario question — write your detailed response below:</div>
             <textarea class="quiz-textarea" id="ans-${quiz.currentQ}" placeholder="Write your answer here…" oninput="saveAnswer(this)">${escHtml(quiz.answers[quiz.currentQ] || '')}</textarea>`
          : `<div class="quiz-options">
              ${(q.options || []).map((opt, i) => `
                <div class="quiz-option ${quiz.answers[quiz.currentQ] === opt ? 'selected' : ''}" onclick="selectOption(this, '${escQ(opt)}')">
                  <div class="quiz-option-letter">${letters[i] || (i+1)}</div>
                  <span>${escHtml(opt)}</span>
                </div>`).join('')}
            </div>`}
      </div>
      <div class="quiz-nav">
        <div style="font-size:12.5px;color:var(--gray-500);font-weight:600">${Object.keys(quiz.answers).filter(k => quiz.answers[k]).length} of ${totalQ} answered</div>
        <div style="display:flex;gap:10px">
          ${quiz.currentQ > 0 ? '<button class="btn btn-secondary" onclick="quizNav(-1)">&larr; Previous</button>' : ''}
          ${isLastQ
            ? `<button class="btn btn-primary" onclick="confirmSubmit()">Submit Assessment</button>`
            : `<button class="btn btn-primary" onclick="quizNav(1)">Next Question &rarr;</button>`}
        </div>
      </div>
    </div>`;

  $('#main-content').innerHTML = quizHtml;
  startTimer();
}

function saveAnswer(el) {
  if (!App.quiz) return;
  App.quiz.answers[App.quiz.currentQ] = el.value;
}

window.resumeProctor = function() {
  const overlay = document.getElementById('proctor-lock');
  if (overlay) overlay.style.display = 'none';
  App.lastViolationAt = Date.now();  // re-entering fullscreen must not count as a new violation
  if (!document.fullscreenElement) {
    document.documentElement.requestFullscreen().catch(e => {});
  }
};

function selectOption(el, value) {
  if (!App.quiz) return;
  App.quiz.answers[App.quiz.currentQ] = value;
  $$('.quiz-option').forEach(o => o.classList.remove('selected'));
  el.classList.add('selected');
}

function quizNav(delta) {
  if (!App.quiz) return;
  // Save textarea if scenario
  const ta = $(`#ans-${App.quiz.currentQ}`);
  if (ta) App.quiz.answers[App.quiz.currentQ] = ta.value;
  App.quiz.currentQ += delta;
  renderQuiz();
}

function startTimer() {
  if (App.quiz.timerInterval) clearInterval(App.quiz.timerInterval);
  App.quiz.timerInterval = setInterval(() => {
    App.quiz.remainingSeconds--;
    const display = $('#timer-display');
    const wrap = $('#quiz-timer');
    if (display) display.textContent = fmtTime(App.quiz.remainingSeconds);
    if (wrap) {
      if (App.quiz.remainingSeconds <= 60) wrap.classList.add('danger');
      else if (App.quiz.remainingSeconds <= 300) wrap.classList.add('warning');
    }
    if (App.quiz.remainingSeconds <= 0) {
      clearInterval(App.quiz.timerInterval);
      submitAssessment(true);
    }
  }, 1000);
}

function fmtTime(secs) {
  const m = Math.floor(secs / 60).toString().padStart(2, '0');
  const s = (secs % 60).toString().padStart(2, '0');
  return `${m}:${s}`;
}

// Proctoring
function _preventEvent(e) { e.preventDefault(); }

function startProctor() {
  document.body.classList.add('in-quiz-mode');
  document.addEventListener('visibilitychange', handleVisibilityChange);
  window.addEventListener('blur', handleWindowBlur);
  document.addEventListener('fullscreenchange', handleFullscreenChange);
  document.addEventListener('contextmenu', _preventEvent);
  document.addEventListener('copy', _preventEvent);
  
  // Try entering fullscreen automatically
  try { document.documentElement.requestFullscreen().catch(()=>{}); } catch(e){}
}

function clearProctor() {
  document.body.classList.remove('in-quiz-mode');
  document.removeEventListener('visibilitychange', handleVisibilityChange);
  window.removeEventListener('blur', handleWindowBlur);
  document.removeEventListener('fullscreenchange', handleFullscreenChange);
  document.removeEventListener('contextmenu', _preventEvent);
  document.removeEventListener('copy', _preventEvent);
  if (App.proctorInterval) clearInterval(App.proctorInterval);
  
  const overlay = document.getElementById('proctor-lock');
  if (overlay) overlay.style.display = 'none';
  
  if (document.fullscreenElement) {
    document.exitFullscreen().catch(()=>{});
  }
}

function lockAssessment(reason) {
  if (!App.quiz) return;
  const now = Date.now();
  const overlayOpen = document.getElementById('proctor-lock')?.style.display === 'flex';
  if (overlayOpen || now - (App.lastViolationAt || 0) < 2000) return;
  App.lastViolationAt = now;

  if (App.proctorWarnings === 0) {
    App.proctorWarnings++;
    api(`/users/${App.user.id}/violation`, { method: 'POST' }).catch(() => {});
    
    let overlay = document.getElementById('proctor-lock');
    if (!overlay) {
      overlay = document.createElement('div');
      overlay.id = 'proctor-lock';
      overlay.style.cssText = 'position:fixed;top:0;left:0;width:100vw;height:100vh;background:rgba(15,23,42,0.98);backdrop-filter:blur(10px);z-index:999999;display:flex;flex-direction:column;align-items:center;justify-content:center;color:white;text-align:center;padding:40px;';
      document.body.appendChild(overlay);
    }
    overlay.innerHTML = `
      <div style="background:var(--amber);width:80px;height:80px;border-radius:50%;display:flex;align-items:center;justify-content:center;margin-bottom:24px;box-shadow:0 0 0 10px rgba(245,158,11,0.2)">
        <svg width="40" height="40" viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"></path><line x1="12" y1="9" x2="12" y2="13"></line><line x1="12" y1="17" x2="12.01" y2="17"></line></svg>
      </div>
      <h2 style="font-size:32px;font-weight:800;margin:0 0 16px 0;letter-spacing:-0.5px">Final Warning!</h2>
      <p style="font-size:16px;color:var(--gray-300);max-width:500px;line-height:1.6;margin:0 0 32px 0">${reason}.<br><br><b style="color:var(--rose-400)">This is your ONE AND ONLY warning. Leaving the environment again will instantly auto-submit your test and grade it as-is.</b></p>
      <button class="btn btn-primary" style="padding:14px 28px;font-size:16px" onclick="resumeProctor()">Return to Assessment</button>
    `;
    overlay.style.display = 'flex';
  } else {
    App.proctorWarnings++;
    api(`/users/${App.user.id}/violation`, { method: 'POST' }).catch(() => {});
    toast(`Proctoring violation: ${reason}. Your test was auto-submitted.`, 'error', 6000);
    const ta = $(`#ans-${App.quiz.currentQ}`);
    if (ta) App.quiz.answers[App.quiz.currentQ] = ta.value;
    submitAssessment(false);
  }
}

function handleFullscreenChange() {
  if (!App.quiz) return;
  if (!document.fullscreenElement) lockAssessment("You exited fullscreen mode");
}

function handleVisibilityChange() {
  if (!App.quiz) return;
  if (document.hidden) lockAssessment("You switched tabs or minimised the window");
}

function handleWindowBlur() {
  if (!App.quiz) return;
  lockAssessment("You clicked outside the assessment window");
}

function confirmSubmit() {
  const ta = $(`#ans-${App.quiz.currentQ}`);
  if (ta) App.quiz.answers[App.quiz.currentQ] = ta.value;
  const answered = Object.keys(App.quiz.answers).filter(k => App.quiz.answers[k]).length;
  const total = App.quiz.questions.length;
  openModal(`
    <div class="modal-head"><div class="modal-title">Submit Assessment?</div><button class="modal-close" onclick="closeModal()">×</button></div>
    <div class="modal-body">
      ${answered < total ? `<div class="info-box amber mb-3"><span style="width:16px;height:16px;display:inline-flex;color:var(--amber);margin-right:6px">${Icons.alert}</span> You have answered ${answered} of ${total} questions. Unanswered questions will score 0.</div>` : '<div class="info-box green mb-3">All questions answered!</div>'}
      <p style="color:var(--gray-600)">Once submitted, you cannot change your answers.</p>
    </div>
    <div class="modal-foot">
      <button class="btn btn-secondary" onclick="closeModal()">Go Back</button>
      <button class="btn btn-primary" onclick="closeModal();submitAssessment(false)">Submit Now</button>
    </div>`, { size: 'sm' });
}

async function submitAssessment(timedOut = false) {
  if (!App.quiz) return;
  clearInterval(App.quiz.timerInterval);
  clearProctor();

  const answersForApi = {};
  App.quiz.questions.forEach((q, i) => {
    answersForApi[String(i)] = App.quiz.answers[i] || '';
  });

  $('#main-content').innerHTML = `<div style="text-align:center;padding:80px"><div class="spinner" style="width:48px;height:48px;margin:0 auto 20px"></div><p style="color:var(--gray-500);font-size:15px">${timedOut ? 'Time\'s up! ' : ''}Submitting and grading assessment…</p></div>`;

  try {
    const result = await api('/assessments/submit', {
      method: 'POST',
      body: JSON.stringify({
        user_id: App.user.id,
        assessment_id: App.quiz.assessmentId,
        answers: answersForApi,
        proctor_warnings: App.proctorWarnings,
        duration_seconds: Math.round((Date.now() - (App.quiz.startedAt || Date.now())) / 1000),
      })
    });
    try { localStorage.removeItem(inProgressKey(App.quiz.assessmentId)); } catch (e) {}
    await loadData();
    await renderAssessmentResult(result, App.quiz.title);
    App.quiz = null;
  } catch(e) {
    toast('Submission error: ' + e.message, 'error');
    renderAssessments();
    App.quiz = null;
  }
}

async function renderAssessmentResult(result, title) {
  const pct = result.score_percent || 0;
  const pass = result.status ? result.status === 'Pass' : attemptPassed(result);
  let feedback = {};
  try {
    feedback = typeof result.ai_feedback === 'string' ? JSON.parse(result.ai_feedback) : (result.ai_feedback || {});
  } catch(e) {}
  
  const circumference = 2 * Math.PI * 52;
  const dashOffset = circumference - (pct / 100) * circumference;
  const color = pass ? '#059669' : '#E11D48';

  const assessmentId = result.assessment_id || (App.quiz && App.quiz.assessmentId) || null;
  const assessmentObj = assessmentId ? (App.data.assessments || []).find(a => a.id === assessmentId) : null;
  const weakTopics = (feedback.weak_topics || result.weak_topics || []).slice(0, 5);
  const strongTopics = (feedback.strong_topics || result.strong_topics || []).slice(0, 5);
  const videoRecs = (result.video_recommendations && result.video_recommendations.length)
    ? result.video_recommendations
    : (feedback.recommended_revision_videos || []);
  const primaryRemedialAsset = window.findVideoAssetForRec(videoRecs[0] || null, assessmentObj ? assessmentObj.policy_id : null, weakTopics);

  let questionResults = result.question_results || [];
  if (!questionResults.length && result.assessment_id) {
    try {
      const qData = await api(`/assessments/${result.assessment_id}/questions?user_id=${result.user_id || App.user.id}`);
      const questions = qData.questions || [];
      const answers = typeof result.answers_json === 'string' ? JSON.parse(result.answers_json || '{}') : (result.answers_json || {});
      questionResults = questions.map((q, idx) => {
        const userAns = String(answers[String(idx)] || '').trim();
        const correctAns = String(q.answer || '').trim();
        const qType = q.question_type || q.type || 'MCQ';
        const isMcq = qType === 'MCQ';
        const isCorrect = isMcq ? (userAns.toLowerCase() === correctAns.toLowerCase()) : (userAns.length > 10);
        return {
          index: idx + 1,
          prompt: q.prompt || q.question || '',
          type: qType,
          options: q.options || [],
          selected_answer: userAns,
          correct_answer: correctAns,
          is_correct: isCorrect,
          topic: q.topic || '',
          marks: q.marks || (isMcq ? 1 : 3),
          explanation: q.explanation || '',
        };
      });
    } catch(e) {}
  }

  const totalQ = questionResults.length;
  const correctCount = questionResults.filter(q => q.is_correct).length;
  const wrongCount = totalQ - correctCount;

  window._currentReviewQuestions = questionResults;

  $('#main-content').innerHTML = `
    <div style="max-width:840px;margin:0 auto;padding-bottom:60px">
      <!-- Result Summary Card -->
      <div class="card section-gap" style="margin-bottom:24px">
        <div class="card-body" style="padding:32px">
          <div class="score-result">
            <div class="score-ring-wrap">
              <svg width="140" height="140" viewBox="0 0 120 120">
                <circle cx="60" cy="60" r="52" fill="none" stroke="var(--gray-200)" stroke-width="8"/>
                <circle cx="60" cy="60" r="52" fill="none" stroke="${color}" stroke-width="8"
                  stroke-dasharray="${circumference}" stroke-dashoffset="${dashOffset}"
                  stroke-linecap="round" transform="rotate(-90 60 60)" style="transition:stroke-dashoffset 1s ease"/>
              </svg>
              <div class="score-number">
                <div class="score-pct">${pct.toFixed(0)}%</div>
                <div class="score-label">Score</div>
              </div>
            </div>
            <div class="result-badge ${pass ? 'pass' : 'fail'}" style="display:inline-flex;align-items:center;gap:6px;font-size:13px;font-weight:700">
              ${pass ? Icons.check : Icons.cross} ${pass ? 'Passed' : 'Needs Improvement'}
            </div>
            <div style="font-size:22px;font-weight:800;color:var(--gray-900);margin-top:10px;margin-bottom:4px">${escHtml(title || 'Assessment Result')}</div>
            <div style="font-size:14px;color:var(--gray-500);margin-bottom:20px">
              ${result.earned_marks != null ? `${result.earned_marks} / ${result.max_marks || 50} marks` : ''}
              ${totalQ > 0 ? ` · ${correctCount} of ${totalQ} questions correct` : ''}
            </div>

            ${feedback.summary ? `<div class="info-box blue mb-3" style="text-align:left"><div><div style="font-weight:700;margin-bottom:4px">AI Assessment Summary</div>${escHtml(feedback.summary)}</div></div>` : ''}

            ${[['Empathy', feedback.empathy_score],['Persuasion', feedback.persuasion_score],['Language', feedback.language_score]].some(([,v])=>v!=null) ? `
            <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(120px,1fr));gap:12px;margin-bottom:20px;text-align:left">
              ${[['Empathy', feedback.empathy_score],['Persuasion', feedback.persuasion_score],['Language', feedback.language_score]].filter(([,v])=>v!=null).map(([label,val])=>`
                <div style="background:var(--gray-50);border:1px solid var(--gray-200);border-radius:var(--r-md);padding:12px 14px">
                  <div style="font-size:11px;font-weight:700;text-transform:uppercase;letter-spacing:0.05em;color:var(--gray-500);margin-bottom:4px">${label}</div>
                  <div style="font-size:20px;font-weight:800;color:${val>=70?'var(--emerald)':'var(--amber)'}">${val}%</div>
                </div>`).join('')}
            </div>` : ''}
          </div>

          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:16px;margin-bottom:20px">
            ${weakTopics.length ? `
              <div class="info-box rose" style="flex-direction:column;align-items:flex-start">
                <div style="font-weight:700;margin-bottom:6px;display:flex;align-items:center;gap:6px">
                  <span style="width:14px;height:14px;display:inline-flex;color:var(--rose)">${Icons.cross}</span> Areas to Improve
                </div>
                <ul style="list-style:disc;padding-left:18px;line-height:1.7;margin:0;font-size:13.5px">
                  ${weakTopics.map(t => `<li>${escHtml(t)}</li>`).join('')}
                </ul>
              </div>` : ''}
            ${strongTopics.length ? `
              <div class="info-box green" style="flex-direction:column;align-items:flex-start">
                <div style="font-weight:700;margin-bottom:6px;display:flex;align-items:center;gap:6px">
                  <span style="width:14px;height:14px;display:inline-flex;color:var(--emerald)">${Icons.check}</span> Strong Areas
                </div>
                <ul style="list-style:disc;padding-left:18px;line-height:1.7;margin:0;font-size:13.5px">
                  ${strongTopics.map(t => `<li>${escHtml(t)}</li>`).join('')}
                </ul>
              </div>` : ''}
          </div>

          ${feedback.coaching_points ? `
            <div class="info-box blue mb-3" style="text-align:left">
              <div><div style="font-weight:700;margin-bottom:4px">Coaching Points</div>${escHtml(feedback.coaching_points)}</div>
            </div>` : ''}

          ${videoRecs.length ? `
            <div style="margin-top:16px;border-top:1px solid var(--gray-200);padding-top:16px">
              <div style="font-size:14px;font-weight:700;margin-bottom:10px;color:var(--gray-900)">Recommended Videos for Revision</div>
              <div style="display:flex;flex-direction:column;gap:8px">
                ${videoRecs.map(v => {
                  const vTitle = typeof v === 'string' ? v : (v.title || 'Recommended Topic');
                  const vId = typeof v === 'object' && v.id ? v.id : null;
                  const chapter = typeof v === 'string' ? '' : (v.chapter ? ' · ' + v.chapter : '');
                  return `
                  <div onclick="window.playRemedialInline('${escQ(vTitle)}', ${vId ? vId : 'null'})" style="display:flex;align-items:center;gap:12px;padding:10px 14px;background:var(--gray-50);border:1px solid var(--gray-200);border-radius:var(--r-md);cursor:pointer;transition:all 0.15s" onmouseover="this.style.background='var(--blue-50)';this.style.borderColor='var(--blue)'" onmouseout="this.style.background='var(--gray-50)';this.style.borderColor='var(--gray-200)'">
                    <div style="width:20px;height:20px;flex-shrink:0;color:var(--blue)">${Icons.video}</div>
                    <span style="font-size:13.5px;font-weight:600;color:var(--gray-800)">${escHtml(vTitle)}${escHtml(chapter)}</span>
                    <div style="margin-left:auto;color:var(--blue);font-size:12.5px;font-weight:700">Watch Here &rarr;</div>
                  </div>`;
                }).join('')}
              </div>
              <div id="remedial-inline-player" style="display:none;margin-top:14px"></div>
            </div>` : `<div id="remedial-inline-player" style="display:none;margin-top:16px"></div>`}
        </div>
      </div>

      <!-- Question-by-Question Review Section -->
      ${totalQ > 0 ? `
      <div class="card" style="margin-bottom:24px">
        <div class="card-header" style="padding:24px 24px 16px;border-bottom:1px solid var(--gray-200);display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:12px">
          <div>
            <div class="card-title" style="font-size:16px;font-weight:700">Detailed Question Review</div>
            <div class="card-subtitle">Review every question, your selected answer, and the correct solution.</div>
          </div>
          <div class="review-filter-bar" style="margin-bottom:0">
            <button class="review-filter-btn active" id="rf-btn-all" onclick="window.filterReviewQuestions('all')">All (${totalQ})</button>
            <button class="review-filter-btn" id="rf-btn-correct" onclick="window.filterReviewQuestions('correct')">
              <span style="color:var(--emerald)">${Icons.check}</span> Correct (${correctCount})
            </button>
            <button class="review-filter-btn" id="rf-btn-wrong" onclick="window.filterReviewQuestions('wrong')">
              <span style="color:var(--rose)">${Icons.cross}</span> Incorrect (${wrongCount})
            </button>
          </div>
        </div>
        <div class="card-body" style="padding:24px" id="review-questions-container">
          ${renderReviewQuestionCards(questionResults)}
        </div>
      </div>` : ''}

      <div style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap">
        <button class="btn btn-secondary" onclick="renderSales('assessments')">&larr; Back to Assessments</button>
        <div style="display:flex;gap:10px;flex-wrap:wrap;align-items:center">
          <button class="btn btn-primary" onclick="renderSales('dashboard')">My Dashboard</button>
          ${assessmentId ? `<button class="btn btn-primary" style="display:inline-flex;align-items:center;gap:6px" onclick="openAssessmentInstructions(${assessmentId})">${Icons.play} Retake Assessment</button>` : ''}
          ${(!pass || primaryRemedialAsset || videoRecs.length) ? `<button class="btn btn-navy" style="display:inline-flex;align-items:center;gap:6px" onclick="${primaryRemedialAsset ? `window.playRemedialInline('${escQ(primaryRemedialAsset.title)}', ${primaryRemedialAsset.id})` : videoRecs.length ? `window.playRemedialInline('${escQ(typeof videoRecs[0] === 'string' ? videoRecs[0] : (videoRecs[0].title || 'Recommended Topic'))}')` : `renderSales('learning')`}">${Icons.video} Watch Remedial Video</button>` : ''}
        </div>
      </div>
    </div>`;
}

function renderReviewQuestionCards(questions) {
  const letters = ['A', 'B', 'C', 'D', 'E', 'F'];
  return questions.map(q => {
    const isCorrect = q.is_correct;
    const isMcq = (q.type || '').toUpperCase() === 'MCQ' || (q.options && q.options.length > 0);
    const userAnsClean = (q.selected_answer || '').trim();
    const correctAnsClean = (q.correct_answer || '').trim();

    let optionsHtml = '';
    if (isMcq && q.options && q.options.length) {
      optionsHtml = `
        <div class="review-opts-list">
          ${q.options.map((opt, i) => {
            const optClean = String(opt).trim();
            const isSelected = (optClean.toLowerCase() === userAnsClean.toLowerCase());
            const isActualCorrect = (optClean.toLowerCase() === correctAnsClean.toLowerCase());

            let rowClass = 'review-opt-row';
            let tagHtml = '';

            if (isSelected && isCorrect) {
              rowClass += ' selected-correct';
              tagHtml = `<span class="review-opt-tag tag-correct">${Icons.check} Your Answer (Correct)</span>`;
            } else if (isSelected && !isCorrect) {
              rowClass += ' selected-wrong';
              tagHtml = `<span class="review-opt-tag tag-wrong">${Icons.cross} Your Answer</span>`;
            } else if (!isSelected && isActualCorrect && !isCorrect) {
              rowClass += ' correct-target';
              tagHtml = `<span class="review-opt-tag tag-target">${Icons.check} Correct Answer</span>`;
            }

            return `
              <div class="${rowClass}">
                <div style="display:flex;align-items:center;gap:10px">
                  <div style="width:24px;height:24px;border-radius:50%;background:rgba(0,0,0,0.06);display:flex;align-items:center;justify-content:center;font-size:11px;font-weight:700;flex-shrink:0">${letters[i] || (i+1)}</div>
                  <span>${escHtml(opt)}</span>
                </div>
                ${tagHtml}
              </div>`;
          }).join('')}
        </div>`;
    } else {
      optionsHtml = `
        <div style="display:flex;flex-direction:column;gap:10px;margin-bottom:12px">
          <div class="review-text-answer ${isCorrect ? 'is-correct' : 'is-wrong'}">
            <div style="font-size:11px;font-weight:700;text-transform:uppercase;color:var(--gray-500);margin-bottom:4px;display:flex;align-items:center;gap:6px">
              ${isCorrect ? `<span style="color:var(--emerald)">${Icons.check}</span> Your Submitted Response (Pass)` : `<span style="color:var(--rose)">${Icons.cross}</span> Your Submitted Response`}
            </div>
            <div style="color:var(--gray-800)">${escHtml(q.selected_answer || '— (No answer provided)')}</div>
          </div>
          ${!isCorrect || q.correct_answer ? `
          <div class="review-text-answer is-correct">
            <div style="font-size:11px;font-weight:700;text-transform:uppercase;color:#065f46;margin-bottom:4px;display:flex;align-items:center;gap:6px">
              <span style="color:var(--emerald)">${Icons.check}</span> Expected Solution / Key Concept
            </div>
            <div style="color:var(--gray-800)">${escHtml(q.correct_answer || 'Complete, structured coverage of client needs and disclosures.')}</div>
          </div>` : ''}
        </div>`;
    }

    return `
      <div class="review-q-card ${isCorrect ? 'is-correct' : 'is-wrong'}" data-status="${isCorrect ? 'correct' : 'wrong'}">
        <div class="review-q-top">
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
            <span style="font-size:13px;font-weight:800;color:var(--gray-900)">Question ${q.index}</span>
            ${q.topic ? `<span class="badge badge-gray">${escHtml(q.topic)}</span>` : ''}
            <span class="badge badge-gray">${q.marks || 1} mark${(q.marks || 1) === 1 ? '' : 's'}</span>
          </div>
          <div>
            ${isCorrect
              ? `<span class="review-badge correct">${Icons.check} Correct</span>`
              : `<span class="review-badge wrong">${Icons.cross} Incorrect</span>`}
          </div>
        </div>
        <div class="review-q-prompt">${escHtml(q.prompt)}</div>
        ${optionsHtml}
        ${q.explanation ? `<div class="review-expl-box"><strong>Explanation:</strong> ${escHtml(q.explanation)}</div>` : ''}
      </div>`;
  }).join('');
}

window.filterReviewQuestions = function(filter) {
  $$('.review-filter-btn').forEach(b => b.classList.remove('active'));
  const btn = $(`#rf-btn-${filter}`);
  if (btn) btn.classList.add('active');

  const cards = $$('.review-q-card');
  cards.forEach(card => {
    const status = card.getAttribute('data-status');
    if (filter === 'all' || status === filter) {
      card.style.display = '';
    } else {
      card.style.display = 'none';
    }
  });
};

function showAttemptHistory(assessmentId) {
  const attempts = App.data.attempts.filter(a => a.user_id === App.user.id && a.attempt_type === 'assessment' && a.assessment_id === assessmentId).sort((a, b) => b.id - a.id);
  openModal(`
    <div class="modal-head"><div class="modal-title">Attempt History</div><button class="modal-close" onclick="closeModal()">×</button></div>
    <div class="modal-body">
      ${attempts.map((a, i) => `
        <div style="display:flex;justify-content:space-between;align-items:center;padding:12px 16px;border-bottom:1px solid var(--gray-100);cursor:pointer;transition:background 0.2s;margin:0 -16px" onmouseover="this.style.background='var(--gray-50)'" onmouseout="this.style.background='transparent'" onclick="closeModal(); renderAssessmentResult(App.data.attempts.find(x => x.id === ${a.id}), '${App.data.assessments.find(x => x.id === assessmentId)?.title?.replace(/'/g, "\\'") || 'Assessment'}')">
          <div>
            <div style="font-size:13px;font-weight:600">Attempt ${attempts.length - i}</div>
            <div style="font-size:12px;color:var(--gray-400)">${fmtDate(a.created_at)} ${a.proctor_warnings > 0 ? `· ${a.proctor_warnings} warning flag${a.proctor_warnings === 1 ? '' : 's'}` : ''}</div>
          </div>
          <div style="text-align:right">
            <div style="font-size:18px;font-weight:800;color:${attemptPassed(a) ? 'var(--emerald)' : 'var(--rose)'}">${(a.score_percent||0).toFixed(0)}%</div>
            ${statusBadge(attemptPassed(a) ? 'Pass' : 'Fail')}
          </div>
        </div>`).join('')}
    </div>
    <div class="modal-foot"><button class="btn btn-secondary" onclick="closeModal()">Close</button></div>`);
}

// ── Sales: Lead Practice ──────────────────────────────────
let _currentPracticeLeads = [];

async function renderLeadPractice(phases = null) {
  if (!isLeadPracticeUnlocked(phases)) {
    $('#main-content').innerHTML = `
      <div class="card" style="max-width:560px;margin:40px auto;text-align:center;padding:48px 32px;">
        <div style="width:64px;height:64px;border-radius:50%;background:var(--gray-100);color:var(--gray-500);display:flex;align-items:center;justify-content:center;margin:0 auto 20px;">
          ${Icons.lock}
        </div>
        <div style="font-size:20px;font-weight:700;color:var(--navy-700);margin-bottom:8px;">Lead Practice is Locked</div>
        <div style="font-size:14px;color:var(--gray-500);line-height:1.6;margin-bottom:24px;">
          Pass an assessment test first to unlock Lead Practice and start practicing with real lead profiles.
        </div>
        <button class="btn btn-primary" onclick="renderSales('assessments')">Go to Assessments</button>
      </div>`;
    return;
  }
  $('#main-content').innerHTML = `<div style="text-align:center;padding:60px"><div class="spinner"></div><p style="margin-top:16px;color:var(--gray-500)">Loading practice leads…</p></div>`;
  try {
    _currentPracticeLeads = await api(`/leads/practice?count=5&user_id=${App.user.id}`);
  } catch(e) {
    toast('Failed to load leads: ' + e.message, 'error');
    return;
  }

  if (_currentPracticeLeads.length === 0) {
    $('#main-content').innerHTML = `
      <div style="padding:60px 20px;text-align:center;background:white;border-radius:var(--r-xl);box-shadow:var(--shadow-sm);margin-top:20px;">
        <div style="margin-bottom:16px;color:var(--gray-300)">${Icons.target}</div>
        <div style="font-size:18px;font-weight:700;color:var(--navy-700)">No Leads Assigned</div>
        <div style="color:var(--gray-500);margin-top:8px">Your manager has not assigned any leads for you to practice on yet.</div>
      </div>
    `;
    return;
  }

  renderLeadPracticeStage1();
}

function renderLeadPracticeStage1() {
  const tierColor = { High: 'high', Medium: 'medium', Low: 'low' };

  $('#main-content').innerHTML = `
    <div class="info-box blue section-gap">
      <div>
        <strong>Step 1: Learn</strong> — Read the AI Guidance for all your assigned leads below. Understand the recommended strategy before moving to the practice stage.
      </div>
    </div>
    ${_currentPracticeLeads.map((l, i) => `
      <div class="lead-card section-gap">
        <div class="lead-card-head">
          <div>
            <div class="lead-name">${l.name} <span style="font-size:12px;opacity:0.7;font-weight:400">${l.masked_phone || ''}</span></div>
            <div style="font-size:12.5px;color:rgba(255,255,255,0.7);margin-top:2px">Age ${l.age} · ${l.location} · ${l.segment}</div>
          </div>
          <div style="display:flex;flex-direction:column;align-items:flex-end;gap:6px">
            <div class="lead-tier ${tierColor[l.tier] || 'medium'}">${l.tier || 'Medium'} Priority</div>
            <button class="btn btn-ghost btn-sm" style="color:rgba(255,255,255,0.8);border-color:rgba(255,255,255,0.2);display:inline-flex;align-items:center;gap:4px" onclick="showLeadGuidance(${l.id})">${Icons.bulb} View AI Strategy</button>
          </div>
        </div>
        <div class="lead-signals">
          <div class="lead-signal-item"><div class="lead-signal-label">CIBIL Score</div><div class="lead-signal-value" style="color:${l.cibil_score >= 700 ? 'var(--emerald)' : 'var(--amber)'}">${l.cibil_score}</div></div>
          <div class="lead-signal-item"><div class="lead-signal-label">Annual Income</div><div class="lead-signal-value">₹${(l.annual_income/100000).toFixed(1)}L</div></div>
          <div class="lead-signal-item"><div class="lead-signal-label">Vehicle</div><div class="lead-signal-value">${l.vehicle_profile || '—'}</div></div>
        </div>
      </div>`).join('')}
    <div style="display:flex;justify-content:flex-end;margin-top:24px">
      <button class="btn btn-primary btn-lg" onclick="startRandomRoleplay()" style="display:inline-flex;align-items:center;gap:8px">${Icons.mic} Start Practice Call</button>
    </div>
  `;
}

let _roleplayState = {
    lead: null,
    history: [],
    recognition: null,
    isRecording: false,
    voices: []
};

// Ensure voices are loaded
if ('speechSynthesis' in window) {
    window.speechSynthesis.onvoiceschanged = () => {
        _roleplayState.voices = window.speechSynthesis.getVoices();
    };
    _roleplayState.voices = window.speechSynthesis.getVoices();
}

async function startRandomRoleplay() {
    if (_currentPracticeLeads.length === 0) {
        try {
            _currentPracticeLeads = await api(`/leads/practice?count=5&user_id=${App.user.id}`);
        } catch(e) {
            toast('Failed to load leads', 'error');
            return;
        }
    }
    if (_currentPracticeLeads.length === 0) {
        toast('No practice leads available.', 'warning');
        return;
    }

    const userAttempts = (App.data.attempts || []).filter(a => a.user_id === App.user.id && a.attempt_type === 'lead_roleplay');
    const attemptedLeadIds = userAttempts.map(a => a.assessment_id);
    
    let availableLeads = _currentPracticeLeads.filter(l => !attemptedLeadIds.includes(l.id));
    
    // If all current leads are attempted, pick any random lead from the current batch
    if (availableLeads.length === 0) {
        availableLeads = _currentPracticeLeads;
    }

    const randomLead = availableLeads[Math.floor(Math.random() * availableLeads.length)];
    
    _roleplayState.lead = randomLead;
    _roleplayState.sessionId = null;
    _roleplayState.scenario = null;
    _roleplayState.history = [];
    _roleplayState.isRecording = false;
    _roleplayState.callStartTime = Date.now();
    
    if (_roleplayState.recognition) {
        _roleplayState.recognition.stop();
    }
    if (window._currentAudio) {
        window._currentAudio.pause();
        window._currentAudio = null;
    }
    if ('speechSynthesis' in window) window.speechSynthesis.cancel();
    
    renderRoleplayUI();
}

function renderRoleplayUI() {
    const l = _roleplayState.lead;
    const isFemale = l.name.toLowerCase().match(/(ita|iya|ina|ika|ati|ali|ani|devi|priya|neha|pooja|riya|anjali|sunita|kavita|meena|rekha|suman|geeta|radha|lata|seema|rita|usha|asha|mamta|anita|jyoti|shanti|parul|divya|sneha|komal|sakshi|nisha|kriti|arti|shweta|tanvi|mansi|bhavna|sonal|heena|reena|veena|meera|deepa|madhu|ruchi|garima|pallavi|poonam|vandana|sapna|bharti)$/) !== null;
    const avatarBg = isFemale ? 'linear-gradient(135deg, #ec4899, #f472b6)' : 'linear-gradient(135deg, #3b82f6, #60a5fa)';
    const avatarGlow = isFemale ? 'rgba(236, 72, 153, 0.3)' : 'rgba(59, 130, 246, 0.3)';
    
    $('#main-content').innerHTML = `
        <div class="roleplay-container" style="display:flex; height:calc(100vh - 120px); gap:16px; padding:16px; box-sizing:border-box;">
            <!-- Left Sidebar: Customer Profile -->
            <div class="roleplay-sidebar" style="width:280px; flex-shrink:0; background:linear-gradient(180deg, #f8fafc 0%, #f1f5f9 100%); border:1px solid var(--gray-200); border-radius:20px; box-shadow:0 4px 20px rgba(0,0,0,0.04); padding:0; display:flex; flex-direction:column; overflow:hidden;">
                <div style="background:linear-gradient(135deg, #1e293b, #334155); padding:28px 20px 24px; text-align:center;">
                    <div style="width:72px; height:72px; border-radius:50%; background:${avatarBg}; color:white; display:flex; align-items:center; justify-content:center; font-size:28px; font-weight:700; margin:0 auto 12px; box-shadow:0 4px 16px ${avatarGlow}; border:3px solid rgba(255,255,255,0.2);">
                        ${l.name.charAt(0)}${l.name.split(' ')[1] ? l.name.split(' ')[1].charAt(0) : ''}
                    </div>
                    <div style="font-size:17px; font-weight:700; color:white;">${l.name}</div>
                    <div style="font-size:12px; color:rgba(255,255,255,0.6); margin-top:4px;">${l.age} yrs · ${l.location}</div>
                    <div style="margin-top:10px; display:inline-flex; align-items:center; gap:5px; background:rgba(255,255,255,0.1); padding:4px 12px; border-radius:20px; font-size:11px; color:rgba(255,255,255,0.7); letter-spacing:0.5px;">
                        <span style="display:inline-block;width:6px;height:6px;background:#4ade80;border-radius:50%;"></span>
                        OUTGOING CALL
                    </div>
                </div>
                
                <div style="flex-grow:1; padding:16px 20px; overflow-y:auto;">
                    <div style="font-size:10px; text-transform:uppercase; letter-spacing:1.5px; color:var(--gray-400); font-weight:700; margin-bottom:12px;">Customer Intel</div>
                    
                    <div style="display:flex; flex-direction:column; gap:10px;">
                        <div style="display:flex; justify-content:space-between; align-items:center; padding:8px 12px; background:white; border-radius:10px; border:1px solid var(--gray-100);">
                            <span style="font-size:12px; color:var(--gray-500);">Segment</span>
                            <span style="font-size:12px; font-weight:700; color:var(--navy-700);">${l.segment}</span>
                        </div>
                        <div style="display:flex; justify-content:space-between; align-items:center; padding:8px 12px; background:white; border-radius:10px; border:1px solid var(--gray-100);">
                            <span style="font-size:12px; color:var(--gray-500);">Income</span>
                            <span style="font-size:12px; font-weight:700; color:var(--navy-700);">₹${(l.annual_income/100000).toFixed(1)}L/yr</span>
                        </div>
                        <div style="display:flex; justify-content:space-between; align-items:center; padding:8px 12px; background:white; border-radius:10px; border:1px solid var(--gray-100);">
                            <span style="font-size:12px; color:var(--gray-500);">CIBIL</span>
                            <span style="font-size:12px; font-weight:700; color:${l.cibil_score >= 700 ? 'var(--emerald)' : 'var(--amber)'};">${l.cibil_score}</span>
                        </div>
                        <div style="display:flex; justify-content:space-between; align-items:center; padding:8px 12px; background:white; border-radius:10px; border:1px solid var(--gray-100);">
                            <span style="font-size:12px; color:var(--gray-500);">Family</span>
                            <span style="font-size:12px; font-weight:700; color:var(--navy-700);">${l.family_profile || '—'}</span>
                        </div>
                        <div style="display:flex; justify-content:space-between; align-items:center; padding:8px 12px; background:white; border-radius:10px; border:1px solid var(--gray-100);">
                            <span style="font-size:12px; color:var(--gray-500);">Vehicle</span>
                            <span style="font-size:12px; font-weight:700; color:var(--navy-700);">${l.vehicle_profile || '—'}</span>
                        </div>
                    </div>
                </div>
                
                <div style="padding:12px 16px; border-top:1px solid var(--gray-200); background:white;">
                    <div style="font-size:10px; text-transform:uppercase; letter-spacing:1px; color:var(--gray-400); font-weight:600; text-align:center;">Recommended: 3-5 min call</div>
                </div>
            </div>
            
            <!-- Middle: Live Call Simulation -->
            <div class="roleplay-middle" style="flex-grow:1; display:flex; flex-direction:column; align-items:center; justify-content:space-between; background:linear-gradient(180deg, #ffffff 0%, #f8fafc 100%); border-radius:20px; border:1px solid var(--gray-200); box-shadow:0 4px 20px rgba(0,0,0,0.04); padding:32px 40px; text-align:center; position:relative; overflow:hidden;">
                <!-- Top Bar -->
                <div style="display:flex; justify-content:space-between; align-items:center; width:100%;">
                    <div style="display:flex; align-items:center; gap:8px;">
                        <div style="width:10px; height:10px; background:#4ade80; border-radius:50%; animation:pulse 2s infinite;"></div>
                        <span style="font-size:13px; font-weight:700; color:var(--navy-700); text-transform:uppercase; letter-spacing:1px;">Live Call</span>
                    </div>
                    <div style="display:flex; align-items:center; gap:8px;">
                        <div id="rp-word-count" style="font-size:12px; font-weight:600; color:var(--amber); background:#fffbeb; border:1px solid #fde68a; padding:4px 12px; border-radius:20px;" title="Minimum 100 words required for AI assessment">0 / 100 words</div>
                        <div id="rp-call-timer" style="font-size:14px; font-weight:600; color:var(--gray-500); font-variant-numeric:tabular-nums; background:var(--gray-100); padding:4px 14px; border-radius:20px;">00:00</div>
                    </div>
                </div>
                
                <!-- Avatar & Soundwave -->
                <div style="display:flex; flex-direction:column; align-items:center; gap:8px;">
                    <div id="rp-avatar" style="width:120px; height:120px; border-radius:50%; background:${avatarBg}; color:white; display:flex; align-items:center; justify-content:center; font-size:44px; font-weight:700; box-shadow:0 12px 32px ${avatarGlow}; transition:all 0.4s cubic-bezier(0.4,0,0.2,1); border:4px solid rgba(255,255,255,0.9);">
                        ${l.name.charAt(0)}${l.name.split(' ')[1] ? l.name.split(' ')[1].charAt(0) : ''}
                    </div>
                    
                    <!-- Sound Wave Bars (visible when AI speaks) -->
                    <div id="rp-soundwave" style="display:none; height:32px; gap:3px; align-items:center; margin-top:8px;">
                        <div class="sw-bar" style="width:3px; height:8px; background:var(--blue); border-radius:2px; animation:soundwave 0.8s ease-in-out infinite;"></div>
                        <div class="sw-bar" style="width:3px; height:16px; background:var(--blue); border-radius:2px; animation:soundwave 0.8s ease-in-out 0.1s infinite;"></div>
                        <div class="sw-bar" style="width:3px; height:24px; background:var(--blue); border-radius:2px; animation:soundwave 0.8s ease-in-out 0.2s infinite;"></div>
                        <div class="sw-bar" style="width:3px; height:32px; background:var(--blue); border-radius:2px; animation:soundwave 0.8s ease-in-out 0.3s infinite;"></div>
                        <div class="sw-bar" style="width:3px; height:24px; background:var(--blue); border-radius:2px; animation:soundwave 0.8s ease-in-out 0.4s infinite;"></div>
                        <div class="sw-bar" style="width:3px; height:16px; background:var(--blue); border-radius:2px; animation:soundwave 0.8s ease-in-out 0.5s infinite;"></div>
                        <div class="sw-bar" style="width:3px; height:8px; background:var(--blue); border-radius:2px; animation:soundwave 0.8s ease-in-out 0.6s infinite;"></div>
                    </div>
                    
                    <div style="font-size:16px; font-weight:700; color:var(--navy-700); margin-top:4px;">${l.name}</div>
                    <div id="rp-status-text" style="font-size:14px; font-weight:500; color:var(--gray-400); min-height:22px;">Call connected · Tap mic to start</div>
                    <div id="rp-interim-text" style="font-size:13px; color:var(--blue); margin-top:4px; font-style:italic; min-height:20px; max-width:400px;"></div>
                </div>
                
                <!-- Controls -->
                <div style="display:flex; align-items:center; gap:24px;">
                    <button onclick="endRoleplay()" style="width:52px; height:52px; border-radius:50%; padding:0; display:flex; align-items:center; justify-content:center; background:#e11d48; color:white; border:none; box-shadow:0 4px 16px rgba(225,29,72,0.25); transition:all 0.3s ease; cursor:pointer;" title="End Call">
                        <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><path d="M10.68 13.31a16 16 0 0 0 3.41 2.6l1.27-1.27a2 2 0 0 1 2.11-.45 12.84 12.84 0 0 0 2.81.7 2 2 0 0 1 1.72 2v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07 19.42 19.42 0 0 1-3.33-2.67m-2.67-3.34a19.79 19.79 0 0 1-3.07-8.63A2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72 12.84 12.84 0 0 0 .7 2.81 2 2 0 0 1-.45 2.11L8.09 9.91"></path><line x1="23" y1="1" x2="1" y2="23"></line></svg>
                    </button>
                    
                    <button id="rp-mic-btn" onclick="toggleRoleplayMic()" class="btn" style="width:72px; height:72px; border-radius:50%; padding:0; display:flex; align-items:center; justify-content:center; background:linear-gradient(135deg, #3b82f6, #2563eb); color:white; border:none; box-shadow:0 8px 24px rgba(37, 99, 235, 0.35); transition:all 0.3s cubic-bezier(0.4,0,0.2,1);">
                        <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3z"></path><path d="M19 10v2a7 7 0 0 1-14 0v-2"></path><line x1="12" y1="19" x2="12" y2="23"></line><line x1="8" y1="23" x2="16" y2="23"></line></svg>
                    </button>
                    
                    <div style="width:52px; height:52px;"></div><!-- spacer for symmetry -->
                </div>

                <!-- Typed input: always available, and the only input when the mic is unavailable -->
                <form id="rp-text-form" class="rp-text-form" onsubmit="event.preventDefault(); submitRoleplayText();">
                    <input id="rp-text-input" class="form-input" autocomplete="off" placeholder="Or type what you would say to ${escHtml(l.name.split(' ')[0])}…" aria-label="Type your reply">
                    <button type="submit" class="btn btn-primary" id="rp-send-btn">${Icons.send} Send</button>
                </form>
                <div id="rp-mode-note" class="rp-mode-note"></div>
            </div>

            <!-- Right: Transcript -->
            <div class="roleplay-transcript-area" style="width:340px; flex-shrink:0; display:flex; flex-direction:column; background:linear-gradient(180deg, #ffffff 0%, #f8fafc 100%); border:1px solid var(--gray-200); border-radius:20px; box-shadow:0 4px 20px rgba(0,0,0,0.04); overflow:hidden;">
                <div style="padding:16px 20px; border-bottom:1px solid var(--gray-200); display:flex; justify-content:space-between; align-items:center;">
                    <div style="display:flex; align-items:center; gap:8px;">
                        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="var(--navy-700)" stroke-width="2"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"></path></svg>
                        <span style="font-weight:700; color:var(--navy-700); font-size:14px;">Live Transcript</span>
                    </div>
                    <div style="font-size:11px; color:var(--gray-400); display:flex; align-items:center; gap:5px;">
                        <span style="display:inline-block;width:6px;height:6px;background:var(--emerald);border-radius:50%;animation:pulse 2s infinite;"></span>
                        RECORDING
                    </div>
                </div>
                
                <div id="rp-transcript" style="flex-grow:1; overflow-y:auto; padding:16px; display:flex; flex-direction:column; gap:12px; background:#fafbfc;">
                    <div style="text-align:center; color:var(--gray-400); font-size:11px; padding:8px; background:var(--gray-100); border-radius:20px; margin:4px 20px;">Call Started · ${new Date().toLocaleTimeString('en-IN', {hour:'2-digit', minute:'2-digit'})}</div>
                </div>
            </div>
        </div>
    `;
    
    _roleplayState.currentDictation = "";
    
    // Start call timer
    if (_roleplayState.timerInterval) clearInterval(_roleplayState.timerInterval);
    _roleplayState.timerInterval = setInterval(() => {
        const elapsed = Math.floor((Date.now() - _roleplayState.callStartTime) / 1000);
        const mins = String(Math.floor(elapsed / 60)).padStart(2, '0');
        const secs = String(elapsed % 60).padStart(2, '0');
        const timerEl = document.getElementById('rp-call-timer');
        if (timerEl) timerEl.textContent = `${mins}:${secs}`;
    }, 1000);
    
    // Initialize Web Speech API
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (SpeechRecognition) {
        _roleplayState.recognition = new SpeechRecognition();
        _roleplayState.recognition.continuous = true; // Stay open during pauses
        _roleplayState.recognition.interimResults = true;
        _roleplayState.recognition.lang = 'en-IN';
        
        _roleplayState.recognition.onresult = function(event) {
            let finalTranscriptChunk = '';
            let interimTranscriptChunk = '';
            for (let i = event.resultIndex; i < event.results.length; ++i) {
                if (event.results[i].isFinal) {
                    finalTranscriptChunk += event.results[i][0].transcript;
                } else {
                    interimTranscriptChunk += event.results[i][0].transcript;
                }
            }
            if (interimTranscriptChunk) {
                const intEl = document.getElementById('rp-interim-text');
                if (intEl) intEl.innerText = `"${interimTranscriptChunk}"`;
            }
            if (finalTranscriptChunk) {
                _roleplayState.currentDictation = (_roleplayState.currentDictation || "") + " " + finalTranscriptChunk;
            }
            
            // Reset silence timer on every new word
            clearTimeout(_roleplayState.silenceTimer);
            _roleplayState.silenceTimer = setTimeout(() => {
                if (_roleplayState.isRecording) _roleplayState.recognition.stop();
            }, 2500); // 2.5 seconds of silence auto-sends
        };
        
        _roleplayState.recognition.onstart = function() {
            _roleplayState.isRecording = true;
            _roleplayState.currentDictation = "";
            updateMicUI();
            
            // Start initial timer
            clearTimeout(_roleplayState.silenceTimer);
            _roleplayState.silenceTimer = setTimeout(() => {
                if (_roleplayState.isRecording) _roleplayState.recognition.stop();
            }, 5000); // 5 seconds initial timeout if they say nothing
        };
        
        _roleplayState.recognition.onend = function() {
            _roleplayState.isRecording = false;
            clearTimeout(_roleplayState.silenceTimer);
            updateMicUI();
            const intEl = document.getElementById('rp-interim-text');
            if (intEl) intEl.innerText = "";
            
            const finalSpeech = (_roleplayState.currentDictation || "").trim();
            _roleplayState.currentDictation = "";
            
            if (finalSpeech) {
                sendRoleplayMessage(finalSpeech);
            }
        };
        
        _roleplayState.recognition.onerror = function(event) {
            _roleplayState.isRecording = false;
            updateMicUI();
            if (event.error === 'not-allowed' || event.error === 'service-not-allowed' || event.error === 'audio-capture') {
                disableRoleplayMic('Microphone access is blocked. Allow it in your browser settings, or type your replies below.');
            } else if (event.error === 'no-speech') {
                setRoleplayStatus("Didn't catch that. Tap the mic and speak again, or type below.", 'var(--amber)');
            } else if (event.error !== 'aborted') {
                setRoleplayStatus(`Voice input error (${event.error}). You can type your reply below.`, 'var(--rose)');
            }
        };
    } else {
        disableRoleplayMic("Voice input isn't supported in this browser (try Chrome or Edge). Type your replies below.");
    }
    const input = document.getElementById('rp-text-input');
    if (input) input.focus();
}

function setRoleplayStatus(text, color = 'var(--gray-400)') {
    const status = document.getElementById('rp-status-text');
    if (status) { status.innerText = text; status.style.color = color; }
}

function disableRoleplayMic(message) {
    _roleplayState.recognition = null;
    const btn = document.getElementById('rp-mic-btn');
    if (btn) btn.style.display = 'none';
    const note = document.getElementById('rp-mode-note');
    if (note) note.textContent = message;
    setRoleplayStatus('Type your reply below to talk to the customer.');
}

function setRoleplayBusy(busy) {
    const input = document.getElementById('rp-text-input');
    const send = document.getElementById('rp-send-btn');
    if (input) input.disabled = busy;
    if (send) send.disabled = busy;
    if (!busy && input) input.focus();
}

function submitRoleplayText() {
    const input = document.getElementById('rp-text-input');
    if (!input || !input.value.trim() || input.disabled) return;
    const text = input.value;
    input.value = '';
    sendRoleplayMessage(text);
}

function updateMicUI() {
    const btn = document.getElementById('rp-mic-btn');
    const status = document.getElementById('rp-status-text');
    if (!btn || !status) return;
    
    if (_roleplayState.isRecording) {
        btn.style.background = 'linear-gradient(135deg, #e11d48, #f43f5e)';
        btn.style.boxShadow = '0 8px 24px rgba(225, 29, 72, 0.35)';
        btn.style.animation = 'pulsate-mic 1.5s infinite';
        status.innerText = "Listening... speak now";
        status.style.color = 'var(--rose-600)';
    } else {
        btn.style.background = 'linear-gradient(135deg, #3b82f6, #2563eb)';
        btn.style.boxShadow = '0 8px 24px rgba(37, 99, 235, 0.35)';
        btn.style.animation = 'none';
        status.innerText = "Tap mic to speak";
        status.style.color = 'var(--gray-400)';
    }
}

function toggleRoleplayMic() {
    if (!_roleplayState.recognition) return;
    
    if (_roleplayState.isRecording) {
        _roleplayState.recognition.stop();
    } else {
        // Stop AI audio if user interrupts
        if (window._currentAudio) {
            window._currentAudio.pause();
            window._currentAudio = null;
        }
        if ('speechSynthesis' in window) window.speechSynthesis.cancel();
        const sw = document.getElementById('rp-soundwave');
        if (sw) sw.style.display = 'none';
        const avatar = document.getElementById('rp-avatar');
        if (avatar) avatar.style.animation = 'none';
        
        _roleplayState.recognition.start();
    }
}

const ROLEPLAY_MIN_WORDS = 100;

function countRoleplayAgentWords(history) {
    return (history || [])
        .filter(m => m.role === 'agent' || m.role === 'trainee')
        .reduce((sum, m) => sum + ((m.content || '').trim().split(/\s+/).filter(Boolean).length), 0);
}

function updateRoleplayWordBadge() {
    const el = document.getElementById('rp-word-count');
    if (!el) return;
    const words = countRoleplayAgentWords(_roleplayState.history);
    if (words >= ROLEPLAY_MIN_WORDS) {
        el.textContent = `${words} words · Ready for assessment`;
        el.style.color = '#059669';
        el.style.background = '#ecfdf5';
        el.style.borderColor = '#a7f3d0';
    } else {
        el.textContent = `${words} / ${ROLEPLAY_MIN_WORDS} words`;
        el.style.color = '#b45309';
        el.style.background = '#fffbeb';
        el.style.borderColor = '#fde68a';
    }
}

function appendMessageToTranscript(role, text, isStreaming = false) {
    _roleplayState.history.push({ role, content: text });
    updateRoleplayWordBadge();
    
    const isCustomer = role === 'customer';
    const name = isCustomer ? _roleplayState.lead.name.split(' ')[0] : 'You';
    const time = new Date().toLocaleTimeString('en-IN', {hour:'2-digit', minute:'2-digit'});
    
    const msgId = 'rp-msg-' + Date.now();
    const content = isStreaming ? '<span style="color:var(--gray-400); font-style:italic;">...</span>' : text;
    
    const msgHtml = `
        <div style="display:flex; gap:8px; ${isCustomer ? '' : 'flex-direction:row-reverse;'}">
            <div style="width:32px; height:32px; border-radius:50%; flex-shrink:0; display:flex; align-items:center; justify-content:center; font-size:12px; font-weight:700; ${isCustomer ? 'background:var(--blue-light); color:var(--blue);' : 'background:#ecfdf5; color:var(--emerald);'}">${isCustomer ? _roleplayState.lead.name.charAt(0) : 'You'}</div>
            <div style="flex:1; min-width:0;">
                <div style="display:flex; align-items:center; gap:6px; margin-bottom:3px; ${isCustomer ? '' : 'justify-content:flex-end;'}">
                    <span style="font-size:11px; font-weight:700; color:var(--navy-700);">${name}</span>
                    <span style="font-size:10px; color:var(--gray-400);">${time}</span>
                </div>
                <div id="${msgId}" style="background:${isCustomer ? 'white' : 'var(--blue)'}; color:${isCustomer ? 'var(--navy-700)' : 'white'}; border-radius:${isCustomer ? '4px 14px 14px 14px' : '14px 4px 14px 14px'}; padding:10px 14px; font-size:13px; line-height:1.55; ${isCustomer ? 'border:1px solid var(--gray-200);' : ''} box-shadow:0 1px 3px rgba(0,0,0,0.04); min-height:40px;">
                    ${content}
                </div>
            </div>
        </div>
    `;
    
    const container = document.getElementById('rp-transcript');
    if (container) {
        container.insertAdjacentHTML('beforeend', msgHtml);
        container.scrollTop = container.scrollHeight;
    }
    
    return msgId;
}

async function triggerAICustomerTurn() {
    const status = document.getElementById('rp-status-text');
    const name = _roleplayState.lead.name.split(' ')[0];
    if (status) {
        status.innerText = `${name} is thinking... (running local inference)`;
        status.style.color = 'var(--amber)';
    }
    
    setRoleplayBusy(true);
    try {
        let customerMsg = '';
        if (_roleplayState.sessionId) {
            const traineeMsg = [..._roleplayState.history].reverse().find(m => m.role === 'trainee' || m.role === 'agent');
            const res = await api(`/roleplay/sessions/${_roleplayState.sessionId}/message`, {
                method: 'POST',
                body: JSON.stringify({ content: traineeMsg ? traineeMsg.content : '' })
            });
            customerMsg = (res.reply || '').trim() || 'I see, please go ahead.';
        } else {
            const payload = { message_history: _roleplayState.history };
            const res = await api(`/leads/${_roleplayState.lead.id}/chat`, {
                method: 'POST',
                body: JSON.stringify(payload)
            });
            customerMsg = (res.response || '').trim() || 'Sorry, can you repeat that?';
            if (res.source === 'offline') {
                const note = document.getElementById('rp-mode-note');
                if (note && !note.textContent) note.textContent = "AI customer is offline. You're practising with a scripted customer built from this lead's profile.";
            }
        }
        // Pass true to indicate streaming so it places a placeholder
        const msgId = appendMessageToTranscript('customer', customerMsg, true);
        
        if (status) {
            status.innerText = `${name} is speaking...`;
            status.style.color = 'var(--blue)';
        }
        
        // Show soundwave
        const sw = document.getElementById('rp-soundwave');
        if (sw) sw.style.display = 'flex';
        
        // Speak the message and pass msgId for synced reveal
        await speakText(customerMsg, _roleplayState.lead, msgId);

    } catch(e) {
        setRoleplayStatus("Couldn't reach the customer. Send your message again.", 'var(--rose)');
        console.error(e);
    } finally {
        setRoleplayBusy(false);
    }
}

function isFemaleLeadName(name) {
    const lower = (name || '').toLowerCase();
    const first = lower.split(' ')[0];
    if (/ (devi|kaur|bai|begum|khatoon|bibi)$/.test(lower)) return true;
    if (/^(krishna|aditya|chaitanya|surya|raja|ravi|hari|shiva|ali|bhaskar|kartik)$/.test(first)) return false;
    return /(a|ee|ita|iya|ina|ika|ati|ali|ani|devi|preet|jyoti)$/.test(first);
}

function revealCustomerText(msgElementId, text) {
    const el = msgElementId && document.getElementById(msgElementId);
    if (el) el.innerText = text;
    const scroll = document.getElementById('rp-transcript');
    if (scroll) scroll.scrollTop = scroll.scrollHeight;
}

function finishCustomerSpeech(msgElementId, text) {
    revealCustomerText(msgElementId, text);
    resetAvatarState();
}

// Browser text-to-speech, used when the server voice is unavailable
function speakWithBrowserVoice(text, female, msgElementId) {
    return new Promise(resolve => {
        revealCustomerText(msgElementId, text);
        if (!('speechSynthesis' in window)) { resetAvatarState(); return resolve(); }
        const utter = new SpeechSynthesisUtterance(text);
        const voices = _roleplayState.voices.length ? _roleplayState.voices : window.speechSynthesis.getVoices();
        const indian = voices.filter(v => /en[-_]IN/i.test(v.lang));
        const pool = indian.length ? indian : voices.filter(v => /^en/i.test(v.lang));
        utter.voice = pool.find(v => female ? /female|heera|neerja|zira|samantha/i.test(v.name) : /male|ravi|prabhat|david/i.test(v.name)) || pool[0] || null;
        utter.lang = utter.voice ? utter.voice.lang : 'en-IN';
        utter.rate = 1.02;
        utter.onend = utter.onerror = () => { resetAvatarState(); resolve(); };
        if ('speechSynthesis' in window) window.speechSynthesis.cancel();
        window.speechSynthesis.speak(utter);
    });
}

async function speakText(text, lead, msgElementId = null) {
    if (window._currentAudio) window._currentAudio.pause();
    const female = isFemaleLeadName(lead.name);
    const avatar = document.getElementById('rp-avatar');
    if (avatar) avatar.style.animation = 'avatar-pop 1.5s infinite';

    let audioUrl = null;
    try {
        const res = await api('/tts', {
            method: 'POST',
            body: JSON.stringify({ text, voice: female ? 'en-IN-NeerjaNeural' : 'en-IN-PrabhatNeural' })
        });
        audioUrl = res.audio_url;
    } catch (e) {
        console.warn('Server TTS unavailable, using browser voice:', e.message);
    }
    if (!audioUrl) return speakWithBrowserVoice(text, female, msgElementId);

    const audio = new Audio(audioUrl);
    window._currentAudio = audio;
    const words = text.split(' ');
    const msgContainer = msgElementId && document.getElementById(msgElementId);
    if (msgContainer) msgContainer.innerText = '';
    audio.ontimeupdate = () => {
        if (!audio.duration || !msgContainer) return;
        msgContainer.innerText = words.slice(0, Math.ceil((audio.currentTime / audio.duration) * words.length)).join(' ');
    };
    return new Promise(resolve => {
        audio.onended = () => { finishCustomerSpeech(msgElementId, text); resolve(); };
        audio.onerror = () => { speakWithBrowserVoice(text, female, msgElementId).then(resolve); };
        audio.play().catch(() => {
            // Autoplay blocked or decode failure: show the text and use the browser voice
            speakWithBrowserVoice(text, female, msgElementId).then(resolve);
        });
    });
}

function resetAvatarState() {
    const avatar = document.getElementById('rp-avatar');
    if (avatar) avatar.style.animation = 'none';
    setRoleplayStatus(_roleplayState.recognition ? 'Your turn · Tap the mic or type below' : 'Your turn · Type your reply below');
    const sw = document.getElementById('rp-soundwave');
    if (sw) sw.style.display = 'none';
}

async function sendRoleplayMessage(text) {
    text = text.trim();
    if (!text) return;
    
    if (_roleplayState.isRecording) {
        _roleplayState.recognition.stop();
    }
    if (window._currentAudio) {
        window._currentAudio.pause();
        window._currentAudio = null;
    }
    if ('speechSynthesis' in window) window.speechSynthesis.cancel();
    
    appendMessageToTranscript('agent', text);
    
    await triggerAICustomerTurn();
}

async function endRoleplay() {
    // Stop everything
    if (window._currentAudio) {
        window._currentAudio.pause();
        window._currentAudio = null;
    }
    if ('speechSynthesis' in window) window.speechSynthesis.cancel();
    if (_roleplayState.recognition && _roleplayState.isRecording) {
        _roleplayState.recognition.stop();
    }
    if (_roleplayState.timerInterval) {
        clearInterval(_roleplayState.timerInterval);
    }
    
    const callDuration = Math.floor((Date.now() - _roleplayState.callStartTime) / 1000);
    const mins = Math.floor(callDuration / 60);
    const secs = callDuration % 60;
    const agentWords = countRoleplayAgentWords(_roleplayState.history);

    if (agentWords < ROLEPLAY_MIN_WORDS) {
        renderRoleplayInsufficientData(agentWords, callDuration);
        return;
    }
    
    $('#main-content').innerHTML = `
        <div style="display:flex; flex-direction:column; align-items:center; justify-content:center; padding:80px 20px; gap:24px;">
            <div class="spinner" style="width:48px; height:48px;"></div>
            <div style="font-size:20px; font-weight:700; color:var(--navy-700);">Analyzing Your Performance</div>
            <div style="font-size:14px; color:var(--gray-500);">Our AI coach is reviewing your ${mins}m ${secs}s call with ${_roleplayState.lead.name}...</div>
            <div style="display:flex; gap:32px; margin-top:8px;">
                <div style="text-align:center;">
                    <div style="font-size:24px; font-weight:800; color:var(--blue);">${_roleplayState.history.filter(m => m.role === 'agent').length}</div>
                    <div style="font-size:11px; color:var(--gray-400); text-transform:uppercase; letter-spacing:1px;">Your Messages</div>
                </div>
                <div style="text-align:center;">
                    <div style="font-size:24px; font-weight:800; color:var(--amber);">${_roleplayState.history.filter(m => m.role === 'customer').length}</div>
                    <div style="font-size:11px; color:var(--gray-400); text-transform:uppercase; letter-spacing:1px;">Customer Replies</div>
                </div>
            </div>
        </div>
    `;
    
    try {
        if (_roleplayState.sessionId) {
            const res = await api(`/roleplay/sessions/${_roleplayState.sessionId}/end`, {
                method: 'POST',
                body: JSON.stringify({ duration_seconds: callDuration })
            });
            renderRoleplayResults(res.report, callDuration);
            return;
        }

        const payload = {
            user_id: App.user.id,
            message_history: _roleplayState.history
        };
        
        const res = await api(`/leads/${_roleplayState.lead.id}/evaluate`, {
            method: 'POST',
            body: JSON.stringify(payload)
        });
        
        renderRoleplayResults(res, callDuration);
        
    } catch(e) {
        toast('Failed to evaluate roleplay: ' + e.message, 'error');
        renderLeadPractice();
    }
}

function renderRoleplayInsufficientData(agentWords, callDuration) {
    const mins = Math.floor((callDuration || 0) / 60);
    const secs = (callDuration || 0) % 60;
    const pct = Math.min(100, Math.round((agentWords / ROLEPLAY_MIN_WORDS) * 100));
    const isScenario = Boolean(_roleplayState.sessionId);
    const scenarioId = _roleplayState.scenario ? _roleplayState.scenario.id : null;
    const backAction = isScenario ? 'renderRoleplayPortal()' : 'renderLeadPractice()';
    const backLabel = isScenario ? 'Back to Roleplay' : 'Back to Lead Practice';
    const retryAction = (isScenario && scenarioId) ? `startScenarioRoleplaySession(${scenarioId})` : 'startRandomRoleplay()';

    $('#main-content').innerHTML = `
        <div class="card" style="max-width:600px;margin:48px auto;text-align:center;padding:48px 36px;">
            <div style="width:64px;height:64px;border-radius:50%;background:#fffbeb;color:#d97706;border:1px solid #fde68a;display:flex;align-items:center;justify-content:center;margin:0 auto 20px;">
                ${Icons.warning}
            </div>
            <div style="font-size:22px;font-weight:800;color:var(--navy-700);margin-bottom:8px;">Insufficient data for assessment</div>
            <div style="font-size:14px;color:var(--gray-500);line-height:1.6;margin-bottom:24px;">
                You spoke <strong>${agentWords}</strong> word${agentWords === 1 ? '' : 's'} during this ${mins}m ${secs}s roleplay.
                A minimum of <strong>${ROLEPLAY_MIN_WORDS} words</strong> is required for AI assessment.
            </div>
            <div style="max-width:340px;margin:0 auto 28px;text-align:left;">
                <div style="display:flex;justify-content:space-between;font-size:12px;font-weight:600;color:var(--gray-600);margin-bottom:6px;">
                    <span>Words spoken</span>
                    <span>${agentWords} / ${ROLEPLAY_MIN_WORDS}</span>
                </div>
                <div style="height:8px;background:var(--gray-100);border-radius:999px;overflow:hidden;">
                    <div style="height:100%;width:${pct}%;background:#f59e0b;border-radius:999px;"></div>
                </div>
            </div>
            <div style="display:flex;justify-content:center;gap:12px;flex-wrap:wrap;">
                <button class="btn btn-secondary" onclick="${backAction}">${backLabel}</button>
                <button class="btn btn-primary" onclick="${retryAction}">Try Again</button>
            </div>
        </div>
    `;
}

function renderRoleplayResults(res, callDuration) {
    if (typeof renderRoleplayResultsDashboard === 'function' && (res.empathy_breakdown || res.overall_score !== undefined)) {
        return renderRoleplayResultsDashboard(res, callDuration);
    }
    const verdictColor = res.customer_verdict === 'Will Buy' ? 'var(--emerald)' : (res.customer_verdict === 'Maybe' ? 'var(--amber)' : 'var(--rose)');
    const verdictBg = res.customer_verdict === 'Will Buy' ? 'var(--emerald-light)' : (res.customer_verdict === 'Maybe' ? 'var(--amber-light)' : 'var(--rose-light)');
    const verdictLabel = res.customer_verdict || 'Outcome';
    const overallGrade = res.score_percent >= 80 ? 'A' : res.score_percent >= 60 ? 'B' : res.score_percent >= 40 ? 'C' : 'D';
    const gradeColor = res.score_percent >= 80 ? '#10b981' : res.score_percent >= 60 ? '#3b82f6' : res.score_percent >= 40 ? '#f59e0b' : '#ef4444';
    const mins = Math.floor((callDuration || 0) / 60);
    const secs = (callDuration || 0) % 60;
    
    function scoreBar(label, score, color) {
        return `
            <div style="margin-bottom:20px;">
                <div style="display:flex; justify-content:space-between; margin-bottom:6px;">
                    <span style="font-size:13px; font-weight:600; color:var(--navy-700);">${label}</span>
                    <span style="font-size:13px; font-weight:800; color:${color};">${score}/100</span>
                </div>
                <div style="height:8px; background:var(--gray-100); border-radius:4px; overflow:hidden;">
                    <div style="height:100%; width:${score}%; background:${color}; border-radius:4px; transition:width 1s ease;"></div>
                </div>
            </div>`;
    }
    
    $('#main-content').innerHTML = `
        <div style="max-width:860px; margin:32px auto; padding:0 20px;">
            <!-- Header -->
            <div style="background:linear-gradient(135deg, #1e293b, #334155); border-radius:20px; padding:32px; margin-bottom:20px; display:flex; justify-content:space-between; align-items:center; color:white;">
                <div>
                    <div style="font-size:13px; text-transform:uppercase; letter-spacing:2px; opacity:0.6; margin-bottom:6px;">Call Performance Report</div>
                    <div style="font-size:24px; font-weight:800;">Roleplay with ${_roleplayState.lead.name}</div>
                    <div style="font-size:13px; opacity:0.5; margin-top:4px;">Duration: ${mins}m ${secs}s · ${_roleplayState.history.length} total exchanges</div>
                </div>
                <div style="text-align:center;">
                    <div style="width:80px; height:80px; border-radius:50%; background:rgba(255,255,255,0.1); border:3px solid ${gradeColor}; display:flex; align-items:center; justify-content:center; flex-direction:column;">
                        <div style="font-size:28px; font-weight:900; color:${gradeColor};">${overallGrade}</div>
                    </div>
                    <div style="font-size:12px; opacity:0.5; margin-top:6px;">${res.score_percent}% Overall</div>
                </div>
            </div>
            
            <!-- Score Cards Row -->
            <div style="display:grid; grid-template-columns:1fr 1fr; gap:16px; margin-bottom:20px;">
                <!-- Customer Verdict -->
                <div style="background:${verdictBg}; border:1px solid ${verdictColor}22; border-radius:16px; padding:24px; text-align:center;">
                    <div style="font-size:32px; margin-bottom:8px;">${verdictIcon}</div>
                    <div style="font-size:10px; text-transform:uppercase; letter-spacing:1.5px; color:var(--gray-500); margin-bottom:4px;">Customer Verdict</div>
                    <div style="font-size:22px; font-weight:800; color:${verdictColor};">${res.customer_verdict}</div>
                    <div style="font-size:12px; color:var(--gray-400); margin-top:4px;">Buy Likelihood: ${res.likelihood_percentage}%</div>
                </div>
                
                <!-- Skill Breakdown -->
                <div style="background:white; border:1px solid var(--gray-200); border-radius:16px; padding:24px;">
                    <div style="font-size:10px; text-transform:uppercase; letter-spacing:1.5px; color:var(--gray-400); margin-bottom:16px; font-weight:700;">Skill Breakdown</div>
                    ${scoreBar('Empathy & Rapport', res.empathy, '#8b5cf6')}
                    ${scoreBar('Persuasion & Objection Handling', res.persuasion, '#3b82f6')}
                    ${scoreBar('Product Knowledge', res.product_knowledge, '#10b981')}
                </div>
            </div>
            
            <!-- AI Coach Feedback -->
            <div style="background:white; border:1px solid var(--gray-200); border-radius:16px; padding:24px; margin-bottom:20px;">
                <div style="display:flex; align-items:center; gap:8px; margin-bottom:16px;">
                    <div style="width:36px; height:36px; border-radius:10px; background:linear-gradient(135deg, #3b82f6, #8b5cf6); display:flex; align-items:center; justify-content:center;">
                        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="2"><path d="M12 20h9"></path><path d="M16.5 3.5a2.121 2.121 0 0 1 3 3L7 19l-4 1 1-4L16.5 3.5z"></path></svg>
                    </div>
                    <div>
                        <div style="font-size:14px; font-weight:700; color:var(--navy-700);">AI Coach Feedback</div>
                        <div style="font-size:11px; color:var(--gray-400);">Personalized improvement insights</div>
                    </div>
                </div>
                <div style="font-size:14px; line-height:1.7; color:#475569; white-space:pre-wrap;">
${escHtml(res.feedback)}
                </div>
                ${res.scored_by === 'offline' ? `<div class="rp-offline-note">${Icons.info} The AI coach was unavailable, so this call was scored from transcript signals (questions asked, empathy, product and closing language).</div>` : ''}
            </div>

            ${res.highlights && (res.highlights.strongest || res.highlights.weakest) ? `
            <div class="rp-highlights">
                ${res.highlights.strongest ? `<div class="rp-highlight good"><div class="rp-highlight-label">Strongest moment</div><div>“${escHtml(res.highlights.strongest)}”</div></div>` : ''}
                ${res.highlights.weakest && res.highlights.weakest !== res.highlights.strongest ? `<div class="rp-highlight weak"><div class="rp-highlight-label">Needs work</div><div>“${escHtml(res.highlights.weakest)}”</div></div>` : ''}
            </div>` : ''}

            <!-- Call Transcript & Coaching -->
            ${(() => {
                let html = '<div style="margin-bottom:24px; border:1px solid var(--gray-200); border-radius:16px; background:white; overflow:hidden;">';
                html += '<div style="background:var(--gray-50); padding:16px 24px; border-bottom:1px solid var(--gray-200); font-weight:700; color:var(--navy-700); display:flex; align-items:center; gap:8px;"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"></path></svg> Call Transcript & Coaching</div>';
                html += '<div style="padding:24px; display:flex; flex-direction:column; gap:16px;">';
                const suggestions = res.suggested_responses || [];
                let agentIndex = 0;
                _roleplayState.history.forEach((msg) => {
                    const isCust = msg.role !== 'agent';
                    const align = isCust ? 'flex-start' : 'flex-end';
                    const bg = isCust ? '#f1f5f9' : '#eff6ff';
                    const color = isCust ? '#334155' : '#1e40af';
                    html += `<div style="display:flex; flex-direction:column; align-items:${align}; width:100%;">`;
                    html += `<div style="background:${bg}; color:${color}; padding:12px 16px; border-radius:12px; max-width:85%; font-size:14px; line-height:1.5; border:1px solid ${isCust ? '#e2e8f0' : '#bfdbfe'};"><b>${isCust ? _roleplayState.lead.name : 'You'}:</b> ${msg.content}</div>`;
                    if (!isCust && suggestions[agentIndex]) {
                        const sug = suggestions[agentIndex];
                        html += `<div style="margin-top:8px; background:#fffbeb; border:1px solid #fcd34d; border-radius:8px; padding:12px; max-width:85%; font-size:13px; text-align:left; align-self:flex-end;">
                            <div style="font-weight:700; color:#b45309; margin-bottom:4px; display:flex; align-items:center; gap:4px;">Suggested Better Response</div>
                            <div style="color:#92400e; margin-bottom:6px; font-style:italic;">"${sug.suggested_better_text}"</div>
                            <div style="font-size:12px; color:#b45309; opacity:0.9;"><b>Why:</b> ${sug.reason}</div>
                        </div>`;
                        agentIndex++;
                    }
                    html += `</div>`;
                });
                html += '</div></div>';
                return html;
            })()}

            
            <!-- Footer Actions -->
            <div style="display:flex; justify-content:space-between; align-items:center;">
                <button class="btn btn-secondary" onclick="renderLeadPractice()" style="display:flex; align-items:center; gap:6px;">
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M19 12H5m7-7-7 7 7 7"/></svg>
                    Back to Leads
                </button>
                <button class="btn btn-primary" onclick="startRandomRoleplay()" style="display:flex; align-items:center; gap:6px;">
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M1 4v6h6M23 20v-6h-6"/><path d="M20.49 9A9 9 0 0 0 5.64 5.64L1 10m22 4-4.64 4.36A9 9 0 0 1 3.51 15"/></svg>
                    Practice Again
                </button>
            </div>
        </div>
    `;
}async function showLeadGuidance(leadId) {
  openModal(`
    <div class="modal-head">
      <div class="modal-title" style="display:flex;align-items:center;gap:8px">
        <span style="width:20px;height:20px;display:inline-flex;color:var(--amber)">${Icons.bulb}</span>
        <span>AI Lead Guidance</span>
      </div>
      <button class="modal-close" onclick="closeModal()">×</button>
    </div>
    <div class="modal-body"><div style="text-align:center;padding:30px"><div class="spinner"></div><p style="margin-top:12px;color:var(--gray-500)">Analyzing lead profile…</p></div></div>`, { size: 'lg' });
  try {
    const res = await api(`/leads/${leadId}/guidance`);
    const g = res.guidance || {};
    const lead = res.lead || {};
    const comm = g.how_to_communicate || {};
    const modal = $('.modal');
    if (!modal) return;
    modal.querySelector('.modal-body').innerHTML = `
      <div style="display:flex;flex-direction:column;gap:24px;padding:8px 4px;background:#fcfcfd;">
        
        <!-- Executive Summary -->
        ${g.lead_analysis ? `
          <div style="background: linear-gradient(135deg, #fffbeb 0%, #fef3c7 100%); border: 1px solid #fde68a; border-radius: 16px; padding: 24px; box-shadow: 0 4px 12px rgba(245, 158, 11, 0.05);">
            <div style="font-weight: 800; font-size: 15px; color: #b45309; margin-bottom: 12px; display: flex; align-items: center; gap: 8px;">
              <span style="width: 22px; height: 22px; display: inline-flex;">${Icons.bulb}</span>
              AI Executive Analysis
            </div>
            <div style="font-size: 14px; line-height: 1.6; color: #78350f; white-space: pre-wrap;">${g.lead_analysis}</div>
          </div>
        ` : ''}

        <!-- Main Content Stack -->
        <div style="display: flex; flex-direction: column; gap: 20px;">
          
          <!-- Communication Playbook -->
          ${comm.tone ? `
            <div style="background: #ffffff; border: 1px solid #e2e8f0; border-radius: 16px; padding: 24px; box-shadow: 0 4px 12px rgba(0,0,0,0.03);">
              <div style="font-weight: 800; font-size: 14.5px; color: #0f172a; margin-bottom: 20px; display: flex; align-items: center; gap: 8px;">
                <span style="width: 20px; height: 20px; color: #3b82f6; display: inline-flex;">${Icons.chat}</span>
                Communication Playbook
              </div>
              
              <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 24px; align-items: start;">
                
                <div style="background: #ffffff; border: 1px solid #e2e8f0; padding: 16px 20px; border-radius: 12px; border-left: 4px solid #3b82f6; box-shadow: 0 2px 4px rgba(0,0,0,0.02);">
                  <div style="font-size: 11px; text-transform: uppercase; letter-spacing: 0.5px; font-weight: 700; color: #64748b; margin-bottom: 6px;">Recommended Tone</div>
                  <div style="font-size: 13.5px; font-weight: 600; color: #1e293b;">${comm.tone}</div>
                </div>
                
                ${comm.opening ? `
                <div style="background: #ffffff; border: 1px solid #e2e8f0; padding: 16px 20px; border-radius: 12px; border-left: 4px solid #10b981; box-shadow: 0 2px 4px rgba(0,0,0,0.02);">
                  <div style="font-size: 11px; text-transform: uppercase; letter-spacing: 0.5px; font-weight: 700; color: #64748b; margin-bottom: 6px;">Best Opening Line</div>
                  <div style="font-size: 13.5px; font-style: italic; color: #1e293b; line-height: 1.5;">"${comm.opening}"</div>
                </div>` : '<div></div>'}
                
                ${comm.objection_tips && comm.objection_tips.length ? `
                <div style="background: #fff1f2; border: 1px solid #ffe4e6; padding: 20px; border-radius: 16px;">
                  <div style="font-size: 12px; text-transform: uppercase; letter-spacing: 0.5px; font-weight: 800; color: #9f1239; margin-bottom: 14px; display: flex; align-items: center; gap: 8px;">
                    Handling Objections
                  </div>
                  <ul style="list-style: none; padding: 0; margin: 0; display: flex; flex-direction: column; gap: 12px;">
                    ${comm.objection_tips.map(t => `<li style="font-size: 13px; color: #881337; display: flex; align-items: flex-start; gap: 8px; line-height: 1.5;"><span style="color: #e11d48; font-weight: 900; margin-top: -1px; font-size: 14px;">•</span> <span>${t}</span></li>`).join('')}
                  </ul>
                </div>` : '<div></div>'}
                
                ${comm.conversation_starters && comm.conversation_starters.length ? `
                <div style="background: #f0f9ff; border: 1px solid #e0f2fe; padding: 20px; border-radius: 16px;">
                  <div style="font-size: 12px; text-transform: uppercase; letter-spacing: 0.5px; font-weight: 800; color: #075985; margin-bottom: 14px; display: flex; align-items: center; gap: 8px;">
                    Conversation Starters
                  </div>
                  <ul style="list-style: none; padding: 0; margin: 0; display: flex; flex-direction: column; gap: 12px;">
                    ${comm.conversation_starters.map(s => `<li style="font-size: 13px; color: #0c4a6e; display: flex; align-items: flex-start; gap: 8px; line-height: 1.5;"><span style="color: #0ea5e9; font-weight: 900; margin-top: -2px; font-size: 16px;">•</span> <span>${s}</span></li>`).join('')}
                  </ul>
                </div>` : '<div></div>'}
                
              </div>
            </div>
          ` : ''}

          <!-- Recommended Products -->
          ${(g.recommended_policies||[]).length ? `
            <div style="background: #ffffff; border: 1px solid #e2e8f0; border-radius: 16px; padding: 24px; box-shadow: 0 4px 12px rgba(0,0,0,0.03);">
              <div style="font-weight: 800; font-size: 14.5px; color: #0f172a; margin-bottom: 20px; display: flex; align-items: center; gap: 8px;">
                <span style="width: 20px; height: 20px; color: #8b5cf6; display: inline-flex;">${Icons.trophy}</span>
                Product Match
              </div>
              <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(250px, 1fr)); gap: 16px;">
                ${g.recommended_policies.map(p => `
                  <div style="background: #f5f3ff; border: 1px solid #ede9fe; border-radius: 12px; padding: 16px; position: relative; overflow: hidden; transition: transform 0.2s;">
                    <div style="position: absolute; top: 0; left: 0; width: 4px; height: 100%; background: #8b5cf6;"></div>
                    <div style="font-weight: 800; font-size: 13.5px; color: #5b21b6; margin-bottom: 6px;">${p.product}</div>
                    <div style="font-size: 12.5px; color: #6d28d9; line-height: 1.55;">${p.reason}</div>
                  </div>
                `).join('')}
              </div>
            </div>
          ` : ''}

        </div>

        <!-- Conversion Roadmap -->
        ${(g.success_milestones||[]).length ? `
          <div style="background: #ffffff; border: 1px solid #e2e8f0; border-radius: 16px; padding: 28px; box-shadow: 0 4px 12px rgba(0,0,0,0.03);">
            <div style="font-weight: 800; font-size: 14.5px; color: #0f172a; margin-bottom: 24px; display: flex; align-items: center; gap: 8px;">
              <span style="width: 20px; height: 20px; color: #10b981; display: inline-flex;">${Icons.map}</span>
              Call Roadmap
            </div>
            <div style="display: flex; flex-direction: column; gap: 20px; position: relative;">
              <!-- Vertical Line -->
              <div style="position: absolute; left: 15px; top: 10px; bottom: 10px; width: 2px; background: #e2e8f0; z-index: 0;"></div>
              
              ${g.success_milestones.map((m, i) => `
                <div style="display: flex; gap: 16px; align-items: flex-start; position: relative; z-index: 1;">
                  <div style="width: 32px; height: 32px; border-radius: 50%; background: ${i === 0 ? '#10b981' : i === g.success_milestones.length - 1 ? '#3b82f6' : '#ffffff'}; border: 2px solid ${i === 0 ? '#10b981' : i === g.success_milestones.length - 1 ? '#3b82f6' : '#cbd5e1'}; color: ${i === 0 || i === g.success_milestones.length - 1 ? 'white' : '#64748b'}; display: flex; align-items: center; justify-content: center; font-size: 12px; font-weight: 800; flex-shrink: 0; box-shadow: 0 0 0 6px #ffffff;">${i+1}</div>
                  <div style="background: #f8fafc; border: 1px solid #f1f5f9; padding: 14px 18px; border-radius: 12px; width: 100%;">
                    <div style="font-size: 12.5px; font-weight: 800; color: #334155; margin-bottom: 6px;">${m.step}</div>
                    <div style="font-size: 13px; color: #475569; line-height: 1.5;">${m.target}</div>
                  </div>
                </div>
              `).join('')}
            </div>
          </div>
        ` : ''}

      </div>`;
  } catch(e) {
    toast('Could not load guidance: ' + e.message, 'error');
    closeModal();
  }
}

// ── Login Page ────────────────────────────────────────────
function renderLogin() {
  $('#app').innerHTML = `
    <div class="login-page">
      <div class="login-split-left">
        <div class="login-hero-content">
          <div style="width: 48px; height: 6px; background: var(--amber); margin-bottom: 24px; border-radius: 4px;"></div>
          <h1>Sales Training Portal</h1>
          <p>Master your product knowledge, handle objections with confidence, and boost your engagement quality using our interactive AI trainer.</p>
        </div>
        <div class="hero-footer">© ${new Date().getFullYear()} Canara HSBC Life Insurance. All rights reserved.</div>
      </div>
      <div class="login-split-right">
        <div class="login-form-container">
          <div class="login-brand-top" style="margin-bottom: 50px; justify-content: center;">
            <img src="/logo.png" alt="Canara HSBC Life Insurance" style="width: 340px; max-width: 100%; object-fit: contain;" onerror="this.style.display='none'">
          </div>

          <div style="margin-bottom: 32px;">
            <h2 style="font-size: 28px; font-weight: 800; color: var(--navy); margin-bottom: 8px;">Welcome Back!</h2>
            <p style="color: var(--gray-500); font-size: 14px;">Please enter your credentials to access your dashboard.</p>
          </div>

          <form id="login-form">
            <input type="email" class="login-input-line" id="login-email" placeholder="Email address" required autocomplete="email">
            <input type="password" class="login-input-line" id="login-password" placeholder="Password" required autocomplete="current-password">
            <div id="login-error" class="form-error" style="margin-bottom:24px; font-weight: 500;"></div>
            <button type="submit" class="btn btn-primary btn-lg btn-full" id="login-btn" style="height: 48px; font-size: 16px; border-radius: 8px;">Login Now</button>
          </form>
        </div>
      </div>
    </div>`;

  $('#login-form').addEventListener('submit', e => {
    e.preventDefault();
    login($('#login-email').value, $('#login-password').value);
  });
}

// ── Floating Chat FAB ─────────────────────────────────────
function renderChatFab() {
  let root = $('#chat-root');
  if (!root) { root = el('div', ''); root.id = 'chat-root'; document.body.appendChild(root); }
  
  if (!App.user || App.user.role !== 'sales' || App.quiz) {
    root.innerHTML = '';
    return;
  }
  
  App.chatMessages = [{ role: 'bot', text: 'Hello! I\'m your AI sales training coach. Ask me anything about life insurance products, sales techniques, or compliance.' }];

  root.innerHTML = `
    <button class="chat-fab" onclick="toggleChat()" title="AI Training Coach">${Icons.chat}</button>
    <div class="chat-panel" id="chat-panel" style="display:none">
      <div class="chat-panel-head">
        <div class="chat-panel-title"><div class="chat-online-dot"></div> AI Coach</div>
        <button onclick="toggleChat()" style="background:rgba(255,255,255,0.1);border:none;border-radius:var(--r-sm);color:white;width:28px;height:28px;cursor:pointer;display:flex;align-items:center;justify-content:center;font-size:16px">×</button>
      </div>
      <div class="chat-messages" id="chat-messages">
        <div class="chat-msg bot">Hello! I'm your AI sales training coach. Ask me anything about life insurance products, sales techniques, or compliance.</div>
      </div>
      <div class="chat-input-row">
        <input class="chat-input" id="chat-input" placeholder="Ask a training question…" onkeydown="if(event.key==='Enter')sendChat()">
        <button class="chat-send-btn" onclick="sendChat()">${Icons.send}</button>
      </div>
    </div>`;
}

function toggleChat() {
  const panel = $('#chat-panel');
  if (!panel) return;
  App.chatOpen = !App.chatOpen;
  panel.style.display = App.chatOpen ? 'flex' : 'none';
  if (App.chatOpen) { setTimeout(() => { const inp = $('#chat-input'); if (inp) inp.focus(); }, 100); }
}

async function sendChat() {
  const input = $('#chat-input');
  if (!input || !input.value.trim()) return;
  const msg = input.value.trim();
  input.value = '';

  const msgs = $('#chat-messages');
  if (!msgs) return;
  msgs.innerHTML += `<div class="chat-msg user">${escHtml(msg)}</div>`;
  msgs.innerHTML += `<div class="chat-msg bot" id="chat-thinking"><span class="spinner spinner-sm"></span> Thinking…</div>`;
  msgs.scrollTop = msgs.scrollHeight;

  try {
    let ctx = `Channel: ${App.user?.channel || 'HSBC'}`;
    if (App.user && App.data && App.data.attempts) {
      const userAttempts = App.data.attempts.filter(a => a.user_id === App.user.id);
      const passed = userAttempts.filter(a => attemptPassed(a)).length;
      const bestScore = userAttempts.length ? Math.max(...userAttempts.map(a => a.score_percent)) : 0;
      let phaseData = '';
      try {
        const phases = await api(`/users/${App.user.id}/phases`);
        phaseData = ` Videos Watched: ${phases.phase1.watched} out of ${phases.phase1.total}.`;
      } catch(e) {}
      ctx = `User Name: ${App.user.name}, Channel: ${App.user.channel || 'HSBC'}. User Stats: Total Tests Attempted: ${userAttempts.length}, Tests Passed: ${passed}, Best Score: ${bestScore}%.${phaseData} Act as a personalized coach for this specific user. Answer their questions utilizing their stats when relevant.`;
    }
    const res = await api('/ai/chat', { method: 'POST', body: JSON.stringify({ user_id: App.user?.id, message: msg, context: ctx }) });
    const thinking = $('#chat-thinking');
    if (thinking) thinking.outerHTML = `<div class="chat-msg bot" style="line-height:1.6;font-size:13.5px">${parseMd(res.response || 'No response')}</div>`;
  } catch(e) {
    const thinking = $('#chat-thinking');
    if (thinking) thinking.outerHTML = `<div class="chat-msg bot" style="color:var(--rose)">Error: ${e.message}</div>`;
  }
  msgs.scrollTop = msgs.scrollHeight;
}

// ── Utilities ─────────────────────────────────────────────
function fmtDate(dt) {
  if (!dt) return '—';
  return new Date(dt).toLocaleDateString('en-IN', { day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' });
}

function escQ(str) {
  return String(str || '').replace(/'/g, "\\'").replace(/"/g, '&quot;');
}

function escHtml(str) {
  return String(str ?? '').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;').replace(/'/g,'&#39;');
}

function parseMd(str) {
  let html = escHtml(str);
  html = html.replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>');
  html = html.replace(/\*(.*?)\*/g, '<em>$1</em>');
  html = html.replace(/^### (.*$)/gim, '<div style="font-weight:700;margin-top:8px">$1</div>');
  html = html.replace(/^## (.*$)/gim, '<div style="font-weight:800;font-size:14px;margin-top:10px;color:var(--navy)">$1</div>');
  html = html.replace(/^- (.*$)/gim, '<div style="display:flex;gap:6px"><span style="color:var(--blue)">•</span><span>$1</span></div>');
  html = html.replace(/\n/g, '<br>');
  return html;
}

// ── App Boot ──────────────────────────────────────────────
async function initApp() {
  const session = localStorage.getItem('chsl-session');
  if (session) {
    try {
      const parsed = JSON.parse(session);
      App.user = parsed.user;
      App.token = parsed.token;
      await loadData();
      App.user.role === 'admin' ? renderAdmin() : renderSales();
      return;
    } catch(e) {
      localStorage.removeItem('chsl-session');
    }
  }
  renderLogin();
}

window.openChannelManager = function() {
  const html = `
    <div style="max-width:500px;margin:0 auto">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:20px">
        <div class="modal-title" style="margin-bottom:0">Manage Channels</div>
        <button class="modal-close" onclick="closeModal()">x</button>
      </div>
      <div style="margin-bottom:20px">
        <label class="form-label">Add New Channel</label>
        <div style="display:flex;gap:10px">
          <input type="text" id="new-channel-name" class="form-input" placeholder="e.g. Corporate" style="flex:1">
          <button class="btn btn-primary" onclick="addChannel()">Add</button>
        </div>
      </div>
      <div class="table-wrap">
        <table class="data-table">
          <thead><tr><th>Channel Name</th><th style="width:60px">Action</th></tr></thead>
          <tbody>
            ${CHANNELS.map(c => `<tr>
              <td class="td-bold">${c}</td>
              <td style="text-align:right">
                <button class="btn btn-danger btn-sm" onclick="deleteChannel('${c}')" style="padding:4px;display:inline-flex;align-items:center;justify-content:center">${Icons.trash}</button>
              </td>
            </tr>`).join('')}
          </tbody>
        </table>
      </div>
    </div>`;
  openModal(html, { size: 'md' });
};

window.addChannel = async function() {
  const name = $('#new-channel-name').value.trim();
  if (!name) return;
  try {
    await api('/channels', { method: 'POST', body: JSON.stringify({ name }) });
    await loadData();
    openChannelManager();
    if (App.adminSection === 'dashboard') renderAdminDashboard();
    toast('Channel added', 'success');
  } catch(e) { toast(e.message, 'error'); }
};

window.deleteChannel = async function(name) {
  if (!(await window.confirmAsync('Confirm Action', `Are you sure you want to delete the ${name} channel?`))) return;
  try {
    await api(`/channels/${encodeURIComponent(name)}`, { method: 'DELETE' });
    await loadData();
    openChannelManager();
    if (App.adminSection === 'dashboard') renderAdminDashboard();
    toast('Channel deleted', 'success');
  } catch(e) { toast(e.message, 'error'); }
};

document.addEventListener('DOMContentLoaded', initApp);


// ── Admin: Teams Management ───────────────────────────────
window.renderTeamsManagement = async function() {
  $('#main-content').innerHTML = `
    <div class="card">
      <div class="card-header">
        <div>
          <div class="card-title">Sales Management</div>
          <div class="card-subtitle">Create sales campaigns for different clusters to assign tests, policies, and leads to multiple users in one go.</div>
        </div>
        <button class="btn btn-primary" onclick="openCreateTeam()">+ Create Sales Campaign</button>
      </div>
      <div class="card-body" style="padding:0">
        <div class="table-wrap">
          <table class="data-table" id="teams-table">
            <thead><tr><th>Campaign ID</th><th>Sales Campaign</th><th>Channel</th><th>Description</th><th>Members</th><th>Actions</th></tr></thead>
            <tbody><tr><td colspan="6" style="text-align:center">Loading sales campaigns...</td></tr></tbody>
          </table>
        </div>
      </div>
    </div>`;
    
  try {
    const res = await api('/admin/teams');
    const teams = res;
    App.data.teams = teams; // cache teams
    const users = App.data.users || [];
    
    const tbody = teams.length === 0 
      ? '<tr><td colspan="5"><div class="empty-state" style="padding:30px">No sales campaigns found</div></td></tr>'
      : teams.map(t => {
        // Since we don't have members directly in TeamOut schema if it's basic, we'll just show the count by checking users.team_ids
        const teamUsers = users.filter(u => u.team_ids && u.team_ids.includes(t.id));
        return `<tr>
          <td>${t.id}</td>
          <td class="td-bold">${t.name}</td>
          <td>${t.channel}</td>
          <td style="color:var(--gray-600);max-width:200px;text-overflow:ellipsis;overflow:hidden;white-space:nowrap" title="${t.description || ''}">${t.description || '—'}</td>
          <td>${teamUsers.length} members</td>
          <td>
            <div style="display:flex; align-items:center; gap:8px">
              <button class="btn btn-secondary btn-sm" onclick="openAssignTeamMembers(${t.id}, '${t.name}')">Manage Members</button>
              <button class="btn btn-ghost btn-sm btn-icon" onclick="deleteTeam(${t.id})" title="Delete Sales Campaign" style="color:var(--gray-500);border-color:var(--gray-200)" onmouseover="this.style.color='var(--red)';this.style.borderColor='var(--red)'" onmouseout="this.style.color='var(--gray-500)';this.style.borderColor='var(--gray-200)'">${Icons.trash}</button>
            </div>
          </td>
        </tr>`;
      }).join('');
    $('#teams-table tbody').innerHTML = tbody;
  } catch (e) {
    $('#teams-table tbody').innerHTML = `<tr><td colspan="5" style="color:red">Failed to load sales campaigns: ${e.message}</td></tr>`;
  }
};

window.openCreateTeam = function() {
  openModal(`
    <div class="modal-head"><div class="modal-title">Create New Sales Campaign</div><button class="modal-close" onclick="closeModal()">×</button></div>
    <div class="modal-body">
      <div class="form-group">
        <label class="form-label">Sales Campaign Name</label>
        <input class="form-input" id="new-team-name" placeholder="e.g. Elite North Region">
      </div>
      <div class="form-group">
        <label class="form-label">Channel</label>
        <select class="form-select" id="new-team-channel">
          <option value="HSBC">HSBC</option>
          <option value="Canara">Canara</option>
          <option value="Direct Distribution">Direct Distribution</option>
          <option value="Agency">Agency</option>
        </select>
      </div>
      <div class="form-group">
        <label class="form-label">Description (Optional)</label>
        <textarea class="form-input" id="new-team-description" placeholder="Short description of this sales campaign's purpose..." rows="2" style="resize:vertical"></textarea>
      </div>
    </div>
    <div class="modal-foot">
      <button class="btn btn-secondary" onclick="closeModal()">Cancel</button>
      <button class="btn btn-primary" onclick="submitCreateTeam()">Create</button>
    </div>
  `);
};

window.submitCreateTeam = async function() {
  const name = $('#new-team-name').value;
  const channel = $('#new-team-channel').value;
  const description = $('#new-team-description').value;
  if (!name) return toast('Please enter a sales campaign name', 'error');
  try {
    await api('/admin/teams', { method: 'POST', body: JSON.stringify({ name, channel, description }) });
    toast('Sales campaign created successfully!', 'success');
    closeModal();
    renderTeamsManagement();
  } catch (e) {
    toast('Error: ' + e.message, 'error');
  }
};

window.openAssignTeamMembers = function(teamId, teamName) {
  const users = App.data.users.filter(u => u.role === 'sales');
  // Store globally for search filtering
  window._teamAssignUsers = users;
  window._teamId = teamId;
  
  openModal(`
    <div class="glass-modal" style="width:100%; height:100%; padding:0; overflow:hidden; display:flex; flex-direction:column; background:#fff; border-radius:0;">
      <div class="modal-head" style="border-bottom:1px solid rgba(0,0,0,0.05); background:rgba(255,255,255,0.5)">
        <div class="modal-title">Manage Members: ${teamName}</div>
        <button class="modal-close" onclick="closeModal()">×</button>
      </div>
      <div class="modal-body" style="padding:20px; background:var(--gray-50); flex:1; display:flex; flex-direction:column; overflow:hidden;">
        
        <div style="display:flex; gap:12px; margin-bottom:16px;">
          <input type="text" class="form-input" id="staff-search-input" placeholder="Search staff by name or ID..." style="flex:1" onkeyup="filterStaffList()">
          <select class="form-select" id="staff-channel-filter" style="width:200px" onchange="filterStaffList()">
            <option value="">All Channels</option>
            ${CHANNELS.map(c => `<option value="${c}">${c}</option>`).join('')}
          </select>
        </div>

        <div style="flex:1; overflow-y:auto; border:1px solid var(--gray-200); border-radius:8px; background:white;">
          <table class="data-table" id="staff-selection-table" style="margin:0">
            <thead style="position:sticky;top:0;z-index:10;box-shadow:0 1px 2px rgba(0,0,0,0.05)">
              <tr>
                <th style="width:40px"><input type="checkbox" onchange="toggleAllStaff(this.checked)"></th>
                <th>Staff Name</th>
                <th>Channel</th>
                <th>Branch</th>
              </tr>
            </thead>
            <tbody id="staff-list-body">
              ${renderStaffListRows(users, teamId)}
            </tbody>
          </table>
        </div>
      </div>
      <div class="modal-foot" style="background:white; border-top:1px solid var(--gray-200);">
        <button class="btn btn-secondary" onclick="closeModal()">Cancel</button>
        <button class="btn btn-primary" onclick="submitTeamMembers(${teamId})">Save Members</button>
      </div>
    </div>
  `, {size: 'full'});
};

window.renderStaffListRows = function(usersToRender, tId) {
  if (usersToRender.length === 0) return '<tr><td colspan="4" style="text-align:center;padding:20px;color:#888">No staff members found.</td></tr>';
  return usersToRender.map(u => `
    <tr class="staff-row-item">
      <td><input type="checkbox" class="team-member-check" value="${u.id}" ${u.team_ids && u.team_ids.includes(tId) ? 'checked' : ''}></td>
      <td class="td-bold staff-name-cell">${u.name} <span style="font-size:11px;color:#888">(ID:${u.id})</span></td>
      <td class="staff-channel-cell">${u.channel}</td>
      <td>${u.branch || 'HO'}</td>
    </tr>
  `).join('');
};

window.filterStaffList = function() {
  const query = $('#staff-search-input').value.toLowerCase();
  const chan = $('#staff-channel-filter').value;
  
  const filtered = window._teamAssignUsers.filter(u => {
    const matchQ = u.name.toLowerCase().includes(query) || u.id.toString().includes(query);
    const matchC = chan ? u.channel === chan : true;
    return matchQ && matchC;
  });
  $('#staff-list-body').innerHTML = renderStaffListRows(filtered, window._teamId);
};

window.toggleAllStaff = function(checked) {
  document.querySelectorAll('.team-member-check').forEach(cb => cb.checked = checked);
};

window.submitTeamMembers = async function(teamId) {
  const checks = document.querySelectorAll('.team-member-check:checked');
  const userIds = Array.from(checks).map(c => parseInt(c.value));
  try {
    await api(`/admin/teams/${teamId}/members`, { method: 'PUT', body: JSON.stringify(userIds) });
    toast('Members updated successfully!', 'success');
    closeModal();
    await loadData(); // Reload users
    renderTeamsManagement();
  } catch(e) {
    toast('Error: ' + e.message, 'error');
  }
};


// ── Advanced Assign UI ──────────────────────────────────────
window.openAdvancedAssignModal = function(type, assetId = null, extraData = null) {
  let itemIds = [];
  if (type === 'leads') {
    const checks = document.querySelectorAll('.lead-select-checkbox:checked');
    if (!checks.length) return toast('No leads selected!', 'error');
    itemIds = Array.from(checks).map(c => parseInt(c.value));
  } else if (type === 'video') {
    itemIds = [assetId];
  } else if (type === 'test') {
    itemIds = extraData;
  } else if (type === 'policy') {
    itemIds = [assetId];
  }
  
  window._currentAssignContext = { type, itemIds };

  openModal(`
    <div class="glass-modal" style="width:100%; height:100%; padding:0; overflow:hidden; display:flex; flex-direction:column; background:#fff; border-radius:0;">
      <div class="modal-head" style="border-bottom:1px solid rgba(0,0,0,0.05); background:rgba(255,255,255,0.5)">
        <div class="modal-title">Assign ${type === 'leads' ? 'Leads ('+itemIds.length+')' : (type === 'policy' ? 'Policy' : 'Content')}</div>
        <button class="modal-close" onclick="closeModal()">×</button>
      </div>
      <div class="split-pane" style="flex:1; height:100%;">
        <div class="split-pane-left">
          <div class="assign-option active" id="ao-channel" onclick="switchAssignPane('channel')">Channels</div>
          <div class="assign-option" id="ao-teams" onclick="switchAssignPane('teams')">Sales Campaign</div>
          <div class="assign-option" id="ao-staff" onclick="switchAssignPane('staff')">Individual Staff</div>
        </div>
        <div class="split-pane-right" id="assign-pane-content">
          <!-- populated dynamically -->
        </div>
      </div>
    </div>
  `, {size: 'full'});
  switchAssignPane('channel');
};

window.switchAssignPane = function(pane) {
  document.querySelectorAll('.assign-option').forEach(el => el.classList.remove('active'));
  $('#ao-' + pane).classList.add('active');
  const right = $('#assign-pane-content');
  
  if (pane === 'channel') {
    const channels = CHANNELS && CHANNELS.length ? CHANNELS : ['HSBC', 'Canara', 'Direct Distribution', 'Agency'];
    right.innerHTML = `
      <h3 style="margin-bottom:16px;font-size:18px;font-weight:600">Assign to Entire Channel</h3>
      <div style="display:flex;flex-direction:column;gap:12px">
        ${channels.map(c => `
          <div class="staff-row">
            <div style="flex:1"><strong>${c}</strong><br><span style="font-size:12px;color:#666">All users in this channel</span></div>
            <button class="btn btn-primary btn-sm" style="white-space:nowrap;flex-shrink:0;margin-left:12px;" onclick="submitAdvancedAssign({channel: '${c}'})">Assign</button>
          </div>
        `).join('')}
      </div>
    `;
  } else if (pane === 'teams') {
    const teams = App.data.teams || [];
    const users = App.data.users || [];
    if (!teams.length) {
      right.innerHTML = `<p>No sales campaigns available. Create them in Sales Management.</p>`;
      return;
    }
    right.innerHTML = `
      <h3 style="margin-bottom:16px;font-size:18px;font-weight:600">Assign to Sales Campaign</h3>
      <div style="display:flex;flex-direction:column;gap:12px; height:400px; overflow-y:auto; padding-right:10px;">
        ${teams.map(t => {
          const tUsers = users.filter(u => u.team_ids && u.team_ids.includes(t.id));
          const previewNames = tUsers.slice(0, 3).map(u => u.name).join(', ') + (tUsers.length > 3 ? '...' : '');
          return `
          <div class="staff-row" style="align-items:center;">
            <div style="flex:1">
              <div style="display:flex; align-items:center; gap:10px;">
                <strong>${t.name}</strong> 
                <span class="badge badge-gray">${t.channel}</span>
                <span style="font-size:12px; color:#666;">(${tUsers.length} members)</span>
              </div>
              <div style="font-size:12px; color:#888; margin-top:4px;">${previewNames || 'No members added yet'}</div>
            </div>
            <button class="btn btn-primary btn-sm" style="white-space:nowrap;flex-shrink:0;margin-left:12px;" onclick="submitAdvancedAssign({team_id: ${t.id}})">Assign</button>
          </div>
        `}).join('')}
      </div>
    `;
  } else if (pane === 'staff') {
    const users = (App.data.users || []).filter(u => u.role === 'sales');
    window._localAssigns = window._localAssigns || [];
    right.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px">
        <h3 style="font-size:18px;font-weight:600">Assign to Specific Staff</h3>
        <button class="btn btn-primary" onclick="submitAdvancedAssignStaff()">Assign Selected</button>
      </div>
      <div style="margin-bottom:16px">
        <input type="text" class="form-input" placeholder="Search staff..." oninput="filterStaffPane(this.value)">
      </div>
      <div style="display:flex;flex-direction:column;gap:8px" id="staff-pane-list">
        ${users.map(u => {
          let assigned = false;
          if (window._currentAssignContext.type === 'policy' || window._currentAssignContext.type === 'video') {
             const assetId = window._currentAssignContext.itemIds[0];
             
             // Check local assigns first
             assigned = window._localAssigns.some(a => a.asset === assetId && a.user === u.id);
             
             // Check backend database assigns if not found locally
             if (!assigned && App.data.policies) {
                 const pol = App.data.policies.find(p => p.id === assetId);
                 if (pol && pol.assigned_to_users) {
                     try {
                         const arr = JSON.parse(pol.assigned_to_users);
                         if (arr.includes(u.id)) assigned = true;
                     } catch(e){}
                 }
             }
          }
          return `
          <div class="staff-row staff-item" data-name="${u.name.toLowerCase()}">
            <div style="display:flex;gap:16px;align-items:center;width:100%">
              <input type="checkbox" class="staff-multi-check" value="${u.id}" ${assigned ? 'disabled' : ''}>
              <div style="width:40px;height:40px;border-radius:50%;background:var(--blue-light);color:var(--blue);display:flex;align-items:center;justify-content:center;font-weight:bold">${u.name.charAt(0)}</div>
              <div style="flex-grow:1">
                <div style="font-weight:600">${u.name} <span style="font-size:12px;color:#888;font-weight:normal">(${u.enrollment_id || 'No ID'})</span></div>
                <div style="font-size:12px;color:#666">${u.branch} | ${u.channel}</div>
              </div>
              ${assigned ? '<span class="badge badge-green">Assigned</span>' : ''}
              ${!assigned ? `<button class="btn btn-secondary btn-sm" style="white-space:nowrap;flex-shrink:0;margin-left:12px;" onclick="submitAdvancedAssign({user_ids: [${u.id}]})">Assign Individually</button>` : ''}
            </div>
          </div>
        `}).join('')}
      </div>
    `;
  }
};

window.filterStaffPane = function(query) {
  const q = query.toLowerCase();
  document.querySelectorAll('.staff-item').forEach(el => {
    if (el.dataset.name.includes(q)) el.style.display = 'flex';
    else el.style.display = 'none';
  });
};

window.submitAdvancedAssign = async function(payloadData) {
  const ctx = window._currentAssignContext;
  if (!ctx) return;
  
  try {
    if (ctx.type === 'leads') {
      await api('/admin/leads/bulk-assign', {
        method: 'POST',
        body: JSON.stringify({ lead_ids: ctx.itemIds, ...payloadData })
      });
      toast('Leads assigned successfully!', 'success');
    } else if (ctx.type === 'video') {
      await api('/admin/assets/assign', {
        method: 'POST',
        body: JSON.stringify({ asset_id: ctx.itemIds[0], ...payloadData })
      });
      toast('Video assigned successfully!', 'success');
    } else if (ctx.type === 'test') {
      let reqBody = { title: ctx.itemIds.title, qids: ctx.itemIds.qids, policy_id: ctx.itemIds.policy_id };
      if (payloadData.channel) { reqBody.assign_mode = 'channel'; reqBody.channel = payloadData.channel; }
      else if (payloadData.team_id) { reqBody.assign_mode = 'team'; reqBody.team_id = payloadData.team_id; reqBody.channel = 'Global'; }
      else if (payloadData.user_ids) { reqBody.assign_mode = 'staff'; reqBody.target_users = payloadData.user_ids; reqBody.channel = 'Global'; }
      else if (payloadData.user_id) { reqBody.assign_mode = 'staff'; reqBody.target_users = [payloadData.user_id]; reqBody.channel = 'Global'; }
      await api('/tests/compose', { method: 'POST', body: JSON.stringify(reqBody) });
      toast('Test composed and assigned successfully!', 'success');
    } else if (ctx.type === 'policy') {
      await api(`/admin/policies/${ctx.itemIds[0]}/assign`, {
        method: 'PUT',
        body: JSON.stringify({ asset_id: ctx.itemIds[0], ...payloadData })
      });
      toast('Training assigned successfully!', 'success');
      window._localAssigns = window._localAssigns || [];
      const targets = payloadData.user_ids || (payloadData.user_id ? [payloadData.user_id] : []);
      targets.forEach(uid => window._localAssigns.push({asset: ctx.itemIds[0], user: uid}));
      openAdvancedAssignModal(ctx.type, ctx.itemIds[0], {title: document.querySelector('.modal-title').innerText});
    }
    closeModal();
    await loadData();
    if (ctx.type === 'leads') renderLeads();
    else if (ctx.type === 'video' || ctx.type === 'policy') renderVideoApproval();
    else if (ctx.type === 'test') renderTestManagement();
  } catch (e) {
    toast('Assignment failed: ' + e.message, 'error');
  }
};

window.deleteTeam = async function(teamId) {
  if (!(await window.confirmAsync('Confirm Action', "Are you sure you want to delete this sales campaign?"))) return;
  try {
    await api(`/admin/teams/${teamId}`, {method: 'DELETE'});
    toast('Sales campaign deleted', 'success');
    renderTeamsManagement();
  } catch(e) { toast('Error: '+e.message, 'error'); }
};

window.archivePolicy = async function(pid, isArchived) {
  const actionName = isArchived ? 'Unarchive' : 'Archive';
  if (!(await window.confirmAsync('Confirm Action', `${actionName} this policy?`))) return;
  try {
    await api(`/admin/policies/${pid}/archive`, {method: 'PUT'});
    toast(`Policy ${actionName.toLowerCase()}d`, 'success');
    await loadData();
    renderVideoApproval();
  } catch(e) { toast('Error: '+e.message, 'error'); }
};

window.submitAdvancedAssignStaff = function() {
  const checks = document.querySelectorAll('.staff-multi-check:checked:not(:disabled)');
  if (!checks.length) return toast('Select at least one staff member!', 'error');
  const userIds = Array.from(checks).map(c => parseInt(c.value));
  submitAdvancedAssign({user_ids: userIds});
};

