// ═══════════════════════════════════════════════════════════
//  Admin: Create Content hub
//  Upload a document · AI video/script module · Questions · Assessment
// ═══════════════════════════════════════════════════════════

const CONTENT_TABS = [
  { id: 'upload', icon: '📄', label: 'Upload Document', hint: 'Turn a policy PDF into modules and a question bank' },
  { id: 'module', icon: '📹', label: 'Video / Script Module', hint: 'AI script, talking points, takeaways and notes' },
  { id: 'questions', icon: '❓', label: 'Create Questions', hint: 'Generate with AI or write your own' },
  { id: 'assessment', icon: '📝', label: 'Create Assessment', hint: 'Compose and publish a test' },
];

function activePolicies() {
  return (App.data.policies || []).filter(p => !p.is_archived);
}

function policyOptions(selectedId, { allowGeneral = false } = {}) {
  const opts = activePolicies().map(p =>
    `<option value="${p.id}" ${p.id === selectedId ? 'selected' : ''}>${escHtml(p.title)}</option>`).join('');
  return (allowGeneral ? '<option value="0">General (no specific product)</option>' : '') + opts;
}

function channelOptions(selected) {
  return CHANNELS.map(c => `<option value="${escHtml(c)}" ${c === selected ? 'selected' : ''}>${escHtml(c)}</option>`).join('');
}

function firstChannelOf(policyId) {
  const p = (App.data.policies || []).find(x => x.id === policyId);
  return p ? (p.channel || 'HSBC').split(',')[0].trim() : CHANNELS[0];
}

function setBusy(button, busy, busyLabel) {
  if (!button) return;
  if (busy) {
    button.dataset.label = button.innerHTML;
    button.innerHTML = `<span class="spinner spinner-sm"></span> ${busyLabel}`;
    button.disabled = true;
  } else {
    button.innerHTML = button.dataset.label || button.innerHTML;
    button.disabled = false;
  }
}

function renderCreateContent(tab) {
  if (tab) window._contentTab = tab;
  const active = window._contentTab || 'upload';
  $('#main-content').innerHTML = `
    <div class="cc-selector" role="tablist" aria-label="What do you want to create?">
      ${CONTENT_TABS.map(t => `
        <button class="cc-option ${t.id === active ? 'active' : ''}" role="tab" aria-selected="${t.id === active}"
                onclick="renderCreateContent('${t.id}')">
          <span class="cc-option-icon" aria-hidden="true">${t.icon}</span>
          <span><span class="cc-option-label">${t.label}</span><span class="cc-option-hint">${t.hint}</span></span>
        </button>`).join('')}
    </div>
    <div id="cc-body"></div>`;
  const body = $('#cc-body');
  ({ upload: renderUpload, module: renderModulePanel, questions: renderQuestionPanel, assessment: renderAssessmentPanel }[active] || renderUpload)(body);
}

