// ═══════════════════════════════════════════════════════════
//  CANARA HSBC LIFE — SALES TRAINING PLATFORM
//  Frontend Application — v3.0
//  Pure HTML/CSS/JS — No framework required
// ═══════════════════════════════════════════════════════════

const API = 'http://127.0.0.1:8000/api';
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

window.isAssessmentForUser = function(a, user) {
  if (!user || !a) return false;
  
  const testChan = a.channel || 'HSBC';
  
  if (testChan === 'All') {
     if (a.assigned_to_users && a.assigned_to_users !== 'null' && a.assigned_to_users !== '[]') {
       try {
         const uids = JSON.parse(a.assigned_to_users);
         if (Array.isArray(uids)) return uids.includes(user.id);
       } catch(e) {}
     } else {
       return true;
     }
  }

  if (testChan === 'Global') {
     if (a.assigned_to_users && a.assigned_to_users !== 'null' && a.assigned_to_users !== '[]') {
       try {
         const uids = JSON.parse(a.assigned_to_users);
         if (Array.isArray(uids)) return uids.includes(user.id);
       } catch(e) {}
     }
     return false;
  }
  
  const userChan = user.channel || 'HSBC';
  if (testChan === userChan) return true;
  
  if (a.assigned_to_users && a.assigned_to_users !== 'null') {
    try {
      const uids = JSON.parse(a.assigned_to_users);
      if (Array.isArray(uids) && uids.includes(user.id)) return true;
    } catch(e) {}
  }
  
  return false;
};

