// Shared practice call: used by Roleplay (scenario sessions) and My Leads (rehearsing a call with an assigned lead).
// Voice in (Web Speech API), voice out (/tts, falling back to the browser voice), typed replies always available.
import { S, api, esc, icon, avatar, meter, tag, money, loading, toast, mountOverlay } from '../core.js';

export const MIN_WORDS = 100;
let call = null;

const firstName = (n) => String(n || '').split(' ')[0];
export function isFemaleName(name) {
  const lower = (name || '').toLowerCase(), first = lower.split(' ')[0];
  if (/ (devi|kaur|bai|begum|khatoon|bibi)$/.test(lower)) return true;
  if (/^(krishna|aditya|chaitanya|surya|raja|ravi|hari|shiva|ali|bhaskar|kartik)$/.test(first)) return false;
  return /(a|ee|ita|iya|ina|ika|ati|ali|ani|devi|preet|jyoti)$/.test(first);
}
const agentWords = (h) => h.filter(m => m.role === 'agent' || m.role === 'trainee').reduce((s, m) => s + (m.content || '').trim().split(/\s+/).filter(Boolean).length, 0);

export function stopCall() {
  if (!call) return;
  clearInterval(call.timer);
  try { call.rec?.abort(); } catch {}
  call.audio?.pause();
  if ('speechSynthesis' in window) speechSynthesis.cancel();
  call = null;
}

