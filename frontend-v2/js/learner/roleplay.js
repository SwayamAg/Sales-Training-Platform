// Roleplay (learner): scenario catalogue, a live call with an AI customer, the scorecard and past attempts.
import { api, esc, icon, tag, avatar, fmtDate, money, loading, toast, empty } from '../core.js';
import { startCall, stopCall, scenarioReport } from './call.js';

const st = window.__v2rp ||= { diff: 'All' };
const LEVELS = ['All', 'Beginner', 'Intermediate', 'Advanced'];

let healthCache = {};

export async function render(root, ctx) {
  stopCall();
  root.innerHTML = loading('Loading roleplay scenarios…');
  let scenarios, attempts;
  try {
    [scenarios, attempts] = await Promise.all([api('/roleplay/scenarios'), api('/roleplay/attempts')]);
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
  const list = st.diff === 'All' ? scenarios : scenarios.filter(s => s.difficulty === st.diff || s.category === st.diff);
  const lvTone = { Beginner: 'good', Intermediate: 'warn', Advanced: 'bad' };
  const back = () => render(root, ctx);

  root.innerHTML = `
    <section class="section">
      <div class="toolbar"><div class="seg" role="group" aria-label="Difficulty">${LEVELS.map(l => `<button data-diff="${l}" aria-pressed="${st.diff === l}">${l}<span class="n">${l === 'All' ? scenarios.length : scenarios.filter(s => s.difficulty === l).length}</span></button>`).join('')}</div>
        <span class="small muted" style="margin-left:auto">Practise consultative selling. You are scored on empathy, persuasion and product knowledge.</span></div>
      ${list.length ? `<ul class="list">${list.map(s => {
        const past = attempts.filter(a => a.scenario_id === s.id); const best = past.length ? Math.max(...past.map(a => a.overall_score || 0)) : null;
        const objection = s.objections?.[0] || s.concerns;
        return `<li style="align-items:flex-start;padding:18px 20px;gap:16px">${avatar(s.customer_name, 'lg')}
          <div class="grow">
            <div class="row" style="gap:8px;flex-wrap:wrap"><span class="title" style="font-size:16px">${esc(s.title)}</span>${tag(s.difficulty, lvTone[s.difficulty] || '')}<span class="chip">${esc(s.category)}</span></div>
            <div class="small muted mt-8">${esc(s.customer_name)}, ${s.customer_age}, ${esc(s.customer_occupation || '')} in ${esc(s.customer_location || '')}. Earns ${money(s.annual_income || 0)} a year, budget ${money(s.monthly_budget || 4000)} a month. Has: ${esc(s.existing_coverage || 'no cover')}.</div>
            ${objection ? `<p class="small mt-8" style="color:var(--ink-2)"><span class="strong">Main objection:</span> “${esc(objection)}”</p>` : ''}
            ${(s.learning_objectives || []).length ? `<p class="small mt-8 muted">You will practise: ${s.learning_objectives.slice(0, 2).map(esc).join('; ')}</p>` : ''}
          </div>
          <div style="text-align:right;display:grid;gap:8px;justify-items:end">
            ${best !== null ? `<span class="small"><b class="strong">${best}%</b> <span class="muted">best of ${past.length}</span></span>` : ''}
            <button class="btn btn-primary" data-start="${s.id}">${icon('mic', 16)}Start Roleplay Session</button></div></li>`; }).join('')}</ul>`
        : empty('No scenarios at this level')}
    </section>
    <section class="section mt-24"><div class="section-head"><div><h2>Roleplay history</h2><p>Compare your scores and reopen any report</p></div></div>
      ${attempts.length ? `<div class="table-wrap"><table class="tbl"><thead><tr><th>Scenario</th><th>Date</th><th class="num">Length</th><th class="num">Empathy</th><th class="num">Persuasion</th><th class="num">Product</th><th class="num">Overall</th><th></th></tr></thead>
        <tbody>${attempts.map(a => `<tr><td><span class="strong">${esc(a.scenario_title)}</span><span class="sub">${esc(a.customer_name)}${a.critical_misinformation_flag ? '. Misinformation flagged' : ''}</span></td>
          <td>${fmtDate(a.created_at)}</td><td class="num">${Math.floor((a.duration_seconds || 0) / 60)}m ${(a.duration_seconds || 0) % 60}s</td>
          <td class="num">${a.empathy_score || 0}%</td><td class="num">${a.persuasion_score || 0}%</td><td class="num">${a.product_knowledge_score || 0}%</td>
          <td class="num"><b class="strong" style="color:${a.overall_score >= 75 ? 'var(--green)' : a.overall_score >= 50 ? 'var(--ink)' : 'var(--amber)'}">${a.overall_score || 0}%</b></td>
          <td class="actions"><button class="btn btn-sm" data-report="${a.session_id}">View Report</button><button class="btn btn-sm btn-quiet" data-start="${a.scenario_id}">Retry</button></td></tr>`).join('')}</tbody></table></div>`
        : empty('No practice sessions yet', 'Pick a scenario above to hold your first call with an AI customer.')}
    </section>`;

  root.querySelectorAll('[data-diff]').forEach(b => b.addEventListener('click', () => { st.diff = b.dataset.diff; render(root, ctx); }));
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
      lead: { id: s.id, name: s.customer_name, age: s.customer_age, location: s.customer_location, segment: s.category || 'Term Insurance', annual_income: s.annual_income, family_profile: s.family_profile },
      facts: [['Scenario', s.title], ['Occupation', s.customer_occupation], ['Income', s.annual_income ? `${money(s.annual_income)} a year` : ''], ['Budget', `${money(s.monthly_budget || 4000)} a month`], ['Family', s.family_profile], ['Has', s.existing_coverage]],
      onBack: back, onRetry: () => start(id) });
  }
}
