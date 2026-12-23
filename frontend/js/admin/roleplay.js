// Roleplay (admin): every learner's path through the Roleplay scenarios (Beginner → Intermediate → Advanced),
// trainer assignments with due dates, and assigning scenarios to a channel, a sales campaign, staff or everyone.
import { S, api, esc, icon, tag, avatar, meter, fmtDate, toast, loading, empty, drawer, busy, confirmBox } from '../core.js';
import { audiencePicker, learners } from './assign.js';

const STATUS = { passed: ['Passed', 'good'], attempted: ['Not passed', 'warn'], not_started: ['To do', 'info'], locked: ['Locked', ''] };
const LV_TONE = { Beginner: 'good', Intermediate: 'warn', Advanced: 'bad' };

export async function render(root, ctx) {
  ctx.actionsEl.innerHTML = `<button class="btn btn-primary" data-act="assign">${icon('plus', 16)}Assign Roleplay</button>`;
  root.innerHTML = loading('Loading roleplay progress…');
  const people = learners();
  let scenarios, progress, assignments;
  try {
    [scenarios, progress, assignments] = await Promise.all([api('/roleplay/scenarios'),
      api(`/roleplay/progress?user_ids=${people.map(u => u.id).join(',')}`), api('/roleplay/assignments')]);
  } catch (e) { root.innerHTML = `<div class="callout bad">Roleplay progress could not load: ${esc(e.message)}</div>`; return; }
  if (ctx.stale()) return;
  const rerender = () => render(root, ctx);
  const byUser = Object.fromEntries(progress.map(p => [p.user_id, p]));
  const byScenario = Object.fromEntries(scenarios.map(s => [s.id, s]));
  const order = progress[0]?.levels.flatMap(lv => lv.scenarios.map(x => x.scenario_id)) || scenarios.map(s => s.id);
  const passMark = progress[0]?.pass_mark ?? 60;

  const cell = (item) => {
    if (!item) return '<td>—</td>';
    const [label, tone] = STATUS[item.status] || ['—', ''];
    return `<td>${tag(label, tone)}${item.best_score != null ? `<span class="sub">best ${Math.round(item.best_score)}</span>` : ''}
      ${item.assigned_by_trainer ? `<span class="sub" style="color:${item.overdue ? 'var(--red)' : 'var(--blue)'}">${item.overdue ? 'Overdue' : 'Assigned'}</span>${item.due_date ? `<span class="sub due-by">Due by ${fmtDate(item.due_date, false)}</span>` : ''}` : ''}</td>`;
  };
  const rows = people.map(u => {
    const p = byUser[u.id]; if (!p) return '';
    const items = Object.fromEntries(p.levels.flatMap(lv => lv.scenarios).map(x => [x.scenario_id, x]));
    return `<tr><td><div class="person">${avatar(u.name)}<span><span class="name">${esc(u.name)}</span><span class="sub">${esc(u.channel || 'HSBC')}</span></span></div></td>
      <td><div class="score"><b>${p.passed}/${p.total}</b>${meter(p.total ? 100 * p.passed / p.total : 0, p.passed === p.total ? 'good' : '')}</div></td>
      <td>${p.current_level ? tag(p.current_level, LV_TONE[p.current_level]) : tag('All passed', 'good')}</td>
      ${order.map(id => cell(items[id])).join('')}</tr>`;
  }).join('');

  root.innerHTML = `
    <div class="callout"><div>Every learner has every roleplay on their path. Levels open in order: <span class="strong">Beginner → Intermediate → Advanced</span>. A level opens when every roleplay
      below it is passed (${passMark}/100 or more, no high-severity compliance flag). Assign a roleplay to give it a due date and show it as assigned by you.</div></div>
    <section class="section mt-24"><div class="section-head"><div><h2>Learner progress</h2><p>Status of each roleplay for each learner</p></div></div>
      ${people.length ? `<div class="table-wrap"><table class="tbl"><thead><tr><th>Learner</th><th>Passed</th><th>Level</th>
        ${order.map(id => { const s = byScenario[id]; return `<th>${esc(s?.customer_name || id)}<span class="sub">${esc(s?.difficulty || '')}</span></th>`; }).join('')}</tr></thead>
        <tbody>${rows}</tbody></table></div>` : empty('No learners yet', 'Add sales staff in User Management.')}</section>
    <section class="section mt-24"><div class="section-head"><div><h2>Assigned by trainers</h2><p>Roleplays you assigned, newest first</p></div></div>
      ${assignments.length ? `<div class="table-wrap"><table class="tbl"><thead><tr><th>Learner</th><th>Roleplay</th><th>Due</th><th>Status</th><th class="num">Best</th><th></th></tr></thead>
        <tbody>${assignments.map(a => { const u = S.data.users.find(x => x.id === a.user_id), s = byScenario[a.scenario_id]; const [label, tone] = STATUS[a.status] || ['—', ''];
          return `<tr><td>${esc(u?.name || `User ${a.user_id}`)}</td><td><span class="strong">${esc(s?.customer_name || '')}</span><span class="sub">${esc(s?.title || '')}</span></td>
            <td>${a.due_date ? `<span style="color:${a.overdue ? 'var(--red)' : 'inherit'}">${fmtDate(a.due_date, false)}${a.overdue ? ' (overdue)' : ''}</span>` : '<span class="muted">No due date</span>'}</td>
            <td>${tag(label, tone)}</td><td class="num">${a.best_score != null ? Math.round(a.best_score) : '—'}</td>
            <td class="actions"><button class="btn btn-sm btn-quiet" data-unassign="${a.id}" aria-label="Remove assignment">${icon('x', 14)}Remove</button></td></tr>`; }).join('')}</tbody></table></div>`
        : empty('No roleplays assigned yet', 'Use Assign Roleplay to give learners a roleplay with a due date.')}</section>`;

  root.querySelectorAll('[data-unassign]').forEach(b => b.addEventListener('click', async () => {
    if (!await confirmBox({ title: 'Remove this assignment?', text: 'The roleplay stays on the learner\'s path; only your assignment and due date are removed.', ok: 'Remove' })) return;
    try { await busy(b, () => api(`/roleplay/assignments/${b.dataset.unassign}`, { method: 'DELETE' })); toast('Assignment removed', 'good'); rerender(); } catch {}
  }));
  ctx.actionsEl.querySelector('[data-act="assign"]').addEventListener('click', () => openAssignRoleplay(scenarios, rerender));
}

