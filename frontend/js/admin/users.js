// User Management (admin): add, edit, activate/deactivate team members; link to their report.
import { S, api, esc, icon, status, avatar, channels, actions, drawer, confirmBox, busy, toast, loadData, empty } from '../core.js';

const f = window.__v2users ||= { q: '', role: 'all', state: 'all' };

export async function render(root, ctx) {
  ctx.actionsEl.innerHTML = `<button class="btn btn-primary" data-act="add">${icon('plus', 16)}Add Member</button>`;
  const users = S.data.users;
  const s = f.q.trim().toLowerCase();
  const list = users.filter(u => (f.role === 'all' || u.role === f.role) && (f.state === 'all' || (f.state === 'active' ? u.active : !u.active))
    && (!s || `${u.name} ${u.email} ${u.enrollment_id || ''} ${u.branch || ''}`.toLowerCase().includes(s)));
  const n = (fn) => users.filter(fn).length;

  root.innerHTML = `
    <section class="section">
      <div class="toolbar">
        <div class="search grow">${icon('search')}<input class="input" id="us-q" placeholder="Search name, email, enrolment ID or branch" aria-label="Search team members" value="${esc(f.q)}"></div>
        <div class="seg" role="group" aria-label="Role">${[['all', 'Everyone', users.length], ['sales', 'Sales', n(u => u.role === 'sales')], ['admin', 'Admins', n(u => u.role === 'admin')]].map(([v, l, c]) => `<button data-role="${v}" aria-pressed="${f.role === v}">${l}<span class="n">${c}</span></button>`).join('')}</div>
        <div class="seg" role="group" aria-label="Status">${[['all', 'Any status'], ['active', 'Active'], ['inactive', 'Inactive']].map(([v, l]) => `<button data-state="${v}" aria-pressed="${f.state === v}">${l}</button>`).join('')}</div>
      </div>
      ${list.length ? `<div class="table-wrap"><table class="tbl">
        <thead><tr><th>Name</th><th>Enrolment ID</th><th>Role</th><th>Channel</th><th>Branch</th><th>Status</th><th class="num">Actions</th></tr></thead>
        <tbody>${list.map(u => `<tr>
          <td><div class="person">${avatar(u.name)}<div><div class="name">${esc(u.name)}</div><div class="small muted">${esc(u.email)}</div></div></div></td>
          <td class="small">${esc(u.enrollment_id || '—')}</td><td>${u.role === 'admin' ? tagRole('Admin') : tagRole('Sales')}</td>
          <td>${esc(u.channel || 'HSBC')}</td><td>${esc(u.branch || '—')}</td><td>${status(u.active ? 'Active' : 'Inactive')}</td>
          <td class="actions">${u.role === 'sales' ? `<a class="btn btn-sm" href="#/admin/reports?learner=${u.id}">Report</a>` : ''}
            <button class="btn btn-sm" data-act="edit" data-id="${u.id}">Edit</button>
            ${u.id === S.user.id ? '' : u.active ? `<button class="btn btn-sm btn-danger" data-act="off" data-id="${u.id}">Deactivate</button>` : `<button class="btn btn-sm" data-act="on" data-id="${u.id}">Activate</button>`}</td>
        </tr>`).join('')}</tbody></table></div>` : empty('No team members match', 'Change the search or filters.')}
    </section>`;

  const rerender = () => render(root, ctx);
  let t; root.querySelector('#us-q').addEventListener('input', (e) => { f.q = e.target.value; clearTimeout(t); t = setTimeout(() => rerender().then(() => { const i = root.querySelector('#us-q'); i.focus(); i.setSelectionRange(i.value.length, i.value.length); }), 200); });
  root.querySelectorAll('[data-role]').forEach(b => b.addEventListener('click', () => { f.role = b.dataset.role; rerender(); }));
  root.querySelectorAll('[data-state]').forEach(b => b.addEventListener('click', () => { f.state = b.dataset.state; rerender(); }));
  const byId = (b) => users.find(u => u.id === Number(b.dataset.id));
  actions(root, {
    edit: (b) => form(byId(b), rerender),
    off: async (b) => { const u = byId(b);
      if (!(await confirmBox({ title: `Deactivate ${u.name}?`, text: 'They can no longer sign in. Their results are kept, and you can activate them again.', ok: 'Deactivate', danger: true }))) return;
      await busy(b, () => api(`/users/${u.id}`, { method: 'DELETE' })); await loadData(); toast(`${u.name} deactivated`, 'good'); rerender(); },
    on: async (b) => { const u = byId(b); await busy(b, () => api(`/users/${u.id}/activate`, { method: 'POST' })); await loadData(); toast(`${u.name} activated`, 'good'); rerender(); },
  });
  actions(ctx.actionsEl, { add: () => form(null, rerender) });
}
const tagRole = (r) => `<span class="chip">${r}</span>`;

