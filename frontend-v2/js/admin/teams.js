// Sales Management (admin): sales campaigns — create, manage members, delete.
import { S, api, esc, icon, avatar, channels, actions, drawer, confirmBox, busy, toast, loadData, loading, empty } from '../core.js';

export async function render(root, ctx) {
  ctx.actionsEl.innerHTML = `<button class="btn btn-primary" data-act="new">${icon('plus', 16)}Create Sales Campaign</button>`;
  root.innerHTML = loading('Loading sales campaigns…');
  let teams;
  try { teams = await api('/admin/teams'); S.data.teams = teams; }
  catch (e) { root.innerHTML = `<div class="callout bad">The sales campaigns could not load: ${esc(e.message)}</div>`; return; }
  if (ctx.stale()) return;
  const sales = S.data.users.filter(u => u.role === 'sales');
  const members = (t) => sales.filter(u => (u.team_ids || []).includes(t.id));

  root.innerHTML = teams.length ? `<div class="grid-2">${teams.map(t => { const m = members(t);
    return `<section class="section"><div class="section-head"><div><h2>${esc(t.name)}</h2><p>${esc(t.channel || '')}${t.description ? `. ${esc(t.description)}` : ''}</p></div>
        <button class="btn btn-sm btn-icon btn-danger" data-act="del" data-id="${t.id}" title="Delete" aria-label="Delete ${esc(t.name)}">${icon('trash', 16)}</button></div>
      <div class="section-body"><div class="row between">
        <div class="row" style="gap:0">${m.slice(0, 6).map((u, i) => `<span style="margin-left:${i ? -8 : 0}px;border-radius:50%;box-shadow:0 0 0 2px var(--surface)" title="${esc(u.name)}">${avatar(u.name)}</span>`).join('')}
          <span class="small ${m.length ? 'strong' : 'muted'}" style="margin-left:${m.length ? 10 : 0}px">${m.length ? `${m.length} member${m.length === 1 ? '' : 's'}` : 'No members yet'}</span></div>
        <button class="btn btn-sm" data-act="members" data-id="${t.id}">${icon('users', 15)}Manage Members</button></div>
        <p class="tiny muted mt-12">Campaign ID ${t.id}</p></div></section>`; }).join('')}</div>`
    : `<section class="section">${empty('No sales campaigns yet', 'Group staff into a campaign so you can assign training, tests and leads to them together.', `<button class="btn btn-primary mt-16" data-act="new">Create a sales campaign</button>`)}</section>`;

  const rerender = () => render(root, ctx);
  const byId = (b) => teams.find(t => t.id === Number(b.dataset.id));
  const handlers = {
    new: () => create(rerender),
    members: (b) => manage(byId(b), sales, rerender),
    del: async (b) => { const t = byId(b);
      if (!(await confirmBox({ title: `Delete ${t.name}?`, text: 'Members stay on the platform; only the campaign grouping is removed.', ok: 'Delete campaign', danger: true }))) return;
      await busy(b, () => api(`/admin/teams/${t.id}`, { method: 'DELETE' })); toast('Sales campaign deleted', 'good'); await loadData(); rerender(); },
  };
  actions(root, handlers); actions(ctx.actionsEl, handlers);
}

function create(after) {
  const h = drawer({ title: 'Create Sales Campaign', body: `
    <div class="field"><label for="tm-name">Campaign name <span class="req">*</span></label><input class="input" id="tm-name" placeholder="For example, Elite North Region"></div>
    <div class="field"><label for="tm-ch">Channel</label><select class="select" id="tm-ch">${channels().map(c => `<option>${esc(c)}</option>`).join('')}</select></div>
    <div class="field"><label for="tm-desc">Description</label><textarea class="textarea" id="tm-desc" rows="3" placeholder="What this campaign is for"></textarea></div>`,
    foot: `<button class="btn" data-close>Cancel</button><button class="btn btn-primary" id="tm-go">Create</button>` });
  h.el.querySelector('#tm-go').addEventListener('click', async (e) => {
    const name = h.el.querySelector('#tm-name').value.trim();
    if (!name) { toast('Enter a campaign name.', 'warn'); return; }
    try { await busy(e.currentTarget, () => api('/admin/teams', { method: 'POST', body: { name, channel: h.el.querySelector('#tm-ch').value, description: h.el.querySelector('#tm-desc').value.trim() } })); } catch { return; }
    h.close(); toast(`${name} created`, 'good'); after();
  });
}

function manage(t, sales, after) {
  const chosen = new Set(sales.filter(u => (u.team_ids || []).includes(t.id)).map(u => u.id));
  const h = drawer({ title: `Members of ${t.name}`, sub: 'Tick the staff who belong to this campaign.', wide: true, body: `
    <div class="row" style="gap:10px"><div class="search grow">${icon('search')}<input class="input" id="mm-q" placeholder="Search staff by name or ID" aria-label="Search staff"></div>
      <select class="select" id="mm-ch" style="width:auto" aria-label="Channel"><option value="">All channels</option>${channels().map(c => `<option>${esc(c)}</option>`).join('')}</select></div>
    <p class="small muted mt-12" id="mm-count" aria-live="polite"></p>
    <ul class="list mt-8" id="mm-list" style="border:1px solid var(--line);border-radius:var(--r-section)">${sales.map(u => `<li data-q="${esc(`${u.name} ${u.id} ${u.enrollment_id || ''}`.toLowerCase())}" data-ch="${esc(u.channel || '')}">
      <label class="check grow" style="align-items:center"><input type="checkbox" value="${u.id}" ${chosen.has(u.id) ? 'checked' : ''}>${avatar(u.name)}
        <span><span class="strong">${esc(u.name)}</span><span class="small muted" style="display:block">${esc(u.channel || 'HSBC')}, ${esc(u.branch || 'HO')}</span></span></label></li>`).join('')}</ul>`,
    foot: `<button class="btn" data-close>Cancel</button><button class="btn btn-primary" id="mm-save">Save Members</button>` });
  const count = () => { h.el.querySelector('#mm-count').textContent = `${chosen.size} selected`; };
  const filter = () => { const q = h.el.querySelector('#mm-q').value.toLowerCase(), ch = h.el.querySelector('#mm-ch').value;
    h.el.querySelectorAll('#mm-list li').forEach(li => { li.hidden = !(li.dataset.q.includes(q) && (!ch || li.dataset.ch === ch)); }); };
  h.el.querySelector('#mm-q').addEventListener('input', filter); h.el.querySelector('#mm-ch').addEventListener('change', filter);
  h.el.querySelectorAll('#mm-list input').forEach(c => c.addEventListener('change', () => { c.checked ? chosen.add(Number(c.value)) : chosen.delete(Number(c.value)); count(); }));
  count();
  h.el.querySelector('#mm-save').addEventListener('click', async (e) => {
    try { await busy(e.currentTarget, () => api(`/admin/teams/${t.id}/members`, { method: 'PUT', body: [...chosen] })); } catch { return; }
    await loadData(); h.close(); toast('Members saved', 'good'); after();
  });
}