function openAssignRoleplay(scenarios, after) {
  const levels = ['Beginner', 'Intermediate', 'Advanced'];
  const h = drawer({ title: 'Assign Roleplay', wide: true,
    sub: 'The learners see it as assigned by you, with the due date. Levels still open in order: a learner reaches an Intermediate or Advanced roleplay after passing the level below.',
    body: `<h3 class="strong" style="font-size:14px">Roleplays</h3>
      <div class="options mt-8">${levels.flatMap(lv => scenarios.filter(s => (s.difficulty || 'Beginner') === lv)).map(s => `<label class="option"><input type="checkbox" name="ar-s" value="${s.id}">
        <div><div class="t">${esc(s.customer_name)} ${tag(s.difficulty, LV_TONE[s.difficulty] || '')}</div><div class="d">${esc(s.title)}</div></div></label>`).join('')}</div>
      <div class="field mt-16" style="max-width:240px"><label for="ar-due">Due date (optional)</label><input class="input" type="date" id="ar-due" min="${new Date().toISOString().slice(0, 10)}"></div>
      <h3 class="strong mt-24" style="font-size:14px">Assign to</h3><div id="ar-who" class="mt-8"></div>`,
    foot: '<button class="btn" data-close>Cancel</button><button class="btn btn-primary" id="ar-go">Assign</button>' });
  const pick = audiencePicker(h.el.querySelector('#ar-who'), { modes: ['channel', 'team', 'staff', 'all'] });
  h.el.querySelector('#ar-go').addEventListener('click', async (e) => {
    const btn = e.currentTarget;
    const scenario_ids = [...h.el.querySelectorAll('[name="ar-s"]:checked')].map(c => Number(c.value));
    if (!scenario_ids.length) { toast('Choose at least one roleplay.', 'warn'); return; }
    const err = pick.error(); if (err) { toast(err, 'warn'); return; }
    const due_date = h.el.querySelector('#ar-due').value || null;
    let res; try { res = await busy(btn, () => api('/roleplay/assignments', { method: 'POST', body: { scenario_ids, due_date, ...pick.payload() } })); } catch { return; }
    h.close(); toast(`Assigned to ${res.learners} learner${res.learners === 1 ? '' : 's'}${res.updated ? ` (${res.updated} due date${res.updated === 1 ? '' : 's'} updated)` : ''}`, 'good'); after();
  });
}