function form(u, after) {
  const v = u || { role: 'sales', channel: channels()[0], branch: 'Unassigned' };
  const h = drawer({ title: u ? `Edit ${u.name}` : 'Add Team Member', sub: u ? '' : 'They can sign in straight away with this email and password.', body: `
    <div class="form-grid">
      <div class="field"><label for="uf-name">Full name <span class="req">*</span></label><input class="input" id="uf-name" value="${esc(v.name || '')}" autocomplete="off"></div>
      <div class="field"><label for="uf-email">Email <span class="req">*</span></label><input class="input" id="uf-email" type="email" value="${esc(v.email || '')}" autocomplete="off"></div>
      <div class="field"><label for="uf-enroll">Enrolment ID</label><input class="input" id="uf-enroll" value="${esc(v.enrollment_id || '')}"></div>
      <div class="field"><label for="uf-pass">${u ? 'New password' : 'Password'}</label><input class="input" id="uf-pass" type="password" autocomplete="new-password" placeholder="${u ? 'Leave blank to keep the current one' : 'training123'}">
        ${u ? '' : '<p class="small muted">Leave blank to use training123.</p>'}</div>
      <div class="field"><span class="label">Role</span><div class="seg" role="radiogroup" aria-label="Role" id="uf-role">${[['sales', 'Sales'], ['admin', 'Admin']].map(([r, l]) => `<button type="button" role="radio" data-r="${r}" aria-pressed="${v.role === r}" aria-checked="${v.role === r}">${l}</button>`).join('')}</div></div>
      <div class="field"><label for="uf-ch">Channel</label><select class="select" id="uf-ch">${channels().map(c => `<option ${c === v.channel ? 'selected' : ''}>${esc(c)}</option>`).join('')}</select></div>
    </div>
    <div class="field"><label for="uf-branch">Branch</label><input class="input" id="uf-branch" value="${esc(v.branch || 'Unassigned')}"></div>`,
    foot: `<button class="btn" data-close>Cancel</button><button class="btn btn-primary" id="uf-save">${u ? 'Save changes' : 'Add member'}</button>` });
  let role = v.role;
  h.el.querySelectorAll('[data-r]').forEach(b => b.addEventListener('click', () => { role = b.dataset.r; h.el.querySelectorAll('[data-r]').forEach(x => { x.setAttribute('aria-pressed', String(x === b)); x.setAttribute('aria-checked', String(x === b)); }); }));
  const val = (id) => h.el.querySelector(id).value.trim();
  h.el.querySelector('#uf-save').addEventListener('click', async (e) => {
    const body = { name: val('#uf-name'), email: val('#uf-email'), enrollment_id: val('#uf-enroll'), role, channel: val('#uf-ch'), branch: val('#uf-branch') };
    if (!body.name || !body.email) { toast('Enter a name and an email.', 'warn'); return; }
    const pass = h.el.querySelector('#uf-pass').value;
    if (u) { if (pass) body.password = pass; } else body.password = pass || 'training123';
    try { await busy(e.currentTarget, () => api(u ? `/users/${u.id}` : '/users', { method: u ? 'PUT' : 'POST', body })); } catch { return; }
    await loadData(); h.close(); toast(u ? 'Changes saved' : `${body.name} added`, 'good'); after();
  });
}
