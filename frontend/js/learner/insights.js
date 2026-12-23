// My Insights (learner): a training report card. Assessment history, Personalized Recommendation, then every roleplay with its three skill scores.
import { S, api, esc, icon, tag, md, meter, fmtDate, fmtDuration, myAttempts, attemptPassed, assessmentById, passPercentFor, parseJSON,
  videoPackages, loading, empty, actions, toast } from '../core.js';
import { scenarioReport, gradeOf, stopCall } from './call.js';

const tone = (s) => (s >= 65 ? 'good' : s >= 45 ? '' : 'bad');
const scoreCell = (s) => `<div class="score"><b>${Math.round(s || 0)}%</b>${meter(s || 0, tone(s))}</div>`;
const day = (v) => new Date(v).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' });
const list = (xs) => (Array.isArray(xs) ? xs : typeof xs === 'string' && xs ? [xs] : []).filter(Boolean);

export async function render(root, ctx) {
  stopCall();
  root.innerHTML = loading('Building your report…');
  let calls = [];
  try { calls = (await api('/roleplay/attempts')) || []; } catch { /* the report still shows tests and coaching */ }
  if (ctx.stale()) return;

  const u = S.user;
  const tests = myAttempts().filter(a => a.attempt_type !== 'lead_roleplay').sort((a, b) => new Date(b.created_at) - new Date(a.created_at));
  const leadCalls = S.data.attempts.filter(a => a.user_id === u.id && a.attempt_type === 'lead_roleplay');
  const leadName = (id) => (S.data.leads || []).find(l => l.id === id)?.name;
  const roleplays = [
    ...calls.map(c => ({ kind: 'Scenario', title: c.scenario_title, who: c.customer_name, at: c.created_at, secs: c.duration_seconds,
      emp: c.empathy_score, per: c.persuasion_score, prod: c.product_knowledge_score, overall: c.overall_score, session: c.session_id, flag: c.critical_misinformation_flag })),
    ...leadCalls.map(a => ({ kind: 'Lead rehearsal', title: leadName(a.assessment_id) ? `Call with ${leadName(a.assessment_id)}` : 'Lead call rehearsal', who: '', at: a.created_at, secs: a.duration_seconds,
      emp: a.empathy_score, per: a.persuasion_score, prod: a.product_knowledge_score, overall: a.score_percent })),
  ].sort((a, b) => new Date(b.at) - new Date(a.at));

  const passed = tests.filter(attemptPassed);
  const passedTests = new Set(passed.map(a => a.assessment_id));
  const avg = (xs, f) => (xs.length ? xs.reduce((s, x) => s + (Number(f(x)) || 0), 0) / xs.length : 0);
  const rpAvg = { emp: avg(roleplays, r => r.emp), per: avg(roleplays, r => r.per), prod: avg(roleplays, r => r.prod), overall: avg(roleplays, r => r.overall) };

  root.innerHTML = `
    <section class="section">
      <div class="section-body row between" style="flex-wrap:wrap;gap:12px">
        <div><h2 style="font-size:20px;font-weight:600">Training report for ${esc(u.name)}</h2>
          <p class="muted mt-8">${esc(u.channel || 'HSBC')} channel. Prepared ${fmtDate(new Date().toISOString())}.</p></div>
        ${tag(passed.length ? 'Cleared for live leads' : tests.length ? 'Assessment not yet passed' : 'No assessment taken', passed.length ? 'good' : tests.length ? 'warn' : '')}
      </div>
      <div class="stats" style="grid-template-columns:repeat(5,1fr);border-top:1px solid var(--line-2)">
        <div class="stat"><div class="v">${tests.length}</div><div class="l">Assessment attempts</div></div>
        <div class="stat"><div class="v">${passedTests.size}</div><div class="l">Assessments passed</div></div>
        <div class="stat"><div class="v">${tests.length ? `${Math.round(avg(tests, a => a.score_percent))}%` : '—'}</div><div class="l">Average test score</div></div>
        <div class="stat"><div class="v">${roleplays.length}</div><div class="l">Roleplays attempted</div></div>
        <div class="stat"><div class="v">${roleplays.length ? `${Math.round(rpAvg.overall)}%` : '—'}</div><div class="l">Average roleplay score</div></div>
      </div>
    </section>

    <section class="section mt-24">
      <div class="section-head"><div><h2>Assessment history</h2><p>Every attempt, newest first. Open Details for the topic breakdown and the AI feedback.</p></div></div>
      ${tests.length ? `<div class="table-wrap"><table class="tbl">
        <thead><tr><th>Assessment</th><th>Date</th><th class="num">Marks</th><th>Score</th><th class="num">Time taken</th><th>Result</th><th class="num"><span class="sr-only">Details</span></th></tr></thead>
        <tbody>${tests.map(a => {
          const t = assessmentById(a.assessment_id), ok = attemptPassed(a), fb = parseJSON(a.ai_feedback || '{}', {});
          return `<tr>
            <td class="strong">${esc(t?.title || 'Assessment')}<span class="sub">Pass mark ${passPercentFor(t)}%</span></td>
            <td style="white-space:nowrap">${day(a.created_at)}</td>
            <td class="num">${a.earned_marks != null ? `${Math.round(a.earned_marks * 10) / 10} / ${a.max_marks || '—'}` : '—'}</td>
            <td>${scoreCell(a.score_percent)}</td>
            <td class="num">${a.duration_seconds ? fmtDuration(a.duration_seconds) : '—'}</td>
            <td>${tag(ok ? 'Passed' : 'Not passed', ok ? 'good' : 'bad')}${a.proctor_warnings > 0 ? `<span class="sub">${a.proctor_warnings} proctoring warning${a.proctor_warnings === 1 ? '' : 's'}</span>` : ''}</td>
            <td class="actions"><button class="btn btn-sm btn-quiet" data-act="exp" aria-expanded="false">Details</button></td></tr>
          <tr class="detail-row" hidden><td colspan="7"><div class="detail-grid">
            <div><div class="small muted">Skill scores in this test</div>
              <div class="skills mt-8">${[['Product knowledge', a.product_knowledge_score], ['Persuasion', a.persuasion_score], ['Empathy', a.empathy_score]].map(([l, s]) =>
                `<div class="skill"><div class="row"><span>${l}</span><b>${Math.round(s || 0)}%</b></div>${meter(s || 0, tone(s))}</div>`).join('')}</div></div>
            <div><div class="small muted">Topics handled well</div><div class="chips mt-8">${list(fb.strong_topics).map(x => `<span class="chip">${esc(x)}</span>`).join('') || '<span class="small muted">None recorded</span>'}</div>
              <div class="small muted mt-16">Topics to revise</div><div class="chips mt-8">${list(fb.weak_topics).map(x => `<span class="chip">${esc(x)}</span>`).join('') || '<span class="small muted">None recorded</span>'}</div></div>
            <div><div class="small muted">AI feedback</div><div class="small mt-8">${fb.coaching_points ? md(String(fb.coaching_points)) : '<span class="muted">No feedback recorded for this attempt.</span>'}</div></div>
          </div></td></tr>`; }).join('')}</tbody></table></div>`
        : empty('No assessments taken yet', 'Your results appear here after your first test.', '<a class="btn btn-primary mt-16" href="#/assessments">Go to Assessments</a>')}
    </section>

    <section class="section mt-24">
      <div class="section-head"><div><h2>${icon('spark', 16)} Personalized Recommendation</h2><p>Built from your test feedback and roleplay scores</p></div>
        <button class="btn btn-primary btn-sm" data-act="coach">Get Personalized Recommendation</button></div>
      <div class="section-body"><div id="my-coach"></div>${coaching(tests, roleplays, rpAvg)}</div>
    </section>

    <section class="section mt-24">
      <div class="section-head"><div><h2>Roleplays attempted</h2><p>Each call is scored on three skills. Overall = empathy 30%, persuasion 35%, product knowledge 35%.</p></div>
        <a class="btn btn-sm" href="#/roleplay">Practise a roleplay</a></div>
      ${roleplays.length ? `
        <div class="section-body" style="border-bottom:1px solid var(--line-2)"><div class="small muted">Your average across ${roleplays.length} roleplay${roleplays.length === 1 ? '' : 's'}</div>
          <div class="grid-3 mt-12">${[['Empathy', rpAvg.emp], ['Persuasion', rpAvg.per], ['Product knowledge', rpAvg.prod]].map(([l, s]) =>
            `<div class="skill"><div class="row"><span>${l}</span><b>${Math.round(s)}%</b></div>${meter(s, tone(s))}</div>`).join('')}</div></div>
        <div class="table-wrap"><table class="tbl">
          <thead><tr><th>Roleplay</th><th>Date</th><th class="num">Length</th><th>Empathy</th><th>Persuasion</th><th>Product knowledge</th><th class="num">Overall</th><th class="num"><span class="sr-only">Report</span></th></tr></thead>
          <tbody>${roleplays.map(r => `<tr>
            <td><span class="strong">${esc(r.title || 'Roleplay')}</span><span class="sub">${esc(r.kind)}${r.who ? `, with ${esc(r.who)}` : ''}${r.flag ? ', misinformation flagged' : ''}</span></td>
            <td style="white-space:nowrap">${day(r.at)}</td><td class="num" style="white-space:nowrap">${r.secs ? fmtDuration(r.secs) : '—'}</td>
            <td>${scoreCell(r.emp)}</td><td>${scoreCell(r.per)}</td><td>${scoreCell(r.prod)}</td>
            <td class="num" style="white-space:nowrap"><span class="grade-chip ${tone(r.overall)}">${gradeOf(r.overall || 0)}</span><b class="strong">${Math.round(r.overall || 0)}%</b></td>
            <td class="actions">${r.session ? `<button class="btn btn-sm" data-act="report" data-id="${r.session}">View Report</button>` : ''}</td></tr>`).join('')}</tbody></table></div>`
        : empty('No roleplays yet', 'Hold a practice call with an AI customer to see your skill scores here.', '<a class="btn btn-primary mt-16" href="#/roleplay">Go to Roleplay</a>')}
    </section>`;

  actions(root, {
    // The same Personalized Recommendation your trainer sees on Reports, written to you
    coach: async (b) => {
      const box = root.querySelector('#my-coach'); box.innerHTML = loading('Preparing your personalized recommendation…');
      b.classList.add('is-busy'); b.disabled = true;
      try { const res = await api(`/reports/learner/${u.id}/coaching`, { method: 'POST' }); if (ctx.stale()) return;
        box.innerHTML = `<div class="callout" style="display:block;margin-bottom:16px"><div class="strong small">Your personalized recommendation</div><div class="markdown mt-8">${md(res.advice)}</div>
          ${res.source === 'offline' ? '<p class="small muted mt-12">The AI service is offline, so this recommendation was built from your scores and weak topics.</p>' : ''}</div>`; }
      catch (e) { box.innerHTML = `<div class="callout bad">${esc(e.message)}</div>`; }
      finally { b.classList.remove('is-busy'); b.disabled = false; }
    },
    exp: (b) => { const row = b.closest('tr').nextElementSibling; row.hidden = !row.hidden; b.setAttribute('aria-expanded', String(!row.hidden)); b.textContent = row.hidden ? 'Details' : 'Hide'; },
    report: async (b) => {
      b.classList.add('is-busy'); b.disabled = true;
      try {
        const r = await api(`/roleplay/sessions/${b.dataset.id}/report`); window.scrollTo({ top: 0 });
        await scenarioReport(root, r.report || r, { onBack: () => render(root, ctx), onRetry: () => { location.hash = '#/roleplay'; }, backLabel: 'Back to My Insights' });
      } catch (e) { toast(`The report could not load: ${e.message}`, 'bad'); b.classList.remove('is-busy'); b.disabled = false; }
    },
  });
}

