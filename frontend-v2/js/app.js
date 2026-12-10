// Shell: routing, navigation, sign-in. Each page is a module with render(root, ctx).
import { S, api, loadData, loadPhases, saveSession, restoreSession, signOut, esc, icon, avatar, toast, $, leadPracticeUnlocked, videoPackages } from './core.js';

// The same pages and links as v1, grouped the same way.
const ADMIN = [
  { id: 'dashboard', label: 'Admin Dashboard', title: 'Admin Dashboard', desc: 'How learners are progressing, and what needs your attention.', group: 'main', mod: './admin/dashboard.js' },
  { id: 'content', label: 'Create Content', title: 'Create Content', desc: 'Upload documents, generate modules, write questions and build tests.', group: 'modules', mod: './admin/content.js' },
  { id: 'videos', label: 'Training Videos', title: 'Training Videos', desc: 'Review and publish AI-generated training videos.', group: 'modules', mod: './admin/videos.js' },
  { id: 'questions', label: 'Question Validation', title: 'Question Validation', desc: 'Review AI-generated questions by channel before they go into tests.', group: 'modules', mod: './admin/questions.js' },
  { id: 'tests', label: 'Test Management', title: 'Test Management', desc: 'Create, assign and schedule assessments.', group: 'modules', mod: './admin/tests.js' },
  { id: 'leads', label: 'Leads', title: 'Lead Management', desc: 'View the enriched lead pool and assign practice leads.', group: 'modules', mod: './admin/leads.js' },
  { id: 'reports', label: 'Reports', title: 'Reports & Analytics', desc: 'Learner performance and channel analytics.', group: 'analytics', mod: './admin/reports.js' },
  { id: 'users', label: 'User Management', title: 'User Management', desc: 'Onboard and manage sales team members.', group: 'analytics', mod: './admin/users.js' },
  { id: 'teams', label: 'Sales Management', title: 'Sales Management', desc: 'Create sales campaigns and manage their members.', group: 'analytics', mod: './admin/teams.js' },
];
const ADMIN_GROUPS = [
  { id: 'main', label: 'Dashboard' },
  { id: 'modules', label: 'Training modules' },
  { id: 'analytics', label: 'Analytics' },
];
const LEARNER = [
  { id: 'home', label: 'My Dashboard', title: 'My Learning Dashboard', desc: 'Track your training journey.', mod: './learner/home.js' },
  { id: 'videos', label: 'Training Videos', title: 'Training Videos', desc: 'Watch the approved training modules for your channel.', mod: './learner/videos.js' },
  { id: 'assessments', label: 'Assessments', title: 'Assessments', desc: 'Take timed assessments and get AI feedback.', mod: './learner/assessments.js' },
  { id: 'roleplay', label: 'Roleplay', title: 'Roleplay', desc: 'Practise consultative selling with AI customers.', mod: './learner/roleplay.js' },
  { id: 'my-leads', label: 'My Leads', title: 'My Leads', desc: 'Real leads assigned to you. Read the AI guidance before you contact each one.', mod: './learner/leads.js', locked: () => !leadPracticeUnlocked() },
  { id: 'insights', label: 'My Insights', title: 'My Insights', desc: 'Your training report: test results, coaching and roleplay scores.', mod: './learner/insights.js' },
];

const app = document.getElementById('app');
let renderToken = 0;

