// My Leads (learner): the real leads a manager assigned. Read the AI guidance, then contact the lead; an AI rehearsal is optional.
import { S, api, esc, icon, tag, meter, money, drawer, loading, empty, actions } from '../core.js';
import { startCall, stopCall } from './call.js';

let leads = [];
const SKILLS = [['product_knowledge', 'Product knowledge', 'MCQ, True/False and roleplay domain knowledge'], ['judgement', 'Applied judgement', 'Scenario questions'],
  ['persuasion', 'Persuasion', 'Roleplay calls and scenario answers'], ['empathy', 'Empathy', 'Roleplay calls and scenario answers']];
const LEVEL_TONE = { Strong: 'good', Developing: '', Weak: 'bad', 'No data': '' };  // the analytics pages' meter tones
const COMPLIANCE_TONE = { Clean: 'good', Warning: 'warn', Hold: 'bad' };

// Performance-based lead assignment: the learner's tier, skills and what is holding back new leads.
function tierPanel(p) {
  if (!p) return '';
  // the analytics pages' skill bars: label and value on one row, the bar under them
  const skill = ([k, label, from]) => { const v = p.skills[k], lv = p.levels[k];
    return `<div class="skill"><div class="row"><span>${label}</span><b>${v == null ? '—' : `${v.toFixed(1).replace(/\.0$/, '')}/10`}</b></div>
      ${meter(v == null ? 0 : v * 10, LEVEL_TONE[lv])}<div class="small muted mt-8">${esc(lv)} · ${esc(from)}</div></div>`; };
  const head = p.eligible
    ? `<h2>${esc(p.tier)} tier</h2><p>Up to ${p.cap} open leads from ${esc(p.segments.join(', '))}. You hold ${p.open_leads} you have not practised yet.</p>`
    : `<h2>New leads are paused</h2><p>${esc(p.blockers.join('. '))}.</p>`;
  return `<section class="section mt-16"><div class="section-head"><div>${head}</div>${tag(`Compliance: ${p.compliance}`, COMPLIANCE_TONE[p.compliance])}</div>
    <div class="section-body skills">${SKILLS.map(skill).join('')}
    <p class="small muted mt-16">Leads are matched to your results: your latest attempt at each assessment and your last 3 scored roleplay calls. Strong persuasion brings cold leads,
      strong empathy family-focused ones, strong product knowledge number-heavy ones, strong judgement complex profiles. Your tier rises as your scores do.</p></div></section>`;
}
const known = (v) => v != null && v !== '' && v !== 'Unknown' && v !== 0;
const tierTone = { High: 'good', Medium: 'warn', Low: '' };
const tierRank = { High: 0, Medium: 1, Low: 2 };

export async function render(root, ctx) {
  stopCall();
  root.innerHTML = loading('Loading your leads…');
  const profileP = api('/leads/my-profile').catch(() => null);
  try { leads = await api(`/leads/practice?count=5&user_id=${S.user.id}`); }
  catch (e) { root.innerHTML = `<div class="callout bad">Your leads could not load: ${esc(e.message)}</div>`; return; }
  const profile = await profileP;
  if (ctx.stale()) return;
  if (!leads.length) { root.innerHTML = `<section class="section">${empty('No leads assigned yet', profile && !profile.eligible ? 'New leads are matched to your results. See what is needed below.' : 'Leads are matched to your assessment and roleplay results. They appear here as they are assigned.')}</section>${tierPanel(profile)}`; return; }
  leads.sort((a, b) => (tierRank[a.tier] ?? 1) - (tierRank[b.tier] ?? 1) || (b.annual_income || 0) - (a.annual_income || 0));
  const rehearsed = new Set(S.data.attempts.filter(a => a.user_id === S.user.id && a.attempt_type === 'lead_roleplay').map(a => a.assessment_id));
  const high = leads.filter(l => l.tier === 'High').length;

  root.innerHTML = `
    <div class="callout"><div>These are real customers assigned to you. Before you contact one, open <span class="strong">Prepare</span> to read the AI guidance on what they need and how to open the conversation.</div></div>
    ${tierPanel(profile)}
    <section class="section mt-16"><div class="stats" style="grid-template-columns:repeat(3,1fr)">
      <div class="stat"><div class="v">${leads.length}</div><div class="l">Leads assigned to you</div></div>
      <div class="stat"><div class="v">${high}</div><div class="l">High priority</div></div>
      <div class="stat"><div class="v">${leads.filter(l => rehearsed.has(l.id)).length} of ${leads.length}</div><div class="l">Rehearsed with AI</div></div></div></section>
    <section class="section mt-24">
      <div class="section-head"><div><h2>Your leads</h2><p>Highest priority first</p></div></div>
      <div class="table-wrap"><table class="tbl">
        <thead><tr><th>Lead</th><th>Contact</th><th>Profile</th><th>Likely need</th><th class="num">Annual income</th><th>Priority</th><th class="num">Actions</th></tr></thead>
        <tbody>${leads.map(l => `<tr>
          <td><div class="strong">${esc(l.name)}</div><span class="sub">${esc([l.age ? `${l.age} years` : '', known(l.location) ? l.location : ''].filter(Boolean).join(', '))}</span></td>
          <td style="white-space:nowrap">${known(l.masked_phone) ? `${icon('phone', 14)} ${esc(l.masked_phone)}` : '<span class="muted">—</span>'}</td>
          <td>${esc(known(l.wealth_segment) ? l.wealth_segment : '—')}<span class="sub">${esc(known(l.profile_tag) ? l.profile_tag : '')}</span></td>
          <td>${esc(known(l.inferred_need) ? l.inferred_need : known(l.intent) ? l.intent : '—')}${l.assignment_reason ? `<span class="sub">${esc(l.assignment_reason)}</span>` : ''}</td>
          <td class="num">${known(l.annual_income) ? money(l.annual_income) : '—'}</td>
          <td>${tag(`${l.tier || 'Medium'}`, tierTone[l.tier] ?? 'warn')}${rehearsed.has(l.id) ? `<div class="mt-8">${tag('Rehearsed', 'good')}</div>` : ''}</td>
          <td class="actions"><button class="btn btn-sm btn-primary" data-act="prep" data-id="${l.id}">${icon('spark', 15)}Prepare</button>
            <button class="btn btn-sm" data-act="rehearse" data-id="${l.id}">${icon('phone', 15)}Rehearse call</button></td></tr>`).join('')}</tbody></table></div>
    </section>`;

  const byId = (b) => leads.find(l => l.id === Number(b.dataset.id));
  const rehearse = (l) => {
    ctx.actionsEl.innerHTML = ''; window.scrollTo({ top: 0 });
    startCall({ root, kind: 'lead', lead: l, backLabel: 'Back to My Leads', onBack: () => render(root, ctx), onRetry: () => { stopCall(); rehearse(l); } });
  };
  actions(root, { prep: (b) => prepare(byId(b), rehearse), rehearse: (b) => rehearse(byId(b)) });
}