// ── Video / script module ─────────────────────────────────
function renderModulePanel(container) {
  const policies = activePolicies();
  if (!policies.length) {
    container.innerHTML = `<div class="card"><div class="card-body"><div class="empty-state">
      <div class="empty-icon">${Icons.emptyFolder}</div><div class="empty-title">Upload a product document first</div>
      <div class="empty-subtitle">Modules are written from a product's brochure or policy document.</div>
      <button class="btn btn-primary" style="margin-top:16px" onclick="renderCreateContent('upload')">Upload Document</button></div></div></div>`;
    return;
  }
  container.innerHTML = `
    <div class="cc-grid">
      <div class="card">
        <div class="card-header"><div><div class="card-title">Generate a training module</div>
          <div class="card-subtitle">AI writes the narration script, talking points, key takeaways and summary notes for one topic.</div></div></div>
        <div class="card-body">
          <div class="form-row">
            <div class="form-group">
              <label class="form-label" for="mod-policy">Product / Policy <span class="required">*</span></label>
              <select class="form-select" id="mod-policy" onchange="$('#mod-channel').value = firstChannelOf(parseInt(this.value))">${policyOptions(policies[0].id)}</select>
            </div>
            <div class="form-group">
              <label class="form-label" for="mod-channel">Channel</label>
              <select class="form-select" id="mod-channel">${channelOptions(firstChannelOf(policies[0].id))}</select>
            </div>
          </div>
          <div class="form-group">
            <label class="form-label" for="mod-topic">Module topic <span class="required">*</span></label>
            <input class="form-input" id="mod-topic" placeholder="e.g. Handling the 'premium is too high' objection">
          </div>
          <div class="form-group">
            <label class="form-label" for="mod-instructions">Instructions for the AI <span class="form-hint" style="display:inline">(optional)</span></label>
            <textarea class="form-input" id="mod-instructions" rows="3" placeholder="e.g. Focus on salaried customers aged 30–40 and the waiver-of-premium rider"></textarea>
          </div>
          <div class="form-row">
            <div class="form-group">
              <label class="form-label" for="mod-voice">Narration voice</label>
              <select class="form-select" id="mod-voice">
                <option value="indian" selected>Natural Indian voice</option>
                <option value="default">Standard voice</option>
              </select>
            </div>
            <div class="form-group" style="display:flex;align-items:flex-end">
              <label class="cc-check"><input type="checkbox" id="mod-render" checked> Render a narrated preview video</label>
            </div>
          </div>
          <button class="btn btn-primary" id="mod-btn" onclick="generateModule()">${Icons.sparkles} Generate Module</button>
          <div id="mod-msg" class="cc-msg" aria-live="polite"></div>
        </div>
      </div>
      <div id="mod-result" class="cc-result-slot">
        <div class="cc-placeholder">${Icons.video}<div>Your generated module will appear here for a quick review.<br>It is saved as <strong>Needs Review</strong> under Training Videos.</div></div>
      </div>
    </div>`;
}

async function generateModule() {
  const topic = $('#mod-topic').value.trim();
  if (topic.length < 3) { toast('Enter a module topic', 'error'); $('#mod-topic').focus(); return; }
  const btn = $('#mod-btn');
  setBusy(btn, true, 'Writing script…');
  $('#mod-msg').innerHTML = `<div class="cc-progress"><span class="spinner spinner-sm"></span> The AI is drafting the script and notes. This usually takes 20–60 seconds.</div>`;
  try {
    const res = await api('/content/module', {
      method: 'POST',
      body: JSON.stringify({
        policy_id: parseInt($('#mod-policy').value),
        topic,
        instructions: $('#mod-instructions').value.trim(),
        channel: $('#mod-channel').value,
        voice: $('#mod-voice').value,
        render_video: $('#mod-render').checked,
      }),
    });
    $('#mod-msg').innerHTML = `<div class="info-box green">✓ Module created. ${res.render_status === 'Processing' ? 'The preview video is rendering in the background.' : ''}</div>`;
    $('#mod-result').innerHTML = moduleResultCard(res);
    toast('Module generated', 'success');
    loadData();
  } catch (e) {
    $('#mod-msg').innerHTML = `<div class="info-box rose">✕ ${escHtml(e.message)}</div>`;
  } finally {
    setBusy(btn, false);
  }
}

function moduleResultCard(m) {
  const list = (items) => items.length ? `<ul class="cc-list">${items.map(i => `<li>${escHtml(i)}</li>`).join('')}</ul>` : '<p class="form-hint">None returned.</p>';
  return `
    <div class="card cc-result">
      <div class="card-header"><div><div class="card-title">${escHtml(m.title)}</div>
        <div class="card-subtitle">${escHtml(m.objective || '')}</div></div>${statusBadge('Needs Review')}</div>
      <div class="card-body">
        <div class="cc-section-title">Talking points</div>${list(m.talking_points || [])}
        <div class="cc-section-title">Key takeaways</div>${list(m.key_takeaways || [])}
        <div class="cc-section-title">Summary notes</div><p class="cc-text">${escHtml(m.summary_notes || '—')}</p>
        <details class="cc-details"><summary>Full narration script</summary><div class="cc-script">${escHtml(m.script)}</div></details>
      </div>
      <div class="card-footer" style="display:flex;gap:10px;flex-wrap:wrap">
        <button class="btn btn-primary btn-sm" onclick="renderAdmin('videos')">Review in Training Videos →</button>
        <button class="btn btn-secondary btn-sm" onclick="renderCreateContent('module')">Create another</button>
      </div>
    </div>`;
}