// opts: { root, kind:'scenario'|'lead', lead:{id,name,age,location,interest,annual_income,cibil_score,occupation,vehicle_profile}, sessionId, opening, facts, onBack, onRetry, backLabel }
export async function startCall(opts) {
  stopCall();
  const { root, lead } = opts;
  call = { ...opts, history: [], started: Date.now(), busy: false, recording: false, dictation: '' };
  const facts = opts.facts || [['Interested in', lead.interest], ['Income', lead.annual_income ? `${money(lead.annual_income)} a year` : ''], ['CIBIL', lead.cibil_score], ['Occupation', lead.occupation], ['Vehicle', lead.vehicle_profile],
    ['GST turnover', lead.gst_value ? `${money(lead.gst_value)} a year` : ''], ['Vehicle value', lead.vehicle_value ? money(lead.vehicle_value) : ''],
    ['Loans & liabilities', lead.liabilities ? money(lead.liabilities) : '']];
  root.innerHTML = `<div class="call">
    <aside class="section persona" id="cl-persona">
      ${avatar(lead.name, 'xl')}
      <div class="strong" style="font-size:18px">${esc(lead.name)}</div>
      <div class="small muted">${[lead.age ? `${lead.age} years` : '', lead.location].filter(Boolean).map(esc).join(', ')}</div>
      <dl class="kv mt-16" style="font-size:13.5px">${facts.filter(([, v]) => v !== undefined && v !== null && v !== '').map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`).join('')}</dl>
      <p class="small muted mt-16">Aim for a 3 to 5 minute call. Speak at least ${MIN_WORDS} words so the AI can score you.</p>
      <button class="btn btn-danger btn-block mt-16" id="cl-end">${icon('phoneOff', 16)}End call and get feedback</button>
    </aside>
    <section class="section convo">
      <div class="callhead"><span class="live">Live call</span><span class="words" id="cl-words"></span><span class="clock" id="cl-clock">00:00</span></div>
      <div class="convo-log" id="cl-log" aria-live="polite"><div class="bubble sys">Call started at ${new Date().toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit' })}</div></div>
      <div class="callstatus" id="cl-status">Say hello to start the conversation.</div>
      <form class="convo-input" id="cl-form">
        <button type="button" class="btn btn-icon mic" id="cl-mic" aria-pressed="false" aria-label="Speak your reply" title="Speak your reply">${icon('mic', 18)}</button>
        <label class="sr-only" for="cl-text">Your reply</label>
        <textarea class="textarea grow" id="cl-text" rows="1" placeholder="Type what you would say to ${esc(firstName(lead.name))}"></textarea>
        <button class="btn btn-primary" id="cl-send" type="submit">${icon('send', 16)}Send</button>
      </form>
      <p class="small muted" id="cl-note" style="padding:0 16px 10px"></p>
    </section></div>`;
  const $c = (s) => root.querySelector(s);
  words();
  call.timer = setInterval(() => { const t = Math.floor((Date.now() - call.started) / 1000); const c = $c('#cl-clock'); if (c) c.textContent = `${String(Math.floor(t / 60)).padStart(2, '0')}:${String(t % 60).padStart(2, '0')}`; }, 1000);
  $c('#cl-end').addEventListener('click', end);
  $c('#cl-form').addEventListener('submit', (e) => { e.preventDefault(); const ta = $c('#cl-text'); const t = ta.value.trim(); if (!t || call.busy) return; ta.value = ''; send(t); });
  $c('#cl-text').addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); $c('#cl-form').requestSubmit(); } });
  setupMic();
  $c('#cl-text').focus();
  if (opts.opening) await customerSays(opts.opening);
}

function status(text, tone = '') { const s = call?.root.querySelector('#cl-status'); if (s) { s.textContent = text; s.className = `callstatus ${tone}`; } }
function words() {
  const n = agentWords(call.history), el = call.root.querySelector('#cl-words'); if (!el) return;
  el.innerHTML = n >= MIN_WORDS ? `${tag(`${n} words. Ready for scoring`, 'good')}` : `${meter(100 * n / MIN_WORDS)}<span>${n} of ${MIN_WORDS} words</span>`;
}
function bubble(role, text) {
  const log = call.root.querySelector('#cl-log');
  const b = document.createElement('div');
  b.className = `bubble ${role === 'customer' ? 'them' : 'me'}`;
  b.innerHTML = `<span class="who">${role === 'customer' ? esc(firstName(call.lead.name)) : 'You'}</span><span class="t"></span>`;
  b.querySelector('.t').textContent = text;
  log.append(b); log.scrollTop = log.scrollHeight;
  return b.querySelector('.t');
}
function setBusy(on) { call.busy = on; const r = call.root; r.querySelector('#cl-send').disabled = on; r.querySelector('#cl-text').disabled = on; if (!on) r.querySelector('#cl-text').focus(); }

async function send(text) {
  if (call.recording) call.rec.stop();
  call.audio?.pause(); if ('speechSynthesis' in window) speechSynthesis.cancel();
  call.history.push({ role: 'agent', content: text }); bubble('agent', text); words();
  const me = call;
  status(`${firstName(call.lead.name)} is thinking…`, 'warn'); setBusy(true);
  const log = call.root.querySelector('#cl-log');
  const typing = document.createElement('div'); typing.className = 'bubble them'; typing.innerHTML = '<span class="typing" aria-label="Customer is typing"><i></i><i></i><i></i></span>'; log.append(typing); log.scrollTop = log.scrollHeight;
  try {
    let reply;
    if (call.sessionId) {
      const res = await api(`/roleplay/sessions/${call.sessionId}/message`, { method: 'POST', body: { content: text } });
      reply = (res.reply || '').trim() || 'I see, please go ahead.';
    } else {
      const res = await api(`/leads/${call.lead.id}/chat`, { method: 'POST', body: { message_history: call.history } });
      reply = (res.response || '').trim() || 'Sorry, can you repeat that?';
      if (res.source === 'offline') { const n = call.root.querySelector('#cl-note'); if (n && !n.textContent) n.textContent = 'The AI customer is offline, so you are practising with a scripted customer built from this lead\'s profile.'; }
    }
    if (call !== me) return;
    typing.remove();
    await customerSays(reply);
  } catch {
    if (call !== me) return;
    typing.remove(); status('The customer could not be reached. Send your message again.', 'bad');
  } finally { if (call === me) setBusy(false); }
}

async function customerSays(text) {
  call.history.push({ role: 'customer', content: text }); words();
  const t = bubble('customer', '');
  const persona = call.root.querySelector('#cl-persona');
  persona.classList.add('speaking'); status(`${firstName(call.lead.name)} is speaking…`);
  const female = isFemaleName(call.lead.name);
  const done = () => { t.textContent = text; persona?.classList.remove('speaking'); if (call) status(call.rec ? 'Your turn. Tap the mic or type your reply.' : 'Your turn. Type your reply.'); };
  let url = null;
  try { url = (await api('/tts', { method: 'POST', body: { text, voice: female ? 'en-IN-NeerjaNeural' : 'en-IN-PrabhatNeural' } })).audio_url; } catch {}
  if (!call) return;
  if (!url) return browserVoice(text, female).then(done, done);
  const audio = new Audio(url); call.audio = audio;
  const w = text.split(' ');
  audio.ontimeupdate = () => { if (audio.duration) t.textContent = w.slice(0, Math.ceil(audio.currentTime / audio.duration * w.length)).join(' '); };
  await new Promise((res) => { audio.onended = res; audio.onerror = () => browserVoice(text, female).then(res, res); audio.play().catch(() => browserVoice(text, female).then(res, res)); });
  done();
}
function browserVoice(text, female) {
  return new Promise((resolve) => {
    if (!('speechSynthesis' in window)) return resolve();
    const u = new SpeechSynthesisUtterance(text);
    const voices = speechSynthesis.getVoices(); const indian = voices.filter(v => /en[-_]IN/i.test(v.lang)); const pool = indian.length ? indian : voices.filter(v => /^en/i.test(v.lang));
    u.voice = pool.find(v => female ? /female|heera|neerja|zira|samantha/i.test(v.name) : /male|ravi|prabhat|david/i.test(v.name)) || pool[0] || null;
    u.lang = u.voice ? u.voice.lang : 'en-IN'; u.rate = 1.02; u.onend = u.onerror = () => resolve();
    speechSynthesis.cancel(); speechSynthesis.speak(u);
  });
}

function setupMic() {
  const btn = call.root.querySelector('#cl-mic');
  // FUTURE: browser speech recognition works only in Chrome and Edge, and sends audio to the browser
  // maker's servers. Streaming the mic to a speech-to-text API (Whisper, Azure Speech, Deepgram) would
  // work in every browser and handle Indian English and Hinglish better.
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  const off = (msg) => { call.rec = null; btn.hidden = true; call.root.querySelector('#cl-note').textContent = msg; };
  if (!SR) return off('Voice input is not supported in this browser, so type your replies. Chrome and Edge support it.');
  const rec = new SR(); call.rec = rec;
  rec.continuous = true; rec.interimResults = true; rec.lang = 'en-IN';
  let silence;
  const ui = () => { btn.classList.toggle('on', call.recording); btn.setAttribute('aria-pressed', String(call.recording)); if (call.recording) status('Listening. Speak now.', 'bad'); };
  rec.onstart = () => { call.recording = true; call.dictation = ''; ui(); clearTimeout(silence); silence = setTimeout(() => call?.recording && rec.stop(), 5000); };
  rec.onresult = (e) => {
    let fin = '', interim = '';
    for (let i = e.resultIndex; i < e.results.length; i++) (e.results[i].isFinal ? (fin += e.results[i][0].transcript) : (interim += e.results[i][0].transcript));
    if (interim) status(`“${interim}”`);
    if (fin) call.dictation += ` ${fin}`;
    clearTimeout(silence); silence = setTimeout(() => call?.recording && rec.stop(), 2500);
  };
  rec.onend = () => { if (!call) return; call.recording = false; clearTimeout(silence); ui(); const said = call.dictation.trim(); call.dictation = ''; if (said) send(said); else status('Your turn. Tap the mic or type your reply.'); };
  rec.onerror = (e) => {
    if (!call) return; call.recording = false; ui();
    if (['not-allowed', 'service-not-allowed', 'audio-capture'].includes(e.error)) off('Microphone access is blocked. Allow it in your browser settings, or type your replies.');
    else if (e.error === 'no-speech') status('Nothing was heard. Tap the mic and speak again, or type your reply.', 'warn');
    else if (e.error !== 'aborted') status(`Voice input stopped (${e.error}). You can type your reply.`, 'bad');
  };
  btn.addEventListener('click', () => {
    if (!call.rec) return;
    if (call.recording) { rec.stop(); return; }
    call.audio?.pause(); if ('speechSynthesis' in window) speechSynthesis.cancel();
    call.root.querySelector('#cl-persona').classList.remove('speaking');
    try { rec.start(); } catch {}
  });
}

// Under the word minimum the call cannot be scored: the learner either resumes it or ends the assessment unscored.
function shortCallChoice(n) {
  return new Promise((resolve) => {
    const el = document.createElement('div');
    el.className = 'dialog'; el.setAttribute('role', 'alertdialog'); el.setAttribute('aria-modal', 'true');
    el.setAttribute('aria-labelledby', 'cl-short-title');
    el.innerHTML = `<h2 id="cl-short-title">${n}/${MIN_WORDS} minimum words completed</h2>
      <div class="skill mt-12">${meter(100 * n / MIN_WORDS)}</div>
      <p>The AI coach needs at least ${MIN_WORDS} words from you to score this call. Say ${MIN_WORDS - n} more word${MIN_WORDS - n === 1 ? '' : 's'} to get your scorecard, or end the roleplay assessment now without a score.</p>
      <div class="row" style="gap:8px"><button class="btn btn-danger" data-choice="end">${icon('phoneOff', 16)}End roleplay assessment</button>
      <button class="btn btn-primary" data-choice="resume" autofocus>${icon('phone', 16)}Resume roleplay</button></div>`;
    let chosen = 'resume';
    const h = mountOverlay(el, { onClose: () => resolve(chosen) });
    el.querySelectorAll('[data-choice]').forEach(b => b.addEventListener('click', () => { chosen = b.dataset.choice; h.close(); }));
  });
}

async function end() {
  const c = call; if (!c || c.choosing) return;
  const n = agentWords(c.history);
  if (n < MIN_WORDS) {
    if (c.recording) { c.dictation = ''; try { c.rec.abort(); } catch {} }
    c.choosing = true;
    const choice = await shortCallChoice(n);
    c.choosing = false;
    if (call !== c) return;
    if (choice === 'resume') { status('Call resumed. Keep talking: your turn.'); c.root.querySelector('#cl-text')?.focus(); return; }
    const secs = Math.floor((Date.now() - c.started) / 1000);
    stopCall();
    if (c.sessionId) api(`/roleplay/sessions/${c.sessionId}/abandon`, { method: 'POST', body: { duration_seconds: secs } }).catch(() => {});
    toast(`Roleplay assessment ended without a score (${n}/${MIN_WORDS} words).`, 'warn', 5000);
    return c.onBack();
  }
  const secs = Math.floor((Date.now() - c.started) / 1000);
  const history = c.history;
  stopCall();
  const root = c.root;
  root.innerHTML = `<section class="section"><div class="section-body" style="text-align:center;padding:56px 24px">${loading(`The AI coach is reviewing your ${Math.floor(secs / 60)}m ${secs % 60}s call with ${c.lead.name}…`)}
    <p class="small muted mt-8">Checking your claims against the policy brochure. This takes about 2 to 3 minutes.</p>
    <p class="small muted mt-8">${history.filter(m => m.role === 'agent').length} messages from you, ${history.filter(m => m.role === 'customer').length} replies from the customer.</p></div></section>`;
  try {
    if (c.sessionId) {
      const res = await api(`/roleplay/sessions/${c.sessionId}/end`, { method: 'POST', body: { duration_seconds: secs } });
      return scenarioReport(root, res.report, { secs, history, onBack: c.onBack, onRetry: c.onRetry, backLabel: c.backLabel, customer: c.lead.name });
    }
    const res = await api(`/leads/${c.lead.id}/evaluate`, { method: 'POST', body: { user_id: S.user.id, message_history: history } });
    if (res.empathy_breakdown || res.overall_score !== undefined) return scenarioReport(root, res, { secs, history, onBack: c.onBack, onRetry: c.onRetry, backLabel: c.backLabel, customer: c.lead.name });
    leadReport(root, res, { secs, history, lead: c.lead, onBack: c.onBack, onRetry: c.onRetry });
  } catch (e) { toast(`The call could not be scored: ${e.message}`, 'bad', 6000); c.onBack(); }
}

// ── Reports ─────────────────────────────────────────────
export const gradeOf = (s) => s >= 80 ? 'A' : s >= 65 ? 'B' : s >= 45 ? 'C' : 'D';
const dur = (s) => `${Math.floor((s || 0) / 60)}m ${(s || 0) % 60}s`;
function transcript(history, suggestions, customer) {
  let k = 0;
  return `<div class="convo-log" style="max-height:none">${history.map(m => {
    const me = m.role === 'agent' || m.role === 'trainee'; const sug = me ? suggestions[k++] : null;
    const good = sug && (sug.feedback_type === 'praise' || sug.feedback_type === 'positive');
    return `<div class="bubble ${me ? 'me' : 'them'}"><span class="who">${me ? 'You' : esc(firstName(customer))}</span>${esc(m.content)}</div>
      ${sug ? `<div class="coach-note ${good ? 'good' : ''}">${good ? `<span class="strong">This worked:</span> ${esc(sug.reason || sug.suggested_text || '')}`
        : `<span class="strong">Try instead:</span> “${esc(sug.suggested_text || sug.suggested_better_text || '')}”${sug.reason ? `<div class="mt-8">${esc(sug.reason)}</div>` : ''}`}</div>` : ''}`; }).join('')}</div>`;
}

// The grounded scorecard from roleplay-service: three aspects out of 10 with quotes, each product claim checked
// against the policy brochure (with page), IRDAI compliance flags, score caps and coaching for any aspect below 6.
const ASPECTS = [['persuasion', 'Persuasion'], ['empathy', 'Empathy'], ['domain_knowledge', 'Domain knowledge']];
const CLAIM_LABEL = { supported: ['good', 'Supported by the brochure'], contradicted: ['bad', 'Contradicted by the brochure'], unsupported: ['warn', 'Not in the brochure'] };
function groundedScorecard(card) {
  const tone = (x) => x >= 7 ? 'good' : x < 5 ? 'bad' : '';  // the analytics pages' meter tones
  const product = card.product?.title || 'the policy brochure';
  const quotes = (list) => (list || []).length ? `<div class="mt-8" style="display:grid;gap:6px">${list.map(q => `<div class="small muted">You said: “${esc(q)}”</div>`).join('')}</div>` : '';
  const aspects = ASPECTS.map(([k, label]) => { const a = card[k] || {}; const sc = Number(a.score) || 0;
    return `<div class="skill" style="padding:14px 0;border-bottom:1px solid var(--line-2)"><div class="row"><span class="strong">${label}</span><b>${sc.toFixed(1).replace(/\.0$/, '')} / 10</b></div>
      ${meter(sc * 10, tone(sc))}${a.reason ? `<p class="small mt-8" style="color:var(--ink-2)">${esc(a.reason)}</p>` : ''}${quotes(a.evidence)}</div>`; }).join('');
  const flags = card.compliance_flags || [];
  const flagHtml = flags.map(f => `<div class="claim ${f.severity === 'high' ? 'bad' : 'warn'}"><div class="row between" style="gap:8px;flex-wrap:wrap"><span class="strong small">${esc(f.title || f.kind)}</span>
      <span>${tag(`${f.severity} severity`, f.severity === 'high' ? 'bad' : 'warn')}${f.rule_id ? ` <span class="small muted">${esc(f.rule_id)}</span>` : ''}</span></div>
      <div class="mt-8">“${esc(f.quote)}”</div>
      ${f.correct_fact ? `<div class="small mt-8" style="color:var(--ink-2)"><span class="strong">The brochure says:</span> ${esc(f.correct_fact)}${f.source ? ` <span class="muted">(${esc(f.source)})</span>` : ''}</div>` : ''}
      ${f.regulation ? `<div class="small muted mt-8">${esc(f.regulation)}</div>` : ''}</div>`).join('');
  const claims = card.domain_knowledge?.claims || [];
  const claimHtml = claims.map(c => { const [k, h] = CLAIM_LABEL[c.label] || ['warn', c.label];
    return `<div class="claim ${k}"><div class="row between"><span class="strong small">${h}</span><span class="small muted">${c.page ? `${esc(product)}, page ${esc(c.page)}` : 'No matching passage'}</span></div>
      <div class="mt-8">“${esc(c.quote)}”</div>${c.correct_fact && c.label !== 'supported' ? `<div class="small mt-8" style="color:var(--ink-2)"><span class="strong">Closest brochure text:</span> ${esc(c.correct_fact)}</div>` : ''}</div>`; }).join('');
  const coaching = (card.coaching || []).map(c => `<div class="coach-note" style="max-width:none;align-self:stretch"><span class="strong">${esc((ASPECTS.find(([k]) => k === c.aspect) || [, c.aspect])[1])}:</span> ${esc(c.what_went_wrong)}
      ${c.better_line ? `<div class="mt-8"><span class="strong">Try saying:</span> “${esc(c.better_line)}”</div>` : ''}${c.practise ? `<div class="mt-8"><span class="strong">Practise:</span> ${esc(c.practise)}</div>` : ''}</div>`).join('');
  const offline = Object.entries(card.graded_by || {}).filter(([, v]) => v === 'offline').map(([k]) => k.replace(/_/g, ' and '));
  return `
    ${(card.caps || []).length ? `<div class="callout warn mt-16"><div><span class="strong">Score caps applied</span><ul class="small mt-8" style="padding-left:18px">${card.caps.map(x => `<li>${esc(x)}</li>`).join('')}</ul></div></div>` : ''}
    <section class="section mt-24"><div class="stats">
      ${ASPECTS.map(([k, label]) => `<div class="stat"><div class="v">${(Number(card[k]?.score) || 0).toFixed(1).replace(/\.0$/, '')}<span class="small muted"> / 10</span></div><div class="l">${label}</div></div>`).join('')}
      <div class="stat"><div class="v">${esc(card.word_count ?? '—')}</div><div class="l">Words you said</div></div></div></section>
    <div class="split mt-24">
      <section class="section"><div class="section-head"><h2>How each aspect was scored</h2></div><div class="section-body" style="padding-top:4px">${aspects}</div></section>
      <section class="section"><div class="section-head"><h2>${icon('spark', 16)} Coaching</h2><p>For any aspect below 6</p></div><div class="section-body" style="display:grid;gap:10px">
        ${coaching || '<p class="small muted">Every aspect scored 6 or more. No coaching needed for this call.</p>'}</div></section></div>
    <section class="section mt-24"><div class="section-head"><div><h2>Compliance flags</h2><p>IRDAI mis-selling rules (rules file pending admin review)</p></div>${flags.length ? tag(`${flags.length} flag${flags.length === 1 ? '' : 's'}`, 'bad') : tag('None', 'good')}</div>
      <div class="section-body">${flagHtml || '<p class="small muted">No mis-selling or compliance issues found.</p>'}</div></section>
    <section class="section mt-24"><div class="section-head"><div><h2>Product claims you made</h2><p>Checked against ${esc(product)}</p></div></div><div class="section-body">
      ${claimHtml || '<p class="small muted">You made no specific product claims. Mention real benefits from the brochure to build trust.</p>'}</div></section>
    ${offline.length ? `<p class="small muted mt-16">The AI grader ran out of time, so ${esc(offline.join(', '))} ${offline.length === 1 && !offline[0].includes(' and ') ? 'was' : 'were'} scored with rule-based checks.</p>` : ''}`;
}

export async function scenarioReport(root, r, { secs, history = [], onBack, onRetry, backLabel = 'Back to Roleplay', customer } = {}) {
  const overall = r.overall_score ?? r.score_percent ?? 0;
  const emp = r.empathy_score ?? r.empathy ?? 0, per = r.persuasion_score ?? r.persuasion ?? 0, prod = r.product_knowledge_score ?? r.product_knowledge ?? 0;
  const who = r.customer_name || customer || 'Customer';
  let compare = '';
  if (r.scenario_id) {
    try {
      const prev = ((await api(`/roleplay/attempts?scenario_id=${r.scenario_id}`)) || []).filter(a => a.session_id !== r.session_id)[0];
      if (prev) { const d = overall - prev.overall_score;
        compare = `<div class="callout ${Math.abs(d) < 0.05 ? '' : d > 0 ? 'good' : 'warn'} mt-16"><div><span class="strong">${Math.abs(d) < 0.05 ? 'Same score as your last try' : `${d > 0 ? 'Up' : 'Down'} ${Math.abs(d).toFixed(1)} points on your last try`}</span> (${prev.overall_score.toFixed(1)} before, ${overall.toFixed(1)} now).
          ${prev.evaluation_reliable === false ? '<div class="small mt-8">Your previous score was flagged as unreliable, so treat this comparison with care.</div>' : ''}</div></div>`; }
    } catch {}
  }
  const metric = (obj) => !obj || !Object.keys(obj).length ? '<p class="small muted">No detail for this skill.</p>' : Object.entries(obj).map(([name, d]) => {
    const na = d.unassessable || d.rating == null; const pc = na ? 0 : Number(d.rating) / 5 * 100;
    return `<div style="padding:12px 0;border-bottom:1px solid var(--line-2)"><div class="row between"><span class="strong small">${esc(name.replace(/_/g, ' ').replace(/\b\w/g, l => l.toUpperCase()))} <span class="muted" style="font-weight:400">(weight ${d.weight_percent || 20}%)</span></span>
      ${na ? tag('Could not assess') : `<span class="small strong">${d.rating} of 5</span>`}</div>${na ? '' : `<div class="mt-8">${meter(pc, pc >= 70 ? 'good' : pc < 40 ? 'bad' : '')}</div>`}
      ${d.explanation ? `<p class="small mt-8" style="color:var(--ink-2)">${esc(d.explanation)}</p>` : ''}${d.recommendation ? `<p class="small mt-8"><span class="strong">Next time:</span> ${esc(d.recommendation)}</p>` : ''}
      ${d.quote && d.quote !== 'No specific direct quote captured.' ? `<p class="small mt-8 muted">You said: “${esc(d.quote)}”${d.quote_verified ? ' (found in the transcript)' : ''}</p>` : ''}</div>`; }).join('');
  const claims = [...(r.incorrect_claims || []).map(c => ({ c, k: 'bad', h: 'Incorrect claim', src: `${c.doc_name || 'Policy norms'}, page ${c.page || 1}`, why: c.issue })),
    ...(r.verified_claims || []).map(c => ({ c, k: 'good', h: 'Verified claim', src: `${c.doc_name}, page ${c.page}`, why: c.verified_fact })),
    ...(r.unverified_claims || []).map(c => ({ c, k: 'warn', h: 'Could not verify', src: 'No matching passage', why: c.reason }))];

  const legacyBody = `
    ${r.critical_misinformation_flag ? `<div class="callout bad mt-16"><div><span class="strong">You gave the customer incorrect policy information.</span> Something you said contradicts verified policy terms or regulations. Check the claims below; accuracy on exclusions and guarantees is mandatory.</div></div>` : ''}
    <section class="section mt-24"><div class="stats">
      <div class="stat"><div class="v">${Math.round(emp)}</div><div class="l">Empathy, 30% of score</div></div>
      <div class="stat"><div class="v">${Math.round(per)}</div><div class="l">Persuasion, 35% of score</div></div>
      <div class="stat"><div class="v">${Math.round(prod)}</div><div class="l">Product knowledge, 35% of score</div></div></div></section>
    <div class="split mt-24">
      <section class="section"><div class="section-head"><h2>How each skill was scored</h2></div><div class="section-body" style="padding-top:4px">
        <details open><summary class="strong" style="cursor:pointer;padding:10px 0">Empathy</summary>${metric(r.empathy_breakdown)}</details>
        <details><summary class="strong" style="cursor:pointer;padding:10px 0">Persuasion</summary>${metric(r.persuasion_breakdown)}</details>
        <details><summary class="strong" style="cursor:pointer;padding:10px 0">Product knowledge</summary>${metric(r.product_breakdown)}</details></div></section>
      <div>
        <section class="section"><div class="section-head"><h2>${icon('spark', 16)} Coach feedback</h2></div><div class="section-body"><p style="white-space:pre-wrap;color:var(--ink-2)">${esc(r.coach_feedback || r.feedback || 'No feedback was returned.')}</p></div></section>
        <section class="section mt-24"><div class="section-body">
          <h3 class="strong" style="font-size:14px;color:var(--green)">Strengths</h3>${(r.strengths || []).length ? `<ul class="small mt-8" style="padding-left:18px;display:grid;gap:4px">${r.strengths.map(x => `<li>${esc(x)}</li>`).join('')}</ul>` : '<p class="small muted mt-8">None stood out in this call.</p>'}
          <h3 class="strong mt-16" style="font-size:14px;color:var(--amber)">Work on next</h3>${(r.improvements || []).length ? `<ul class="small mt-8" style="padding-left:18px;display:grid;gap:4px">${r.improvements.map(x => `<li>${esc(x)}</li>`).join('')}</ul>` : '<p class="small muted mt-8">No major gaps found.</p>'}</div></section>
      </div></div>
    <section class="section mt-24"><div class="section-head"><div><h2>Policy claims you made</h2><p>Checked against the policy documents</p></div></div><div class="section-body">
      ${claims.length ? claims.map(({ c, k, h, src, why }) => `<div class="claim ${k}"><div class="row between"><span class="strong small">${h}</span><span class="small muted">${esc(src)}</span></div><div class="mt-8">“${esc(c.statement)}”</div>${why ? `<div class="small mt-8" style="color:var(--ink-2)">${esc(why)}</div>` : ''}</div>`).join('')
        : '<p class="small muted">You made no specific policy or number claims. Mention real benefits and eligibility rules to build trust.</p>'}</div></section>
`;
  root.innerHTML = `
    <section class="track"><div class="row between" style="gap:20px;flex-wrap:wrap;align-items:center">
      <div><p style="margin:0">Roleplay scorecard</p><h2 style="margin-top:4px">${esc(r.scenario_title || 'Consultative sales call')}</h2><p>With ${esc(who)}, ${dur(secs || r.duration_seconds)}</p></div>
      <div class="row" style="gap:16px"><div class="grade" style="border-color:${overall >= 65 ? 'var(--green)' : overall >= 45 ? 'var(--marigold)' : 'var(--red)'}">${gradeOf(overall)}</div>
        <div><div style="font-size:28px;font-weight:600;font-variant-numeric:tabular-nums">${overall.toFixed(1)}</div><div class="small" style="color:rgba(255,255,255,.65)">out of 100</div></div></div></div></section>
    ${compare}
    ${r.scorecard ? groundedScorecard(r.scorecard) : legacyBody}
    <section class="section mt-24"><div class="section-head"><h2>Transcript with coaching</h2></div>${transcript(r.transcript || history, r.suggested_responses || [], who)}</section>
    <div class="row between mt-24"><button class="btn" id="rp-back">${icon('chevL', 16)}${esc(backLabel)}</button>${onRetry ? `<button class="btn btn-primary" id="rp-retry">${icon('refresh', 16)}Retry This Scenario</button>` : ''}</div>`;
  root.querySelector('#rp-back').addEventListener('click', onBack);
  root.querySelector('#rp-retry')?.addEventListener('click', onRetry);
  window.scrollTo({ top: 0 });
}

function leadReport(root, r, { secs, history, lead, onBack, onRetry }) {
  const v = r.customer_verdict || 'Outcome', tone = v === 'Will Buy' ? 'good' : v === 'Maybe' ? 'warn' : 'bad';
  const s = r.score_percent || 0;
  const bar = (l, x) => `<div class="skill"><div class="row"><span>${l}</span><b>${Math.round(x || 0)}%</b></div>${meter(x || 0, x >= 70 ? 'good' : x < 40 ? 'bad' : '')}</div>`;
  root.innerHTML = `
    <section class="track"><div class="row between" style="gap:20px;flex-wrap:wrap;align-items:center">
      <div><p style="margin:0">Lead practice result</p><h2 style="margin-top:4px">Call with ${esc(lead.name)}</h2><p>${dur(secs)}</p></div>
      <div class="row" style="gap:16px"><div class="grade" style="border-color:${s >= 60 ? 'var(--green)' : s >= 40 ? 'var(--marigold)' : 'var(--red)'}">${gradeOf(s)}</div>
        <div><div style="font-size:28px;font-weight:600">${s}%</div><div class="small" style="color:rgba(255,255,255,.65)">overall</div></div></div></div></section>
    <div class="split mt-24">
      <section class="section"><div class="section-head"><h2>Skills</h2></div><div class="section-body skills">${bar('Empathy and rapport', r.empathy)}${bar('Persuasion and objection handling', r.persuasion)}${bar('Product knowledge', r.product_knowledge)}</div></section>
      <section class="section"><div class="section-head"><h2>Customer decision</h2></div><div class="section-body">${tag(v, tone)}<div class="mt-12" style="font-size:24px;font-weight:600">${r.likelihood_percentage ?? '—'}%</div><div class="small muted">likely to buy</div></div></section></div>
    <section class="section mt-24"><div class="section-head"><h2>${icon('spark', 16)} Coach feedback</h2></div><div class="section-body"><p style="white-space:pre-wrap;color:var(--ink-2)">${esc(r.feedback || '')}</p>
      ${r.scored_by === 'offline' ? '<p class="small muted mt-12">The AI coach was unavailable, so this call was scored from signals in the transcript.</p>' : ''}
      ${r.highlights && (r.highlights.strongest || r.highlights.weakest) ? `<div class="grid-2 mt-16" style="gap:12px">${r.highlights.strongest ? `<div class="coach-note good" style="max-width:none"><span class="strong">Strongest moment:</span> “${esc(r.highlights.strongest)}”</div>` : ''}
        ${r.highlights.weakest && r.highlights.weakest !== r.highlights.strongest ? `<div class="coach-note" style="max-width:none"><span class="strong">Needs work:</span> “${esc(r.highlights.weakest)}”</div>` : ''}</div>` : ''}</div></section>
    <section class="section mt-24"><div class="section-head"><h2>Transcript with coaching</h2></div>${transcript(history, r.suggested_responses || [], lead.name)}</section>
    <div class="row between mt-24"><button class="btn" id="lr-back">${icon('chevL', 16)}Back to Leads</button><button class="btn btn-primary" id="lr-retry">${icon('phone', 16)}Practise another lead</button></div>`;
  root.querySelector('#lr-back').addEventListener('click', onBack);
  root.querySelector('#lr-retry').addEventListener('click', onRetry);
  window.scrollTo({ top: 0 });
}

// Stop any call when the learner leaves the page.
window.addEventListener('hashchange', stopCall);