// Profile facts plus the AI guidance for one lead.
async function prepare(l, rehearse) {
  const facts = [['Phone', l.masked_phone], ['Age', l.age && `${l.age} years`], ['Location', l.location], ['Wealth segment', l.wealth_segment], ['Profile', l.profile_tag],
    ['Occupation', l.occupation], ['Annual income', l.annual_income && money(l.annual_income)], ['GST turnover', l.gst_value ? `${money(l.gst_value)} a year` : ''],
    ['Vehicle', l.vehicle_profile], ['Vehicle value', l.vehicle_value ? money(l.vehicle_value) : ''], ['Loans & liabilities', l.liabilities ? money(l.liabilities) : ''],
    ['CIBIL score', l.cibil_score],
    ['Employment (EPFO)', l.epfo_status], ['GST registered', l.gst_registration], ['Lead source', l.lead_source], ['Intent', l.intent]].filter(([, v]) => known(v));
  const h = drawer({ title: `Prepare for ${l.name}`, sub: 'Profile and AI guidance for your conversation', wide: true,
    body: `<dl class="kv">${facts.map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(String(v))}</dd>`).join('')}</dl><div id="lg-body" class="mt-24">${loading('Preparing guidance…')}</div>`,
    foot: '<button class="btn" data-close>Close</button><button class="btn btn-primary" id="lg-rehearse">Rehearse this call</button>' });
  h.el.querySelector('#lg-rehearse').addEventListener('click', () => { h.close(); rehearse(l); });
  const box = h.el.querySelector('#lg-body');
  let res;
  try { res = await api(`/leads/${l.id}/guidance`); } catch (e) { box.innerHTML = `<div class="callout bad">The guidance could not load: ${esc(e.message)}</div>`; return; }
  const g = res.guidance || {}, c = g.how_to_communicate || {};
  const list = (xs) => `<ul class="small mt-8" style="padding-left:18px;display:grid;gap:6px">${xs.map(x => `<li>${esc(typeof x === 'string' ? x : JSON.stringify(x))}</li>`).join('')}</ul>`;
  box.innerHTML = `
    ${g.lead_analysis ? `<h3 class="strong" style="font-size:14px">What we know</h3><p class="mt-8" style="white-space:pre-wrap;color:var(--ink-2)">${esc(g.lead_analysis)}</p>` : ''}
    ${c.opening || c.tone ? `<h3 class="strong mt-24" style="font-size:14px">How to open</h3>${c.opening ? `<div class="callout mt-8">“${esc(c.opening)}”</div>` : ''}${c.tone ? `<p class="small mt-8"><span class="strong">Tone:</span> ${esc(c.tone)}</p>` : ''}` : ''}
    ${(c.conversation_starters || []).length ? `<h3 class="strong mt-24" style="font-size:14px">Conversation starters</h3>${list(c.conversation_starters)}` : ''}
    ${(c.objection_tips || []).length ? `<h3 class="strong mt-24" style="font-size:14px">Handling objections</h3>${list(c.objection_tips)}` : ''}
    ${(g.recommended_policies || []).length ? `<h3 class="strong mt-24" style="font-size:14px">Products to recommend</h3><ul class="list mt-8" style="border:1px solid var(--line);border-radius:var(--r-section)">${g.recommended_policies.map(p => `<li style="align-items:flex-start"><div class="grow"><div class="title">${esc(p.product || '')}</div><div class="meta">${esc(p.reason || '')}</div></div></li>`).join('')}</ul>` : ''}
    ${(g.success_milestones || []).length ? `<h3 class="strong mt-24" style="font-size:14px">Milestones for the call</h3><ol class="mt-8" style="padding-left:20px;display:grid;gap:8px;font-size:14px">${g.success_milestones.map(m => `<li><span class="strong">${esc(m.step || '')}</span>${m.target ? `<div class="small muted">${esc(m.target)}</div>` : ''}</li>`).join('')}</ol>` : ''}
    ${!g.lead_analysis && !c.opening && !(g.recommended_policies || []).length ? '<p class="muted">No guidance is available for this lead yet.</p>' : ''}`;
}