// ── Questions: AI generation + manual entry ───────────────
function renderQuestionPanel(container) {
  const policies = activePolicies();
  const firstId = policies[0] ? policies[0].id : 0;
  container.innerHTML = `
    <div class="cc-grid">
      <div class="card">
        <div class="card-header"><div><div class="card-title">${Icons.sparkles} Generate with AI</div>
          <div class="card-subtitle">Questions are added to the bank as <strong>Pending Review</strong>.</div></div></div>
        <div class="card-body">
          <div class="form-row">
            <div class="form-group"><label class="form-label" for="gq-policy">Product / Policy</label>
              <select class="form-select" id="gq-policy" onchange="$('#gq-channel').value = firstChannelOf(parseInt(this.value))">${policyOptions(firstId, { allowGeneral: true })}</select></div>
            <div class="form-group"><label class="form-label" for="gq-channel">Channel</label>
              <select class="form-select" id="gq-channel">${channelOptions(firstChannelOf(firstId))}</select></div>
          </div>
          <div class="form-row">
            <div class="form-group"><label class="form-label" for="gq-count">How many</label>
              <div class="cc-count">
                <input class="form-input" id="gq-count" type="number" min="1" max="30" value="10">
                ${[5, 10, 20].map(n => `<button type="button" class="chip" onclick="$('#gq-count').value=${n}">${n}</button>`).join('')}
              </div></div>
            <div class="form-group"><label class="form-label" for="gq-difficulty">Difficulty</label>
              <select class="form-select" id="gq-difficulty">${['Easy', 'Medium', 'Hard', 'Mixed'].map(d => `<option ${d === 'Medium' ? 'selected' : ''}>${d}</option>`).join('')}</select></div>
          </div>
          <div class="form-group"><span class="form-label">Question types</span>
            <div class="cc-checks">
              <label class="cc-check"><input type="checkbox" class="gq-type" value="MCQ" checked> Multiple choice</label>
              <label class="cc-check"><input type="checkbox" class="gq-type" value="TrueFalse"> True / False</label>
              <label class="cc-check"><input type="checkbox" class="gq-type" value="Scenario"> Scenario-based</label>
            </div></div>
          <div class="form-group"><label class="form-label" for="gq-instructions">Focus (optional)</label>
            <textarea class="form-input" id="gq-instructions" rows="2" placeholder="e.g. Test maturity benefits and the grace period rules"></textarea></div>
          <button class="btn btn-primary" id="gq-btn" onclick="generateQuestionBatch()">${Icons.sparkles} Generate Questions</button>
          <div id="gq-result" class="cc-msg" aria-live="polite"></div>
        </div>
      </div>

      <div class="card">
        <div class="card-header"><div><div class="card-title">${Icons.edit} Write your own</div>
          <div class="card-subtitle">Questions you write are approved straight away.</div></div></div>
        <div class="card-body" id="mq-form"></div>
      </div>
    </div>`;
  renderManualQuestionForm('MCQ');
}

