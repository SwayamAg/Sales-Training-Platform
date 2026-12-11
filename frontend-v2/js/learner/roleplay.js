// Roleplay (learner): the roleplay path (Beginner → Intermediate → Advanced, trainer assignments), a live call
// with an AI customer, the scorecard and past attempts.
import { api, esc, icon, tag, avatar, fmtDate, money, loading, toast, empty } from '../core.js';
import { startCall, stopCall, scenarioReport } from './call.js';

const STATUS = { passed: ['Passed', 'good'], attempted: ['Not passed yet', 'warn'], not_started: ['To do', 'info'], locked: ['Locked', ''] };

let healthCache = {};

export async function render(root, ctx) {
  stopCall();
  root.innerHTML = loading('Loading roleplay scenarios…');
  let scenarios, attempts, path;
  try {
    [scenarios, attempts, path] = await Promise.all([api('/roleplay/scenarios'), api('/roleplay/attempts'), api('/roleplay/my-path')]);
  } catch (e) {
    root.innerHTML = `<div class="callout bad"><div>The roleplay scenarios could not load: ${esc(e.message)}<div class="mt-8"><button class="btn btn-sm" id="rp-retry">Try again</button></div></div></div>`;
    root.querySelector('#rp-retry').addEventListener('click', () => render(root, ctx)); return;
  }
  if (ctx.stale()) return;
  scenarios ||= []; attempts ||= [];
  // The health check is slow (it pings the model), so it fills in the status tag after the page has rendered.
  ctx.actionsEl.innerHTML = '<span class="tag">Checking AI customer…</span>';
  if (!healthCache.p || Date.now() - healthCache.t > 30000) healthCache = { t: Date.now(), p: api('/roleplay/health').catch(() => ({ ok: false })) };
  healthCache.p.then((health) => {
    if (ctx.stale()) return;
    ctx.actionsEl.innerHTML = `<span class="tag ${health?.ok ? 'good' : 'warn'}" title="${esc(health?.ok ? (health.active_model || '') : (health?.ollama_status?.error || 'The AI model is not reachable. Calls may fail until it is running.'))}">${health?.ok ? 'AI customer online' : 'AI customer offline'}</span>`;
  });
  const lvTone = { Beginner: 'good', Intermediate: 'warn', Advanced: 'bad' };
  const back = () => render(root, ctx);
  const byId = Object.fromEntries(scenarios.map(s => [s.id, s]));
  const pm = path.pass_mark;

  const card = (item) => {
    const s = byId[item.scenario_id]; if (!s) return '';
    const objection = s.objections?.[0] || s.concerns;
    const [label, tone] = STATUS[item.status] || ['', ''];
    const locked = item.status === 'locked';
    return `<li style="align-items:flex-start;padding:18px 20px;gap:16px;${locked ? 'opacity:.6' : ''}">${avatar(s.customer_name, 'lg')}
      <div class="grow">
        <div class="row" style="gap:8px;flex-wrap:wrap"><span class="title" style="font-size:16px">${esc(s.customer_name)}</span>${tag(s.difficulty, lvTone[s.difficulty] || '')}<span class="chip">${esc(s.category)}</span>
          ${item.assigned_by_trainer ? `<span class="tag ${item.overdue ? 'bad' : 'info'}">${item.overdue ? 'Overdue' : 'Assigned by your trainer'}</span>${item.due_date ? `<span class="tag bad">Due by ${fmtDate(item.due_date, false)}</span>` : ''}` : ''}</div>
        <div class="small strong" style="color:var(--ink-2);margin-top:4px">${esc(s.title)}</div>
        <div class="small muted mt-8">${s.customer_age}, ${esc(s.customer_occupation || '')} in ${esc(s.customer_location || '')}. Earns ${money(s.annual_income || 0)} a year. GST turnover: ${s.gst_value ? money(s.gst_value) : 'none'}. Vehicle: ${s.vehicle_value ? money(s.vehicle_value) : 'none'}. Loans: ${s.liabilities ? money(s.liabilities) : 'none'}. Has: ${esc(s.existing_coverage || 'no cover')}.</div>
        ${objection ? `<p class="small mt-8" style="color:var(--ink-2)"><span class="strong">Main objection:</span> “${esc(objection)}”</p>` : ''}
        ${(s.learning_objectives || []).length ? `<p class="small mt-8 muted">You will practise: ${s.learning_objectives.slice(0, 2).map(esc).join('; ')}</p>` : ''}
      </div>
      <div style="text-align:right;display:grid;gap:8px;justify-items:end;min-width:200px">
        ${tag(label, tone)}
        ${item.best_score != null ? `<span class="small"><b class="strong">${Math.round(item.best_score)}/100</b> <span class="muted">best of ${item.attempts}${item.passed ? '' : `, need ${pm}`}</span></span>` : ''}
        ${locked ? `<button class="btn" disabled title="Pass the earlier level first">${icon('lock', 15)}Locked</button>`
          : `<button class="btn ${item.passed ? '' : 'btn-primary'}" data-start="${s.id}">${icon('mic', 16)}${item.passed ? 'Practise again' : item.attempts ? 'Try again' : 'Start Roleplay Session'}</button>`}</div></li>`;
  };
  const levelBlock = (lv, i) => {
    const prev = path.levels[i - 1];
    const done = lv.scenarios.filter(x => x.passed).length;
    return `<section class="section ${i ? 'mt-24' : ''}">
      <div class="section-head"><div><h2>${!lv.unlocked ? icon('lock', 16) + ' ' : ''}Level ${i + 1}: ${esc(lv.level)}</h2>
        <p>${lv.complete ? 'Complete: every roleplay at this level passed.' : lv.unlocked ? `Pass all ${lv.scenarios.length} to unlock the next level (${pm}/100 or more, no high-severity compliance flag).`
          : `Opens when you pass every ${esc(prev.level)} roleplay.`}</p></div>
        ${tag(`${done} of ${lv.scenarios.length} passed`, lv.complete ? 'good' : '')}</div>
      ${lv.scenarios.length ? `<ul class="list">${lv.scenarios.map(card).join('')}</ul>` : empty('No roleplays at this level yet')}</section>`;
  };
  const assignedOpen = path.levels.flatMap(lv => lv.scenarios).filter(x => x.assigned_by_trainer && !x.passed);

  root.innerHTML = `
    <section class="section"><div class="stats">
      <div class="stat"><div class="v">${path.passed} of ${path.total}</div><div class="l">Roleplays passed</div></div>
      <div class="stat"><div class="v">${esc(path.current_level || 'All done')}</div><div class="l">Current level</div></div>
      <div class="stat"><div class="v">${assignedOpen.length}</div><div class="l">Assigned by your trainer, still to pass</div>
        ${assignedOpen.length ? `<div class="small muted mt-8">${assignedOpen.map(x => `${esc(x.customer_name)}${x.due_date ? ` <span class="due-by">(Due by ${fmtDate(x.due_date, false)})</span>` : ''}`).join(', ')}</div>` : ''}</div></div></section>
    <div class="mt-24">${path.levels.map(levelBlock).join('')}</div>
    <section class="section mt-24"><div class="section-head"><div><h2>Roleplay history</h2><p>Compare your scores and reopen any report</p></div></div>
      ${attempts.length ? `<div class="table-wrap"><table class="tbl"><thead><tr><th>Scenario</th><th>Date</th><th class="num">Length</th><th class="num">Empathy</th><th class="num">Persuasion</th><th class="num">Product</th><th class="num">Overall</th><th></th></tr></thead>
        <tbody>${attempts.map(a => `<tr><td><span class="strong">${esc(a.scenario_title)}</span><span class="sub">${esc(a.customer_name)}${a.critical_misinformation_flag ? '. Misinformation flagged' : ''}</span></td>
          <td>${fmtDate(a.created_at)}</td><td class="num">${Math.floor((a.duration_seconds || 0) / 60)}m ${(a.duration_seconds || 0) % 60}s</td>
          <td class="num">${a.empathy_score || 0}%</td><td class="num">${a.persuasion_score || 0}%</td><td class="num">${a.product_knowledge_score || 0}%</td>
          <td class="num"><b class="strong" style="color:${a.overall_score >= 75 ? 'var(--green)' : a.overall_score >= 50 ? 'var(--ink)' : 'var(--amber)'}">${a.overall_score || 0}%</b></td>
          <td class="actions"><button class="btn btn-sm" data-report="${a.session_id}">View Report</button><button class="btn btn-sm btn-quiet" data-start="${a.scenario_id}">Retry</button></td></tr>`).join('')}</tbody></table></div>`
        : empty('No practice sessions yet', 'Pick a scenario above to hold your first call with an AI customer.')}
    </section>`;

  root.querySelectorAll('[data-start]').forEach(b => b.addEventListener('click', () => start(Number(b.dataset.start), b)));
  root.querySelectorAll('[data-report]').forEach(b => b.addEventListener('click', async () => {
    b.classList.add('is-busy'); b.disabled = true;
    try { const r = await api(`/roleplay/sessions/${b.dataset.report}/report`); ctx.actionsEl.innerHTML = '';
      await scenarioReport(root, r.report || r, { onBack: back, onRetry: () => start(r.scenario_id ?? (r.report || r).scenario_id), backLabel: 'Back to Roleplay' }); }
    catch (e) { toast(`The report could not load: ${e.message}`, 'bad'); b.classList.remove('is-busy'); b.disabled = false; }
  }));

  async function start(id, btn) {
    if (btn) { btn.classList.add('is-busy'); btn.disabled = true; }
    let res;
    try { res = await api('/roleplay/sessions', { method: 'POST', body: { scenario_id: id } }); }
    catch (e) { toast(`The session could not start: ${e.message}`, 'bad'); if (btn) { btn.classList.remove('is-busy'); btn.disabled = false; } return; }
    const s = res.scenario;
    ctx.actionsEl.innerHTML = '';
    window.scrollTo({ top: 0 });
    startCall({ root, kind: 'scenario', sessionId: res.session_id, opening: res.initial_message || 'Hello? Who is this?', backLabel: 'Back to Roleplay',
      lead: { id: s.id, name: s.customer_name, age: s.customer_age, location: s.customer_location, segment: s.category || 'Term Insurance', annual_income: s.annual_income, family_profile: s.customer_occupation },
      facts: [['Scenario', s.title], ['Occupation', s.customer_occupation], ['Income', s.annual_income ? `${money(s.annual_income)} a year` : ''],
        ['GST turnover', s.gst_value ? `${money(s.gst_value)} a year` : 'None'], ['Vehicle value', s.vehicle_value ? money(s.vehicle_value) : 'None'],
        ['Loans & liabilities', s.liabilities ? money(s.liabilities) : 'None'], ['Has', s.existing_coverage]],
      onBack: back, onRetry: () => start(id) });
  }
}