function parseHash() {
  const [path, query = ''] = location.hash.replace(/^#\/?/, '').split('?');
  const parts = path.split('/').filter(Boolean);
  return { parts, query: Object.fromEntries(new URLSearchParams(query)) };
}
export const go = (path) => { location.hash = `#/${path}`; };
export const refresh = () => route(true);
window.addEventListener('hashchange', () => route());

async function route(force = false) {
  const { parts, query } = parseHash();
  if (!S.user) return renderLogin();
  if (!S.data || force) {
    app.innerHTML = `<div class="loading" style="padding:80px">Loading your workspace…</div>`;
    try { await loadData(); await loadPhases(); }
    catch (e) { app.innerHTML = `<div class="page">${'<div class="callout bad">'}${esc(e.message)}</div></div>`; return; }
  }
  const isAdmin = S.user.role === 'admin';
  if (isAdmin) {
    const page = ADMIN.find(p => p.id === parts[1]) || ADMIN[0];
    if (parts[0] !== 'admin' || !parts[1]) return go(`admin/${page.id}`);
    return renderPage(page, { parts, query, isAdmin });
  }
  if (parts[0] === 'lead-practice') return go('my-leads');   // old link
  const page = LEARNER.find(p => p.id === parts[0]) || LEARNER[0];
  if (!parts[0] || parts[0] === 'admin' || parts[0] === 'login') return go(page.id);
  return renderPage(page, { parts, query, isAdmin });
}

function topbar(page, isAdmin) {
  const u = S.user;
  let nav;
  if (isAdmin) {
    const pending = videoPackages().filter(a => a.status !== 'Approved').length;
    nav = ADMIN_GROUPS.map(g => {
      const first = ADMIN.find(p => p.group === g.id);
      const current = page.group === g.id;
      const count = g.id === 'modules' && pending ? `<span class="count" title="${pending} videos to review">${pending}</span>` : '';
      return `<a href="#/admin/${first.id}" ${current ? 'aria-current="page"' : ''}>${esc(g.label)}${count}</a>`;
    }).join('');
  } else {
    nav = LEARNER.map(p => {
      const locked = p.locked && p.locked();
      return `<a href="#/${p.id}" class="${locked ? 'is-locked' : ''}" ${p.id === page.id ? 'aria-current="page"' : ''} ${locked ? 'title="Pass an assessment to unlock My Leads"' : ''}>${locked ? icon('lock', 14) : ''}${esc(p.label)}</a>`;
    }).join('');
  }
  return `
    <header class="topbar">
      <a class="brand" href="#/${isAdmin ? 'admin/dashboard' : 'home'}" aria-label="Home">
        <img src="/logo.png" alt="Canara HSBC Life Insurance" onerror="this.remove()">
        <span class="brand-name">Sales Training<small>${isAdmin ? 'Admin portal' : 'Training portal'}</small></span>
      </a>
      <nav class="mainnav" aria-label="Main">${nav}</nav>
      <div class="topbar-end">
        <div class="usermenu">
          <button class="usermenu-btn" id="usermenu-btn" aria-haspopup="true" aria-expanded="false">
            ${avatar(u.name)}<span class="who">${esc(u.name)}<small>${isAdmin ? 'Administrator' : `Sales learner · ${esc(u.channel || 'HSBC')}`}</small></span>
          </button>
          <div class="menu" id="usermenu" hidden>
            <div class="menu-note">${esc(u.email || '')}</div>
            <button data-menu="refresh">${icon('refresh', 16)} Refresh data</button>
            <hr><button data-menu="signout">Sign out</button>
          </div>
        </div>
      </div>
    </header>`;
}

function subnav(page, isAdmin) {
  if (!isAdmin) return '';
  const group = ADMIN_GROUPS.find(g => g.id === page.group);
  const pages = ADMIN.filter(p => p.group === page.group);
  if (pages.length < 2) return '';
  return `<div class="subnav"><nav class="subnav-inner" aria-label="${esc(group.label)}">${pages.map(p => `<a href="#/admin/${p.id}" ${p.id === page.id ? 'aria-current="page"' : ''}>${esc(p.label)}</a>`).join('')}</nav></div>`;
}

async function renderPage(page, ctx) {
  const token = ++renderToken;
  document.title = `${page.title} · Sales Training`;
  app.innerHTML = `${topbar(page, ctx.isAdmin)}${subnav(page, ctx.isAdmin)}
    <main class="page" id="page">
      <div class="page-head"><div><h1>${esc(page.title)}</h1><p>${esc(page.desc)}</p></div><div class="page-actions" id="page-actions"></div></div>
      <div id="page-body">${'<div class="loading">Loading…</div>'}</div>
    </main>`;
  wireUserMenu();
  if (page.locked && page.locked()) {
    $('#page-body').innerHTML = `<div class="section"><div class="empty"><h3>My Leads opens after you pass an assessment</h3>
      <p>Pass any assigned test and your manager's leads appear here for you to work on.</p><a class="btn btn-primary" href="#/assessments">Go to Assessments</a></div></div>`;
    return;
  }
  try {
    const mod = await import(page.mod);
    if (token !== renderToken) return;
    await mod.render($('#page-body'), { ...ctx, page, actionsEl: $('#page-actions'), stale: () => token !== renderToken });
  } catch (e) {
    console.error(e);
    if (token === renderToken) $('#page-body').innerHTML = `<div class="callout bad">This page could not load: ${esc(e.message)}</div>`;
  }
}

function wireUserMenu() {
  const btn = $('#usermenu-btn'), menu = $('#usermenu');
  if (!btn) return;
  const close = () => { menu.hidden = true; btn.setAttribute('aria-expanded', 'false'); };
  btn.addEventListener('click', (e) => { e.stopPropagation(); menu.hidden = !menu.hidden; btn.setAttribute('aria-expanded', String(!menu.hidden)); });
  document.addEventListener('click', close, { once: true });
  menu.addEventListener('click', (e) => {
    const act = e.target.closest('[data-menu]')?.dataset.menu;
    if (act === 'signout') signOut();
    if (act === 'refresh') { toast('Refreshing…'); refresh(); }
  });
}

function renderLogin() {
  document.title = 'Sign in · Sales Training';
  app.innerHTML = `
    <div class="login">
      <section class="login-art">
        <div>
          <h1>Learn the product. Pass the test. Practise the call.</h1>
          <p>The Canara HSBC Life sales training portal takes every learner through the same three stages.</p>
          <ol class="login-path">
            <li><span class="n">1</span><div><b>Training Videos</b><span>Short AI-produced modules for each product in your channel.</span></div></li>
            <li><span class="n">2</span><div><b>Assessments</b><span>Timed, proctored tests with feedback on every answer.</span></div></li>
            <li><span class="n">3</span><div><b>Roleplay &amp; My Leads</b><span>Practise calls with AI customers, then work the real leads assigned to you.</span></div></li>
          </ol>
        </div>
        <footer>© ${new Date().getFullYear()} Canara HSBC Life Insurance</footer>
      </section>
      <section class="login-form">
        <img src="/logo.png" alt="Canara HSBC Life Insurance" onerror="this.remove()">
        <h2>Sign in</h2>
        <p>Use the email and password your trainer gave you.</p>
        <form id="login" novalidate>
          <div class="field"><label for="email">Email</label><input class="input" id="email" type="email" autocomplete="email" required autofocus></div>
          <div class="field"><label for="password">Password</label><input class="input" id="password" type="password" autocomplete="current-password" required></div>
          <button class="btn btn-primary btn-lg btn-block" type="submit" id="login-btn">Sign in</button>
          <div class="form-error" id="login-error" role="alert"></div>
        </form>
      </section>
    </div>`;
  $('#login').addEventListener('submit', async (e) => {
    e.preventDefault();
    const email = $('#email').value.trim(), password = $('#password').value;
    const err = $('#login-error'); err.textContent = '';
    if (!email || !password) { err.textContent = 'Enter your email and password.'; return; }
    const btn = $('#login-btn'); btn.classList.add('is-busy');
    try {
      const res = await api('/auth/login', { method: 'POST', body: { email, password }, quiet401: true });
      saveSession(res);
      S.data = null;
      go(res.user.role === 'admin' ? 'admin/dashboard' : 'home');
    } catch (ex) {
      err.textContent = ex.message === 'Invalid credentials' ? 'That email and password do not match an account.' : ex.message;
    } finally { btn.classList.remove('is-busy'); }
  });
}

restoreSession();
route();