async function generateQuestionBatch() {
  const types = [...$$('.gq-type:checked')].map(cb => cb.value);
  if (!types.length) { toast('Pick at least one question type', 'error'); return; }
  const count = Math.max(1, Math.min(30, parseInt($('#gq-count').value) || 10));
  const btn = $('#gq-btn');
  setBusy(btn, true, `Generating ${count}…`);
  $('#gq-result').innerHTML = `<div class="cc-progress"><span class="spinner spinner-sm"></span> Writing ${count} questions from the product document…</div>`;
  try {
    const res = await api('/questions/generate-batch', {
      method: 'POST',
      body: JSON.stringify({
        policy_id: parseInt($('#gq-policy').value), channel: $('#gq-channel').value, count, types,
        difficulty: $('#gq-difficulty').value, instructions: $('#gq-instructions').value.trim(),
      }),
    });
    await loadData();
    $('#gq-result').innerHTML = `
      <div class="info-box green">✓ ${res.added} question${res.added === 1 ? '' : 's'} added for review.</div>
      <div class="cc-preview-list">${res.questions.map(q => `
        <div class="cc-preview-item"><span class="badge badge-gray">${q.format === 'TrueFalse' ? 'True/False' : escHtml(q.question_type)}</span> ${escHtml(q.prompt)}</div>`).join('')}</div>
      <button class="btn btn-primary btn-sm" style="margin-top:12px" onclick="openQuestionBank({ status: 'Needs Review' })">Review &amp; approve in Question Bank →</button>`;
    toast(`${res.added} questions generated`, 'success');
  } catch (e) {
    $('#gq-result').innerHTML = `<div class="info-box rose">✕ ${escHtml(e.message)}</div>`;
  } finally {
    setBusy(btn, false);
  }
}

function renderManualQuestionForm(type) {
  const policies = activePolicies();
  const firstId = policies[0] ? policies[0].id : 0;
  const keep = (id, fallback) => ($(id) ? $(id).value : fallback);
  const policyId = parseInt(keep('#mq-policy', firstId));
  const channel = keep('#mq-channel', firstChannelOf(policyId));
  const optionRows = type === 'TrueFalse' ? ['True', 'False'] : ['', '', '', ''];
  $('#mq-form').innerHTML = `
    <div class="form-row">
      <div class="form-group"><label class="form-label" for="mq-policy">Product / Policy</label>
        <select class="form-select" id="mq-policy">${policyOptions(policyId, { allowGeneral: true })}</select></div>
      <div class="form-group"><label class="form-label" for="mq-channel">Channel</label>
        <select class="form-select" id="mq-channel">${channelOptions(channel)}</select></div>
    </div>
    <div class="form-group"><span class="form-label">Type</span>
      <div class="seg" role="radiogroup" aria-label="Question type">
        ${[['MCQ', 'Multiple choice'], ['TrueFalse', 'True / False'], ['Scenario', 'Scenario']].map(([v, l]) =>
          `<button type="button" role="radio" aria-checked="${v === type}" class="seg-btn ${v === type ? 'active' : ''}" onclick="renderManualQuestionForm('${v}')">${l}</button>`).join('')}
      </div></div>
    <div class="form-group"><label class="form-label" for="mq-prompt">Question <span class="required">*</span></label>
      <textarea class="form-input" id="mq-prompt" rows="3" placeholder="${type === 'Scenario' ? 'Describe the customer situation and what the learner should do…' : 'Type the question…'}"></textarea></div>
    ${type === 'Scenario' ? `
      <div class="form-group"><label class="form-label" for="mq-ideal">Ideal answer</label>
        <textarea class="form-input" id="mq-ideal" rows="3" placeholder="What a strong answer covers"></textarea></div>
      <div class="form-group"><label class="form-label" for="mq-rubric">Keywords a good answer must mention</label>
        <input class="form-input" id="mq-rubric" placeholder="Comma separated, e.g. affordability, family protection, policy term"></div>` : `
      <div class="form-group"><span class="form-label">Options — select the correct one</span>
        <div class="mq-options">
          ${optionRows.map((o, i) => `
            <label class="mq-option">
              <input type="radio" name="mq-correct" value="${i}" ${i === 0 ? 'checked' : ''} aria-label="Mark option ${i + 1} correct">
              <input class="form-input mq-opt" value="${o}" ${type === 'TrueFalse' ? 'readonly' : ''} placeholder="Option ${String.fromCharCode(65 + i)}">
            </label>`).join('')}
        </div></div>`}
    <div class="form-group"><label class="form-label" for="mq-explanation">Explanation <span class="form-hint" style="display:inline">(shown after the test)</span></label>
      <textarea class="form-input" id="mq-explanation" rows="2" placeholder="Why this is the right answer"></textarea></div>
    <div class="form-row">
      <div class="form-group"><label class="form-label" for="mq-difficulty">Difficulty</label>
        <select class="form-select" id="mq-difficulty">${['Easy', 'Medium', 'Hard'].map(d => `<option ${d === 'Medium' ? 'selected' : ''}>${d}</option>`).join('')}</select></div>
      <div class="form-group"><label class="form-label" for="mq-marks">Marks</label>
        <input class="form-input" id="mq-marks" type="number" min="1" max="10" value="${type === 'Scenario' ? 2 : 1}"></div>
    </div>
    <button class="btn btn-primary" id="mq-btn" onclick="saveManualQuestion('${type}')">Save Question</button>`;
}

