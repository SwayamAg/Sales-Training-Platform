// Audience picker: a channel, a sales campaign, chosen staff, or everyone.
// payload() returns {channel} | {team_id} | {user_ids:[…]} | {channel:'All'}, exactly as v1 sent them.
import { S, esc, icon, avatar, drawer, busy, toast, channels } from '../core.js';

const LABELS = { channel: 'A whole channel', team: 'A sales campaign', staff: 'Individual staff', all: 'Everyone' };
export const learners = () => S.data.users.filter(u => u.role === 'sales' && u.active !== 0 && u.active !== false);

// Mounts into `box`. initial: {mode, channel, team_id, user_ids}
export function audiencePicker(box, { modes = ['channel', 'team', 'staff'], initial = {}, alreadyAssigned = [] } = {}) {
  const people = learners();
  const teams = S.data.teams || [];
  const st = { mode: modes.includes(initial.mode) ? initial.mode : modes[0], channel: initial.channel || channels()[0],
    team_id: initial.team_id ?? teams[0]?.id ?? null, user_ids: new Set(initial.user_ids || []) };
  box.innerHTML = `
    <div class="seg" role="group" aria-label="Assign to">${modes.map(m => `<button type="button" data-mode="${m}" aria-pressed="${m === st.mode}">${LABELS[m]}</button>`).join('')}</div>
    <div class="ap-pane mt-16"></div>
    <p class="small muted mt-16 ap-reach" aria-live="polite"></p>`;
  const pane = box.querySelector('.ap-pane');

  const reach = () => {
    if (st.mode === 'all') return people.length;
    if (st.mode === 'channel') return people.filter(u => (u.channel || 'HSBC') === st.channel).length;
    if (st.mode === 'team') return people.filter(u => (u.team_ids || []).includes(st.team_id)).length;
    return st.user_ids.size + alreadyAssigned.length;
  };
  const showReach = () => { const n = reach(); box.querySelector('.ap-reach').innerHTML = `Visible to <b class="strong" style="color:var(--ink)">${n}</b> learner${n === 1 ? '' : 's'}`; };

  const draw = () => {
    if (st.mode === 'channel') {
      pane.innerHTML = `<div class="options">${channels().map(c => {
        const n = people.filter(u => (u.channel || 'HSBC') === c).length;
        return `<label class="option"><input type="radio" name="ap-ch" value="${esc(c)}" ${c === st.channel ? 'checked' : ''}><div><div class="t">${esc(c)}</div><div class="d">${n} learner${n === 1 ? '' : 's'}</div></div></label>`;
      }).join('')}</div>`;
      pane.querySelectorAll('[name="ap-ch"]').forEach(r => r.addEventListener('change', () => { st.channel = r.value; showReach(); }));
    } else if (st.mode === 'team') {
      pane.innerHTML = teams.length ? `<div class="options">${teams.map(t => {
        const n = people.filter(u => (u.team_ids || []).includes(t.id)).length;
        return `<label class="option"><input type="radio" name="ap-team" value="${t.id}" ${t.id === st.team_id ? 'checked' : ''}><div><div class="t">${esc(t.name)}</div><div class="d">${n} member${n === 1 ? '' : 's'}${t.channel ? ` in ${esc(t.channel)}` : ''}</div></div></label>`;
      }).join('')}</div>` : `<div class="callout">There are no sales campaigns yet. Create one in Sales Management.</div>`;
      pane.querySelectorAll('[name="ap-team"]').forEach(r => r.addEventListener('change', () => { st.team_id = Number(r.value); showReach(); }));
    } else if (st.mode === 'staff') {
      pane.innerHTML = `<div class="search">${icon('search')}<input class="input" placeholder="Search by name, branch or channel" aria-label="Search staff"></div>
        <ul class="list mt-8 ap-list" style="border:1px solid var(--line);border-radius:var(--r-section);max-height:48vh;overflow:auto">${people.map(u => {
          const done = alreadyAssigned.includes(u.id);
          return `<li data-q="${esc(`${u.name} ${u.email || ''} ${u.branch || ''} ${u.channel || ''}`.toLowerCase())}"><label class="check grow" style="align-items:center">
            <input type="checkbox" value="${u.id}" ${done || st.user_ids.has(u.id) ? 'checked' : ''} ${done ? 'disabled' : ''}>${avatar(u.name)}
            <span><span class="strong">${esc(u.name)}</span><span class="small muted" style="display:block">${esc(u.branch || '—')}, ${esc(u.channel || 'HSBC')}${done ? '. Already assigned' : ''}</span></span></label></li>`;
        }).join('')}</ul>`;
      pane.querySelector('input.input').addEventListener('input', (e) => {
        const q = e.target.value.toLowerCase();
        pane.querySelectorAll('.ap-list li').forEach(li => { li.hidden = !li.dataset.q.includes(q); });
      });
      pane.querySelectorAll('.ap-list input[type=checkbox]:not(:disabled)').forEach(c => c.addEventListener('change', () => { c.checked ? st.user_ids.add(Number(c.value)) : st.user_ids.delete(Number(c.value)); showReach(); }));
    } else {
      pane.innerHTML = `<div class="callout">Every active learner in every channel will see it.</div>`;
    }
    showReach();
  };
  box.querySelector('.seg').addEventListener('click', (e) => {
    const b = e.target.closest('[data-mode]'); if (!b) return;
    st.mode = b.dataset.mode;
    box.querySelectorAll('.seg button').forEach(x => x.setAttribute('aria-pressed', String(x === b)));
    draw();
  });
  draw();

  return {
    state: st,
    reach,
    label() {
      if (st.mode === 'all') return 'Everyone';
      if (st.mode === 'channel') return `${st.channel} channel`;
      if (st.mode === 'team') return teams.find(t => t.id === st.team_id)?.name || 'Sales campaign';
      return `${st.user_ids.size} selected learner${st.user_ids.size === 1 ? '' : 's'}`;
    },
    error() {
      if (st.mode === 'team' && !st.team_id) return 'Choose a sales campaign.';
      if (st.mode === 'staff' && !st.user_ids.size) return 'Select at least one learner.';
      if (!reach()) return 'Nobody is in this audience yet. Choose another.';
      return '';
    },
    payload() {
      if (st.mode === 'all') return { channel: 'All' };
      if (st.mode === 'channel') return { channel: st.channel };
      if (st.mode === 'team') return { team_id: st.team_id };
      return { user_ids: [...st.user_ids] };
    },
  };
}

export function openAssign({ title, sub = 'Choose who should receive this.', modes, initial, alreadyAssigned = [], ok = 'Assign', onAssign }) {
  const h = drawer({ title, sub, body: `<div id="ap"></div>`,
    foot: `<button class="btn" data-close>Cancel</button><button class="btn btn-primary" id="ap-go">${esc(ok)}</button>` });
  const pick = audiencePicker(h.el.querySelector('#ap'), { modes, initial, alreadyAssigned });
  h.el.querySelector('#ap-go').addEventListener('click', async (e) => {
    const err = pick.error();
    if (err) { toast(err, 'warn'); return; }
    try { await busy(e.currentTarget, () => onAssign(pick.payload(), pick)); h.close(); } catch {}
  });
  return h;
}