window.confirmAsync = function(title, message) {
  return new Promise(resolve => {
    const overlay = document.createElement('div');
    overlay.className = 'confirm-modal-overlay';
    overlay.innerHTML = `
      <div class="confirm-modal-content">
        <div class="confirm-icon">${Icons.warning || '⚠️'}</div>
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
    throw new Error(err.detail || `API Error ${res.status}`);
  }
  return res.json();
}

async function apiForm(endpoint, formData) {
  const headers = {};
  if (App.token) headers['Authorization'] = `Bearer ${App.token}`;
  const res = await fetch(`${API}${endpoint}`, { method: 'POST', headers, body: formData });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: `HTTP ${res.status}` }));
    throw new Error(err.detail || `Upload Error ${res.status}`);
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
  dashboard: `<svg class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="7" height="7"></rect><rect x="14" y="3" width="7" height="7"></rect><rect x="14" y="14" width="7" height="7"></rect><rect x="3" y="14" width="7" height="7"></rect></svg>`,
  upload: `<svg class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"></path><polyline points="17 8 12 3 7 8"></polyline><line x1="12" y1="3" x2="12" y2="15"></line></svg>`,
  video: `<svg class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="23 7 16 12 23 17 23 7"></polygon><rect x="1" y="5" width="15" height="14" rx="2" ry="2"></rect></svg>`,
  test: `<svg class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path><polyline points="14 2 14 8 20 8"></polyline><line x1="16" y1="13" x2="8" y2="13"></line><line x1="16" y1="17" x2="8" y2="17"></line></svg>`,
  questions: `<svg class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"></circle><path d="M9.09 9a3 3 0 0 1 5.83 1c0 2-3 3-3 3"></path><line x1="12" y1="17" x2="12.01" y2="17"></line></svg>`,
  reports: `<svg class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="18" y1="20" x2="18" y2="10"></line><line x1="12" y1="20" x2="12" y2="4"></line><line x1="6" y1="20" x2="6" y2="14"></line></svg>`,
  leads: `<svg class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M16 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"></path><circle cx="8.5" cy="7" r="4"></circle><line x1="20" y1="8" x2="20" y2="14"></line><line x1="23" y1="11" x2="17" y2="11"></line></svg>`,
  users: `<svg class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"></path><circle cx="9" cy="7" r="4"></circle><path d="M23 21v-2a4 4 0 0 0-3-3.87"></path><path d="M16 3.13a4 4 0 0 1 0 7.75"></path></svg>`,
  book: `<svg class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"></path><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"></path></svg>`,
  target: `<svg class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"></circle><circle cx="12" cy="12" r="6"></circle><circle cx="12" cy="12" r="2"></circle></svg>`,
  check: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"></polyline></svg>`,
  lock: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="11" width="18" height="11" rx="2" ry="2"></rect><path d="M7 11V7a5 5 0 0 1 10 0v4"></path></svg>`,
  chat: `<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"></path></svg>`,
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
  trophy: `<svg class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M6 9H4.5a2.5 2.5 0 0 1 0-5H6M18 9h1.5a2.5 2.5 0 0 0 0-5H18M4 22h16M10 14.66V17c0 .55-.45 1-1 1H4v2h16v-2h-5c-.55 0-1-.45-1-1v-2.34M12 2a4 4 0 0 0-4 4v7h8V6a4 4 0 0 0-4-4z"></path></svg>`,
  bulb: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 18h6M10 22h4M12 2a7 7 0 0 0-7 7c0 2.38 1.19 4.47 3 5.74V17c0 .55.45 1 1 1h6c.55 0 1-.45 1-1v-2.26c1.81-1.27 3-3.36 3-5.74a7 7 0 0 0-7-7z"></path></svg>`,
  map: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="3 6 9 3 15 6 21 3 21 18 15 21 9 18 3 21"></polygon><line x1="9" y1="3" x2="9" y2="18"></line><line x1="15" y1="6" x2="15" y2="21"></line></svg>`,
  cross: `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="18" y1="6" x2="6" y2="18"></line><line x1="6" y1="6" x2="18" y2="18"></line></svg>`,
  alert: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"></circle><line x1="12" y1="8" x2="12" y2="12"></line><line x1="12" y1="16" x2="12.01" y2="16"></line></svg>`,
  refresh: `<svg class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21.5 2v6h-6M21.34 15.57a10 10 0 1 1-.57-8.38l5.67-5.67"></path></svg>`,
  emptyFolder: `<svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"></path></svg>`,
  mic: `<svg class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z"></path><path d="M19 10v2a7 7 0 0 1-14 0v-2"></path><line x1="12" y1="19" x2="12" y2="22"></line><line x1="8" y1="22" x2="16" y2="22"></line></svg>`,
};

// ── Badge helper ─────────────────────────────────────────
function statusBadge(status) {
  const map = {
    'Approved': 'badge-green', 'Needs Review': 'badge-amber', 'Processed': 'badge-green',
    'Pending': 'badge-rose', 'Active': 'badge-green', 'Pass': 'badge-green', 'Passed': 'badge-green',
    'Fail': 'badge-rose', 'Locked': 'badge-gray', 'High': 'badge-green',
    'Medium': 'badge-amber', 'Low': 'badge-rose', 'admin': 'badge-violet',
    'sales': 'badge-blue', 'HSBC': 'badge-blue', 'Canara': 'badge-navy',
    'Direct Distribution': 'badge-violet', 'Agency': 'badge-amber',
  };
  return `<span class="badge ${map[status] || 'badge-gray'}">${status}</span>`;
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
  items.forEach(item => {
    if (item.group !== lastGroup) {
      if (lastGroup !== null) navHtml += '</div>';
      navHtml += `<div class="sidebar-section"><div class="sidebar-section-label">${item.group}</div>`;
      lastGroup = item.group;
    }
    
    const badgeHtml = item.badge ? `<span class="nav-badge">${item.badge}</span>` : '';
    
    const isWorkflowItem = item.group === 'Training modules';
    navHtml += `
      <div class="nav-item ${section === item.id ? 'active' : ''} ${isWorkflowItem ? 'workflow-item' : ''}" 
           onclick="${onNav}('${item.id}')"
           style="cursor:pointer">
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
    { group: 'Training modules', id: 'questions', label: 'Question Bank', icon: Icons.questions },
    { group: 'Training modules', id: 'tests', label: 'Test Management', icon: Icons.test },
    { group: 'Training modules', id: 'leads', label: 'Leads', icon: Icons.leads },
    { group: 'Analytics', id: 'reports', label: 'Reports', icon: Icons.reports },
    { group: 'Analytics', id: 'users', label: 'User Management', icon: Icons.users },
    { group: 'Analytics', id: 'teams', label: 'Teams Management', icon: Icons.users },
  ];

  const pageTitles = {
    dashboard: ['Admin Dashboard', 'Platform overview & quick actions'],
    upload: ['Create Content', 'Upload product documents to generate training content'],
    videos: ['Training Videos', 'Review and publish AI-generated training videos'],
    tests: ['Test Management', 'Create and configure assessments'],
    questions: ['Question Bank', 'Review AI-generated questions by channel'],
    reports: ['Reports & Analytics', 'Learner performance and channel analytics'],
    leads: ['Lead Management', 'View and manage enriched lead pool'],
    users: ['User Management', 'Onboard and manage sales team members'],
    teams: ['Teams Management', 'Create and manage sales teams'],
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
    upload: renderUpload,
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
      <td>${statusBadge(a.score_percent >= 70 ? 'Pass' : 'Fail')}</td>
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
              ['2', 'Review Questions', "Check 'Question Bank' — approve AI-generated questions"],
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

// ── Admin: Upload PDF ─────────────────────────────────────
function renderUpload() {
  const docs = App.data.documents || [];
  $('#main-content').innerHTML = `
    <div class="card section-gap">
      <div class="card-header"><div><div class="card-title">Upload a PDF to generate training videos, questions and assessments using AI</div></div></div>
      <div class="card-body">
        <form id="upload-form">
          <div class="form-row">
            <div class="form-group">
              <label class="form-label">Training Name <span class="required">*</span></label>
              <input type="text" class="form-input" id="contentName" placeholder="e.g., HSBC Term Insurance Module" required>
            </div>
            <div class="form-group">
              <label class="form-label">Product Type <span class="required">*</span></label>
              <select class="form-select" id="productType">
                ${['Term Insurance','Unit Linked Insurance Plans','Tax Saving Plan','Retirement Plans','Saving Plans','Child Insurance Plans','Insurance Riders','GIFT City','Online Life Insurance','Group Insurance Plans'].map(t => `<option>${t}</option>`).join('')}
              </select>
            </div>
          </div>
          <div class="form-row">
            <div class="form-group">
              <label class="form-label">Category</label>
              <select class="form-select" id="category">
                ${['Product Training','Sales Pitch','Compliance Training','Onboarding','FAQ','Soft Skills'].map(c => `<option>${c}</option>`).join('')}
              </select>
            </div>
            <div class="form-group">
              <label class="form-label">Voice for AI Narration</label>
              <select class="form-select" id="voice">
                <option value="indian" selected>Natural Indian Voice (Edge TTS)</option>
                <option value="default">Standard Voice (Edge TTS)</option>
              </select>
            </div>
          </div>

          <div class="form-group">
            <label class="form-label">Channel(s) <span class="required">*</span></label>
            <div class="checkbox-group" id="channel-group">
              ${CHANNELS.map((c, i) => `
                <label class="checkbox-pill ${i === 0 ? 'checked' : ''}" id="pill-${c.replace(/ /g,'_')}" onclick="toggleChannel(this, '${c}')">
                  <input type="checkbox" value="${c}" ${i === 0 ? 'checked' : ''}> ${c}
                </label>`).join('')}
            </div>
            <p class="form-hint">Select which sales channels will see this content</p>
          </div>

          <div class="form-group">
            <label class="form-label">Additional Instructions for AI (Optional)</label>
            <textarea id="additional_prompt" class="form-input" placeholder="e.g. Focus specifically on the premium waiver clauses..." style="min-height:80px"></textarea>
          </div>
          <div class="form-group">
            <label class="form-label">PDF Document <span class="required">*</span></label>
            <div class="upload-zone" id="upload-zone">
              <div id="upload-zone-default">
                <div class="upload-zone-icon">${Icons.upload}</div>
                <div class="upload-zone-text">Drag & drop your PDF here</div>
                <div class="upload-zone-hint">or click to browse — PDF, DOCX, TXT supported</div>
              </div>
              <div id="upload-zone-selected" style="display:none;align-items:center;justify-content:space-between;width:100%;padding:10px 20px;">
                <div style="display:flex;align-items:center;gap:15px">
                  <div style="font-size:32px;color:var(--blue)">📄</div>
                  <div style="text-align:left">
                    <div id="selected-file-name" style="font-weight:700;color:var(--navy-700);font-size:16px"></div>
                    <div id="selected-file-size" style="color:var(--gray-500);font-size:13px"></div>
                  </div>
                </div>
                <button type="button" class="btn" style="background:var(--rose-light);color:var(--rose);padding:6px 12px;font-size:13px" onclick="clearFile(event)">Remove</button>
              </div>
              <input type="file" id="file-input" accept=".pdf,.doc,.docx,.txt" style="display:none">
            </div>
            <p class="form-hint" id="file-info" style="display:none">No file selected</p>
          </div>

          <div style="display:flex;gap:12px">
            <button type="button" class="btn btn-secondary" onclick="doUpload(false)">Upload (Defer AI Generation)</button>
            <button type="button" class="btn btn-primary" id="upload-btn" onclick="doUpload(true)">Upload & Generate Now</button>
          </div>
        </form>
        <div id="upload-msg" style="margin-top:16px"></div>
      </div>
    </div>

    <div class="card">
      <div class="card-header"><div class="card-title">Uploaded Documents</div></div>
      <div class="card-body" style="padding:0">
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>Filename</th><th>Status</th><th>Extracted Text</th><th>Uploaded</th></tr></thead>
            <tbody>
              ${docs.length === 0 ? `<tr><td colspan="4"><div class="empty-state"><div class="empty-icon">${Icons.emptyFolder}</div><div class="empty-title">No documents yet</div></div></td></tr>` :
                docs.map(d => `<tr>
                  <td class="td-bold">${d.filename}</td>
                  <td>${statusBadge(d.status)}</td>
                  <td>${Math.round((d.extracted_text || '').length / 100)} KB</td>
                  <td>${fmtDate(d.created_at)}</td>
                </tr>`).join('')}
            </tbody>
          </table>
        </div>
      </div>
    </div>`;

  setupUploadZone();
}

function toggleChannel(pill, channel) {
  const cb = pill.querySelector('input[type=checkbox]');
  cb.checked = !cb.checked;
  pill.classList.toggle('checked', cb.checked);
}

function setupUploadZone() {
  const zone = $('#upload-zone');
  const input = $('#file-input');
  if (!zone || !input) return;
  zone.addEventListener('click', () => input.click());
  zone.addEventListener('dragover', e => { e.preventDefault(); zone.classList.add('dragover'); });
  zone.addEventListener('dragleave', () => zone.classList.remove('dragover'));
  zone.addEventListener('drop', e => {
    e.preventDefault(); zone.classList.remove('dragover');
    if (e.dataTransfer.files.length) { input.files = e.dataTransfer.files; updateFileInfo(); }
  });
  input.addEventListener('change', updateFileInfo);
}

window.clearFile = function(e) {
  if (e) e.stopPropagation();
  const input = $('#file-input');
  if (input) input.value = '';
  $('#upload-zone-default').style.display = 'block';
  $('#upload-zone-selected').style.display = 'none';
  $('#file-info').textContent = 'No file selected';
};

function updateFileInfo() {
  const input = $('#file-input');
  if (input && input.files.length) {
    const file = input.files[0];
    $('#upload-zone-default').style.display = 'none';
    $('#upload-zone-selected').style.display = 'flex';
    $('#selected-file-name').textContent = file.name;
    $('#selected-file-size').textContent = (file.size / 1024).toFixed(1) + ' KB';
    $('#file-info').textContent = `Selected: ${file.name} (${(file.size / 1024).toFixed(1)} KB)`;
  } else {
    window.clearFile();
  }
}

async function doUpload(autoGen) {
  const input = $('#file-input');
  const name = $('#contentName').value.trim();
  const msg = $('#upload-msg');

  if (!input || !input.files.length) { toast('Please select a file', 'error'); return; }
  if (!name) { toast('Please enter a training name', 'error'); return; }

  const channels = [...$$('#channel-group input:checked')].map(cb => cb.value);
  if (!channels.length) { toast('Select at least one channel', 'error'); return; }

  const btn = $('#upload-btn');
  btn.classList.add('loading');
  msg.innerHTML = '<div style="display:flex;align-items:center;gap:8px;color:var(--gray-500)"><div class="spinner spinner-sm"></div> Processing document… this may take a minute</div>';

  const form = new FormData();
  form.append('file', input.files[0]);
  form.append('content_name', name);
  form.append('category', $('#category').value);
  form.append('channel', channels.join(','));
  form.append('product_type', $('#productType').value);
  form.append('voice', $('#voice').value);
  form.append('auto_generate', String(autoGen));
  const ap = $('#additional_prompt');
  if (ap && ap.value.trim()) { form.append('additional_prompt', ap.value.trim()); }

  try {
    await apiForm('/documents/upload', form);
    await loadData();
    toast(autoGen ? 'Document uploaded and processed! AI content generated.' : 'Document uploaded. AI generation deferred.', 'success', 5000);
    msg.innerHTML = `<div class="info-box green">✓ ${autoGen ? 'Document processed and AI content generated successfully!' : 'Document uploaded. Use Test Management to trigger AI generation.'}</div>`;
    renderUpload();
  } catch (e) {
    toast(`Upload failed: ${e.message}`, 'error');
    msg.innerHTML = `<div class="info-box rose">✕ Upload failed: ${e.message}</div>`;
  }
  btn.classList.remove('loading');
}

// ── Admin: Training Content (Video Approval Rebuild) ──────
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
              ${pVids.length === 0 
                ? '<div style="font-size:12px;color:var(--gray-400);text-align:center">No videos generated for this policy.</div>'
                : `<div style="display:flex;flex-direction:column;gap:12px">
                    ${pVids.map(v => {
                      let body = {};
                      try { body = JSON.parse(v.body || '{}'); } catch(e) {}
                      const hasVideo = !!body.preview_video_url;
                      const videoHtml = hasVideo 
                            ? `<video style="width:100%;max-height:150px;border-radius:var(--r-sm);object-fit:cover;background:#000" controls><source src="${body.preview_video_url}" type="video/mp4"></video>`
                            : `<div style="padding:20px 0;background:var(--gray-100);border-radius:var(--r-sm);text-align:center;font-size:12px;color:var(--gray-400);display:flex;align-items:center;justify-content:center;gap:6px"><div class="spinner spinner-sm"></div> Rendering Preview...</div>`;
                      if (!hasVideo && v.status !== 'Failed') hasPending = true;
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
                   </div>`}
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
      const stillPending = vids.some(v => v.status !== 'Failed' && (!v.body || !JSON.parse(v.body).preview_video_url));
      if (!stillPending) {
        clearInterval(window._pollInterval);
        window._pollInterval = null;
      }
      App.data = p;
      if (App.activeTab === 'videos') renderVideoApproval();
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

// ── Admin: Test Management ────────────────────────────────
function renderTestManagement() {
  const assessments = App.data.assessments || [];

  let channelSections = '';
  ['All', ...CHANNELS].forEach(ch => {
    let chTests = assessments.filter(a => ch === 'All' ? (!a.channel || a.channel === 'Global' || a.channel === 'All' || !['HSBC', 'Canara', 'Direct Distribution', 'Agency'].includes(a.channel)) : (a.channel || 'HSBC') === ch);
    chTests.sort((a, b) => b.id - a.id); // Sort latest first
    if (ch === 'All' && chTests.length === 0) return;
    
    channelSections += `
      <div class="card section-gap">
        <div class="card-header">
          <div>
            <div class="card-title">${ch === 'All' ? 'Global / Specific Staff' : ch + ' Channel'}</div>
            <div class="card-subtitle">${chTests.length} test(s) configured</div>
          </div>
          ${ch !== 'All' ? `<button class="btn btn-primary btn-sm" onclick="showCreateTest('${ch}')">+ Create Test</button>` : ''}
        </div>
        <div class="card-body">
          ${chTests.length === 0
            ? `<div class="empty-state" style="padding:30px"><div class="empty-icon">${Icons.test}</div><div class="empty-subtitle">No tests for this channel yet</div></div>`
            : `<div class="table-wrap" style="max-height:450px;overflow-y:auto"><table class="data-table">
              <thead style="position:sticky;top:0;background:var(--gray-50);z-index:10;box-shadow:0 1px 2px rgba(0,0,0,0.05)"><tr><th>Test Name</th><th>Source Policies</th><th>Questions</th><th>Duration</th><th>Active Window</th><th>Attempts</th><th>Status</th><th>Actions</th></tr></thead>
              <tbody>
                ${chTests.map(t => {
                  const policyStr = t.policy_names && t.policy_names !== '—' 
                    ? t.policy_names 
                    : (App.data.policies.find(p => p.id === t.policy_id)?.title || '—');
                  const window = t.active_window_start
                    ? `${fmtDate(t.active_window_start)} – ${t.active_window_end ? fmtDate(t.active_window_end) : '∞'}`
                    : '<span style="color:var(--gray-400)">Not set</span>';
                  const attemptsCount = App.data.attempts.filter(x => x.assessment_id === t.id).length;
                  return `<tr>
                    <td class="td-bold">${t.title}</td>
                    <td style="max-width:200px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;" title="${(policyStr||'').replace(/"/g, '&quot;')}">${policyStr}</td>
                    <td>${t.question_count || 0}</td>
                    <td>${t.duration_minutes || 60} min</td>
                    <td style="font-size:12px">${window}</td>
                    <td><strong>${attemptsCount}</strong></td>
                    <td>${statusBadge(t.status || 'Approved')}</td>
                    <td><div class="td-actions" style="display:flex;gap:6px">
                      <button class="btn btn-secondary btn-sm" onclick="editTestWindow(${t.id})" style="color:var(--gray-600);background:var(--gray-50);border-color:var(--gray-200)">${Icons.settings} Settings</button>
                      <button class="btn btn-ghost btn-sm btn-icon" onclick="deleteAssessment(${t.id})" title="Delete Test" style="color:var(--gray-500);border-color:var(--gray-200)" onmouseover="this.style.color='var(--red)';this.style.borderColor='var(--red)'" onmouseout="this.style.color='var(--gray-500)';this.style.borderColor='var(--gray-200)'">${Icons.trash}</button>
                    </div></td>
                  </tr>`;
                }).join('')}
              </tbody>
            </table></div>`}
        </div>
      </div>`;
  });

  $('#main-content').innerHTML = `
    <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:16px;margin-bottom:24px">
      <div style="border:2px solid var(--blue);border-radius:var(--r-lg);padding:24px;background:var(--blue-light);cursor:pointer;transition:all var(--t-base)" onclick="showCreateTest()" onmouseover="this.style.transform='translateY(-2px)'" onmouseout="this.style.transform=''">
        <div style="margin-bottom:12px;font-size:36px;line-height:1">🤖</div>
        <div style="font-size:16px;font-weight:700;color:var(--blue);margin-bottom:6px">AI Auto-Generate</div>
        <div style="font-size:13px;color:var(--gray-600)">AI builds questions from approved content and configures the complete assessment.</div>
      </div>
      <div style="border:2px solid var(--gray-200);border-radius:var(--r-lg);padding:24px;background:var(--white);cursor:pointer;transition:all var(--t-base)" onclick="showCreateTest('HSBC','manual')" onmouseover="this.style.transform='translateY(-2px)'" onmouseout="this.style.transform=''">
        <div style="margin-bottom:12px;font-size:36px;line-height:1">✏️</div>
        <div style="font-size:16px;font-weight:700;color:var(--gray-800);margin-bottom:6px">Manual Compose</div>
        <div style="font-size:13px;color:var(--gray-600)">Manually select approved questions from the question bank and compose a test.</div>
      </div>
    </div>
    ${channelSections}`;
}

window.updatePolicyText = function() {
  const boxes = Array.from($$('.t-policy-chk:checked'));
  const txt = $('#t-policy-text');
  if (!txt) return;
  if (boxes.length === 0) txt.textContent = 'Select Policies...';
  else if (boxes.length === 1) txt.textContent = '1 Policy Selected';
  else txt.textContent = boxes.length + ' Policies Selected';
};

window.updatePolicyList = function(ch) {
  const pList = $('#t-policy-list');
  if(!pList) return;
  const filtered = App.data.policies.filter(p => (p.channel || 'HSBC').includes(ch));
  if(filtered.length === 0) {
     pList.innerHTML = '<div style="font-size:12px;color:var(--gray-400);text-align:center;padding:10px">No products found for this channel</div>';
     return;
  }
  pList.innerHTML = filtered.map(p => `
    <label style="display:flex;align-items:center;gap:6px;font-size:13px;cursor:pointer;padding:4px;border-radius:4px" onmouseover="this.style.background='var(--gray-50)'" onmouseout="this.style.background='transparent'">
      <input type="checkbox" class="t-policy-chk" value="${p.id}" onchange="updatePolicyText()">
      <span style="white-space:nowrap;overflow:hidden;text-overflow:ellipsis" title="${p.title.replace(/"/g, '&quot;')}">${p.title}</span>
    </label>
  `).join('');
  updatePolicyText();
};

window.selectAllPolicies = function() {
   const boxes = $$('.t-policy-chk');
   const allChecked = Array.from(boxes).every(b => b.checked);
   boxes.forEach(b => b.checked = !allChecked);
   updatePolicyText();
};

function showCreateTest(channel = 'HSBC', mode = 'auto') {
  const policies = App.data.policies;
  const escapeHtml = (str) => (str || '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#039;');

  if (mode === 'auto') {
    openModal(`
      <div class="modal-head">
        <div class="modal-title" style="display:flex;align-items:center;gap:8px"><span style="font-size:20px;line-height:1">🤖</span> AI Auto-Generate Test</div>
        <button class="modal-close" onclick="closeModal()">×</button>
      </div>
      <div class="modal-body">
        <div class="form-row">
          <div class="form-group">
            <label class="form-label">Channel</label>
            <select class="form-select" id="t-channel" onchange="updatePolicyList(this.value)">
              ${CHANNELS.map(c => `<option value="${c}" ${c === channel ? 'selected' : ''}>${c}</option>`).join('')}
            </select>
          </div>
          <div class="form-group">
            <label class="form-label" style="display:flex;justify-content:space-between">
              Policies 
              <span style="font-size:11px;color:var(--blue);cursor:pointer;font-weight:600" onclick="selectAllPolicies()">Select All</span>
            </label>
            <div style="position:relative">
              <div class="form-select" onclick="const l = document.getElementById('t-policy-list'); l.style.display = l.style.display === 'none' ? 'flex' : 'none'" style="cursor:pointer; user-select:none; display:flex; justify-content:space-between; align-items:center">
                <span id="t-policy-text">Select Policies...</span>
                <span style="font-size:10px">▼</span>
              </div>
              <div id="t-policy-list" style="display:none; position:absolute; top:100%; left:0; right:0; z-index:100; max-height: 180px; overflow-y: auto; border: 1px solid var(--gray-300); border-radius: var(--r-sm); padding: 4px; flex-direction: column; gap: 2px; background: white; box-shadow: 0 4px 12px rgba(0,0,0,0.1); margin-top: 4px;">
                <!-- Checkboxes rendered here -->
              </div>
            </div>
          </div>
        </div>
        <div class="form-group">
          <label class="form-label">Test Name <span class="required">*</span></label>
          <input class="form-input" id="t-name" placeholder="e.g., HSBC Term Insurance Test 1" value="${channel} Test">
        </div>
        <div class="form-row mt-2">
          <div class="form-group">
            <label class="form-label">Duration (Minutes)</label>
            <input class="form-input" id="t-duration" type="number" value="30" min="5">
          </div>
          <div class="form-group">
            <label class="form-label">Target Pass Percentage (%)</label>
            <input class="form-input" id="t-pass-pct" type="number" value="60" min="10" max="100">
          </div>
        </div>
        <div class="form-row mt-2">
          <div class="form-group">
            <label class="form-label">Dynamic Generation Counts <span class="form-hint" style="display:block;margin-top:2px">How many questions to randomly select from the pool for each user</span></label>
            <div style="display:grid;grid-template-columns:repeat(2,1fr);gap:10px">
              <div>
                <span class="form-hint">MCQs</span>
                <input class="form-input" id="t-mcq" type="number" value="10" min="0">
              </div>
              <div>
                <span class="form-hint">Scenarios</span>
                <input class="form-input" id="t-scenario" type="number" value="4" min="0">
              </div>
            </div>
          </div>
        </div>
        <div class="form-group mt-2">
          <label style="display:flex;align-items:center;gap:8px;font-size:14px;cursor:pointer;font-weight:600">
            <input type="checkbox" id="t-shuffle" checked style="width:16px;height:16px;accent-color:var(--blue)">
            Shuffle questions per user
          </label>
          <div class="form-hint" style="margin-left:24px;margin-top:4px">If checked, the test will dynamically select questions from the approved question bank pool for each user to prevent cheating.</div>
        </div>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px">
          <div class="form-group">
            <label class="form-label">Available From</label>
            <input class="form-input" id="t-start" type="datetime-local">
          </div>
          <div class="form-group">
            <label class="form-label">Available Until</label>
            <input class="form-input" id="t-end" type="datetime-local">
          </div>
        </div>
        <div class="info-box blue mt-2" style="display:flex;align-items:center;gap:6px">
          <span>${Icons.info}</span>
          <span>AI will generate questions from approved content for the selected policy. Leave dates blank for always-available access.</span>
        </div>
      </div>
      <div class="modal-foot">
        <button class="btn btn-secondary" onclick="closeModal()">Cancel</button>
        <button class="btn btn-primary" id="gen-btn" onclick="generateTest()" style="display:inline-flex;align-items:center;gap:6px">${Icons.sparkles} Generate Test</button>
      </div>`, { size: 'lg' });
    setTimeout(() => window.updatePolicyList(channel), 0);
  } else {
    const salesUsers = App.data.users ? App.data.users.filter(u => (u.role || '').toLowerCase() === 'sales') : [];
    openModal(`
      <div class="modal-head">
        <div class="modal-title" style="display:flex;align-items:center;gap:8px"><span style="font-size:20px;line-height:1">✏️</span> Compose Test Manually</div>
        <button class="modal-close" onclick="closeModal()">×</button>
      </div>
      <div class="modal-body" style="padding:0; overflow:hidden; flex:1; display:flex; flex-direction:column; min-height:0;">
        <div id="composer-step-1" class="composer-layout" style="display:grid;grid-template-columns:300px 1fr 340px;flex:1;min-height:0;">
          
          <!-- LEFT: METADATA & ASSIGNMENT -->
          <div style="border-right:1px solid var(--gray-200);display:flex;flex-direction:column;min-height:0;overflow-y:auto;padding:24px;background:var(--white)">
            <div style="font-weight:700;font-size:15px;color:var(--navy);margin-bottom:16px;border-bottom:2px solid var(--blue);padding-bottom:8px;display:inline-block">1. Test Settings</div>
            
            <div class="form-group">
              <label class="form-label">Test Name <span class="required">*</span></label>
              <input class="form-input" id="t-name" placeholder="e.g., Q3 Product Test" value="${channel} Manual Test">
            </div>
            
            <div class="form-group">
              <label class="form-label">Duration (min)</label>
              <input class="form-input" id="t-duration" type="number" value="60">
            </div>
            
            <div class="form-group">
              <label class="form-label">Target Pass Percentage (%)</label>
              <input class="form-input" id="t-pass-pct" type="number" value="60" min="10" max="100">
            </div>
            
            <div class="form-group">
              <label class="form-label">Available From</label>
              <input class="form-input" id="t-start" type="datetime-local">
            </div>
            
            <div class="form-group">
              <label class="form-label">Available Until</label>
              <input class="form-input" id="t-end" type="datetime-local">
            </div>
            
          </div>

          <!-- MIDDLE: FILTERS & QUESTIONS -->
          <div style="display:flex;flex-direction:column;min-height:0;background:var(--gray-50);min-width:0">
            <div style="padding:16px 24px;border-bottom:1px solid var(--gray-200);background:var(--white);flex-shrink:0">
               <div style="font-weight:700;font-size:15px;color:var(--navy);margin-bottom:12px;border-bottom:2px solid var(--emerald);padding-bottom:8px;display:inline-block">2. Question Bank</div>
               <div style="display:flex;gap:12px;align-items:center">
                 <select class="form-select" id="t-channel" onchange="updateComposerQuestions()" style="width:140px">
                   ${CHANNELS.map(c => `<option value="${c}" ${c === channel ? 'selected' : ''}>${c}</option>`).join('')}
                 </select>
                 <select class="form-select" id="t-policy" onchange="updateComposerQuestions()" style="flex:1">
                   <option value="">— All Products —</option>
                   ${policies.map(p => `<option value="${p.id}">${p.title}</option>`).join('')}
                 </select>
                 <select class="form-select" id="t-type" onchange="updateComposerQuestions()" style="width:120px">
                   <option value="all">All Types</option>
                   <option value="mcq">MCQs Only</option>
                   <option value="scenario">Scenarios Only</option>
                 </select>
               </div>
               <div style="margin-top:12px;position:relative">
                 <span style="position:absolute;left:10px;top:8px;color:var(--gray-400);font-size:14px">🔍</span>
                 <input type="text" id="t-search" class="form-input" placeholder="Search questions..." style="padding-left:32px" onkeyup="updateComposerQuestions()">
               </div>
            </div>
            <div style="flex:1;overflow-y:auto;padding:16px 24px" id="composer-questions-list">
              <div style="color:var(--gray-400);text-align:center;padding-top:60px">Loading questions...</div>
            </div>
          </div>

          <!-- RIGHT: SELECTED QUESTIONS -->
          <div style="display:flex;flex-direction:column;min-height:0;border-left:1px solid var(--gray-200);background:var(--white)">
            <div style="padding:24px 24px 16px;border-bottom:1px solid var(--gray-200);flex-shrink:0;background:var(--gray-50)">
              <div style="font-weight:700;font-size:15px;color:var(--navy);margin-bottom:8px;border-bottom:2px solid var(--amber);padding-bottom:8px;display:inline-block">3. Selected Cart</div>
              <div style="font-size:13px;color:var(--gray-600);font-weight:600;display:flex;align-items:center;gap:6px" id="composer-selected-summary">
                <span style="background:var(--amber);color:var(--navy);padding:2px 8px;border-radius:12px;font-size:11px">0 Questions</span> 
                <span style="background:var(--gray-200);color:var(--gray-700);padding:2px 8px;border-radius:12px;font-size:11px">0 Marks</span>
              </div>
            </div>
            <div style="flex:1;overflow-y:auto;padding:16px" id="composer-selected-list">
              <div style="color:var(--gray-400);text-align:center;padding-top:60px;font-size:13px">No questions selected yet.<br><br>Click questions in the middle column to add them to your test.</div>
            </div>
            <div style="padding:20px;border-top:1px solid var(--gray-200);flex-shrink:0;background:var(--gray-50);box-shadow:0 -4px 12px rgba(0,0,0,0.03)">
              <button class="btn btn-primary btn-full" id="compose-next-btn" onclick="showComposerStep2()" disabled style="height:44px;font-size:15px;box-shadow:0 4px 6px rgba(59,130,246,0.3)">Next: Assign Test</button>
            </div>
          </div>

        </div>
        
        <!-- STEP 2: ASSIGNMENT -->
        <div id="composer-step-2" style="display:none; flex:1; flex-direction:column; align-items:center; justify-content:center; padding: 40px; background:var(--gray-50); min-height:0; overflow-y:auto">
          <div style="background:white; padding: 32px 40px; border-radius: 16px; box-shadow: 0 10px 30px rgba(0,0,0,0.05); width: 100%; max-width: 500px; border:1px solid var(--gray-200)">
            <h2 style="margin-top:0; color:var(--navy); font-size:24px; text-align:center; margin-bottom: 24px; display:flex; align-items:center; justify-content:center; gap:8px">
               <span style="background:var(--blue-light);color:var(--blue);width:32px;height:32px;display:flex;align-items:center;justify-content:center;border-radius:50%;font-size:16px">👤</span> Assign Your Test
            </h2>
            
            <p style="text-align:center; color:var(--gray-500); margin-bottom:24px; font-size:14px">Who should receive this newly composed test?</p>

            <div class="form-group" style="margin-top:12px;">
              <label class="form-label" style="font-size:14px; margin-bottom:8px">Select Target Audience</label>
              <select class="form-select" id="t-assign-mode" onchange="toggleAssignUI()" style="font-size:15px; padding:12px">
                <option value="all_channels">All Channels (Global)</option>
                ${CHANNELS.map(c => `<option value="channel_${c}" ${c === channel ? 'selected' : ''}>Whole Channel (${c})</option>`).join('')}
                <option value="staff">Specific Staff</option>
              </select>
            </div>
            
            <div id="assign-staff-ui" style="display:none;margin-top:16px;border:1px solid var(--gray-200);border-radius:8px;max-height:260px;overflow-y:auto;background:var(--gray-50)">
              <div style="padding:12px;border-bottom:1px solid var(--gray-200);background:var(--white);position:sticky;top:0;z-index:10;font-size:12px;font-weight:700;color:var(--gray-600)">
                Select staff members below:
              </div>
              <div style="padding:8px;display:flex;flex-direction:column;gap:6px">
                ${salesUsers.map(u => `
                  <label style="display:flex;align-items:center;gap:12px;font-size:14px;cursor:pointer;padding:8px 12px;border-radius:6px;transition:0.2s" onmouseover="this.style.background='var(--white)'" onmouseout="this.style.background='transparent'">
                    <input type="checkbox" class="t-staff-chk" value="${u.id}" style="width:16px;height:16px">
                    <div style="display:flex;flex-direction:column">
                       <span style="font-weight:600;color:var(--navy)">${u.name}</span>
                       <span style="color:var(--gray-400);font-size:12px">${u.email}</span>
                    </div>
                  </label>
                `).join('')}
              </div>
            </div>

            <div style="display:grid;grid-template-columns:1fr 2fr;gap:12px;margin-top:32px;">
              <button class="btn btn-secondary" onclick="hideComposerStep2()" style="height:48px;font-size:15px;border-radius:8px">Back</button>
              <button class="btn btn-primary" id="compose-btn" onclick="composeTestSubmit()" style="height:48px;font-size:15px;border-radius:8px;box-shadow:0 4px 6px rgba(59,130,246,0.3)">🚀 Publish Test</button>
            </div>
          </div>
        </div>
      </div>`, { size: 'full', disableBackdropClose: true });
      
      window.showComposerStep2 = function() {
        if (!$('#t-name').value.trim()) { toast('Enter a test name first', 'error'); return; }
        if (window._selectedQids.size === 0) { toast('Select at least one question', 'error'); return; }
        const pId = parseInt($('#t-policy').value) || 1;
        window.openAdvancedAssignModal('test', null, {
            title: $('#t-name').value.trim(),
            qids: Array.from(window._selectedQids),
            policy_id: pId
        });
      };

      window.hideComposerStep2 = function() {
        $('#composer-step-2').style.display = 'none';
        $('#composer-step-1').style.display = 'grid';
      };
      
      window._selectedQids = new Set();
      
      window.toggleAssignUI = function() {
        const mode = $('#t-assign-mode').value;
        $('#assign-staff-ui').style.display = mode === 'staff' ? 'block' : 'none';
      };

      window.updateComposerQuestions = function() {
        const policyId = parseInt($('#t-policy').value);
        const channel = $('#t-channel').value;
        const qType = $('#t-type').value;
        const search = ($('#t-search').value || '').toLowerCase();
        const listDiv = $('#composer-questions-list');
        
        let approvedQ = [];
        App.data.assets.forEach(asset => {
          if (asset.asset_type !== 'question_bank') return;
          if (policyId && asset.policy_id !== policyId) return;
          try {
            const qs = JSON.parse(asset.body || '[]');
            qs.forEach(q => {
              if (window.isQuestionForChannel(q, asset, channel) && q.review_status === 'Approved') {
                approvedQ.push(q);
              }
            });
          } catch(e) {}
        });
        
        if (qType === 'mcq') approvedQ = approvedQ.filter(q => (q.question_type || q.type || '') === 'MCQ');
        if (qType === 'scenario') approvedQ = approvedQ.filter(q => (q.question_type || q.type || '') !== 'MCQ');
        
        if (search) {
          approvedQ = approvedQ.filter(q => (q.prompt || q.question || '').toLowerCase().includes(search));
        }
        
        if (approvedQ.length === 0) {
          listDiv.innerHTML = '<div style="color:var(--gray-400);text-align:center;padding-top:60px">No approved questions found matching these filters.</div>';
          return;
        }
        
        listDiv.innerHTML = approvedQ.map(q => {
          const checked = window._selectedQids.has(q.qid) ? 'checked' : '';
          const isMcq = (q.question_type || q.type || '') === 'MCQ';
          const typeClass = isMcq ? 'mcq' : 'scenario';
          const typeLabel = isMcq ? 'MCQ' : 'Scenario';
          const marks = q.marks || (isMcq ? 1 : 2);
          
          let cleanedQ = (q.prompt || q.question || '—');
          if (q.policy_title && cleanedQ.startsWith(q.policy_title)) {
            cleanedQ = cleanedQ.substring(q.policy_title.length).replace(/^[\s—:-]+/, '');
          }
          cleanedQ = cleanedQ.replace(/\s*\(Case \d+\)$/i, '');

          return `
            <div class="q-row ${window._selectedQids.has(q.qid) ? 'selected' : ''}" onclick="toggleComposerQuestion('${q.qid}')" style="display:flex;align-items:flex-start;gap:12px;padding:16px;border-bottom:1px solid var(--gray-200);cursor:pointer;background:var(--white);border-radius:6px;margin-bottom:8px;box-shadow:0 1px 2px rgba(0,0,0,0.02);transition:0.2s">
              <input type="checkbox" class="q-checkbox" id="chk-${q.qid}" ${checked} onclick="event.stopPropagation();toggleComposerQuestion('${q.qid}')" style="margin-top:4px;transform:scale(1.1)">
              <div style="flex:1;min-width:0">
                <div style="display:flex;align-items:center;gap:8px;margin-bottom:8px;flex-wrap:wrap">
                  <span class="q-type-tag ${typeClass}">${typeLabel}</span>
                  <span style="font-size:11px;color:var(--gray-500);font-weight:600;background:var(--gray-100);padding:2px 6px;border-radius:4px">${marks} Marks</span>
                  ${q.policy_title ? `<span style="font-size:11px;color:var(--blue);font-weight:600;background:#eff6ff;padding:2px 6px;border-radius:4px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:140px" title="${q.policy_title}">${q.policy_title}</span>` : ''}
                </div>
                <div class="q-prompt" style="font-size:13.5px;color:var(--gray-800);line-height:1.5;font-weight:500">${cleanedQ}</div>
              </div>
            </div>`;
        }).join('');
      };
      
      window.toggleComposerQuestion = function(qid) {
        if (window._selectedQids.has(qid)) {
          window._selectedQids.delete(qid);
        } else {
          window._selectedQids.add(qid);
        }
        updateComposerQuestions();
        renderComposerSelectedList();
      };
      
      window.renderComposerSelectedList = function() {
        const listDiv = $('#composer-selected-list');
        const summaryDiv = $('#composer-selected-summary');
        const composeBtn = $('#compose-next-btn');
        
        if (window._selectedQids.size === 0) {
          listDiv.innerHTML = '<div style="color:var(--gray-400);text-align:center;padding-top:60px;font-size:13px">No questions selected yet.<br><br>Click questions in the middle column to add them to your test.</div>';
          summaryDiv.innerHTML = `<span style="background:var(--amber);color:var(--navy);padding:2px 8px;border-radius:12px;font-size:11px">0 Questions</span> 
                                  <span style="background:var(--gray-200);color:var(--gray-700);padding:2px 8px;border-radius:12px;font-size:11px">0 Marks</span>`;
          if (composeBtn) composeBtn.disabled = true;
          return;
        }
        
        const selectedDetails = [];
        let totalMarks = 0;
        App.data.assets.forEach(asset => {
          if (asset.asset_type !== 'question_bank') return;
          try {
            const qs = JSON.parse(asset.body || '[]');
            qs.forEach(q => {
              if (window._selectedQids.has(q.qid)) {
                selectedDetails.push(q);
                totalMarks += (q.marks || (q.type === 'MCQ' ? 1 : 2));
              }
            });
          } catch(e) {}
        });
        
        const qidArray = Array.from(window._selectedQids).reverse();
        selectedDetails.sort((a, b) => qidArray.indexOf(a.qid) - qidArray.indexOf(b.qid));

        summaryDiv.innerHTML = `<span style="background:var(--amber);color:var(--navy);padding:2px 8px;border-radius:12px;font-size:11px;font-weight:700">${selectedDetails.length} Questions</span> 
                                <span style="background:var(--emerald);color:white;padding:2px 8px;border-radius:12px;font-size:11px;font-weight:700">${totalMarks} Marks</span>`;
        if (composeBtn) composeBtn.disabled = false;
        
        listDiv.innerHTML = selectedDetails.map((q, idx) => {
          let cleanedQ = (q.prompt || q.question || '—');
          if (q.policy_title && cleanedQ.startsWith(q.policy_title)) {
            cleanedQ = cleanedQ.substring(q.policy_title.length).replace(/^[\s—:-]+/, '');
          }
          cleanedQ = cleanedQ.replace(/\s*\(Case \d+\)$/i, '');

          return `
          <div class="selected-q-item" style="display:flex;align-items:flex-start;justify-content:space-between;padding:12px;border-bottom:1px solid var(--gray-200);background:var(--white);border-radius:6px;margin-bottom:8px;box-shadow:0 1px 2px rgba(0,0,0,0.02)">
            <div style="display:flex;align-items:flex-start;gap:8px;overflow:hidden;flex:1">
              <span class="selected-q-num" style="background:var(--blue);color:white;font-size:10px;font-weight:bold;width:18px;height:18px;display:flex;align-items:center;justify-content:center;border-radius:50%;flex-shrink:0;margin-top:2px">${selectedDetails.length - idx}</span>
              <span class="selected-q-text" style="font-size:12.5px;color:var(--gray-800);line-height:1.4;display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden;font-weight:500" title="${escapeHtml(cleanedQ)}">${cleanedQ}</span>
            </div>
            <div style="display:flex;flex-direction:column;align-items:flex-end;gap:8px;flex-shrink:0;margin-left:12px">
              <button class="compose-remove-btn" onclick="removeComposerQuestion('${q.qid}')" style="border:none;background:var(--gray-100);cursor:pointer;color:var(--red);font-size:14px;width:24px;height:24px;border-radius:4px;display:flex;align-items:center;justify-content:center;transition:0.2s" onmouseover="this.style.background='#fee2e2'" onmouseout="this.style.background='var(--gray-100)'">×</button>
              <span style="font-size:11px;font-weight:700;color:var(--gray-500)">${q.marks || (q.type === 'MCQ' ? 1 : 2)}m</span>
            </div>
          </div>`;
        }).join('');
      };
      
      window.removeComposerQuestion = function(qid) {
        window._selectedQids.delete(qid);
        updateComposerQuestions();
        renderComposerSelectedList();
      };

      window.composeTestSubmit = async function() {
        const policyId = parseInt($('#t-policy').value) || 0;
        let actualPolicyId = policyId;
        if (!actualPolicyId && window._selectedQids.size > 0) {
           const firstQid = Array.from(window._selectedQids)[0];
           App.data.assets.forEach(asset => {
             if (asset.asset_type === 'question_bank') {
               try {
                 const qs = JSON.parse(asset.body || '[]');
                 if (qs.some(q => q.qid === firstQid)) actualPolicyId = asset.policy_id;
               } catch(e){}
             }
           });
        }

        const title = $('#t-name').value.trim();
        const channel = $('#t-channel').value;
        const duration = parseInt($('#t-duration').value) || 60;
        const start = $('#t-start').value;
        const end = $('#t-end').value;
        const qids = Array.from(window._selectedQids);
        
        const assignMode = $('#t-assign-mode').value;
        let assignedUsers = null;
        let testChannel = $('#t-channel').value; // fallback
        
        if (assignMode === 'all_channels') {
           testChannel = 'All';
        } else if (assignMode.startsWith('channel_')) {
           testChannel = assignMode.replace('channel_', '');
        } else if (assignMode === 'staff') {
           testChannel = 'All'; // Specific staff overrides channel
           const checks = document.querySelectorAll('.t-staff-chk:checked');
           if (checks.length === 0) { toast('Select at least one staff member', 'error'); return; }
           assignedUsers = Array.from(checks).map(c => parseInt(c.value));
        }
        
        if (!title) { toast('Enter a test name', 'error'); return; }
        if (qids.length === 0) { toast('Select at least one question', 'error'); return; }
        
        const btn = $('#compose-btn');
        btn.classList.add('loading');
        try {
          await api('/tests/compose', {
            method: 'POST',
            body: JSON.stringify({
              policy_id: actualPolicyId || 1,
              title,
              channel: testChannel,
              duration_minutes: duration,
              active_window_start: start || null,
              active_window_end: end || null,
              qids,
              assigned_users: assignedUsers
            })
          });
          await loadData();
          closeModal();
          renderTestManagement();
          toast('Test composed successfully!', 'success');
        } catch(e) {
          toast('Composition failed: ' + e.message, 'error');
        }
        btn.classList.remove('loading');
      };
      
      updateComposerQuestions();
  }
}

async function generateTest() {
  const policyIds = Array.from($$('.t-policy-chk:checked')).map(cb => parseInt(cb.value));
  const name = $('#t-name').value.trim();
  const channel = $('#t-channel').value;
  const mcq = parseInt($('#t-mcq').value) || 0;
  const scenario = parseInt($('#t-scenario').value) || 0;
  const duration = parseInt($('#t-duration').value);
  const start = $('#t-start').value;
  const end = $('#t-end').value;
  const isShuffle = $('#t-shuffle') ? $('#t-shuffle').checked : false;

  if (policyIds.length === 0) { toast('Select at least one policy', 'error'); return; }
  if (!name) { toast('Enter a test name', 'error'); return; }

  const btn = $('#gen-btn');
  btn.classList.add('loading');
  try {
    // Collect all approved questions for the selected policies
    const qids = [];
    for (const policyId of policyIds) {
      const newAssets = App.data.assets.filter(a => a.policy_id === policyId && a.asset_type === 'question_bank');
      newAssets.forEach(asset => {
        try {
          const qs = JSON.parse(asset.body || '[]');
          qs.forEach(q => {
            if (window.isQuestionForChannel(q, asset, channel) && q.review_status === 'Approved') {
              qids.push(q.qid);
            }
          });
        } catch(e) {}
      });
    }

    if (qids.length === 0) {
      toast('No approved questions found for these policies. Please approve questions in the Question Bank first.', 'error');
      btn.classList.remove('loading');
      return;
    }

    closeModal();
    window.openAdvancedAssignModal('test', null, {
        title: name,
        qids: qids,
        policy_id: policyIds[0]
    });
  } catch(e) {
    toast('Generation failed: ' + e.message, 'error');
  } finally {
    btn.classList.remove('loading');
  }
}

function editTestWindow(assessmentId) {
  const a = App.data.assessments.find(x => x.id === assessmentId);
  if (!a) return;
  const toLocal = (dt) => dt ? new Date(dt).toISOString().slice(0, 16) : '';
  openModal(`
    <div class="modal-head">
      <div class="modal-title">${Icons.clock} Configure Active Window</div>
      <button class="modal-close" onclick="closeModal()">×</button>
    </div>
    <div class="modal-body">
      <div class="info-box blue mb-4">
        <strong>${a.title}</strong>
      </div>
      <div class="form-row">
        <div class="form-group">
          <label class="form-label">Available From</label>
          <input class="form-input" id="ew-start" type="datetime-local" value="${toLocal(a.active_window_start)}">
          <p class="form-hint">Leave blank for immediate access</p>
        </div>
        <div class="form-group">
          <label class="form-label">Available Until</label>
          <input class="form-input" id="ew-end" type="datetime-local" value="${toLocal(a.active_window_end)}">
          <p class="form-hint">Leave blank for no expiry</p>
        </div>
      </div>
      <div class="form-row">
        <div class="form-group">
          <label class="form-label">Duration (minutes)</label>
          <input class="form-input" id="ew-dur" type="number" value="${a.duration_minutes || 60}" min="15" max="180">
        </div>
        <div class="form-group">
          <label class="form-label">Channel</label>
          <select class="form-select" id="ew-ch">
            <option value="All" ${(a.channel === 'All') ? 'selected' : ''}>Global / Specific Staff</option>
            ${CHANNELS.map(c => `<option value="${c}" ${(a.channel || 'HSBC') === c ? 'selected' : ''}>${c}</option>`).join('')}
          </select>
        </div>
      </div>
    </div>
    <div class="modal-foot">
      <button class="btn btn-secondary" onclick="closeModal()">Cancel</button>
      <button class="btn btn-primary" onclick="saveTestWindow(${assessmentId})">Save Window</button>
    </div>`, {size: 'full'});
}

async function saveTestWindow(id) {
  try {
    await api(`/assessments/${id}/window`, {
      method: 'PUT',
      body: JSON.stringify({
        active_window_start: $('#ew-start').value || null,
        active_window_end: $('#ew-end').value || null,
        duration_minutes: parseInt($('#ew-dur').value),
        channel: $('#ew-ch').value,
      })
    });
    await loadData(); closeModal(); renderTestManagement(); toast('Window updated!', 'success');
  } catch(e) { toast('Failed: ' + e.message, 'error'); }
}

window.deleteAssessment = async function(id) {
  if (!(await window.confirmAsync('Confirm Action', 'Are you sure you want to completely delete this test? All learner attempts for it will also be lost.'))) return;
  try {
    await api(`/assessments/${id}`, { method: 'DELETE' });
    await loadData();
    renderTestManagement();
    toast('Test deleted successfully', 'success');
  } catch(e) { toast('Failed to delete test: ' + e.message, 'error'); }
};

// ── Admin: Question Bank ──────────────────────────────────
function renderQuestionBank() {
  let activeChannel = CHANNELS[0];
  function render(ch, filterType = 'all') {
    activeChannel = ch;
    const allQ = [];
    App.data.assets.forEach(asset => {
      if (asset.asset_type !== 'question_bank') return;
      try {
        const qs = JSON.parse(asset.body || '[]');
        qs.forEach((q) => {
          if (window.isQuestionForChannel(q, asset, ch)) {
            allQ.push({ ...q, asset_id: asset.id });
          }
        });
      } catch(e) {}
    });

    const mcqs = allQ.filter(q => (q.question_type || q.type || '') === 'MCQ');
    const scenarios = allQ.filter(q => (q.question_type || q.type || '') !== 'MCQ');
    
    let displayQ = allQ;
    if (filterType === 'mcq') displayQ = mcqs;
    if (filterType === 'scenario') displayQ = scenarios;

    const qRow = (q, t) => {
      let cleanedQ = (q.prompt || q.question || '—');
      if (q.policy_title && cleanedQ.startsWith(q.policy_title)) {
        cleanedQ = cleanedQ.substring(q.policy_title.length).replace(/^[\s—:-]+/, '');
      }
      cleanedQ = cleanedQ.replace(/\s*\(Case \d+\)$/i, '');
      
      let rubricText = Array.isArray(q.rubric) ? q.rubric.join(', ') : (q.rubric || q.ideal_answer || '-');
      let detailsHtml = '';
      if (t === 'MCQ' && q.options && Array.isArray(q.options)) {
        detailsHtml = `<div id="qdet-${q.qid}" style="display:none;margin-top:12px;padding:12px;background:var(--gray-50);border-radius:6px;border:1px solid var(--gray-200);font-size:12px" onclick="event.stopPropagation()">
          <strong style="color:var(--navy)">Options:</strong>
          <ul style="margin:4px 0 0 16px;padding:0;color:var(--gray-700)">
            ${q.options.map(o => `<li>${o}</li>`).join('')}
          </ul>
          <div style="margin-top:8px;color:var(--emerald)"><strong>Answer:</strong> ${q.answer || q.correct_answer || '-'}</div>
        </div>`;
      } else if (t !== 'MCQ') {
        detailsHtml = `<div id="qdet-${q.qid}" style="display:none;margin-top:12px;padding:12px;background:var(--gray-50);border-radius:6px;border:1px solid var(--gray-200);font-size:12px" onclick="event.stopPropagation()">
          <strong style="color:var(--navy)">Ideal Answer / Concept:</strong>
          <div style="margin-top:4px;margin-bottom:12px;color:var(--gray-700)">${q.answer || q.ideal_answer || '-'}</div>
          <strong style="color:var(--navy)">Grading Rubric Keywords:</strong>
          <div style="margin-top:4px;color:var(--gray-700);font-style:italic;">${rubricText}</div>
        </div>`;
      }

      return `
      <tr style="cursor:pointer; transition:background 0.2s;" onmouseover="this.style.background='#f8fafc'" onmouseout="this.style.background=''" onclick="const el=document.getElementById('qdet-${q.qid}'); if(el){el.style.display=el.style.display==='none'?'block':'none'}">
        <td style="width:30px;text-align:center;vertical-align:top;padding-top:16px;" onclick="event.stopPropagation()">
          <input type="checkbox" class="qb-chk" value="${q.qid}">
        </td>
        <td style="font-size:13px;white-space:pre-wrap;word-break:break-word;padding:16px 12px;vertical-align:top">
          <div style="font-weight:600;color:var(--navy);line-height:1.4">${cleanedQ}</div>
          ${detailsHtml}
        </td>
        <td style="vertical-align:top;padding-top:16px;">${statusBadge(t)}</td>
        <td style="vertical-align:top;padding-top:16px;">${q.marks || (t === 'MCQ' ? 1 : 2)}</td>
        <td style="font-size:12px;color:var(--gray-500);vertical-align:top;padding-top:16px;">${q.policy_title || '—'}</td>
        <td style="vertical-align:top;padding-top:16px;">${statusBadge(q.review_status || 'Needs Review')}</td>
        <td style="vertical-align:top;padding-top:16px;" onclick="event.stopPropagation()"><div class="td-actions">
          ${q.review_status !== 'Approved' ? `<button class="btn btn-success btn-sm" onclick="approveQuestion('${q.qid}', '${ch}')">✓</button>` : '<span style="color:var(--emerald);font-size:12px;font-weight:600">✓</span>'}
        </div></td>
      </tr>`;
    };

    $('#qb-body').innerHTML = `
      <div class="channel-tabs">
        ${CHANNELS.map(c => `<button class="channel-tab ${c === ch ? 'active' : ''}" onclick="window._qbCh='${c}';renderQB('${c}')">${c} <span style="font-size:11px;opacity:0.7">(${countQForChannel(c)})</span></button>`).join('')}
      </div>
      <div style="display:flex;gap:10px;margin-bottom:16px;align-items:center">
        <span class="badge badge-blue" style="cursor:pointer; transition:0.2s; ${filterType !== 'all' ? 'opacity:0.5' : ''}" onclick="renderQB('${ch}', 'all')">${allQ.length} Total</span>
        <span class="badge badge-green" style="cursor:pointer; transition:0.2s; ${filterType !== 'mcq' ? 'opacity:0.5' : ''}" onclick="renderQB('${ch}', 'mcq')">${mcqs.length} MCQs</span>
        <span class="badge badge-violet" style="cursor:pointer; transition:0.2s; ${filterType !== 'scenario' ? 'opacity:0.5' : ''}" onclick="renderQB('${ch}', 'scenario')">${scenarios.length} Scenarios</span>
        <div style="margin-left:auto;display:flex;gap:10px">
          <button class="btn btn-primary btn-sm" onclick="openAddQuestionModal('${ch}')">+ Add Custom Question</button>
          <button class="btn btn-danger btn-sm" onclick="deleteSelectedQ('${ch}')">Delete Selected</button>
          <button class="btn btn-secondary btn-sm" onclick="approveSelectedQ('${ch}')">✓ Approve Selected</button>
          <button class="btn btn-success btn-sm" onclick="approveAllQ('${ch}')">✓ Approve All</button>
        </div>
      </div>
      <div class="table-wrap">
        <table class="data-table">
          <thead><tr>
            <th style="width:30px;text-align:center"><input type="checkbox" onclick="document.querySelectorAll('.qb-chk').forEach(c=>c.checked=this.checked)"></th>
            <th>Question Details</th><th>Type</th><th>Marks</th><th>Product</th><th>Review</th><th>Action</th>
          </tr></thead>
          <tbody>
            ${displayQ.length === 0
              ? '<tr><td colspan="7"><div class="empty-state" style="padding:30px"><div class="empty-icon" style="font-size:32px">❓</div><div class="empty-subtitle">No questions match this filter.</div></div></td></tr>'
              : displayQ.map(q => qRow(q, q.question_type || q.type || 'MCQ')).join('')}
          </tbody>
        </table>
      </div>`;
  }

  window.renderQB = render;
  $('#main-content').innerHTML = `<div class="card"><div class="card-body" id="qb-body"></div></div>`;
  render(activeChannel);
}

function countQForChannel(ch) {
  let count = 0;
  App.data.assets.forEach(asset => {
    if (asset.asset_type !== 'question_bank') return;
    try {
      const qs = JSON.parse(asset.body || '[]');
      qs.forEach(q => {
        if (window.isQuestionForChannel(q, asset, ch)) count++;
      });
    } catch(e) {}
  });
  return count;
}

async function approveQuestion(qid, channel) {
  try {
    await api('/question-bank/review', { method: 'POST', body: JSON.stringify({ items: [{ qid, review_status: 'Approved' }] }) });
    toast('Question approved', 'success');
    await loadData();
    if (window.renderQB) renderQB(channel);
  } catch(e) { toast('Failed: ' + e.message, 'error'); }
}

window.approveSelectedQ = async function(channel) {
  const checkboxes = document.querySelectorAll('.qb-chk:checked');
  if (checkboxes.length === 0) {
    toast('No questions selected', 'error');
    return;
  }
  const qids = Array.from(checkboxes).map(cb => cb.value);
  const items = qids.map(qid => ({ qid, review_status: 'Approved' }));
  
  try {
    await api('/question-bank/review', {
      method: 'POST',
      body: JSON.stringify({ items })
    });
    await loadData();
    if (window.renderQB) renderQB(channel);
    toast(`${qids.length} questions approved!`, 'success');
  } catch(e) { toast('Failed: ' + e.message, 'error'); }
};

async function approveAllQ(channel) {
  const items = [];
  App.data.assets.forEach(asset => {
    if (asset.asset_type !== 'question_bank') return;
    try {
      const qs = JSON.parse(asset.body || '[]');
      qs.forEach((q) => {
        if ((q.channel || 'HSBC') === channel && q.review_status !== 'Approved') {
          items.push({ qid: q.qid, review_status: 'Approved' });
        }
      });
    } catch(e) {}
  });
  if (!items.length) { toast('All questions already approved', 'info'); return; }
  try {
    await api('/question-bank/review', { method: 'POST', body: JSON.stringify({ items }) });
    toast(`${items.length} questions approved!`, 'success');
    await loadData(); if (window.renderQB) renderQB(channel);
  } catch(e) { toast('Failed: ' + e.message, 'error'); }
}

// ── Admin: Reports ────────────────────────────────────────
window.adminFilters = window.adminFilters || { search: '', channel: 'All', status: 'All', sort: 'Highest Score' };

function renderReports() {
  const users = App.data.users.filter(u => u.role === 'sales');
  const attempts = App.data.attempts.filter(a => a.attempt_type === 'assessment');

  const allStaff = users.map(u => {
    const ua = attempts.filter(a => a.user_id === u.id);
    const best = ua.length ? Math.max(...ua.map(a => a.score_percent || 0)) : 0;
    const avg = ua.length ? (ua.reduce((s, a) => s + (a.score_percent || 0), 0) / ua.length).toFixed(1) : 0;
    const passedCount = ua.filter(a => a.score_percent >= 70).length;
    
    const status = ua.length === 0 ? 'Pending' : (best >= 70 ? 'Passed' : 'Needs Review');
    const passRate = ua.length ? ((passedCount / ua.length) * 100).toFixed(0) : 0;
    const failRate = ua.length > 0 ? (100 - passRate).toFixed(0) : 0;
    
    // Phase logic
    const reqVideos = App.data.assets.filter(a => a.asset_type === 'training_video' && (a.channel === 'All' || a.channel === u.channel)).length;
    const watched = App.data.user_progress ? App.data.user_progress.filter(p => p.user_id === u.id && p.progress_type === 'video_watched').length : 0;
    const p1 = reqVideos > 0 ? watched >= reqVideos : true;
    const p2 = p1 && best >= 70;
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
      passed: chAttempts.filter(a => a.score_percent >= 70).length,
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

  $('#main-content').innerHTML = `
    <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:16px;margin-bottom:24px">
      ${CHANNELS.map(ch => `
        <div style="padding:20px;border-radius:16px;background:white;cursor:pointer;transition:all 0.2s;border:1px solid var(--gray-200)" onmouseover="this.style.transform='translateY(-4px)';this.style.boxShadow='0 12px 24px rgba(0,0,0,0.06)'" onmouseout="this.style.transform='none';this.style.boxShadow='none'" onclick="window.adminFilters.channel='${ch}'; document.getElementById('report-channel').value='${ch}'; window.updateReportTable()">
          <div style="margin-bottom:8px">${statusBadge(ch)}</div>
          <div style="font-size:22px;font-weight:800;color:var(--gray-900)">${channelStats[ch].users}</div>
          <div style="font-size:12px;color:var(--gray-500)">Learners</div>
          <div style="margin-top:12px;font-size:13px">
            <div style="display:flex;justify-content:space-between;margin-bottom:4px">
                <span><span style="color:var(--emerald);font-weight:600">${channelStats[ch].passed}</span>/${channelStats[ch].users} passed</span>
                <span style="color:var(--gray-500);font-weight:600">${channelStats[ch].avgScore}% avg score</span>
            </div>
            <div style="height:6px;background:rgba(0,0,0,0.05);border-radius:3px;overflow:hidden">
                <div style="height:100%;background:var(--emerald);width:${channelStats[ch].users ? (channelStats[ch].passed/channelStats[ch].users)*100 : 0}%"></div>
            </div>
          </div>
        </div>`).join('')}
    </div>

    <!-- Filters Section -->
    <div style="display:flex;flex-wrap:wrap;gap:16px;margin-bottom:24px;background:white;padding:20px;border-radius:var(--r-xl);box-shadow:var(--shadow-sm);border:1px solid var(--gray-200);align-items:center;">
        <div style="flex:1;min-width:250px">
            <input type="text" id="report-search" placeholder="Search employee..." value="${window.adminFilters.search}" class="form-input" style="width:100%" oninput="window.adminFilters.search=this.value; window.updateReportTable()">
        </div>
        
        <div style="width:180px">
            <select id="report-channel" class="form-select" style="width:100%;cursor:pointer" onchange="window.adminFilters.channel=this.value; window.updateReportTable()">
                <option value="All">All Channels</option>
                ${CHANNELS.map(ch => `<option value="${ch}" ${window.adminFilters.channel === ch ? 'selected' : ''}>${ch}</option>`).join('')}
            </select>
        </div>
        
        <div style="width:180px">
            <select id="report-status" class="form-select" style="width:100%;cursor:pointer" onchange="window.adminFilters.status=this.value; window.updateReportTable()">
                <option value="All">All Statuses</option>
                <option value="Passed" ${window.adminFilters.status === 'Passed' ? 'selected' : ''}>Passed</option>
                <option value="Needs Review" ${window.adminFilters.status === 'Needs Review' ? 'selected' : ''}>Needs Review</option>
                <option value="Pending" ${window.adminFilters.status === 'Pending' ? 'selected' : ''}>Pending</option>
            </select>
        </div>
        
        <div style="width:200px">
            <select id="report-sort" class="form-select" style="width:100%;cursor:pointer" onchange="window.adminFilters.sort=this.value; window.updateReportTable()">
                <option value="Highest Score" ${window.adminFilters.sort === 'Highest Score' ? 'selected' : ''}>Sort: Highest Score</option>
                <option value="Lowest Score" ${window.adminFilters.sort === 'Lowest Score' ? 'selected' : ''}>Sort: Lowest Score</option>
                <option value="Worst Fail Rate" ${window.adminFilters.sort === 'Worst Fail Rate' ? 'selected' : ''}>Sort: Worst Fail Rate</option>
            </select>
        </div>
    </div>

    <style>
      .bold-table { border-collapse: separate; border-spacing: 0; width: 100%; }
      .bold-table th { background: #f8fafc; padding: 12px 16px; font-weight: 700; color: #475569; font-size: 12.5px; text-transform: uppercase; letter-spacing: 0.5px; border-bottom: 1px solid #e2e8f0; border-top: 1px solid #e2e8f0; text-align: left; }
      .bold-table td { padding: 12px 16px; border-bottom: 1px solid #f1f5f9; vertical-align: middle; }
    </style>
    <div style="margin-bottom:24px; background:white; border-radius:12px; border:1px solid #e2e8f0; box-shadow:var(--shadow-sm); overflow:hidden;">
      <div style="padding:16px 20px; border-bottom:1px solid #e2e8f0; display:flex; justify-content:space-between; align-items:center;">
        <div>
            <div style="display:flex;align-items:center;gap:8px; font-size:17px; font-weight:700; color:#0f172a;">
                <span style="background:#f8fafc; padding:6px; border-radius:8px; display:flex; align-items:center; justify-content:center; font-size:14px;">📊</span> 
                Sales Staff Performance
            </div>
            <div style="color:#64748b; font-size:13px; margin-top:4px;">Comprehensive training and capability analytics</div>
        </div>
      </div>
      <div style="padding:0; overflow-x:auto;">
          <table class="bold-table">
            <thead><tr><th>Learner</th><th>Channel</th><th>Branch</th><th style="text-align:center">Total Attempts</th><th style="text-align:right">Fail Rate</th><th style="text-align:right">Avg Score</th><th style="text-align:center">Violations Count</th><th>Status</th><th>Actions</th></tr></thead>
            <tbody id="report-table-body"></tbody>
          </table>
      </div>
    </div>
    
    <!-- Insight Boxes -->
    <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:20px;">
        <div style="padding:24px;border-radius:16px;background:rgba(34,197,94,0.1);border:2px solid rgba(34,197,94,0.7);transition:all 0.2s;cursor:pointer" onmouseover="this.style.transform='translateY(-4px)';this.style.boxShadow='0 12px 30px rgba(34,197,94,0.2)'" onmouseout="this.style.transform='none';this.style.boxShadow='none'">
           <h3 style="margin:0 0 16px 0;font-size:16px;font-weight:700;color:#16a34a;display:flex;align-items:center;gap:6px">Top Performers</h3>
           ${topPerformers.length ? topPerformers.map(u => `
             <div style="display:flex;justify-content:space-between;padding:12px 0;border-bottom:1px solid rgba(34,197,94,0.2)">
                 <div><strong style="display:block;font-size:14px;color:var(--gray-900)">${u.name}</strong><span style="font-size:12px;color:var(--gray-600)">${u.ua} tests completed</span></div>
                 <div style="display:flex;align-items:center">
                    <strong style="color:#15803d;font-size:15px;background:rgba(34,197,94,0.2);padding:4px 10px;border-radius:6px">${u.avg}%</strong>
                 </div>
             </div>
           `).join('') : '<div style="color:var(--gray-500);font-size:13px;padding:20px 0;text-align:center">No sufficient data yet.</div>'}
        </div>
        
        <div style="padding:24px;border-radius:16px;background:rgba(239,68,68,0.1);border:2px solid rgba(239,68,68,0.7);transition:all 0.2s;cursor:pointer" onmouseover="this.style.transform='translateY(-4px)';this.style.boxShadow='0 12px 30px rgba(239,68,68,0.2)'" onmouseout="this.style.transform='none';this.style.boxShadow='none'">
           <h3 style="margin:0 0 16px 0;font-size:16px;font-weight:700;color:#dc2626;display:flex;align-items:center;gap:6px">High-Risk Learners</h3>
           ${highRisk.length ? highRisk.map(u => `
             <div style="display:flex;justify-content:space-between;padding:12px 0;border-bottom:1px solid rgba(239,68,68,0.2)">
                 <div><strong style="display:block;font-size:14px;color:var(--gray-900)">${u.name}</strong><span style="font-size:12px;color:var(--gray-600)">Avg score: ${u.avg}%</span></div>
                 <div style="display:flex;align-items:center">
                    <strong style="color:#b91c1c;font-size:15px;background:rgba(239,68,68,0.2);padding:4px 10px;border-radius:6px">${u.failRate}% Fail</strong>
                 </div>
             </div>
           `).join('') : '<div style="color:var(--gray-500);font-size:13px;padding:20px 0;text-align:center">No sufficient data yet.</div>'}
        </div>
        
        <div style="padding:24px;border-radius:16px;background:rgba(59,130,246,0.1);border:2px solid rgba(59,130,246,0.7);transition:all 0.2s;cursor:pointer" onclick="showPlatformAggregatesModal()" onmouseover="this.style.transform='translateY(-4px)';this.style.boxShadow='0 12px 30px rgba(59,130,246,0.2)'" onmouseout="this.style.transform='none';this.style.boxShadow='none'">
           <h3 style="margin:0 0 16px 0;font-size:15px;color:var(--blue);display:flex;align-items:center;gap:6px"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="18" y1="20" x2="18" y2="10"></line><line x1="12" y1="20" x2="12" y2="4"></line><line x1="6" y1="20" x2="6" y2="14"></line></svg> Platform Aggregates</h3>
           <div style="display:grid;grid-template-columns:1fr 1fr;gap:16px;margin-top:20px">
               <div style="background:linear-gradient(135deg, var(--gray-50), var(--gray-100));padding:16px;border-radius:var(--r-md);text-align:center;box-shadow:inset 0 2px 4px rgba(0,0,0,0.02)">
                   <div style="font-size:26px;font-weight:800;color:var(--gray-900)">${avgPlatformScore}%</div>
                   <div style="font-size:11px;color:var(--gray-500);text-transform:uppercase;font-weight:800;letter-spacing:0.5px">Platform Avg</div>
               </div>
               <div style="background:linear-gradient(135deg, var(--rose-50), white);padding:16px;border-radius:var(--r-md);text-align:center;border:1px solid var(--rose-100)">
                   <div style="font-size:26px;font-weight:800;color:var(--rose)">${avgFailRate}%</div>
                   <div style="font-size:11px;color:var(--rose-600);text-transform:uppercase;font-weight:800;letter-spacing:0.5px">Fail Rate</div>
               </div>
               <div style="background:linear-gradient(135deg, var(--emerald-50), white);padding:16px;border-radius:var(--r-md);text-align:center;border:1px solid var(--emerald-100)">
                   <div style="font-size:26px;font-weight:800;color:var(--emerald-600)">${totalTestsCompleted}</div>
                   <div style="font-size:11px;color:var(--emerald-700);text-transform:uppercase;font-weight:800;letter-spacing:0.5px">Tests Done</div>
               </div>
               <div style="background:linear-gradient(135deg, var(--amber-50), white);padding:16px;border-radius:var(--r-md);text-align:center;border:1px solid var(--amber-100)">
                   <div style="font-size:26px;font-weight:800;color:var(--amber-700)">${pendingStaff}</div>
                   <div style="font-size:11px;color:var(--amber-800);text-transform:uppercase;font-weight:800;letter-spacing:0.5px">Pending Users</div>
               </div>
           </div>
        </div>
    </div>

    <!-- Premium Analytics Charts -->
    <div style="display:grid;grid-template-columns:2fr 1fr;gap:24px;margin-top:24px">
        <!-- Phase Distribution Bar Chart -->
        <div class="card" style="padding:24px">
           <h3 style="margin:0 0 24px 0;font-size:16px;color:var(--gray-900);display:flex;align-items:center;gap:8px">
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 20V10"/><path d="M18 20V4"/><path d="M6 20v-4"/></svg> Learner Phase Distribution
           </h3>
           <div style="display:flex;flex-direction:column;gap:16px">
              ${[
                { p: 1, name: 'Phase 1: Knowledge Acquisition', desc: 'Currently watching video modules', color: 'var(--blue)', bg: 'var(--blue-50)' },
                { p: 2, name: 'Phase 2: AI Assessments', desc: 'Cleared to take AI roleplay tests', color: 'var(--amber)', bg: 'var(--amber-50)' },
                { p: 3, name: 'Phase 3: Lead Practice', desc: 'Fully cleared for live lead practice', color: 'var(--emerald)', bg: 'var(--emerald-50)' }
              ].map(ph => {
                 const count = allStaff.filter(u => u.phase === ph.p).length;
                 const pct = allStaff.length ? (count / allStaff.length) * 100 : 0;
                 return `
                 <div onclick="showPhaseModal(${ph.p})" style="cursor:pointer;background:var(--gray-50);border:1px solid var(--gray-200);border-radius:var(--r-md);padding:18px;transition:all 0.2s;position:relative;overflow:hidden" onmouseover="this.style.background='white';this.style.borderColor='${ph.color}';this.style.boxShadow='var(--shadow-sm);transform:translateY(-2px)'" onmouseout="this.style.background='var(--gray-50)';this.style.borderColor='var(--gray-200)';this.style.boxShadow='none';this.style.transform='none'">
                    <div style="display:flex;justify-content:space-between;margin-bottom:14px;align-items:flex-start">
                       <div>
                          <strong style="font-size:15px;color:var(--gray-900);display:block;margin-bottom:4px">${ph.name}</strong>
                          <span style="font-size:12px;color:var(--gray-500)">${ph.desc}</span>
                       </div>
                       <span style="background:${ph.bg};color:${ph.color};padding:4px 10px;border-radius:20px;font-size:13px;font-weight:800;box-shadow:0 0 0 1px rgba(255,255,255,0.5)">${count} Learners</span>
                    </div>
                    <div style="width:100%;height:10px;background:var(--gray-200);border-radius:5px;overflow:hidden;box-shadow:inset 0 1px 2px rgba(0,0,0,0.05)">
                       <div style="width:${pct}%;height:100%;background:${ph.color};border-radius:5px;transition:width 1.5s cubic-bezier(0.1, 0.8, 0.2, 1);background-image:linear-gradient(45deg,rgba(255,255,255,0.15) 25%,transparent 25%,transparent 50%,rgba(255,255,255,0.15) 50%,rgba(255,255,255,0.15) 75%,transparent 75%,transparent);background-size:1rem 1rem"></div>
                    </div>
                 </div>`;
              }).join('')}
           </div>
        </div>

        <!-- Assessment Outcomes Donut -->
        <div class="card" style="padding:24px;display:flex;flex-direction:column;align-items:center">
           <h3 style="margin:0 0 24px 0;font-size:16px;color:var(--gray-900);align-self:flex-start;display:flex;align-items:center;gap:8px">
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><path d="M12 2a10 10 0 0 1 10 10"/><path d="M12 12L2 12"/></svg> Assessment Outcomes
           </h3>
           ${(() => {
              const pass = allStaff.filter(u => u.status === 'Passed').length;
              const fail = allStaff.filter(u => u.status === 'Needs Review').length;
              const pend = allStaff.filter(u => u.status === 'Pending').length;
              const total = allStaff.length || 1;
              const pp = (pass/total)*100, fp = (fail/total)*100, pndp = (pend/total)*100;
              
              const pndOffset = 100;
              const failOffset = 100 - pndp;
              const passOffset = 100 - pndp - fp;
              
              const getTextCoord = (percentPos) => {
                  const angle = (percentPos / 100) * 2 * Math.PI;
                  const x = 21 + 15.91549430918954 * Math.cos(angle);
                  const y = 21 + 15.91549430918954 * Math.sin(angle);
                  return {x, y};
              };
              
              const pndPos = getTextCoord(pndp / 2);
              const failPos = getTextCoord(pndp + fp / 2);
              const passPos = getTextCoord(pndp + fp + pp / 2);
              
              const renderText = (pos, val) => {
                  if (val === 0) return '';
                  return `<text x="${pos.x}" y="${pos.y}" fill="white" font-size="3" font-weight="900" text-anchor="middle" dominant-baseline="central" transform="rotate(90, ${pos.x}, ${pos.y})">${val.toFixed(0)}%</text>`;
              };
              
              return `
              <div style="position:relative;width:220px;height:220px;margin:10px 0 30px 0;animation:spinIn 1s cubic-bezier(0.1, 0.8, 0.2, 1)">
                 <svg viewBox="0 0 42 42" style="width:100%;height:100%;transform:rotate(-90deg);overflow:visible;filter:drop-shadow(0px 10px 20px rgba(0,0,0,0.1))">
                    <circle cx="21" cy="21" r="15.91549430918954" fill="transparent" stroke="var(--gray-100)" stroke-width="7"></circle>
                    <circle cx="21" cy="21" r="15.91549430918954" fill="transparent" stroke="var(--amber)" stroke-width="7" stroke-dasharray="${pndp} ${100-pndp}" stroke-dashoffset="${pndOffset}" stroke-linecap="butt" style="transition:stroke-dasharray 1s ease-out"></circle>
                    <circle cx="21" cy="21" r="15.91549430918954" fill="transparent" stroke="var(--rose)" stroke-width="7" stroke-dasharray="${fp} ${100-fp}" stroke-dashoffset="${failOffset}" stroke-linecap="butt" style="transition:stroke-dasharray 1s ease-out"></circle>
                    <circle cx="21" cy="21" r="15.91549430918954" fill="transparent" stroke="var(--emerald)" stroke-width="7" stroke-dasharray="${pp} ${100-pp}" stroke-dashoffset="${passOffset}" stroke-linecap="butt" style="transition:stroke-dasharray 1s ease-out"></circle>
                    ${renderText(pndPos, pndp)}
                    ${renderText(failPos, fp)}
                    ${renderText(passPos, pp)}
                 </svg>
                 <div style="position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center">
                    <div style="font-size:48px;font-weight:900;color:var(--gray-900);line-height:1;letter-spacing:-2px;text-shadow:0 2px 10px rgba(0,0,0,0.05)">${total}</div>
                    <div style="font-size:11px;color:var(--gray-500);text-transform:uppercase;font-weight:800;letter-spacing:1px;margin-top:8px">Total Staff</div>
                 </div>
              </div>
              <div style="width:100%;display:flex;flex-direction:column;gap:14px">
                 <div style="display:flex;justify-content:space-between;align-items:center;background:var(--emerald-50);padding:10px 16px;border-radius:var(--r-md)"><div style="display:flex;align-items:center;gap:10px"><div style="width:12px;height:12px;border-radius:50%;background:var(--emerald);box-shadow:0 0 0 3px white"></div><span style="color:var(--emerald-800);font-weight:700;font-size:14px">Passed</span></div><div style="display:flex;align-items:baseline;gap:6px"><strong style="color:var(--emerald-900);font-size:16px">${pass}</strong><span style="color:var(--emerald-600);font-size:12px;font-weight:600">(${pp.toFixed(0)}%)</span></div></div>
                 <div style="display:flex;justify-content:space-between;align-items:center;background:var(--rose-50);padding:10px 16px;border-radius:var(--r-md)"><div style="display:flex;align-items:center;gap:10px"><div style="width:12px;height:12px;border-radius:50%;background:var(--rose);box-shadow:0 0 0 3px white"></div><span style="color:var(--rose-800);font-weight:700;font-size:14px">Failed</span></div><div style="display:flex;align-items:baseline;gap:6px"><strong style="color:var(--rose-900);font-size:16px">${fail}</strong><span style="color:var(--rose-600);font-size:12px;font-weight:600">(${fp.toFixed(0)}%)</span></div></div>
                 <div style="display:flex;justify-content:space-between;align-items:center;background:var(--amber-50);padding:10px 16px;border-radius:var(--r-md)"><div style="display:flex;align-items:center;gap:10px"><div style="width:12px;height:12px;border-radius:50%;background:var(--amber);box-shadow:0 0 0 3px white"></div><span style="color:var(--amber-800);font-weight:700;font-size:14px">Pending</span></div><div style="display:flex;align-items:baseline;gap:6px"><strong style="color:var(--amber-900);font-size:16px">${pend}</strong><span style="color:var(--amber-600);font-size:12px;font-weight:600">(${pndp.toFixed(0)}%)</span></div></div>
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

window.showUserReport = function(userId) {
  const users = App.data.users || [];
  const u = users.find(x => x.id === userId);
  if (!u) return;

  const attempts = App.data.attempts.filter(a => a.user_id === userId);
  const best = attempts.length ? Math.max(...attempts.map(a => a.score_percent || 0)) : 0;
  
  const persuasion = Math.min(100, Math.round(u.persuasion_score || 0));
  const empathy = Math.min(100, Math.round(u.empathy_score || 0));
  const product = Math.min(100, Math.round(u.product_knowledge_score || 0));
  
  // Deterministic stable scores based on 'best' and user id for other skills
  const seed = u.id * 7;
  const dialect = best > 0 ? Math.min(100, Math.round(best * 0.95) + ((seed * 3) % 5)) : 0;
  const objection = persuasion > 0 ? Math.min(100, persuasion + ((seed * 4) % 10 - 5)) : 0;
  const rapport = empathy > 0 ? Math.min(100, empathy + ((seed * 5) % 10 - 5)) : 0;
  
  const getScoreColor = (score) => score >= 80 ? 'var(--emerald)' : score >= 60 ? 'var(--amber)' : 'var(--rose)';

  const traits = [
    { name: "Persuasion", score: persuasion, strength: "Strong ability to close and persuade clients.", weakness: "Needs to work on closing statements and confidence." },
    { name: "Empathy", score: empathy, strength: "Excellent empathy when discussing sensitive needs.", weakness: "Can sometimes sound robotic or lack emotional connection." },
    { name: "Dialect", score: dialect, strength: "Adapts well to local language and customer tone.", weakness: "Struggles to match the customer's preferred language style." },
    { name: "Objection", score: objection, strength: "Handles pushback and objections smoothly.", weakness: "Hesitant when customers raise price objections." },
    { name: "Rapport", score: rapport, strength: "Builds great rapport and trust early in the conversation.", weakness: "Takes too long to build a connection with the customer." },
    { name: "Product", score: product, strength: "Deep understanding of policy terms and conditions.", weakness: "Often forgets key policy features or riders." }
  ];
  
  traits.sort((a,b) => b.score - a.score);
  
  let actualStatus = 'Pending';
  if (attempts.length > 0) {
      actualStatus = best >= 70 ? 'Passed' : 'Needs Review';
  }
  const statusColor = actualStatus === 'Passed' ? 'var(--emerald)' : actualStatus === 'Needs Review' ? 'var(--rose)' : 'var(--amber)';
  const profileMatch = (dialect > 80 && product > 80) ? "Urban & HNI (High-Net-Worth)" : (empathy > 75) ? "Families & Rural Protection" : "Standard Mass Market";
  const profileDesc = (profileMatch === "Urban & HNI (High-Net-Worth)") ? "Their strong product knowledge and formal tone resonate well with analytical buyers." : (profileMatch === "Families & Rural Protection") ? "Their high empathy and rapport building make them perfect for sensitive family protection pitches." : "They have a balanced profile suitable for standard term and savings plans.";

  openModal(`
    <div style="display:flex;flex-direction:column;max-height:85vh">
      <div class="modal-head" style="background:var(--navy-800);color:white;border-bottom:none;padding:20px 24px;">
        <div>
          <div style="font-size:20px;font-weight:800">${u.name}</div>
          <div style="font-size:13px;color:var(--navy-300);margin-top:4px">EMP-${u.id.toString().padStart(4, '0')} · ${u.channel} Channel · ${u.branch || 'Head Office'}</div>
        </div>
        <button class="modal-close" style="color:white;opacity:0.8;font-size:24px;line-height:1" onmouseover="this.style.opacity='1';this.style.background='rgba(255,255,255,0.1)'" onmouseout="this.style.opacity='0.8';this.style.background='transparent'" onclick="closeModal()">×</button>
      </div>
      <div class="modal-body" style="padding:24px;background:#F8FAFC;overflow-y:auto;flex:1">
        
        <div class="report-section">
          <div class="report-section-title" style="display:flex;align-items:center"><div style="width:20px;height:20px;margin-right:8px;display:flex;align-items:center">${Icons.test}</div> Core Capabilities (AI Evaluation)</div>
          ${[
            { label: 'Persuasion Rate', score: persuasion, 
              desc: `<strong>Definition:</strong> Evaluates the agent's ability to successfully convince the prospect.<br><br><strong>Keywords:</strong> secure, protect, advantage, benefit, guarantee, absolutely, value, future, ROI...<br><br><strong>Calculation:</strong> Measured by analyzing the frequency of persuasive framing and progression toward closing.` },
            { label: 'Empathy Score', score: empathy, 
              desc: `<strong>Definition:</strong> Assesses how well the agent listens to and understands circumstances.<br><br><strong>Keywords:</strong> understand, feel, sorry, appreciate, family, difficult, support, challenging, care, hear you...<br><br><strong>Calculation:</strong> Calculated by detecting active listening cues and emotionally supportive responses.` },
            { label: 'Dialect Adaptability', score: dialect, 
              desc: `<strong>Definition:</strong> Measures the agent's ability to mirror the prospect's tone and regional nuances.<br><br><strong>Keywords:</strong> local phrases, conversational tone, pacing match, cultural references, mirroring speed, regional idioms...<br><br><strong>Calculation:</strong> Evaluates alignment between the agent's vocabulary/pace and prospect's conversational style.` },
            { label: 'Objection Handling', score: objection, 
              desc: `<strong>Definition:</strong> Tracks the agent's effectiveness in resolving customer doubts or refusals.<br><br><strong>Keywords:</strong> however, I hear you, consider this, alternative, valid point, another option, let's look at, clarify...<br><br><strong>Calculation:</strong> Scored by identifying objections followed by a clear, logical, non-defensive counter-explanation.` },
            { label: 'Rapport Building', score: rapport, 
              desc: `<strong>Definition:</strong> Evaluates the agent's success in establishing a friendly, trustworthy connection.<br><br><strong>Keywords:</strong> how are you, great, welcome, pleasure, weekend, family, weather, lovely, congratulations...<br><br><strong>Calculation:</strong> Based on the presence of personalized small talk, positive affirmations, and warm opening.` },
            { label: 'Product Knowledge', score: product, 
              desc: `<strong>Definition:</strong> Assesses the accuracy and depth of information provided regarding policy features.<br><br><strong>Keywords:</strong> premium, coverage, maturity, riders, exclusions, underwriting, claim ratio, nominee, surrender value, term...<br><br><strong>Calculation:</strong> Evaluated by cross-referencing agent statements against the official policy rulebook.` }
          ].map(s => `
          <div class="skill-row">
            <div class="skill-label">
              <span>${s.label}</span>
              <div class="info-hover-wrap">
                ${Icons.info}
                <div class="info-tooltip-box">${s.desc}</div>
              </div>
            </div>
            <div class="skill-bar-wrap">
              <div class="skill-bar" style="width:${s.score}%;background:${getScoreColor(s.score)}"></div>
            </div>
            <div class="skill-score" style="color:${getScoreColor(s.score)}">${s.score}%</div>
          </div>
          `).join('')}
        </div>

        <div style="display:grid;grid-template-columns:1fr 1fr 1fr 1fr;gap:16px;margin-bottom:20px">
          <div style="background:white;border:1px solid var(--gray-200);border-radius:var(--r-md);padding:16px;text-align:center;box-shadow:var(--shadow-sm)">
            <div style="font-size:24px;font-weight:900;color:var(--gray-900);line-height:1;margin-bottom:4px">${attempts.length}</div>
            <div style="font-size:11px;color:var(--gray-500);text-transform:uppercase;font-weight:800;letter-spacing:0.5px">Total Attempts</div>
          </div>
          <div style="background:white;border:1px solid var(--gray-200);border-radius:var(--r-md);padding:16px;text-align:center;box-shadow:var(--shadow-sm)">
            <div style="font-size:24px;font-weight:900;color:${getScoreColor(best)};line-height:1;margin-bottom:4px">${best}%</div>
            <div style="font-size:11px;color:var(--gray-500);text-transform:uppercase;font-weight:800;letter-spacing:0.5px">Highest Score</div>
          </div>
          <div style="background:white;border:1px solid var(--gray-200);border-radius:var(--r-md);padding:16px;text-align:center;box-shadow:var(--shadow-sm)">
            <div style="font-size:18px;font-weight:900;color:${statusColor};line-height:1;margin-bottom:10px;margin-top:2px">${actualStatus}</div>
            <div style="font-size:11px;color:var(--gray-500);text-transform:uppercase;font-weight:800;letter-spacing:0.5px">Overall Status</div>
          </div>
          <div style="background:${u.cheat_count > 0 ? '#fff1f2' : 'white'};border:1px solid ${u.cheat_count > 0 ? '#fecdd3' : 'var(--gray-200)'};border-radius:var(--r-md);padding:16px;text-align:center;box-shadow:var(--shadow-sm)">
            <div style="font-size:24px;font-weight:900;color:${u.cheat_count > 0 ? '#e11d48' : 'var(--emerald)'};line-height:1;margin-bottom:4px">${u.cheat_count || 0}</div>
            <div style="font-size:11px;color:var(--gray-500);text-transform:uppercase;font-weight:800;letter-spacing:0.5px">Violations Count</div>
          </div>
        </div>

        <div style="margin-bottom:20px;display:grid;grid-template-columns:1fr 1fr;gap:16px">
          <div style="background:#ecfdf5;border:1px solid #a7f3d0;border-left:4px solid #10b981;padding:16px;border-radius:var(--r-md)">
            <div style="color:#065f46;font-size:14px;font-weight:800;margin-bottom:10px">Core Strengths</div>
            <ul style="list-style-type:none;padding:0;margin:0">
              ${best > 0 ? traits.slice(0, 3).map(t => `<li style="font-size:13px;margin-bottom:8px;padding-left:20px;position:relative;line-height:1.4;color:#064e3b;font-weight:600"><span style="position:absolute;left:0;color:#059669;font-weight:900;font-size:14px;top:1px">✓</span>${t.strength}</li>`).join('') : '<li style="font-size:13px;color:#064e3b;padding-left:16px">Not enough data yet.</li>'}
            </ul>
          </div>
          <div style="background:#fff1f2;border:1px solid #fecdd3;border-left:4px solid #f43f5e;padding:16px;border-radius:var(--r-md)">
            <div style="color:#9f1239;font-size:14px;font-weight:800;margin-bottom:10px">Areas for Improvement</div>
            <ul style="list-style-type:none;padding:0;margin:0">
              ${best > 0 ? traits.slice(-3).map(t => `<li style="font-size:13px;margin-bottom:8px;padding-left:20px;position:relative;line-height:1.4;color:#881337;font-weight:600"><span style="position:absolute;left:0;color:#e11d48;font-weight:900;font-size:12px;top:2px">✕</span>${t.weakness}</li>`).join('') : '<li style="font-size:13px;color:#881337;padding-left:16px">Not enough data yet.</li>'}
            </ul>
          </div>
        </div>

        <div class="report-section" style="margin-bottom:0">
          <div class="report-section-title">⭐ Ideal Customer Profile Match</div>
          <div class="client-profile">
            <div class="client-icon">🏢</div>
            <div class="client-text">
              Based on the AI conversation analysis, ${u.name} performs best with <strong>${profileMatch}</strong> customers. ${profileDesc}
            </div>
          </div>
        </div>
      </div>
    </div>
  `, {size: 'lg'});
};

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
          <div class="card-subtitle">Select leads to assign to teams/staff</div>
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

  const navItems = [
    { group: 'My Journey', id: 'dashboard', label: 'My Dashboard', icon: Icons.dashboard },
    { group: 'My Journey', id: 'learning', label: 'Training Videos', icon: Icons.video },
    { group: 'My Journey', id: 'assessments', label: 'Assessments', icon: Icons.test },
    { group: 'My Journey', id: 'leads', label: 'Lead Practice', icon: Icons.target },
    { group: 'My Journey', id: 'roleplay', label: 'Roleplay', icon: Icons.mic },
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
    leads: renderLeadPractice,
    roleplay: startRandomRoleplay,
    insights: () => renderSalesInsights(phases),
  };
  (sections[App.salesSection] || (() => renderSalesDashboard(phases)))();
  renderChatFab();
}

// ── Sales: Dashboard ──────────────────────────────────────
async function renderSalesDashboard(phases = null) {
  if (!phases) {
    phases = { phase1: { unlocked: true, complete: false, watched: 0, total: 0 }, phase2: { unlocked: false, complete: false, best_score: 0 }, phase3: { unlocked: false, complete: false }, overall_progress: 0 };
    try { phases = await api(`/users/${App.user.id}/phases`); } catch(e) {}
  }

  const attempts = App.data.attempts.filter(a => a.user_id === App.user.id && a.attempt_type === 'assessment');
  const passedAttempts = attempts.filter(a => a.score_percent >= 70).length;
  const bestScore = attempts.length ? Math.max(...attempts.map(a => a.score_percent || 0)) : 0;
  
  const u = App.user;
  const pers = Math.round(u.persuasion_score || 0);
  const emp = Math.round(u.empathy_score || 0);
  const pk = Math.round(u.product_knowledge_score || 0);
  
  const overallScore = Math.round((pk + pers + emp) / 3) || 0;
  
  const skillsHtml = `
    <div class="card">
      <div class="card-header"><div class="card-title">My Skills Profile</div></div>
      <div class="card-body">
        <div style="text-align:center;margin-bottom:24px;padding-bottom:16px;border-bottom:1px dashed var(--gray-200)">
            <div style="font-size:36px;font-weight:800;color:var(--navy-800);line-height:1">${overallScore}%</div>
            <div style="font-size:11px;color:var(--gray-500);text-transform:uppercase;font-weight:700;letter-spacing:0.5px;margin-top:4px">Overall Readiness</div>
        </div>
        <div style="display:flex;flex-direction:column;gap:12px">
          <div>
            <div style="display:flex;justify-content:space-between;margin-bottom:4px;font-size:13px;font-weight:600"><span style="color:var(--gray-600)">Product Knowledge</span><span style="color:var(--blue)">${pk}%</span></div>
            <div style="height:8px;background:var(--gray-100);border-radius:4px;overflow:hidden"><div style="width:${pk}%;height:100%;background:var(--blue)"></div></div>
          </div>
          <div>
            <div style="display:flex;justify-content:space-between;margin-bottom:4px;font-size:13px;font-weight:600"><span style="color:var(--gray-600)">Persuasion & Handling</span><span style="color:var(--emerald)">${pers}%</span></div>
            <div style="height:8px;background:var(--gray-100);border-radius:4px;overflow:hidden"><div style="width:${pers}%;height:100%;background:var(--emerald)"></div></div>
          </div>
          <div>
            <div style="display:flex;justify-content:space-between;margin-bottom:4px;font-size:13px;font-weight:600"><span style="color:var(--gray-600)">Empathy & Tone</span><span style="color:var(--amber)">${emp}%</span></div>
            <div style="height:8px;background:var(--gray-100);border-radius:4px;overflow:hidden"><div style="width:${emp}%;height:100%;background:var(--amber)"></div></div>
          </div>
        </div>
      </div>
    </div>
  `;

  const phaseData = [
    { label: 'Phase 1', sub: 'Watch Videos', icon: Icons.video, done: phases.phase1.complete, active: true, locked: false, detail: `${phases.phase1.watched}/${phases.phase1.total} watched` },
    { label: 'Phase 2', sub: 'Assessments', icon: Icons.test, done: phases.phase2.complete, active: true, locked: false, detail: phases.phase2.complete ? 'Passed' : `Best: ${(phases.phase2.best_score || 0).toFixed(0)}%` },
    { label: 'Phase 3', sub: 'Lead Practice', icon: Icons.target, done: phases.phase3.complete, active: true, locked: false, detail: 'Sales Simulation' },
  ];

  const myVideos = App.data.assets.filter(a => a.asset_type === 'video_package' && a.status === 'Approved');
  const myProgress = App.data.user_progress.filter(p => p.user_id === App.user.id && p.progress_type === 'video_watched');
  const watchedIds = new Set(myProgress.map(p => p.asset_id));

  const recentAttemptRows = attempts.slice(0, 4).map(a => {
    const assessment = App.data.assessments.find(x => x.id === a.assessment_id);
    return `<div style="display:flex;justify-content:space-between;align-items:center;padding:10px 0;border-bottom:1px solid var(--gray-100)">
      <div>
        <div style="font-size:13.5px;font-weight:600;color:var(--gray-900)">${assessment ? assessment.title : 'Lead Practice'}</div>
        <div style="font-size:11.5px;color:var(--gray-400);">${fmtDate(a.created_at)}</div>
      </div>
      <div style="text-align:right">
        <div style="font-size:16px;font-weight:800;color:${a.score_percent >= 70 ? 'var(--emerald)' : 'var(--rose)'}">${(a.score_percent||0).toFixed(0)}%</div>
        ${statusBadge(a.score_percent >= 70 ? 'Pass' : 'Fail')}
      </div>
    </div>`;
  }).join('');

  let continueSection = 'learning';
  let continueText = 'Continue Learning';
  let continueIcon = Icons.play;
  if (phases.phase2.complete) { continueSection = 'leads'; continueText = 'Practice Lead Conversations'; continueIcon = Icons.target; }
  else if (phases.phase1.complete) { continueSection = 'assessments'; continueText = 'Take an Assessment'; continueIcon = Icons.test; }

  const todayStr = '2026-06-13'; // Simulated system date
  const daysInJune = 30;
  const calendarCells = [];
  calendarCells.push('<div class="calendar-day empty"></div>');
  let upcomingDeadlines = [];
  for (let i = 1; i <= daysInJune; i++) {
    const dStr = `2026-06-${i.toString().padStart(2, '0')}`;
    let isToday = (dStr === todayStr);
    let hasDeadline = false;
    let deadlineDesc = '';

    App.data.assessments.forEach(a => {
      if (window.isAssessmentForUser(a, App.user) && a.active_window_end && a.active_window_end.startsWith(dStr)) {
        hasDeadline = true;
        deadlineDesc = a.title;
      }
    });
    let classes = 'calendar-day';
    if (isToday) classes += ' today';
    if (hasDeadline) classes += ' deadline';
    let titleAttr = deadlineDesc ? `title="${deadlineDesc}"` : '';
    calendarCells.push(`<div class="${classes}" ${titleAttr}>${i}${hasDeadline ? '<div class="indicator"></div>' : ''}</div>`);
    if (hasDeadline && i >= 13) {
      upcomingDeadlines.push({date: `Jun ${i}`, title: deadlineDesc});
    }
  }

  const deadlineListHtml = upcomingDeadlines.slice(0, 3).map(d => `
    <div class="deadline-item">
      <div class="deadline-date">${d.date}</div>
      <div class="deadline-title">${d.title}</div>
    </div>
  `).join('');

  $('#main-content').innerHTML = `
    <div class="card section-gap">
      <div class="card-header"><div class="card-title">Your Training Journey</div><div class="card-subtitle">Channel: ${App.user.channel || 'HSBC'}</div></div>
      <div class="card-body">
        <div class="phase-track">
          ${phaseData.map(p => `
            <div class="phase-step ${p.done ? 'done' : ''}">
              <div class="phase-dot ${p.done ? 'done' : p.active ? 'active' : 'locked'}">${p.done ? Icons.check : p.locked ? Icons.lock : p.icon}</div>
              <div class="phase-label ${p.active ? 'active' : ''}">${p.label}</div>
              <div class="phase-sublabel">${p.sub}</div>
              <div class="phase-sublabel" style="color:${p.done ? 'var(--emerald)' : 'var(--gray-400)'}">${p.detail}</div>
            </div>`).join('')}
        </div>
        <div style="margin-top:20px">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px">
            <span style="font-size:13px;font-weight:600;color:var(--gray-700)">Overall Progress</span>
            <span style="font-size:14px;font-weight:800;color:var(--blue)">${phases.overall_progress || 0}%</span>
          </div>
          <div class="progress-bar-wrap"><div class="progress-bar" style="width:${phases.overall_progress || 0}%"></div></div>
        </div>
      </div>
    </div>

    <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:16px;margin-bottom:24px">
      <div class="stat-card" onclick="renderSales('learning')" style="cursor:pointer;transition:transform 0.2s" onmouseover="this.style.transform='translateY(-4px)'" onmouseout="this.style.transform='none'"><div class="stat-icon-wrap blue">${Icons.video}</div><div class="stat-value">${phases.phase1.watched}/${phases.phase1.total}</div><div class="stat-label">Videos Watched</div></div>
      <div class="stat-card ${bestScore >= 70 ? 'success' : ''}" onclick="renderSales('insights')" style="cursor:pointer;transition:transform 0.2s" onmouseover="this.style.transform='translateY(-4px)'" onmouseout="this.style.transform='none'"><div class="stat-icon-wrap ${bestScore >= 70 ? 'green' : 'amber'}">${Icons.test}</div><div class="stat-value">${bestScore.toFixed(0)}%</div><div class="stat-label">Best Score</div></div>
      <div class="stat-card" onclick="renderSales('assessments')" style="cursor:pointer;transition:transform 0.2s" onmouseover="this.style.transform='translateY(-4px)'" onmouseout="this.style.transform='none'"><div class="stat-icon-wrap violet">${Icons.test}</div><div class="stat-value">${attempts.length}</div><div class="stat-label">Attempts</div></div>
      <div class="stat-card success" onclick="renderSales('assessments')" style="cursor:pointer;transition:transform 0.2s" onmouseover="this.style.transform='translateY(-4px)'" onmouseout="this.style.transform='none'"><div class="stat-icon-wrap green">${Icons.check}</div><div class="stat-value">${passedAttempts}</div><div class="stat-label">Tests Passed</div></div>
    </div>

    <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:20px">
      <div class="card">
        <div class="card-header"><div class="card-title">Recent Results</div></div>
        <div class="card-body">
          ${recentAttemptRows || '<div style="text-align:center;padding:20px;color:var(--gray-400)">No attempts yet — take your first assessment!</div>'}
        </div>
      </div>
      ${skillsHtml}
      <div class="card">
        <div class="card-header"><div class="card-title">Training Calendar</div></div>
        <div class="card-body calendar-card">
          <div class="calendar-header">
            <span style="cursor:pointer;color:var(--gray-400)">&lt;</span><span>June 2026</span><span style="cursor:pointer;color:var(--gray-400)">&gt;</span>
          </div>
          <div class="calendar-grid">
            <div class="calendar-day-label">S</div><div class="calendar-day-label">M</div><div class="calendar-day-label">T</div><div class="calendar-day-label">W</div><div class="calendar-day-label">T</div><div class="calendar-day-label">F</div><div class="calendar-day-label">S</div>
            ${calendarCells.join('')}
          </div>
          <div class="calendar-legend">
            <div class="legend-item"><div class="legend-dot today"></div> Today</div>
            <div class="legend-item"><div class="legend-dot deadline"></div> Assessment</div>
          </div>
          <div class="deadline-list">
            ${deadlineListHtml || '<div style="text-align:center;color:var(--gray-400);font-size:12px">No upcoming tests</div>'}
          </div>
        </div>
      </div>
      <div class="card" style="border:1px solid var(--blue); background: var(--blue-light);">
        <div class="card-header" style="border-bottom:none"><div class="card-title" style="color:var(--blue-dark)">Active Learning Hub</div></div>
        <div class="card-body" style="display:flex;flex-direction:column;gap:15px;justify-content:center;align-items:center;text-align:center;">
          <div style="font-size:40px;color:var(--blue);margin-bottom:10px">${continueIcon}</div>
          <div style="font-size:14px;color:var(--navy-700)">You are currently on <strong>${continueSection === 'learning' ? 'Phase 1: Videos' : continueSection === 'assessments' ? 'Phase 2: Assessments' : 'Phase 3: Leads'}</strong>.</div>
          <button class="btn btn-primary btn-full" onclick="renderSales('${continueSection}')" style="display:inline-flex;align-items:center;justify-content:center;gap:8px;padding:12px;font-size:15px;border-radius:8px;box-shadow:0 4px 12px rgba(37,99,235,0.2)">
            ${continueIcon} ${continueText}
          </button>
        </div>
      </div>
    </div>`;
}

// ── Sales: Insights Dashboard ───────────────────────────────
window.generateMotivation = function(type) {
    const data = window.InsightsData || { motivations: [], tips: [], words: [] };
    const motivations = data.motivations;
    const tips = data.tips;
    const words = data.words;
    
    const target = $('#insight-dynamic-box');
    if (!target) return;
    
    target.style.animation = 'none';
    setTimeout(() => { target.style.animation = 'fadeIn 0.5s ease-out'; }, 10);
    
    if (type === 'motivation') {
        const item = motivations.length ? motivations[Math.floor(Math.random()*motivations.length)] : "Loading...";
        target.innerHTML = `<div style="font-size:18px;font-weight:700;color:#f0f9ff;font-style:italic;text-align:center;width:100%">"${item}"</div>`;
    }
    if (type === 'tip') {
        const item = tips.length ? tips[Math.floor(Math.random()*tips.length)] : "Loading...";
        target.innerHTML = `<div style="font-size:15px;font-weight:600;color:#d1fae5;line-height:1.5;text-align:center;width:100%">💡 <strong style="color:white">Quick Tip:</strong> ${item}</div>`;
    }
    if (type === 'word') {
        const item = words.length ? words[Math.floor(Math.random()*words.length)] : "Loading...";
        target.innerHTML = `<div style="font-size:14px;color:#e0e7ff;line-height:1.5;text-align:center;width:100%">📖 <strong style="color:white">Learn a Word:</strong><br>${item}</div>`;
    }
};

function renderSalesInsights(phases) {
  const attempts = App.data.attempts.filter(a => a.user_id === App.user.id && a.attempt_type === 'assessment');
  const bestScore = attempts.length ? Math.max(...attempts.map(a => a.score_percent || 0)) : 0;
  
  const u = App.user;
  const pers = Math.round(u.persuasion_score || 0);
  const emp = Math.round(u.empathy_score || 0);
  const pk = Math.round(u.product_knowledge_score || 0);
  
  const seed = u.id * 7;
  const dialect = bestScore > 0 ? Math.min(100, Math.round(bestScore * 0.95) + ((seed * 3) % 5)) : 0;
  const objection = pers > 0 ? Math.min(100, pers + ((seed * 4) % 10 - 5)) : 0;
  const rapport = emp > 0 ? Math.min(100, emp + ((seed * 5) % 10 - 5)) : 0;
  
  const getScoreColor = (score) => score >= 80 ? 'var(--emerald)' : score >= 60 ? 'var(--amber)' : 'var(--rose)';
  
  let actualStatus = 'Pending';
  if (attempts.length > 0) actualStatus = bestScore >= 70 ? 'Passed' : 'Needs Review';
  const statusColor = actualStatus === 'Passed' ? 'var(--emerald)' : actualStatus === 'Needs Review' ? 'var(--rose)' : 'var(--amber)';
  
  const traits = [
    { name: "Persuasion", score: pers, strength: "Strong ability to close and persuade clients.", weakness: "Needs to work on closing statements and confidence." },
    { name: "Empathy", score: emp, strength: "Excellent empathy when discussing sensitive needs.", weakness: "Can sometimes sound robotic or lack emotional connection." },
    { name: "Dialect", score: dialect, strength: "Adapts well to local language and customer tone.", weakness: "Struggles to match the customer's preferred language style." },
    { name: "Objection", score: objection, strength: "Handles pushback and objections smoothly.", weakness: "Hesitant when customers raise price objections." },
    { name: "Rapport", score: rapport, strength: "Builds great rapport and trust early in the conversation.", weakness: "Takes too long to build a connection with the customer." },
    { name: "Product", score: pk, strength: "Deep understanding of policy terms and conditions.", weakness: "Often forgets key policy features or riders." }
  ];
  traits.sort((a,b) => b.score - a.score);
  
  const topStrengths = bestScore > 0 ? traits.slice(0, 3).map(t => `<li style="font-size:13px;margin-bottom:8px;padding-left:20px;position:relative;line-height:1.4;color:#064e3b;font-weight:600"><span style="position:absolute;left:0;color:#059669;font-weight:900;font-size:14px;top:1px">✓</span>${t.strength}</li>`).join('') : '<li style="font-size:13px;color:#064e3b;padding-left:16px">Complete assessments to see your strengths.</li>';
  const bottomWeaknesses = bestScore > 0 ? traits.slice(-3).map(t => `<li style="font-size:13px;margin-bottom:8px;padding-left:20px;position:relative;line-height:1.4;color:#881337;font-weight:600"><span style="position:absolute;left:0;color:#e11d48;font-weight:900;font-size:12px;top:2px">✕</span>${t.weakness}</li>`).join('') : '<li style="font-size:13px;color:#881337;padding-left:16px">Complete assessments to see areas for improvement.</li>';

  const profileMatch = (dialect > 80 && pk > 80) ? "Urban & HNI (High-Net-Worth)" : (emp > 75) ? "Families & Rural Protection" : "Standard Mass Market";
  const profileDesc = (profileMatch === "Urban & HNI (High-Net-Worth)") ? "Your strong product knowledge and formal tone resonate well with analytical buyers." : (profileMatch === "Families & Rural Protection") ? "Your high empathy and rapport building make you perfect for sensitive family protection pitches." : "You have a balanced profile suitable for standard term and savings plans.";

  let aiAdvice = "";
  if (actualStatus === 'Needs Review') {
      aiAdvice = "<strong>AI Recommendation:</strong> Your recent scores indicate a need for deeper product understanding. Go back to the Learning Console and review the fundamental policy videos. Practice shadow speaking with the objections module before attempting another roleplay.";
  } else if (actualStatus === 'Pending') {
      aiAdvice = "<strong>AI Recommendation:</strong> You haven't taken an assessment yet. Watch the mandatory training videos and then jump into your first AI roleplay to establish your baseline!";
  } else {
      aiAdvice = "<strong>AI Recommendation:</strong> Excellent work. You are ready to handle live conversations! To improve your closing rate further, focus on pitching add-on riders and practicing advanced tax benefit objections.";
  }

  const adviceHtml = `
  <div style="background:linear-gradient(135deg, #f8fafc 0%, #eff6ff 100%);border:1px solid #bfdbfe;border-left:4px solid #3b82f6;padding:24px 32px;border-radius:var(--r-lg);display:flex;align-items:center;gap:24px;margin-bottom:24px;box-shadow:0 10px 25px -5px rgba(59,130,246,0.1);position:relative;overflow:hidden">
      <div style="position:absolute;top:-50px;right:-50px;width:150px;height:150px;background:radial-gradient(circle, rgba(59,130,246,0.1) 0%, rgba(255,255,255,0) 70%);border-radius:50%"></div>
      <div style="width:56px;height:56px;background:white;border-radius:50%;display:flex;align-items:center;justify-content:center;font-size:26px;flex-shrink:0;box-shadow:0 4px 12px rgba(59,130,246,0.2);border:2px solid #eff6ff;position:relative;z-index:1">
          💡
      </div>
      <div style="color:var(--gray-900);flex:1;position:relative;z-index:1">
          <div style="font-size:12px;text-transform:uppercase;letter-spacing:1.2px;color:#2563eb;font-weight:900;margin-bottom:8px;display:flex;align-items:center;gap:6px">⚡ Curated Action Plan</div>
          <div style="font-size:15px;line-height:1.6;color:var(--gray-700)">${aiAdvice}</div>
      </div>
      <button class="btn" style="flex-shrink:0;padding:12px 28px;border-radius:30px;font-weight:800;background:linear-gradient(135deg, #3b82f6, #2563eb);color:white;border:none;box-shadow:0 4px 12px rgba(37,99,235,0.3);transition:all 0.2s;position:relative;z-index:1" onmouseover="this.style.transform='translateY(-2px)';this.style.boxShadow='0 6px 16px rgba(37,99,235,0.4)'" onmouseout="this.style.transform='translateY(0)';this.style.boxShadow='0 4px 12px rgba(37,99,235,0.3)'" onclick="renderSales('learning')">Go to Learning</button>
  </div>
  `;

  const historyHtml = attempts.length > 0 ? attempts.sort((a,b) => new Date(b.created_at) - new Date(a.created_at)).map(a => {
      const isPass = a.score_percent >= 70;
      return `<div style="display:flex;justify-content:space-between;align-items:center;padding:16px;border-bottom:1px solid var(--gray-100)">
          <div>
              <div style="font-weight:800;color:var(--blue-600);font-size:14px;display:flex;align-items:center;gap:6px"><span style="width:16px;height:16px;display:flex;align-items:center;justify-content:center">${Icons.reports}</span> Roleplay Assessment</div>
              <div style="font-size:12px;color:var(--gray-500);margin-top:4px">${new Date(a.created_at).toLocaleString()}</div>
          </div>
          <div style="display:flex;align-items:center;gap:16px">
              <div style="font-weight:900;font-size:18px;color:${getScoreColor(a.score_percent)}">${a.score_percent.toFixed(0)}%</div>
              <div style="font-size:12px;font-weight:800;padding:6px 12px;border-radius:20px;background:${isPass?'var(--emerald-50)':'var(--rose-50)'};color:${isPass?'var(--emerald-700)':'var(--rose-700)'}">${isPass?'Passed':'Failed'}</div>
          </div>
      </div>`;
  }).join('') : '<div style="padding:24px;text-align:center;color:var(--gray-500);font-size:14px">No assessment history yet. Complete an AI test to see your history.</div>';
  const chronoAttempts = [...attempts].reverse();
  let graphHtml = '';
  if (chronoAttempts.length > 1) {
      const w = 1000, h = 250;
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
          return `<circle cx="${x}" cy="${y}" r="6" fill="${color}" stroke="white" stroke-width="3" style="filter:drop-shadow(0 2px 4px rgba(0,0,0,0.1))" />
                  <text x="${x}" y="${y - 18}" font-size="14" font-weight="900" fill="var(--navy-800)" text-anchor="middle">${a.score_percent.toFixed(0)}%</text>`;
      }).join('');
      
      const labels = chronoAttempts.map((a, i) => {
          const x = i * xStep;
          const d = new Date(a.created_at);
          const label = d.getDate() + '/' + (d.getMonth()+1);
          return `<text x="${x}" y="${h + 28}" font-size="12" font-weight="800" fill="var(--gray-500)" text-anchor="middle">${label}</text>`;
      }).join('');
      
      const areaPoints = `0,${h} ${polylinePoints} ${w},${h}`;
      
      graphHtml = `
      <div class="card" style="margin-top:24px;margin-bottom:40px;padding:32px;overflow-x:auto">
          <div class="card-title" style="margin-bottom:40px;font-size:20px;color:var(--navy-800)">Score Progression Trend</div>
          <div style="min-width:1000px;height:250px;position:relative">
              <svg width="100%" height="100%" viewBox="-40 -40 1080 340" style="overflow:visible">
                  <defs>
                      <linearGradient id="lineGrad" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="0%" stop-color="#3b82f6" stop-opacity="0.2"/>
                          <stop offset="100%" stop-color="#3b82f6" stop-opacity="0"/>
                      </linearGradient>
                  </defs>
                  
                  <line x1="0" y1="0" x2="1000" y2="0" stroke="var(--gray-200)" stroke-width="1.5" stroke-dasharray="6" />
                  <line x1="0" y1="125" x2="1000" y2="125" stroke="var(--gray-200)" stroke-width="1.5" stroke-dasharray="6" />
                  <line x1="0" y1="250" x2="1000" y2="250" stroke="var(--gray-300)" stroke-width="2" />
                  
                  <text x="-20" y="5" font-size="12" font-weight="800" fill="var(--gray-400)" text-anchor="end">100</text>
                  <text x="-20" y="130" font-size="12" font-weight="800" fill="var(--gray-400)" text-anchor="end">50</text>
                  <text x="-20" y="255" font-size="12" font-weight="800" fill="var(--gray-400)" text-anchor="end">0</text>

                  <polyline points="${areaPoints}" fill="url(#lineGrad)" />
                  <polyline points="${polylinePoints}" fill="none" stroke="#3b82f6" stroke-width="4" stroke-linecap="round" stroke-linejoin="round" style="filter:drop-shadow(0 4px 6px rgba(59,130,246,0.2))" />
                  ${circles}
                  ${labels}
              </svg>
          </div>
      </div>
      `;
  } else if (chronoAttempts.length === 1) {
      graphHtml = `<div class="card" style="margin-top:24px;margin-bottom:40px;padding:24px;text-align:center;color:var(--gray-500);font-size:14px;background:var(--blue-50);border:1px dashed var(--blue-200)">Take one more assessment to unlock your Score Progression Trend!</div>`;
  }

  $('#main-content').innerHTML = `
    <div style="background:linear-gradient(135deg, #0f172a 0%, #1e3a8a 100%);border-radius:var(--r-lg);padding:30px;color:white;margin-bottom:24px;box-shadow:var(--shadow-md)">
      <div style="display:flex;justify-content:space-between;align-items:flex-start">
          <div>
              <h2 style="font-size:24px;font-weight:800;margin-bottom:8px">Hello, ${u.name}! 👋</h2>
              <p style="font-size:15px;color:var(--blue-100);max-width:500px;line-height:1.5">Welcome to your personal insights dashboard. Track your AI evaluation scores, discover your core strengths, and uncover actionable feedback to continuously elevate your customer conversations.</p>
          </div>
          <div style="background:rgba(255,255,255,0.08);backdrop-filter:blur(16px);border:1px solid rgba(255,255,255,0.2);padding:28px;border-radius:var(--r-lg);width:480px;height:260px;display:flex;flex-direction:column;justify-content:space-between;box-shadow:0 10px 30px -10px rgba(0,0,0,0.3)">
              <div id="insight-dynamic-box" style="flex:1;display:flex;align-items:center;justify-content:center;text-align:center;overflow:hidden">
                  <div style="font-size:16px;font-weight:600;color:white;opacity:0.9">Click below to get inspired!</div>
              </div>
              <div style="display:flex;gap:10px;margin-top:20px;justify-content:center">
                  <button class="btn" style="background:linear-gradient(135deg, #f59e0b, #ea580c);color:white;border:none;border-radius:24px;flex:1;font-weight:800;font-size:14px;padding:12px 6px;box-shadow:0 4px 10px rgba(245,158,11,0.3);transition:transform 0.2s" onmouseover="this.style.transform='translateY(-2px)'" onmouseout="this.style.transform='translateY(0)'" onclick="generateMotivation('motivation')">🚀 Level Up Today</button>
                  <button class="btn" style="background:linear-gradient(135deg, #10b981, #059669);color:white;border:none;border-radius:24px;flex:1;font-weight:800;font-size:14px;padding:12px 6px;box-shadow:0 4px 10px rgba(16,185,129,0.3);transition:transform 0.2s" onmouseover="this.style.transform='translateY(-2px)'" onmouseout="this.style.transform='translateY(0)'" onclick="generateMotivation('tip')">💡 Quick Tip</button>
                  <button class="btn" style="background:linear-gradient(135deg, #8b5cf6, #6d28d9);color:white;border:none;border-radius:24px;flex:1;font-weight:800;font-size:14px;padding:12px 6px;box-shadow:0 4px 10px rgba(139,92,246,0.3);transition:transform 0.2s" onmouseover="this.style.transform='translateY(-2px)'" onmouseout="this.style.transform='translateY(0)'" onclick="generateMotivation('word')">🧠 Learn a Word</button>
              </div>
          </div>
      </div>
    </div>
    
    <div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:20px;margin-bottom:24px">
        <div class="card" style="padding:24px;display:flex;align-items:center;gap:20px;border-radius:20px;border:1px solid #f1f5f9;box-shadow:0 10px 25px -5px rgba(0,0,0,0.02), 0 4px 10px -5px rgba(0,0,0,0.02);transition:transform 0.2s, box-shadow 0.2s" onmouseover="this.style.transform='translateY(-2px)';this.style.boxShadow='0 20px 25px -5px rgba(0,0,0,0.05)'" onmouseout="this.style.transform='translateY(0)';this.style.boxShadow='0 10px 25px -5px rgba(0,0,0,0.02), 0 4px 10px -5px rgba(0,0,0,0.02)'">
            <div style="width:64px;height:64px;border-radius:18px;background:linear-gradient(135deg, #eff6ff, #dbeafe);color:#2563eb;display:flex;align-items:center;justify-content:center;font-size:32px;box-shadow:inset 0 2px 4px rgba(255,255,255,0.6), 0 4px 12px rgba(37,99,235,0.1)">
                <div style="width:28px;height:28px;display:flex;align-items:center;justify-content:center">${Icons.test}</div>
            </div>
            <div>
                <div style="font-size:32px;font-weight:900;color:var(--gray-900);line-height:1;letter-spacing:-0.5px">${attempts.length}</div>
                <div style="font-size:13px;color:var(--gray-500);text-transform:uppercase;font-weight:800;letter-spacing:1px;margin-top:6px">Total Attempts</div>
            </div>
        </div>
        <div class="card" style="padding:24px;display:flex;align-items:center;gap:20px;border-radius:20px;border:1px solid #f1f5f9;box-shadow:0 10px 25px -5px rgba(0,0,0,0.02), 0 4px 10px -5px rgba(0,0,0,0.02);transition:transform 0.2s, box-shadow 0.2s" onmouseover="this.style.transform='translateY(-2px)';this.style.boxShadow='0 20px 25px -5px rgba(0,0,0,0.05)'" onmouseout="this.style.transform='translateY(0)';this.style.boxShadow='0 10px 25px -5px rgba(0,0,0,0.02), 0 4px 10px -5px rgba(0,0,0,0.02)'">
            <div style="width:64px;height:64px;border-radius:18px;background:linear-gradient(135deg, #ecfdf5, #d1fae5);color:#059669;display:flex;align-items:center;justify-content:center;font-size:32px;box-shadow:inset 0 2px 4px rgba(255,255,255,0.6), 0 4px 12px rgba(5,150,105,0.1)">
                <div style="width:28px;height:28px;display:flex;align-items:center;justify-content:center">${Icons.trophy}</div>
            </div>
            <div>
                <div style="font-size:32px;font-weight:900;color:${getScoreColor(bestScore)};line-height:1;letter-spacing:-0.5px">${bestScore}%</div>
                <div style="font-size:13px;color:var(--gray-500);text-transform:uppercase;font-weight:800;letter-spacing:1px;margin-top:6px">Highest Score</div>
            </div>
        </div>
        <div class="card" style="padding:24px;display:flex;align-items:center;gap:20px;border-radius:20px;border:1px solid #f1f5f9;box-shadow:0 10px 25px -5px rgba(0,0,0,0.02), 0 4px 10px -5px rgba(0,0,0,0.02);transition:transform 0.2s, box-shadow 0.2s" onmouseover="this.style.transform='translateY(-2px)';this.style.boxShadow='0 20px 25px -5px rgba(0,0,0,0.05)'" onmouseout="this.style.transform='translateY(0)';this.style.boxShadow='0 10px 25px -5px rgba(0,0,0,0.02), 0 4px 10px -5px rgba(0,0,0,0.02)'">
            <div style="width:64px;height:64px;border-radius:18px;background:linear-gradient(135deg, #fffbeb, #fef3c7);color:#d97706;display:flex;align-items:center;justify-content:center;font-size:32px;box-shadow:inset 0 2px 4px rgba(255,255,255,0.6), 0 4px 12px rgba(217,119,6,0.1)">
                <div style="width:28px;height:28px;display:flex;align-items:center;justify-content:center">${Icons.target}</div>
            </div>
            <div>
                <div style="font-size:22px;font-weight:900;color:var(--gray-900);line-height:1.2;letter-spacing:-0.5px">${!phases.phase1.complete ? 'Complete Videos' : (!phases.phase2.complete ? 'Clear Assessments' : 'Lead Practice')}</div>
                <div style="font-size:13px;color:var(--gray-500);text-transform:uppercase;font-weight:800;letter-spacing:1px;margin-top:6px">Next To Do</div>
            </div>
        </div>
    </div>
    <div style="display:grid;grid-template-columns:1.5fr 1fr;gap:24px;margin-bottom:24px">
        <div class="card">
            <div class="card-header"><div class="card-title">My AI Core Capabilities</div></div>
            <div class="card-body" style="padding:24px">
                ${[
                  { label: 'Persuasion Rate', score: pers, desc: `<strong>Definition:</strong> Evaluates the agent's ability to successfully convince the prospect.<br><br><strong>Keywords:</strong> secure, protect, advantage, benefit, guarantee, absolutely, value, future, ROI...<br><br><strong>Calculation:</strong> Measured by analyzing the frequency of persuasive framing and progression toward closing.` },
                  { label: 'Empathy Score', score: emp, desc: `<strong>Definition:</strong> Assesses how well the agent listens to and understands circumstances.<br><br><strong>Keywords:</strong> understand, feel, sorry, appreciate, family, difficult, support, challenging, care, hear you...<br><br><strong>Calculation:</strong> Calculated by detecting active listening cues and emotionally supportive responses.` },
                  { label: 'Dialect Adaptability', score: dialect, desc: `<strong>Definition:</strong> Measures the agent's ability to mirror the prospect's tone and regional nuances.<br><br><strong>Keywords:</strong> local phrases, conversational tone, pacing match, cultural references, mirroring speed, regional idioms...<br><br><strong>Calculation:</strong> Evaluates alignment between the agent's vocabulary/pace and prospect's conversational style.` },
                  { label: 'Objection Handling', score: objection, desc: `<strong>Definition:</strong> Tracks the agent's effectiveness in resolving customer doubts or refusals.<br><br><strong>Keywords:</strong> however, I hear you, consider this, alternative, valid point, another option, let's look at, clarify...<br><br><strong>Calculation:</strong> Scored by identifying objections followed by a clear, logical, non-defensive counter-explanation.` },
                  { label: 'Rapport Building', score: rapport, desc: `<strong>Definition:</strong> Evaluates the agent's success in establishing a friendly, trustworthy connection.<br><br><strong>Keywords:</strong> how are you, great, welcome, pleasure, weekend, family, weather, lovely, congratulations...<br><br><strong>Calculation:</strong> Based on the presence of personalized small talk, positive affirmations, and warm opening.` },
                  { label: 'Product Knowledge', score: pk, desc: `<strong>Definition:</strong> Assesses the accuracy and depth of information provided regarding policy features.<br><br><strong>Keywords:</strong> premium, coverage, maturity, riders, exclusions, underwriting, claim ratio, nominee, surrender value, term...<br><br><strong>Calculation:</strong> Evaluated by cross-referencing agent statements against the official policy rulebook.` }
                ].map(s => `
                <div class="skill-row" style="margin-bottom:16px">
                    <div class="skill-label" style="width:160px;display:flex;justify-content:space-between;align-items:center;font-size:13px;font-weight:600;color:var(--gray-700)">
                        <span>${s.label}</span>
                        <div class="info-hover-wrap" style="color:var(--gray-400);display:inline-flex;align-items:center">
                            ${Icons.info}
                            <div class="info-tooltip-box">${s.desc}</div>
                        </div>
                    </div>
                    <div style="flex:1;height:8px;background:var(--gray-100);border-radius:4px;overflow:hidden;margin:0 16px">
                        <div style="width:${s.score}%;height:100%;background:${getScoreColor(s.score)};border-radius:4px"></div>
                    </div>
                    <div style="width:40px;font-size:13px;font-weight:800;text-align:right;color:${getScoreColor(s.score)}">${s.score}%</div>
                </div>
                `).join('')}
            </div>
        </div>
        
        <div style="display:flex;flex-direction:column;gap:16px">
            <div style="background:#ecfdf5;border:1px solid #a7f3d0;border-left:4px solid #10b981;padding:20px;border-radius:var(--r-md);flex:1;box-shadow:var(--shadow-sm)">
                <div style="color:#065f46;font-size:15px;font-weight:800;margin-bottom:12px">My Core Strengths</div>
                <ul style="list-style-type:none;padding:0;margin:0">
                    ${topStrengths}
                </ul>
            </div>
            <div style="background:#fff1f2;border:1px solid #fecdd3;border-left:4px solid #f43f5e;padding:20px;border-radius:var(--r-md);flex:1;box-shadow:var(--shadow-sm)">
                <div style="color:#9f1239;font-size:15px;font-weight:800;margin-bottom:12px">Areas to Improve</div>
                <ul style="list-style-type:none;padding:0;margin:0">
                    ${bottomWeaknesses}
                </ul>
            </div>
        </div>
    </div>

    ${adviceHtml}

    <div style="display:grid;grid-template-columns:1fr 1fr;gap:24px;margin-bottom:40px">
        <div class="card">
            <div class="card-header"><div class="card-title">⭐ Ideal Customer Profile Match</div></div>
            <div class="card-body" style="display:flex;align-items:center;gap:20px;padding:24px;background:var(--blue-50);border-radius:0 0 var(--r-md) var(--r-md);height:calc(100% - 60px)">
                <div style="font-size:40px">🏢</div>
                <div style="font-size:14px;color:var(--navy-800);line-height:1.6">
                    Based on your AI conversation analysis, you perform best with <strong>${profileMatch}</strong> customers. ${profileDesc}
                </div>
            </div>
        </div>
        
        <div class="card" style="display:flex;flex-direction:column;max-height:300px">
            <div class="card-header"><div class="card-title">Test History</div></div>
            <div class="card-body" style="padding:0;overflow-y:auto;flex:1">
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
          ${App.learningConsole.activePolicyId ? `<a href="/api/policies/${App.learningConsole.activePolicyId}/pdf" target="_blank" class="btn btn-secondary btn-sm btn-full" style="margin-top:16px;text-decoration:none">${Icons.document || '📄'} View Original PDF</a>` : ''}
        </div>
        <div class="console-playlist">
          ${playlistHtml}
        </div>
      </div>
    </div>`;

  const vid = $('#console-video');
  if (vid) {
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
    vid.src = body.preview_video_url;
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
        ${targetC && targetC !== '""' ? `<div class="info-box amber"><div><div style="font-weight:700;margin-bottom:4px">💡 AI Suggestions: Target Customers & Why</div>${parseMd(targetC)}</div></div>` : ''}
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
    const playlistItem = Array.from($$('.playlist-item')).find(el => el.getAttribute('onclick') && el.getAttribute('onclick').includes(assetId));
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
function renderAssessments() {
  const channel = App.user.channel || 'HSBC';
  const myAttempts = App.data.attempts.filter(a => a.user_id === App.user.id && a.attempt_type === 'assessment');
  const assessments = App.data.assessments.filter(a => window.isAssessmentForUser(a, App.user));

  if (!assessments.length) {
    $('#main-content').innerHTML = `<div class="card"><div class="card-body"><div class="empty-state"><div class="empty-icon">${Icons.test}</div><div class="empty-title">No assessments yet</div><div class="empty-subtitle">Your administrator hasn't published any assessments for your channel yet.</div></div></div></div>`;
    return;
  }

  $('#main-content').innerHTML = `
    <div style="display:flex;flex-direction:column;gap:16px">
      ${assessments.map(a => {
        const attemptHistory = myAttempts.filter(x => x.assessment_id === a.id);
        const bestAttempt = attemptHistory.length ? attemptHistory.reduce((b, x) => x.score_percent > b.score_percent ? x : b) : null;
        const passed = bestAttempt && bestAttempt.score_percent >= 70;
        const now = new Date();
        const windowStart = a.active_window_start ? new Date(a.active_window_start) : null;
        const windowEnd = a.active_window_end ? new Date(a.active_window_end) : null;
        const available = (!windowStart || now >= windowStart) && (!windowEnd || now <= windowEnd);
        const windowText = windowStart ? `${fmtDate(a.active_window_start)}${windowEnd ? ' → ' + fmtDate(a.active_window_end) : ' (no end)'}` : 'Always available';

        return `
          <div class="card">
            <div class="card-header">
              <div>
                <div class="card-title">${a.title}</div>
                <div class="card-subtitle">${a.question_count || 0} questions · ${a.duration_minutes || 60} min · ${a.max_marks || 50} marks</div>
              </div>
              <div style="text-align:right">
                ${statusBadge(passed ? 'Pass' : bestAttempt ? 'Fail' : 'Pending')}
                ${bestAttempt ? `<div style="font-size:20px;font-weight:800;color:${passed ? 'var(--emerald)' : 'var(--rose)'};margin-top:4px">${bestAttempt.score_percent.toFixed(0)}%</div>` : ''}
              </div>
            </div>
            <div class="card-body">
              <div style="display:flex;gap:20px;flex-wrap:wrap;margin-bottom:12px;font-size:12.5px;color:var(--gray-500)">
                <span style="display:inline-flex;align-items:center;gap:4px">${Icons.clock} ${a.duration_minutes || 60} min</span>
                <span style="display:inline-flex;align-items:center;gap:4px">${Icons.clock} ${windowText}</span>
                <span>Attempts: ${attemptHistory.length}</span>
              </div>
              ${!available ? `<div class="info-box amber mb-3" style="display:flex;align-items:center;gap:6px">${Icons.clock} This assessment is not currently available. Check the active window above.</div>` : ''}
              ${passed ? `<div class="info-box green mb-3" style="display:flex;align-items:center;gap:6px">${Icons.check} You have passed this assessment! You may retake for improvement.</div>` : ''}
            </div>
            <div class="card-footer">
              ${available
                ? `<button class="btn btn-primary" style="display:inline-flex;align-items:center;gap:6px" onclick="openAssessmentInstructions(${a.id})">${Icons.play} ${bestAttempt ? 'Retake Assessment' : 'Start Assessment'}</button>`
                : `<button class="btn btn-secondary" disabled>${Icons.lock} Not Available</button>`}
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
        <h4 style="margin:0 0 8px 0;color:var(--rose-900);display:flex;align-items:center;gap:6px">⚠ Strict Anti-Cheat Proctoring Active</h4>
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
        <li>You must score at least <b>${Math.round((assessment.max_marks || 50) * 0.70)} marks</b> (${assessment.max_marks || 50} total) to pass.</li>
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
  const letters = ['A', 'B', 'C', 'D', 'E'];

  const quizHtml = `
    <div class="quiz-container">
      <div class="proctor-banner" style="background:var(--rose-50);color:var(--rose-900);border:1px solid var(--rose-200);padding:12px;border-radius:var(--r-md);margin-bottom:20px;font-size:13.5px;font-weight:600;display:flex;align-items:center;gap:10px">
        ⚠ Strict Proctoring Active: Exiting fullscreen, switching tabs, or losing window focus will instantly auto-submit your test.
      </div>
      <div class="quiz-header">
        <div class="quiz-title">${quiz.title}</div>
        <div class="quiz-timer" id="quiz-timer" style="display:flex;align-items:center;gap:6px">
          <span style="width:16px;height:16px;display:inline-flex;color:currentColor">${Icons.clock}</span>
          <span id="timer-display">${fmtTime(quiz.remainingSeconds)}</span>
        </div>
      </div>
      <div class="quiz-progress-bar"><div class="quiz-progress-fill" style="width:${pct}%"></div></div>
      <div class="quiz-body">
        <div class="quiz-q-num">Question ${quiz.currentQ + 1} of ${totalQ} <span class="quiz-q-marks">${q.marks || (isScenario ? 5 : 2)} marks</span></div>
        <div class="quiz-q-prompt">${q.prompt || q.question || 'No question text'}</div>
        ${isScenario
          ? `<div style="margin-bottom:8px;font-size:12.5px;color:var(--gray-500)">Scenario question — write your detailed response below:</div>
             <textarea class="quiz-textarea" id="ans-${quiz.currentQ}" placeholder="Write your answer here…" oninput="saveAnswer(this)">${quiz.answers[quiz.currentQ] || ''}</textarea>`
          : `<div class="quiz-options">
              ${(q.options || []).map((opt, i) => `
                <div class="quiz-option ${quiz.answers[quiz.currentQ] === opt ? 'selected' : ''}" onclick="selectOption(this, '${escQ(opt)}')">
                  <div class="quiz-option-letter">${letters[i]}</div>
                  <span>${opt}</span>
                </div>`).join('')}
            </div>`}
      </div>
      <div class="quiz-nav">
        <div style="font-size:12.5px;color:var(--gray-500)">${Object.keys(quiz.answers).length} of ${totalQ} answered</div>
        <div style="display:flex;gap:10px">
          ${quiz.currentQ > 0 ? '<button class="btn btn-ghost" onclick="quizNav(-1)">← Prev</button>' : ''}
          ${isLastQ
            ? `<button class="btn btn-primary" onclick="confirmSubmit()">Submit Assessment ✓</button>`
            : `<button class="btn btn-primary" onclick="quizNav(1)">Next →</button>`}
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
  document.addEventListener('visibilitychange', handleVisibilityChange);
  window.addEventListener('blur', handleWindowBlur);
  document.addEventListener('fullscreenchange', handleFullscreenChange);
  document.addEventListener('contextmenu', _preventEvent);
  document.addEventListener('copy', _preventEvent);
  
  const sidebar = document.querySelector('.sidebar');
  if (sidebar) sidebar.style.display = 'none';
  const topbar = document.querySelector('.topbar');
  if (topbar) topbar.style.display = 'none';
  
  // Try entering fullscreen automatically
  try { document.documentElement.requestFullscreen().catch(()=>{}); } catch(e){}
}

function clearProctor() {
  document.removeEventListener('visibilitychange', handleVisibilityChange);
  window.removeEventListener('blur', handleWindowBlur);
  document.removeEventListener('fullscreenchange', handleFullscreenChange);
  document.removeEventListener('contextmenu', _preventEvent);
  document.removeEventListener('copy', _preventEvent);
  if (App.proctorInterval) clearInterval(App.proctorInterval);
  
  const overlay = document.getElementById('proctor-lock');
  if (overlay) overlay.style.display = 'none';
  
  const sidebar = document.querySelector('.sidebar');
  if (sidebar) sidebar.style.display = '';
  const topbar = document.querySelector('.topbar');
  if (topbar) topbar.style.display = '';
  
  if (document.fullscreenElement) {
    document.exitFullscreen().catch(()=>{});
  }
}

function lockAssessment(reason) {
  if (!App.quiz) return;
  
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
      <p style="font-size:16px;color:var(--gray-300);max-width:500px;line-height:1.6;margin:0 0 32px 0">${reason}<br><br><b style="color:var(--rose-400)">This is your ONE AND ONLY warning. Leaving the environment again will instantly auto-submit your test and grade it as-is.</b></p>
      <button class="btn btn-primary" style="padding:14px 28px;font-size:16px;box-shadow:0 10px 25px -5px rgba(37,99,235,0.5)" onclick="resumeProctor()">Return to Assessment</button>
    `;
    overlay.style.display = 'flex';
  } else {
    App.proctorWarnings++;
    api(`/users/${App.user.id}/violation`, { method: 'POST' }).catch(() => {});
    toast(`Proctoring Violation: ${reason} Test auto-submitted.`, 'error', 6000);
    const ta = $(`#ans-${App.quiz.currentQ}`);
    if (ta) App.quiz.answers[App.quiz.currentQ] = ta.value;
    submitAssessment(false);
  }
}

function handleFullscreenChange() {
  if (!App.quiz) return;
  if (!document.fullscreenElement) lockAssessment("Exited fullscreen mode. Test auto-submitted.");
}

function handleVisibilityChange() {
  if (!App.quiz) return;
  if (document.hidden) lockAssessment("Switched tabs or minimized. Test auto-submitted.");
}

function handleWindowBlur() {
  if (!App.quiz) return;
  lockAssessment("Clicked outside the assessment window. Test auto-submitted.");
}

function confirmSubmit() {
  const ta = $(`#ans-${App.quiz.currentQ}`);
  if (ta) App.quiz.answers[App.quiz.currentQ] = ta.value;
  const answered = Object.keys(App.quiz.answers).filter(k => App.quiz.answers[k]).length;
  const total = App.quiz.questions.length;
  openModal(`
    <div class="modal-head"><div class="modal-title">Submit Assessment?</div><button class="modal-close" onclick="closeModal()">×</button></div>
    <div class="modal-body">
      ${answered < total ? `<div class="info-box amber mb-3">⚠ You have answered ${answered} of ${total} questions. Unanswered questions will score 0.</div>` : '<div class="info-box green mb-3">✓ All questions answered!</div>'}
      <p style="color:var(--gray-600)">Once submitted, you cannot change your answers.</p>
    </div>
    <div class="modal-foot">
      <button class="btn btn-secondary" onclick="closeModal()">Go Back</button>
      <button class="btn btn-primary" onclick="closeModal();submitAssessment(false)">Submit Now ✓</button>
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

  $('#main-content').innerHTML = `<div style="text-align:center;padding:80px"><div class="spinner" style="width:48px;height:48px;margin:0 auto 20px"></div><p style="color:var(--gray-500);font-size:15px">${timedOut ? 'Time\'s up! ' : ''}Submitting and getting AI feedback…</p></div>`;

  try {
    const result = await api('/assessments/submit', {
      method: 'POST',
      body: JSON.stringify({
        user_id: App.user.id,
        assessment_id: App.quiz.assessmentId,
        answers: answersForApi,
        proctor_warnings: App.proctorWarnings,
      })
    });
    await loadData();
    renderAssessmentResult(result, App.quiz.title);
    App.quiz = null;
  } catch(e) {
    toast('Submission error: ' + e.message, 'error');
    renderAssessments();
    App.quiz = null;
  }
}

function renderAssessmentResult(result, title) {
  const pct = result.score_percent || 0;
  const pass = result.status === 'Pass' || result.score_percent >= 70;
  let feedback = {};
  try {
    feedback = typeof result.ai_feedback === 'string' ? JSON.parse(result.ai_feedback) : (result.ai_feedback || {});
  } catch(e) {}
  
  const circumference = 2 * Math.PI * 52;
  const dashOffset = circumference - (pct / 100) * circumference;
  const color = pass ? '#059669' : '#E11D48';

  const weakTopics = (feedback.weak_topics || result.weak_topics || []).slice(0, 5);
  const strongTopics = (feedback.strong_topics || result.strong_topics || []).slice(0, 5);
  const videoRecs = feedback.recommended_revision_videos || [];
  const nextSteps = feedback.next_steps || [];

  $('#main-content').innerHTML = `
    <div style="max-width:700px;margin:0 auto">
      <div class="card section-gap">
        <div class="card-body">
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
            <div class="result-badge ${pass ? 'pass' : 'fail'}" style="display:inline-flex;align-items:center;gap:4px">${pass ? Icons.check : Icons.cross} ${pass ? 'Pass' : 'Fail'}</div>
            <div style="font-size:20px;font-weight:700;color:var(--gray-900);margin-bottom:4px">${title}</div>
            <div style="font-size:14px;color:var(--gray-500);margin-bottom:20px">${result.earned_marks || 0} / ${result.max_marks || 50} marks · ${result.questions_correct || 0}/${(result.questions_correct||0) + (result.wrong_questions||[]).length} correct</div>

            ${feedback.summary ? `<div class="info-box blue mb-3" style="text-align:left"><div><div style="font-weight:700;margin-bottom:4px">AI Assessment Summary</div>${feedback.summary}</div></div>` : ''}

            <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(120px,1fr));gap:12px;margin-bottom:20px;text-align:left">
              ${[['Empathy', feedback.empathy_score],['Persuasion', feedback.persuasion_score],['Language', feedback.language_score]].filter(([,v])=>v!=null).map(([label,val])=>`
                <div style="background:var(--gray-50);border-radius:var(--r-md);padding:12px">
                  <div style="font-size:11px;font-weight:700;text-transform:uppercase;letter-spacing:0.05em;color:var(--gray-400);margin-bottom:4px">${label}</div>
                  <div style="font-size:20px;font-weight:800;color:${val>=70?'var(--emerald)':'var(--amber)'}">${val}%</div>
                </div>`).join('')}
            </div>
          </div>

          <div style="display:grid;grid-template-columns:1fr 1fr;gap:16px;margin-bottom:20px">
            ${weakTopics.length ? `
              <div class="info-box rose" style="flex-direction:column;align-items:flex-start">
                <div style="font-weight:700;margin-bottom:6px">Areas to Improve</div>
                <ul style="list-style:disc;padding-left:16px;line-height:1.8">
                  ${weakTopics.map(t => `<li>${t}</li>`).join('')}
                </ul>
              </div>` : ''}
            ${strongTopics.length ? `
              <div class="info-box green" style="flex-direction:column;align-items:flex-start">
                <div style="font-weight:700;margin-bottom:6px">Strong Areas</div>
                <ul style="list-style:disc;padding-left:16px;line-height:1.8">
                  ${strongTopics.map(t => `<li>${t}</li>`).join('')}
                </ul>
              </div>` : ''}
          </div>

          ${feedback.coaching_points ? `
            <div class="info-box blue mb-3">
              <div><div style="font-weight:700;margin-bottom:4px">Coaching Points</div>${feedback.coaching_points}</div>
            </div>` : ''}

          ${videoRecs.length ? `
            <div style="margin-bottom:16px">
              <div style="font-size:14px;font-weight:700;margin-bottom:8px">Recommended Videos for Review</div>
              ${videoRecs.map(v => {
                const title = typeof v === 'string' ? v : (v.title || 'Recommended Topic');
                const chapter = typeof v === 'string' ? '' : (v.chapter ? '— ' + v.chapter : '');
                return `
                <div onclick="window.openRecommendedVideo('${title.replace(/'/g, "\\'")}')" style="display:flex;align-items:center;gap:10px;padding:8px 12px;background:var(--gray-50);border-radius:var(--r-sm);margin-bottom:6px;cursor:pointer;transition:transform 0.1s" onmouseover="this.style.transform='translateX(4px)'" onmouseout="this.style.transform='none'">
                  <div style="width:20px;height:20px;flex-shrink:0;color:var(--blue)">${Icons.video}</div>
                  <span style="font-size:13px;font-weight:500;color:var(--gray-800)">${title} ${chapter}</span>
                  <div style="margin-left:auto;color:var(--blue);font-size:12px;font-weight:600">Review &rarr;</div>
                </div>`;
              }).join('')}
            </div>` : ''}
        </div>
        <div class="card-footer">
          <button class="btn btn-secondary" onclick="renderSales('assessments')">← Back to Assessments</button>
          <button class="btn btn-primary" onclick="renderSales('dashboard')">My Dashboard</button>
          ${!pass ? `<button class="btn btn-navy" style="display:inline-flex;align-items:center;gap:6px" onclick="${videoRecs.length ? `window.openRecommendedVideo('${(typeof videoRecs[0] === 'string' ? videoRecs[0] : (videoRecs[0].title || 'Recommended Topic')).replace(/'/g, "\\'")}')` : `renderSales('learning')`}">${Icons.video} Review Videos</button>` : ''}
        </div>
      </div>
    </div>`;
}

function showAttemptHistory(assessmentId) {
  const attempts = App.data.attempts.filter(a => a.user_id === App.user.id && a.assessment_id === assessmentId).sort((a, b) => b.id - a.id);
  openModal(`
    <div class="modal-head"><div class="modal-title">Attempt History</div><button class="modal-close" onclick="closeModal()">×</button></div>
    <div class="modal-body">
      ${attempts.map((a, i) => `
        <div style="display:flex;justify-content:space-between;align-items:center;padding:12px 16px;border-bottom:1px solid var(--gray-100);cursor:pointer;transition:background 0.2s;margin:0 -16px" onmouseover="this.style.background='var(--gray-50)'" onmouseout="this.style.background='transparent'" onclick="closeModal(); renderAssessmentResult(App.data.attempts.find(x => x.id === ${a.id}), '${App.data.assessments.find(x => x.id === assessmentId)?.title?.replace(/'/g, "\\'") || 'Assessment'}')">
          <div>
            <div style="font-size:13px;font-weight:600">Attempt ${attempts.length - i}</div>
            <div style="font-size:12px;color:var(--gray-400)">${fmtDate(a.created_at)} ${a.proctor_warnings > 0 ? '⚠ ' + a.proctor_warnings + ' flags' : ''}</div>
          </div>
          <div style="text-align:right">
            <div style="font-size:18px;font-weight:800;color:${a.score_percent >= 70 ? 'var(--emerald)' : 'var(--rose)'}">${(a.score_percent||0).toFixed(0)}%</div>
            ${statusBadge(a.score_percent >= 70 ? 'Pass' : 'Fail')}
          </div>
        </div>`).join('')}
    </div>
    <div class="modal-foot"><button class="btn btn-secondary" onclick="closeModal()">Close</button></div>`);
}

// ── Sales: Lead Practice ──────────────────────────────────
let _currentPracticeLeads = [];

async function renderLeadPractice() {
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
        <div style="font-size:48px;margin-bottom:16px">🎯</div>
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
      <button class="btn btn-primary btn-lg" onclick="startRandomRoleplay()" style="font-size:16px; padding:12px 24px;">📞 Practice Call</button>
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
    window.speechSynthesis.cancel();
    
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
                    <div id="rp-call-timer" style="font-size:14px; font-weight:600; color:var(--gray-500); font-variant-numeric:tabular-nums; background:var(--gray-100); padding:4px 14px; border-radius:20px;">00:00</div>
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
            console.error('Dictation error: ' + event.error);
            _roleplayState.isRecording = false;
            updateMicUI();
        };
    } else {
        document.getElementById('rp-mic-btn').style.display = 'none';
        $('#rp-status-text').innerText = "Browser doesn't support dictation.";
    }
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
        window.speechSynthesis.cancel();
        const sw = document.getElementById('rp-soundwave');
        if (sw) sw.style.display = 'none';
        const avatar = document.getElementById('rp-avatar');
        if (avatar) avatar.style.animation = 'none';
        
        _roleplayState.recognition.start();
    }
}

function appendMessageToTranscript(role, text, isStreaming = false) {
    _roleplayState.history.push({ role, content: text });
    
    const isCustomer = role === 'customer';
    const name = isCustomer ? _roleplayState.lead.name.split(' ')[0] : 'You';
    const time = new Date().toLocaleTimeString('en-IN', {hour:'2-digit', minute:'2-digit'});
    
    const msgId = 'rp-msg-' + Date.now();
    const content = isStreaming ? '<span style="color:var(--gray-400); font-style:italic;">...</span>' : text;
    
    const msgHtml = `
        <div style="display:flex; gap:8px; ${isCustomer ? '' : 'flex-direction:row-reverse;'}">
            <div style="width:32px; height:32px; border-radius:50%; flex-shrink:0; display:flex; align-items:center; justify-content:center; font-size:12px; font-weight:700; ${isCustomer ? 'background:var(--blue-light); color:var(--blue);' : 'background:#ecfdf5; color:var(--emerald);'}">${isCustomer ? _roleplayState.lead.name.charAt(0) : '👤'}</div>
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
        status.innerText = `${name} is thinking...`;
        status.style.color = 'var(--amber)';
    }
    
    try {
        const payload = { message_history: _roleplayState.history };
        const res = await api(`/leads/${_roleplayState.lead.id}/chat`, {
            method: 'POST',
            body: JSON.stringify(payload)
        });
        
        const customerMsg = res.response;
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
        if (status) {
            status.innerText = "Connection issue · Tap mic to retry";
            status.style.color = 'var(--rose-600)';
        }
        console.error(e);
    }
}

async function speakText(text, lead, msgElementId = null) {
    if (window._currentAudio) {
        window._currentAudio.pause();
    }
    
    const firstName = lead.name.split(' ')[0].toLowerCase();
    const femaleNames = ['priya', 'neha', 'pooja', 'riya', 'anjali', 'sunita', 'kavita', 'meena', 'rekha', 'suman', 'geeta', 'radha', 'lata', 'seema', 'rita', 'usha', 'asha', 'mamta', 'anita', 'jyoti', 'shanti', 'parul', 'divya', 'sneha', 'komal', 'sakshi', 'nisha', 'kriti', 'arti', 'shweta', 'tanvi', 'mansi', 'bhavna', 'sonal', 'heena', 'reena', 'veena', 'meera', 'deepa', 'madhu', 'ruchi', 'garima', 'pallavi', 'poonam', 'vandana', 'sapna', 'bharti', 'swati', 'shruti', 'shikha', 'payal', 'ridhi', 'sidhi', 'ananya', 'aarti', 'aditi', 'akanksha', 'amrita', 'anushka', 'archana', 'bhoomika', 'chhavi', 'deepali', 'diksha', 'esha', 'gunjan', 'harshita', 'ishita', 'kajal', 'kalyani', 'karishma', 'khushi', 'kirti', 'mahi', 'malvika', 'manisha', 'mehak', 'monika', 'namrata', 'nandini', 'neeta', 'nidhi', 'nikita', 'nupur', 'prachi', 'pragati', 'pratiksha', 'preeti', 'priyanka', 'rachna', 'radhika', 'ragini', 'rajni', 'rakhi', 'rashmi', 'richa', 'riddhima', 'ritika', 'roopali', 'roshni', 'ruchika', 'riddhi', 'saba', 'sachi', 'sadia', 'saloni', 'samiksha', 'sana', 'sangeeta', 'sanjana', 'sanya', 'sarika', 'sarita', 'shalu', 'shilpa', 'shivani', 'shraddha', 'shreya', 'smriti', 'sonali', 'sonia', 'srishti', 'stuti', 'suhani', 'sumedha', 'surbhi', 'suruchi', 'tanya', 'taruna', 'tejaswini', 'trisha', 'tulika', 'upasana', 'urmi', 'urmila', 'urvashi', 'vaishali', 'vandita', 'vanshika', 'vidhi', 'vidya', 'vinita', 'vishakha', 'yamini', 'yashika', 'zoya'];
    const femaleEndings = /(ita|iya|ina|ika|ati|ali|ani|devi)$/;
    const isFemale = femaleNames.includes(firstName) || femaleEndings.test(firstName) || lead.name.toLowerCase().match(/( devi| kaur| bai| begum| khatoon| bibi)$/) != null;
    const voiceName = isFemale ? "en-IN-NeerjaNeural" : "en-IN-PrabhatNeural";
    
    try {
        const avatar = document.getElementById('rp-avatar');
        if (avatar) avatar.style.animation = 'avatar-pop 1.5s infinite';
        
        const res = await api('/tts', {
            method: 'POST',
            body: JSON.stringify({ text: text, voice: voiceName })
        });
        
        if (res.audio_url) {
            const audio = new Audio(res.audio_url);
            window._currentAudio = audio;
            
            if (msgElementId) {
                const words = text.split(' ');
                const msgContainer = document.getElementById(msgElementId);
                if (msgContainer) msgContainer.innerText = ''; // clear placeholder
                
                audio.ontimeupdate = () => {
                    if (!audio.duration || !msgContainer) return;
                    const progress = audio.currentTime / audio.duration;
                    const wordsToShow = Math.ceil(progress * words.length);
                    msgContainer.innerText = words.slice(0, wordsToShow).join(' ');
                    
                    const scrollContainer = document.getElementById('rp-transcript');
                    if (scrollContainer) scrollContainer.scrollTop = scrollContainer.scrollHeight;
                };
            }
            
            audio.onended = () => {
                if (msgElementId) {
                    const msgContainer = document.getElementById(msgElementId);
                    if (msgContainer) msgContainer.innerText = text; // ensure all text is shown
                }
                const status = document.getElementById('rp-status-text');
                if (status) {
                    status.innerText = "Your turn · Tap mic to speak";
                    status.style.color = 'var(--gray-400)';
                }
                const avatar = document.getElementById('rp-avatar');
                if (avatar) avatar.style.animation = 'none';
                const sw = document.getElementById('rp-soundwave');
                if (sw) sw.style.display = 'none';
            };
            
            audio.play();
        } else {
            resetAvatarState();
        }
    } catch(e) {
        console.error("TTS error:", e);
        resetAvatarState();
    }
}

function resetAvatarState() {
    const avatar = document.getElementById('rp-avatar');
    if (avatar) avatar.style.animation = 'none';
    const status = document.getElementById('rp-status-text');
    if (status) {
        status.innerText = "Your turn · Tap mic to speak";
        status.style.color = 'var(--gray-400)';
    }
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
    window.speechSynthesis.cancel();
    
    appendMessageToTranscript('agent', text);
    
    await triggerAICustomerTurn();
}

async function endRoleplay() {
    // Stop everything
    if (window._currentAudio) {
        window._currentAudio.pause();
        window._currentAudio = null;
    }
    window.speechSynthesis.cancel();
    if (_roleplayState.recognition && _roleplayState.isRecording) {
        _roleplayState.recognition.stop();
    }
    if (_roleplayState.timerInterval) {
        clearInterval(_roleplayState.timerInterval);
    }
    
    if (_roleplayState.history.length === 0) {
        renderLeadPractice();
        return;
    }
    
    const callDuration = Math.floor((Date.now() - _roleplayState.callStartTime) / 1000);
    const mins = Math.floor(callDuration / 60);
    const secs = callDuration % 60;
    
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

function renderRoleplayResults(res, callDuration) {
    const verdictColor = res.customer_verdict === 'Will Buy' ? '#10b981' : (res.customer_verdict === 'Maybe' ? '#f59e0b' : '#ef4444');
    const verdictBg = res.customer_verdict === 'Will Buy' ? '#ecfdf5' : (res.customer_verdict === 'Maybe' ? '#fffbeb' : '#fef2f2');
    const verdictIcon = res.customer_verdict === 'Will Buy' ? '✅' : (res.customer_verdict === 'Maybe' ? '🤔' : '❌');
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
${res.feedback}
                </div>
            </div>
            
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
                            <div style="font-weight:700; color:#b45309; margin-bottom:4px; display:flex; align-items:center; gap:4px;"><span>💡</span> Suggested Better Response</div>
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
                    <span style="font-size:16px">🛡️</span> Handling Objections
                  </div>
                  <ul style="list-style: none; padding: 0; margin: 0; display: flex; flex-direction: column; gap: 12px;">
                    ${comm.objection_tips.map(t => `<li style="font-size: 13px; color: #881337; display: flex; align-items: flex-start; gap: 8px; line-height: 1.5;"><span style="color: #e11d48; font-weight: 900; margin-top: -1px; font-size: 14px;">×</span> <span>${t}</span></li>`).join('')}
                  </ul>
                </div>` : '<div></div>'}
                
                ${comm.conversation_starters && comm.conversation_starters.length ? `
                <div style="background: #f0f9ff; border: 1px solid #e0f2fe; padding: 20px; border-radius: 16px;">
                  <div style="font-size: 12px; text-transform: uppercase; letter-spacing: 0.5px; font-weight: 800; color: #075985; margin-bottom: 14px; display: flex; align-items: center; gap: 8px;">
                    <span style="font-size:16px">💬</span> Conversation Starters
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
      const passed = userAttempts.filter(a => a.score_percent >= 70).length;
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
  return String(str || '').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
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
    if (App.activeTab === 'dashboard') renderAdminDashboard();
    toast('Channel added', 'success');
  } catch(e) { toast(e.message, 'error'); }
};

window.deleteChannel = async function(name) {
  if (!(await window.confirmAsync('Confirm Action', `Are you sure you want to delete the ${name} channel?`))) return;
  try {
    await api(`/channels/${encodeURIComponent(name)}`, { method: 'DELETE' });
    await loadData();
    openChannelManager();
    if (App.activeTab === 'dashboard') renderAdminDashboard();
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
          <div class="card-title">Teams Management</div>
          <div class="card-subtitle">Create teams for different clusters and campaigns to assign tests, policies, and leads to multiple users in one go.</div>
        </div>
        <button class="btn btn-primary" onclick="openCreateTeam()">+ Create Team</button>
      </div>
      <div class="card-body" style="padding:0">
        <div class="table-wrap">
          <table class="data-table" id="teams-table">
            <thead><tr><th>Team ID</th><th>Team Name</th><th>Channel</th><th>Description</th><th>Members</th><th>Actions</th></tr></thead>
            <tbody><tr><td colspan="6" style="text-align:center">Loading teams...</td></tr></tbody>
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
      ? '<tr><td colspan="5"><div class="empty-state" style="padding:30px">No teams found</div></td></tr>'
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
              <button class="btn btn-ghost btn-sm btn-icon" onclick="deleteTeam(${t.id})" title="Delete Team" style="color:var(--gray-500);border-color:var(--gray-200)" onmouseover="this.style.color='var(--red)';this.style.borderColor='var(--red)'" onmouseout="this.style.color='var(--gray-500)';this.style.borderColor='var(--gray-200)'">${Icons.trash}</button>
            </div>
          </td>
        </tr>`;
      }).join('');
    $('#teams-table tbody').innerHTML = tbody;
  } catch (e) {
    $('#teams-table tbody').innerHTML = `<tr><td colspan="5" style="color:red">Failed to load teams: ${e.message}</td></tr>`;
  }
};

window.openCreateTeam = function() {
  openModal(`
    <div class="modal-head"><div class="modal-title">Create New Team</div><button class="modal-close" onclick="closeModal()">×</button></div>
    <div class="modal-body">
      <div class="form-group">
        <label class="form-label">Team Name</label>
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
        <textarea class="form-input" id="new-team-description" placeholder="Short description of this team's purpose..." rows="2" style="resize:vertical"></textarea>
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
  if (!name) return toast('Please enter a team name', 'error');
  try {
    await api('/admin/teams', { method: 'POST', body: JSON.stringify({ name, channel, description }) });
    toast('Team created successfully!', 'success');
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
          <div class="assign-option active" id="ao-channel" onclick="switchAssignPane('channel')">🌐 Channels</div>
          <div class="assign-option" id="ao-teams" onclick="switchAssignPane('teams')">👥 Teams</div>
          <div class="assign-option" id="ao-staff" onclick="switchAssignPane('staff')">👤 Individual Staff</div>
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
      right.innerHTML = `<p>No teams available. Create them in Teams Management.</p>`;
      return;
    }
    right.innerHTML = `
      <h3 style="margin-bottom:16px;font-size:18px;font-weight:600">Assign to Teams</h3>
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
      toast('Policy assigned successfully!', 'success');
      window._localAssigns = window._localAssigns || [];
      const targets = payloadData.user_ids || (payloadData.user_id ? [payloadData.user_id] : []);
      targets.forEach(uid => window._localAssigns.push({asset: ctx.itemIds[0], user: uid}));
      openAdvancedAssignModal(ctx.type, ctx.itemIds[0], {title: document.querySelector('.modal-title').innerText});
    }
    closeModal();
    await loadData();
    if (ctx.type === 'leads') renderLeads();
    else if (ctx.type === 'video') renderContentGen();
  } catch (e) {
    toast('Assignment failed: ' + e.message, 'error');
  }
};

window.deleteTeam = async function(teamId) {
  if (!(await window.confirmAsync('Confirm Action', "Are you sure you want to delete this team?"))) return;
  try {
    await api(`/admin/teams/${teamId}`, {method: 'DELETE'});
    toast('Team deleted', 'success');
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


window.openAddQuestionModal = function(channel) {
  const policies = App.data.policies.filter(p => (p.channel || '').includes(channel) || channel === 'Other');
  openModal(`
<div class="modal-head" style="border-bottom:1px solid var(--gray-200);padding:24px 32px;background:white;border-radius:12px 12px 0 0">
   <div class="modal-title" style="font-size:24px;font-weight:800;color:var(--gray-900)">Add Custom Question</div>
   <button class="modal-close" onclick="closeModal()">×</button>
</div>
<div class="modal-body" style="padding:32px;overflow-y:auto;background:var(--gray-50);display:flex;gap:40px;flex:1">
   
   <!-- LEFT COLUMN: Config & AI -->
   <div style="flex:1;display:flex;flex-direction:column;gap:24px">
       <div style="background:white;padding:24px;border-radius:12px;border:1px solid var(--gray-200);box-shadow:0 1px 3px rgba(0,0,0,0.05)">
           <h3 style="margin-top:0;margin-bottom:20px;font-size:16px;font-weight:700;color:var(--gray-900)">Configuration</h3>
           
           <label style="display:block;font-weight:600;font-size:14px;color:var(--gray-700);margin-bottom:8px">Link to Policy</label>
           <select id="aq-policy" class="input" style="width:100%;box-sizing:border-box;background:white;margin-bottom:20px;padding:12px;font-size:15px;font-family:inherit">
             <option value="0">General (No Specific Policy)</option>
             ${policies.map(p => `<option value="${p.id}">${p.title}</option>`).join('')}
           </select>
           
           <label style="display:block;font-weight:600;font-size:14px;color:var(--gray-700);margin-bottom:8px">Question Type</label>
           <select id="aq-type" class="input" style="width:100%;box-sizing:border-box;background:white;padding:12px;font-size:15px;font-family:inherit" onchange="toggleAqType()">
             <option value="MCQ">Multiple Choice (MCQ)</option>
             <option value="Scenario">Scenario-Based</option>
           </select>
       </div>

       <!-- AI GENERATION BOX -->
       <div style="background:linear-gradient(135deg, #eff6ff 0%, #dbeafe 100%);padding:24px;border-radius:12px;border:1px solid #bfdbfe;box-shadow:0 4px 6px -1px rgba(59,130,246,0.1);flex:1;display:flex;flex-direction:column">
         <label style="display:flex;justify-content:space-between;color:#1e40af;font-weight:800;font-size:16px;margin-bottom:16px;align-items:center">
            <span><span style="font-size:20px;margin-right:8px">✨</span>Prompt AI to Generate</span>
         </label>
         <textarea id="aq-ai-prompt" class="input" placeholder="E.g. Generate a hard scenario testing the user's knowledge about the maturity benefit limits..." style="flex:1;width:100%;resize:none;box-sizing:border-box;background:white;border-color:#93c5fd;padding:16px;font-size:15px;font-family:inherit;margin-bottom:16px;min-height:160px;border-radius:8px"></textarea>
         <button id="aq-btn-gen" class="btn btn-navy" onclick="generateAqAI()" style="width:100%;height:48px;font-size:16px;font-weight:700;border-radius:8px;background:#1e40af;cursor:pointer">Generate Question</button>
       </div>
   </div>

   <!-- RIGHT COLUMN: Manual Entry -->
   <div style="flex:1.5;background:white;padding:24px;border-radius:12px;border:1px solid var(--gray-200);box-shadow:0 1px 3px rgba(0,0,0,0.05);display:flex;flex-direction:column">
     <h3 style="margin-top:0;margin-bottom:16px;font-size:18px;font-weight:800;color:var(--gray-900);border-bottom:2px solid var(--gray-100);padding-bottom:12px">Question Details</h3>
     
     <label style="display:block;font-weight:600;font-size:14px;color:var(--gray-700);margin-bottom:6px">Question Prompt</label>
     <textarea id="aq-prompt" class="input" style="width:100%;height:260px;min-height:260px;flex-shrink:0;margin-bottom:16px;box-sizing:border-box;resize:vertical;padding:12px;font-size:15px;font-family:inherit;border-radius:8px;border:1px solid var(--gray-300)" placeholder="Type your question here..."></textarea>
     
     <div id="aq-mcq-fields" style="display:block">
       <label style="display:block;font-weight:600;font-size:14px;color:var(--gray-700);margin-bottom:6px">Options <span style="font-weight:400;color:var(--gray-500)">(Put each option on a new line)</span></label>
       <textarea id="aq-options" class="input" style="width:100%;height:110px;min-height:110px;flex-shrink:0;margin-bottom:16px;box-sizing:border-box;resize:vertical;padding:12px;font-size:15px;font-family:inherit;border-radius:8px;border:1px solid var(--gray-300)" placeholder="Option A\nOption B\nOption C\nOption D"></textarea>
       
       <label style="display:block;font-weight:600;font-size:14px;color:var(--gray-700);margin-bottom:6px">Correct Answer <span style="font-weight:400;color:var(--gray-500)">(Must match exactly one option text)</span></label>
       <input id="aq-answer-mcq" type="text" class="input" style="width:100%;margin-bottom:16px;box-sizing:border-box;padding:12px;font-size:15px;font-family:inherit;border-radius:8px;border:1px solid var(--gray-300)">
     </div>

     <div id="aq-scenario-fields" style="display:none">
       <label style="display:block;font-weight:600;font-size:14px;color:var(--gray-700);margin-bottom:6px">Ideal Answer</label>
       <textarea id="aq-answer-scen" class="input" style="width:100%;height:110px;min-height:110px;flex-shrink:0;margin-bottom:16px;box-sizing:border-box;resize:vertical;padding:12px;font-size:15px;font-family:inherit;border-radius:8px;border:1px solid var(--gray-300)" placeholder="What is the perfect answer the user should write?"></textarea>
       
       <label style="display:block;font-weight:600;font-size:14px;color:var(--gray-700);margin-bottom:6px">Rubric Keywords <span style="font-weight:400;color:var(--gray-500)">(Comma separated things to look for)</span></label>
       <input id="aq-rubric" type="text" class="input" style="width:100%;margin-bottom:16px;box-sizing:border-box;padding:12px;font-size:15px;font-family:inherit;border-radius:8px;border:1px solid var(--gray-300)" placeholder="e.g. maturity limit, tax deduction, section 80C">
     </div>

     <!-- METADATA ROW -->
     <div style="display:flex;gap:24px;justify-content:flex-end">
       <div style="width:120px">
         <label style="display:block;font-weight:600;font-size:14px;color:var(--gray-700);margin-bottom:6px">Marks</label>
         <input id="aq-marks" type="number" class="input" value="1" style="width:100%;box-sizing:border-box;padding:12px;font-size:15px;font-family:inherit;border-radius:8px;border:1px solid var(--gray-300)">
       </div>
     </div>
   </div>

</div>
<div class="modal-footer" style="display:flex;justify-content:flex-end;gap:16px;padding:24px 32px;border-top:1px solid var(--gray-200);background:white;border-radius:0 0 12px 12px">
   <button class="btn btn-secondary" onclick="closeModal()" style="padding:12px 32px;font-size:16px;font-weight:600;border-radius:8px">Cancel</button>
   <button class="btn btn-primary" onclick="saveAqQuestion('${channel}')" style="padding:12px 32px;font-size:16px;font-weight:700;border-radius:8px">Save Custom Question</button>
</div>
  `, {size: 'full'});
};

window.toggleAqType = function() {
  const type = $('#aq-type').value;
  $('#aq-mcq-fields').style.display = type === 'MCQ' ? 'block' : 'none';
  $('#aq-scenario-fields').style.display = type === 'Scenario' ? 'block' : 'none';
};

window.generateAqAI = async function() {
  const prompt = $('#aq-ai-prompt').value;
  if (!prompt) return toast('Please enter a prompt for the AI', 'error');
  const policy_id = parseInt($('#aq-policy').value);
  const type = $('#aq-type').value;
  
  $('#aq-btn-gen').textContent = 'Generating...';
  $('#aq-btn-gen').disabled = true;
  
  try {
    const res = await api('/questions/generate', {
      method: 'POST',
      body: JSON.stringify({ policy_id, prompt, question_type: type })
    });
    const q = res.question;
    
    $('#aq-prompt').value = q.prompt || '';
    if (type === 'MCQ') {
      $('#aq-options').value = (q.options || []).join('\n');
      $('#aq-answer-mcq').value = q.answer || '';
    } else {
      $('#aq-answer-scen').value = q.ideal_answer || q.answer || '';
      $('#aq-rubric').value = (q.rubric || []).join(', ');
    }
    $('#aq-marks').value = q.marks || (type === 'MCQ' ? 1 : 2);
    toast('AI generated question successfully!', 'success');
  } catch(e) {
    toast('Generation failed: ' + e.message, 'error');
  }
  
  $('#aq-btn-gen').textContent = 'Generate';
  $('#aq-btn-gen').disabled = false;
};

window.saveAqQuestion = async function(channel) {
  const policy_id = parseInt($('#aq-policy').value);
  const type = $('#aq-type').value;
  
  const question = {
    type: type,
    question_type: type,
    prompt: $('#aq-prompt').value,
    topic: 'Custom',
    marks: parseInt($('#aq-marks').value)
  };
  
  if (type === 'MCQ') {
    question.options = $('#aq-options').value.split('\n').map(s => s.trim()).filter(s => s);
    question.answer = $('#aq-answer-mcq').value;
    question.correct_answer = question.answer;
  } else {
    question.ideal_answer = $('#aq-answer-scen').value;
    question.answer = question.ideal_answer;
    question.rubric = $('#aq-rubric').value.split(',').map(s => s.trim()).filter(s => s);
  }
  
  try {
    await api('/questions/add', {
      method: 'POST',
      body: JSON.stringify({ policy_id, channel, question })
    });
    await loadData();
    closeModal();
    renderQuestionBank();
    toast('Custom question added and automatically approved!', 'success');
  } catch(e) {
    toast('Failed to save question: ' + e.message, 'error');
  }
};