async function saveManualQuestion(type) {
  const prompt = $('#mq-prompt').value.trim();
  if (!prompt) { toast('Write the question first', 'error'); $('#mq-prompt').focus(); return; }
  const question = {
    prompt,
    explanation: $('#mq-explanation').value.trim(),
    difficulty: $('#mq-difficulty').value,
    marks: parseInt($('#mq-marks').value) || 1,
    topic: 'Custom',
  };
  if (type === 'Scenario') {
    Object.assign(question, {
      type: 'Scenario', question_type: 'Scenario',
      ideal_answer: $('#mq-ideal').value.trim(), answer: $('#mq-ideal').value.trim(),
      rubric: $('#mq-rubric').value.split(',').map(s => s.trim()).filter(Boolean),
    });
  } else {
    const options = [...$$('.mq-opt')].map(i => i.value.trim());
    const correct = options[parseInt(($('input[name="mq-correct"]:checked') || {}).value || 0)];
    if (options.filter(Boolean).length < 2 || !correct) { toast('Fill in the options and mark the correct one', 'error'); return; }
    Object.assign(question, { type: 'MCQ', question_type: 'MCQ', options: options.filter(Boolean), answer: correct, correct_answer: correct });
    if (type === 'TrueFalse') question.format = 'TrueFalse';
  }
  const btn = $('#mq-btn');
  setBusy(btn, true, 'Saving…');
  try {
    await api('/questions/add', {
      method: 'POST',
      body: JSON.stringify({ policy_id: parseInt($('#mq-policy').value), channel: $('#mq-channel').value, question }),
    });
    await loadData();
    toast('Question saved and approved', 'success');
    renderManualQuestionForm(type);
  } catch (e) {
    toast('Could not save: ' + e.message, 'error');
    setBusy(btn, false);
  }
}

// ── Assessment entry points ───────────────────────────────
function renderAssessmentPanel(container) {
  const recent = [...(App.data.assessments || [])].sort((a, b) => b.id - a.id).slice(0, 5);
  container.innerHTML = `
    <div class="cc-cards">
      <button class="cc-card" onclick="openTestComposer()">
        <span class="cc-card-icon" aria-hidden="true">🧩</span>
        <span class="cc-card-title">Compose from the question bank</span>
        <span class="cc-card-text">Pick approved questions or auto-select 10 / 20, set the window and audience, then publish.</span>
      </button>
      <button class="cc-card" onclick="openTestComposer({ generate: true })">
        <span class="cc-card-icon" aria-hidden="true">✨</span>
        <span class="cc-card-title">Generate a fresh test with AI</span>
        <span class="cc-card-text">Write new questions for a product, review them in the composer, and publish in one flow.</span>
      </button>
    </div>
    <div class="card" style="margin-top:20px">
      <div class="card-header"><div class="card-title">Recent tests</div>
        <button class="btn btn-ghost btn-sm" onclick="renderAdmin('tests')">All tests →</button></div>
      <div class="card-body" style="padding:0">
        ${recent.length ? `<div class="table-wrap"><table class="data-table"><thead><tr><th>Test</th><th>Audience</th><th>Questions</th><th>Pass mark</th></tr></thead><tbody>
          ${recent.map(t => `<tr><td class="td-bold">${escHtml(t.title)}</td><td>${testAudienceLabel(t)}</td><td>${t.question_count || 0}</td><td>${passPercentFor(t)}%</td></tr>`).join('')}
        </tbody></table></div>` : '<div class="empty-state" style="padding:30px"><div class="empty-subtitle">No tests yet.</div></div>'}
      </div>
    </div>`;
}