// Coaching from the learner's own records: next steps, the latest AI note, and the topics missed most often (with a video to revise each).
function coaching(tests, roleplays, rpAvg) {
  if (!tests.length && !roleplays.length) return '<p class="muted">Take an assessment or a roleplay and your coaching appears here.</p>';
  const latest = tests.find(a => parseJSON(a.ai_feedback || '{}', {}).coaching_points);
  const note = latest ? String(parseJSON(latest.ai_feedback, {}).coaching_points) : '';
  const misses = new Map();
  tests.forEach(a => list(parseJSON(a.ai_feedback || '{}', {}).weak_topics).forEach(t => misses.set(t, (misses.get(t) || 0) + 1)));
  const weak = [...misses].sort((a, b) => b[1] - a[1]).slice(0, 5);
  const vids = videoPackages().filter(v => v.status === 'Approved');
  const videoFor = (topic) => { const k = topic.toLowerCase(); return vids.find(v => [v.title, v.chapter].some(x => x && (x.toLowerCase().includes(k) || k.includes(x.toLowerCase())))); };

  const steps = [];
  const failing = [...new Set(tests.map(a => a.assessment_id))].filter(id => !tests.some(a => a.assessment_id === id && attemptPassed(a)));
  failing.slice(0, 2).forEach(id => { const t = assessmentById(id); const best = Math.max(...tests.filter(a => a.assessment_id === id).map(a => a.score_percent || 0));
    steps.push(`Retake <span class="strong">${esc(t?.title || 'your assessment')}</span>. Your best is ${Math.round(best)}% and you need ${passPercentFor(t)}%.`); });
  if (weak[0]) steps.push(`Revise <span class="strong">${esc(weak[0][0])}</span> first. You missed it in ${weak[0][1]} attempt${weak[0][1] === 1 ? '' : 's'}.`);
  if (roleplays.length) {
    const low = [['empathy', rpAvg.emp, 'acknowledge the customer\'s worry before you answer it'], ['persuasion', rpAvg.per, 'link each benefit to a need the customer told you'], ['product knowledge', rpAvg.prod, 'state plan terms, riders and exclusions accurately']].sort((a, b) => a[1] - b[1])[0];
    steps.push(`Your weakest roleplay skill is <span class="strong">${low[0]}</span> at ${Math.round(low[1])}% on average. In your next call, ${low[2]}.`);
    if (roleplays.filter(r => (r.secs || 0) < 180).length > roleplays.length / 2) steps.push('Most of your calls ended in under three minutes. Ask more discovery questions before you recommend a plan.');
  } else steps.push('Try a Beginner roleplay to get scores for empathy, persuasion and product knowledge.');

  return `<div class="coach-grid">
    <div><h3 class="strong" style="font-size:14px">Your next steps</h3><ol class="mt-8" style="padding-left:20px;display:grid;gap:8px;font-size:14px">${steps.map(s => `<li>${s}</li>`).join('')}</ol>
      ${note ? `<h3 class="strong mt-24" style="font-size:14px">Note from your latest test</h3><div class="small mt-8" style="color:var(--ink-2)">${md(note)}</div>` : ''}</div>
    <div><h3 class="strong" style="font-size:14px">Topics to revise</h3>
      ${weak.length ? `<ul class="list mt-8" style="border:1px solid var(--line);border-radius:var(--r-section)">${weak.map(([t, n]) => { const v = videoFor(t);
        return `<li><div class="grow"><div class="title">${esc(t)}</div><div class="meta">Missed in ${n} attempt${n === 1 ? '' : 's'}</div></div>${v ? `<a class="btn btn-sm" href="#/videos">${icon('play', 14)}Watch</a>` : ''}</li>`; }).join('')}</ul>`
        : '<p class="small muted mt-8">No weak topics recorded yet.</p>'}</div>
  </div>`;
}
