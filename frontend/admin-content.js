// ═══════════════════════════════════════════════════════════
//  CANARA HSBC LIFE — SALES TRAINING PLATFORM
//  Admin: Create Content Workflow (Single Scrollable Flow)
// ═══════════════════════════════════════════════════════════

window._ccState = window._ccState || {
  selectedDocId: null,
  selectedFile: null,
  uploading: false,
  uploadError: null,
  uploadSuccess: null,
  genVideo: true,
  genQuestions: false,
  generatingVideo: false,
  generatingQuestions: false,
  videoResult: null,
  videoError: null,
  questionResult: null,
  questionError: null,
  activeGenPolicyId: null,
  autoGenStatus: null,
};

let _coursePollTimer = null;
let _checkedInitialStatus = false;

async function startCourseProgressPolling(policyId) {
  if (!policyId) return;
  const s = window._ccState;
  s.activeGenPolicyId = policyId;
  s.generatingVideo = true;
  clearTimeout(_coursePollTimer);

  async function check() {
    try {
      const res = await api(`/admin/auto-generation/${policyId}`);
      s.autoGenStatus = res;
      const detail = res.detail || {};
      const status = res.status;

      renderCreateContent();

      if (status === 'running' || status === 'queued') {
        _coursePollTimer = setTimeout(check, 2500);
      } else {
        s.generatingVideo = false;
        if (status === 'done') {
          s.videoResult = {
            title: detail.plan_title || 'Course Generation Complete',
            modules: detail.modules || [],
            count: (detail.modules || []).length,
          };
          toast(`Animated course complete: ${(detail.modules || []).length} videos generated!`, 'success');
        } else if (status === 'failed') {
          s.videoError = (detail.errors && detail.errors.length) ? detail.errors.join('; ') : 'Course generation failed';
          toast('Course generation failed', 'error');
        }
        await loadData();
        renderCreateContent();
      }
    } catch (err) {
      if (s.generatingVideo) {
        _coursePollTimer = setTimeout(check, 3000);
      }
    }
  }

  await check();
}

async function checkExistingProgress(policyId) {
  if (!policyId) return;
  try {
    const res = await api(`/admin/auto-generation/${policyId}`);
    if (res && (res.status === 'running' || res.status === 'queued')) {
      startCourseProgressPolling(policyId);
    }
  } catch (e) {}
}

function activePolicies() {
  return (App.data?.policies || []).filter(p => !p.is_archived);
}

function allDocuments() {
  return App.data?.documents || [];
}

function getActiveDocument() {
  const docs = allDocuments();
  if (!docs.length) return null;
  if (window._ccState.selectedDocId) {
    const found = docs.find(d => String(d.id) === String(window._ccState.selectedDocId));
    if (found) return found;
  }
  // Default to the first (most recent) document
  window._ccState.selectedDocId = docs[0].id;
  return docs[0];
}

function getPolicyForDocument(docId) {
  if (!docId) return null;
  return (App.data?.policies || []).find(p => String(p.source_document_id) === String(docId)) || null;
}

function policyOptions(selectedId, { allowGeneral = false } = {}) {
  const opts = activePolicies().map(p =>
    `<option value="${p.id}" ${String(p.id) === String(selectedId) ? 'selected' : ''}>${escHtml(p.title)}</option>`).join('');
  return (allowGeneral ? '<option value="0">General (no specific product)</option>' : '') + opts;
}

function documentOptions(selectedDocId) {
  const docs = allDocuments();
  if (!docs.length) return '<option value="">No documents available</option>';
  return docs.map(d => {
    const policy = getPolicyForDocument(d.id);
    const label = `${d.filename}${policy ? ` — ${policy.title}` : ''}`;
    return `<option value="${d.id}" ${String(d.id) === String(selectedDocId) ? 'selected' : ''}>${escHtml(label)}</option>`;
  }).join('');
}

function channelOptions(selected) {
  return CHANNELS.map(c => `<option value="${escHtml(c)}" ${c === selected ? 'selected' : ''}>${escHtml(c)}</option>`).join('');
}

function firstChannelOf(policyId) {
  const p = (App.data?.policies || []).find(x => x.id === policyId);
  return p ? (p.channel || 'HSBC').split(',')[0].trim() : CHANNELS[0] || 'HSBC';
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

// ── Main Render: Single Scrollable Flow ───────────────────────
function renderCreateContent() {
  const s = window._ccState;
  const activeDoc = getActiveDocument();
  const linkedPolicy = activeDoc ? getPolicyForDocument(activeDoc.id) : null;
  const policies = activePolicies();
  const defaultPolicyId = linkedPolicy ? linkedPolicy.id : (policies[0] ? policies[0].id : 0);
  const defaultChannel = linkedPolicy ? (linkedPolicy.channel || 'HSBC').split(',')[0].trim() : firstChannelOf(defaultPolicyId);
  const docs = allDocuments();

  const isAutoRunning = s.autoGenStatus && (s.autoGenStatus.status === 'running' || s.autoGenStatus.status === 'queued');
  const isBusyGenerating = s.generatingVideo || s.generatingQuestions || isAutoRunning;
  const canGenerate = Boolean(activeDoc) && (s.genVideo || s.genQuestions) && !isBusyGenerating && !s.uploading;

  if (linkedPolicy && !s.generatingVideo && (!_checkedInitialStatus || s.activeGenPolicyId !== linkedPolicy.id)) {
    _checkedInitialStatus = true;
    checkExistingProgress(linkedPolicy.id);
  }

  let generateBtnLabel = 'Generate Selected Content';
  if (s.genVideo && !s.genQuestions) generateBtnLabel = 'Generate Course Videos';
  else if (!s.genVideo && s.genQuestions) generateBtnLabel = 'Generate Questions';

  const autoDetail = (s.autoGenStatus && s.autoGenStatus.detail) || {};
  const autoStage = autoDetail.stage || autoDetail.course_status || (s.autoGenStatus?.status === 'queued' ? 'planning' : '');
  const autoPercent = Math.min(100, Math.max(5, autoDetail.progress_percent || (s.autoGenStatus?.status === 'queued' ? 10 : (s.generatingVideo ? 15 : 0))));
  const autoMsg = autoDetail.message || (s.generatingVideo ? 'Planning course modules and extracting talking points from document...' : 'Processing content...');

  const isPlanningDone = ['scripting', 'reviewing', 'done'].includes(autoStage);
  const isPlanningActive = autoStage === 'planning' || s.autoGenStatus?.status === 'queued' || (!autoStage && s.generatingVideo);

  const isScriptingDone = ['reviewing', 'done'].includes(autoStage);
  const isScriptingActive = autoStage === 'scripting';

  const isVoiceDone = ['done'].includes(autoStage);
  const isVoiceActive = autoStage === 'reviewing';

  const isDoneState = s.autoGenStatus?.status === 'done';

  const stagePlanningClass = isPlanningDone ? 'done' : (isPlanningActive ? 'active' : '');
  const stageScriptingClass = isScriptingDone ? 'done' : (isScriptingActive ? 'active' : '');
  const stageVoiceClass = isVoiceDone ? 'done' : (isVoiceActive ? 'active' : '');
  const stageDoneClass = isDoneState ? 'done' : '';

  const plannedVideos = autoDetail.planned_videos || [];
  const plannedVideosDone = plannedVideos.filter(v => v.status === 'succeeded' || v.status === 'needs_review').length;

  $('#main-content').innerHTML = `
    <div class="cc-workflow-container">

      <!-- SECTION 1: UPLOAD DOCUMENT -->
      <div class="card cc-workflow-card" id="cc-sec-upload">
        <div class="card-header">
          <div>
            <div class="cc-step-badge">Step 1</div>
            <div class="card-title">Upload Document</div>
            <div class="card-subtitle">Upload a policy brochure or guideline (PDF, DOCX, TXT) to establish the source for AI training content.</div>
          </div>
        </div>
        <div class="card-body">
          <form id="cc-upload-form" onsubmit="event.preventDefault(); handleCcUpload();">
            <div class="form-row">
              <div class="form-group">
                <label class="form-label" for="cc-content-name">Training Name <span class="required">*</span></label>
                <input type="text" class="form-input" id="cc-content-name" placeholder="e.g. Canara Smart Life Protection" required>
              </div>
              <div class="form-group">
                <label class="form-label" for="cc-product-type">Product Type <span class="required">*</span></label>
                <select class="form-select" id="cc-product-type">
                  ${['Term Insurance','Unit Linked Insurance Plans','Tax Saving Plan','Retirement Plans','Saving Plans','Child Insurance Plans','Insurance Riders','GIFT City','Online Life Insurance','Group Insurance Plans'].map(t => `<option value="${t}">${t}</option>`).join('')}
                </select>
              </div>
            </div>

            <div class="form-row">
              <div class="form-group">
                <label class="form-label" for="cc-category">Category</label>
                <select class="form-select" id="cc-category">
                  ${['Product Training','Sales Pitch','Compliance Training','Onboarding','FAQ','Soft Skills'].map(c => `<option value="${c}">${c}</option>`).join('')}
                </select>
              </div>
              <div class="form-group">
                <label class="form-label">Channel(s) <span class="required">*</span></label>
                <div class="checkbox-group" id="cc-channel-group">
                  ${CHANNELS.map((c, i) => `
                    <label class="checkbox-pill ${i === 0 ? 'checked' : ''}" id="cc-pill-${c.replace(/\s+/g,'_')}" onclick="toggleCcChannel(this, '${escHtml(c)}')">
                      <input type="checkbox" class="cc-chan-input" value="${escHtml(c)}" ${i === 0 ? 'checked' : ''}> ${escHtml(c)}
                    </label>`).join('')}
                </div>
              </div>
            </div>

            <div class="form-group">
              <label class="form-label" for="cc-upload-instructions">Additional Instructions for AI <span class="form-hint" style="display:inline">(Optional)</span></label>
              <textarea id="cc-upload-instructions" class="form-input" rows="2" placeholder="e.g. Focus on dual-income couples and tax exemption under Section 80C..."></textarea>
            </div>

            <div class="form-group">
              <label class="form-label">Policy Document <span class="required">*</span></label>
              <div class="upload-zone" id="cc-dropzone" onclick="$('#cc-file-input').click()">
                <div id="cc-dropzone-default" style="${s.selectedFile ? 'display:none' : 'display:flex;flex-direction:column;align-items:center'}">
                  <div class="upload-zone-icon">${Icons.upload}</div>
                  <div class="upload-zone-text">Drag and drop your file here, or click to browse</div>
                  <div class="upload-zone-hint">Supported formats: PDF, DOCX, TXT (up to 50MB)</div>
                </div>
                <div id="cc-dropzone-selected" style="${s.selectedFile ? 'display:flex' : 'display:none'};align-items:center;justify-content:space-between;width:100%;padding:10px 20px;">
                  <div style="display:flex;align-items:center;gap:15px">
                    <div style="color:var(--blue)">${Icons.document}</div>
                    <div style="text-align:left">
                      <div id="cc-selected-filename" style="font-weight:700;color:var(--navy);font-size:15px">${escHtml(s.selectedFile?.name || '')}</div>
                      <div id="cc-selected-filesize" style="color:var(--gray-500);font-size:13px">${s.selectedFile ? (Math.round(s.selectedFile.size / 1024) + ' KB') : ''}</div>
                    </div>
                  </div>
                  <button type="button" class="btn btn-secondary btn-sm" onclick="event.stopPropagation(); clearCcFile();">Remove</button>
                </div>
                <input type="file" id="cc-file-input" accept=".pdf,.doc,.docx,.txt" style="display:none" onchange="handleCcFileSelect(this.files)">
              </div>
            </div>

            <div style="margin-top:12px">
              <label class="cc-check" style="font-size:13.5px;color:var(--navy);font-weight:600">
                <input type="checkbox" id="cc-upload-auto-gen">
                Automatically plan &amp; generate animated course videos (multiple short videos) upon upload
              </label>
            </div>

            <div style="display:flex;gap:12px;align-items:center;margin-top:16px;">
              <button type="submit" class="btn btn-primary" id="cc-upload-btn" ${s.uploading ? 'disabled' : ''}>
                ${s.uploading ? '<span class="spinner spinner-sm"></span> Processing document…' : `${Icons.upload} Upload Document`}
              </button>
              ${s.uploading ? '<span style="font-size:13.5px;color:var(--gray-600);">Extracting text and preparing document for AI…</span>' : ''}
            </div>
          </form>

          <div id="cc-upload-feedback" style="margin-top:16px">
            ${s.uploadError ? `<div class="info-box rose">${Icons.crossCircle} ${escHtml(s.uploadError)}</div>` : ''}
            ${s.uploadSuccess ? `<div class="info-box green">${Icons.checkCircle} ${escHtml(s.uploadSuccess)}</div>` : ''}
          </div>

          <!-- ACTIVE SOURCE DOCUMENT STATUS CARD -->
          <div class="cc-source-status-box" style="margin-top:20px;">
            ${activeDoc ? `
              <div class="cc-source-card active">
                <div class="cc-source-header">
                  <div style="display:flex;align-items:center;gap:10px">
                    <div class="cc-source-icon">${Icons.document}</div>
                    <div>
                      <div class="cc-source-title">${escHtml(activeDoc.filename)}</div>
                      <div class="cc-source-meta">
                        <span>Product: <strong>${escHtml(linkedPolicy?.title || 'General')}</strong></span>
                        <span>Channel: <strong>${escHtml(linkedPolicy?.channel || 'HSBC')}</strong></span>
                        <span>Size: ${Math.round((activeDoc.extracted_text || '').length / 1024 * 10) / 10} KB extracted text</span>
                      </div>
                    </div>
                  </div>
                  <div style="display:flex;align-items:center;gap:10px">
                    <span class="badge badge-green">${Icons.check} Ready for Generation</span>
                  </div>
                </div>
                <div class="cc-source-footer">
                  <div style="display:flex;align-items:center;gap:8px;font-size:13px;color:var(--navy);font-weight:600">
                    <span>${Icons.checkCircle} Document ready for AI generation.</span>
                  </div>
                  ${docs.length > 1 ? `
                    <div style="display:flex;align-items:center;gap:8px">
                      <label for="cc-switch-doc" style="font-size:12.5px;color:var(--gray-600);white-space:nowrap">Switch source:</label>
                      <select id="cc-switch-doc" class="form-select form-select-sm" style="min-width:220px" onchange="switchSourceDocument(this.value)">
                        ${documentOptions(activeDoc.id)}
                      </select>
                    </div>` : ''}
                </div>
              </div>
            ` : `
              <div class="cc-source-card empty">
                <div class="empty-icon" style="margin-bottom:8px">${Icons.emptyFolder}</div>
                <div style="font-weight:700;color:var(--navy);font-size:15px;margin-bottom:4px">No source document selected yet</div>
                <div style="font-size:13px;color:var(--gray-500);max-width:480px;line-height:1.5">
                  Upload a policy document above or select an existing document below to enable AI video and question generation.
                </div>
                ${docs.length ? `
                  <div style="margin-top:14px;display:flex;align-items:center;gap:10px">
                    <label for="cc-select-existing-doc" style="font-size:13px;font-weight:600;color:var(--navy)">Select from uploaded:</label>
                    <select id="cc-select-existing-doc" class="form-select" style="max-width:280px" onchange="switchSourceDocument(this.value)">
                      <option value="">Choose an uploaded document…</option>
                      ${documentOptions('')}
                    </select>
                  </div>` : ''}
              </div>
            `}
          </div>
        </div>
      </div>

      <!-- SECTION 2: SELECT WHAT TO GENERATE -->
      <div class="card cc-workflow-card" id="cc-sec-select">
        <div class="card-header">
          <div>
            <div class="cc-step-badge">Step 2</div>
            <div class="card-title">Select What to Generate</div>
            <div class="card-subtitle">Choose the content types to create from the selected source document. You can select either one or both.</div>
          </div>
        </div>
        <div class="card-body">
          <div class="cc-gen-selector">
            <label class="cc-gen-type-card ${s.genVideo ? 'selected' : ''}" onclick="toggleGenType('video')">
              <input type="checkbox" id="cc-chk-video" ${s.genVideo ? 'checked' : ''} onclick="event.stopPropagation(); toggleGenType('video');">
              <div class="cc-gen-type-content">
                <div class="cc-gen-type-header">
                  <span class="cc-gen-type-icon">${Icons.video}</span>
                  <span class="cc-gen-type-title">Animated Course Videos</span>
                </div>
                <div class="cc-gen-type-desc">AI plans structured modules and generates multiple short videos using vector animations, ElevenLabs narration, and lip-synced presenter.</div>
              </div>
            </label>

            <label class="cc-gen-type-card ${s.genQuestions ? 'selected' : ''}" onclick="toggleGenType('questions')">
              <input type="checkbox" id="cc-chk-questions" ${s.genQuestions ? 'checked' : ''} onclick="event.stopPropagation(); toggleGenType('questions');">
              <div class="cc-gen-type-content">
                <div class="cc-gen-type-header">
                  <span class="cc-gen-type-icon">${Icons.questions}</span>
                  <span class="cc-gen-type-title">Questions</span>
                </div>
                <div class="cc-gen-type-desc">AI generates MCQs, True/False, and Scenario questions with rubrics and answers, saved directly to Question Validation.</div>
              </div>
            </label>
          </div>
        </div>
      </div>

      <!-- SECTION 3: VIDEO GENERATION CONFIGURATION (CONDITIONAL) -->
      ${s.genVideo ? `
        <div class="card cc-workflow-card" id="cc-sec-video-config">
          <div class="card-header">
            <div>
              <div class="cc-step-badge">Configuration</div>
              <div class="card-title">Animated Course Video Configuration</div>
              <div class="card-subtitle">AI will analyze the document, plan structured modules, and generate multiple short animated videos with ElevenLabs narration and presenter lip-sync.</div>
            </div>
          </div>
          <div class="card-body">
            <div class="form-row">
              <div class="form-group">
                <label class="form-label" for="cc-vid-source">Source Document</label>
                <select class="form-select" id="cc-vid-source" onchange="switchSourceDocument(this.value)">
                  ${documentOptions(activeDoc?.id)}
                </select>
              </div>
              <div class="form-group">
                <label class="form-label" for="cc-vid-policy">Product / Policy <span class="required">*</span></label>
                <select class="form-select" id="cc-vid-policy" onchange="$('#cc-vid-channel').value = firstChannelOf(parseInt(this.value))">
                  ${policyOptions(defaultPolicyId)}
                </select>
              </div>
            </div>

            <div class="form-row">
              <div class="form-group">
                <label class="form-label" for="cc-vid-channel">Channel</label>
                <select class="form-select" id="cc-vid-channel">${channelOptions(defaultChannel)}</select>
              </div>
              <div class="form-group">
                <label class="form-label" for="cc-vid-voice">Narration Voice</label>
                <select class="form-select" id="cc-vid-voice">
                  <option value="indian" selected>Natural Indian Voice (Edge TTS)</option>
                  <option value="default">Standard Voice (Edge TTS)</option>
                </select>
              </div>
            </div>

            <div class="form-group">
              <label class="form-label" for="cc-vid-topic">Module Topic <span class="required">*</span></label>
              <input class="form-input" id="cc-vid-topic" placeholder="e.g. Plan Overview, Benefits &amp; Objection Handling">
            </div>

            <div class="form-group">
              <label class="form-label" for="cc-vid-instructions">Instructions for AI <span class="form-hint" style="display:inline">(Optional)</span></label>
              <textarea class="form-input" id="cc-vid-instructions" rows="2" placeholder="e.g. Emphasize death benefit options and customer eligibility rules..."></textarea>
            </div>

            <div class="form-group">
              <label class="cc-check">
                <input type="checkbox" id="cc-vid-render" checked>
                Render narrated preview video in background
              </label>
            </div>
          </div>
        </div>
      ` : ''}

      <!-- SECTION 4: QUESTION GENERATION CONFIGURATION (CONDITIONAL) -->
      ${s.genQuestions ? `
        <div class="card cc-workflow-card" id="cc-sec-q-config">
          <div class="card-header">
            <div>
              <div class="cc-step-badge">Configuration</div>
              <div class="card-title">Question Generation Configuration</div>
              <div class="card-subtitle">Set question volume, difficulty, and question formats to create for Question Validation.</div>
            </div>
          </div>
          <div class="card-body">
            <div class="form-row">
              <div class="form-group">
                <label class="form-label" for="cc-q-source">Source Document</label>
                <select class="form-select" id="cc-q-source" onchange="switchSourceDocument(this.value)">
                  ${documentOptions(activeDoc?.id)}
                </select>
              </div>
              <div class="form-group">
                <label class="form-label" for="cc-q-policy">Product / Policy</label>
                <select class="form-select" id="cc-q-policy" onchange="$('#cc-q-channel').value = firstChannelOf(parseInt(this.value))">
                  ${policyOptions(defaultPolicyId, { allowGeneral: true })}
                </select>
              </div>
            </div>

            <div class="form-row">
              <div class="form-group">
                <label class="form-label" for="cc-q-channel">Channel</label>
                <select class="form-select" id="cc-q-channel">${channelOptions(defaultChannel)}</select>
              </div>
              <div class="form-group">
                <label class="form-label" for="cc-q-difficulty">Difficulty</label>
                <select class="form-select" id="cc-q-difficulty">
                  ${['Easy', 'Medium', 'Hard', 'Mixed'].map(d => `<option ${d === 'Medium' ? 'selected' : ''}>${d}</option>`).join('')}
                </select>
              </div>
            </div>

            <div class="form-row">
              <div class="form-group">
                <label class="form-label" for="cc-q-count">Number of Questions</label>
                <div class="cc-count">
                  <input class="form-input" id="cc-q-count" type="number" min="1" max="30" value="10">
                  ${[5, 10, 20].map(n => `<button type="button" class="chip" onclick="$('#cc-q-count').value=${n}">${n}</button>`).join('')}
                </div>
              </div>
              <div class="form-group">
                <span class="form-label">Question Types</span>
                <div class="cc-checks">
                  <label class="cc-check"><input type="checkbox" class="cc-q-type" value="MCQ" checked> Multiple Choice</label>
                  <label class="cc-check"><input type="checkbox" class="cc-q-type" value="TrueFalse"> True / False</label>
                  <label class="cc-check"><input type="checkbox" class="cc-q-type" value="Scenario"> Scenario-based</label>
                </div>
              </div>
            </div>

            <div class="form-group">
              <label class="form-label" for="cc-q-instructions">Focus / Additional Instructions <span class="form-hint" style="display:inline">(Optional)</span></label>
              <textarea class="form-input" id="cc-q-instructions" rows="2" placeholder="e.g. Focus on grace periods, surrender values, and exclusions..."></textarea>
            </div>
          </div>
        </div>
      ` : ''}

      <!-- SECTION 5: GENERATE ACTION & RESULTS -->
      <div class="card cc-workflow-card" id="cc-sec-generate">
        <div class="card-header">
          <div>
            <div class="cc-step-badge">Step 3</div>
            <div class="card-title">Generate Content</div>
            <div class="card-subtitle">AI will process the extracted document text and draft the selected materials.</div>
          </div>
        </div>
        <div class="card-body">
          <div style="display:flex;align-items:center;gap:16px;flex-wrap:wrap">
            <button class="btn btn-primary btn-lg" id="cc-generate-btn" ${canGenerate ? '' : 'disabled'} onclick="executeGeneration()">
              ${Icons.sparkles} ${generateBtnLabel}
            </button>
            ${!activeDoc ? `<span style="font-size:13.5px;color:var(--rose);font-weight:600">${Icons.alert} Please upload or select a source document above to enable generation.</span>` : ''}
            ${activeDoc && !s.genVideo && !s.genQuestions ? `<span style="font-size:13.5px;color:var(--amber);font-weight:600">${Icons.info} Select at least one content type in Step 2 above.</span>` : ''}
          </div>

          <!-- GENERATION PROGRESS DISPLAY -->
          <div id="cc-gen-progress-container" style="margin-top:20px;display:${isBusyGenerating ? 'block' : 'none'}">
            <div class="cc-progress-card" style="background:linear-gradient(180deg, #f0f7ff 0%, #ffffff 100%);border:1.5px solid var(--blue-200);box-shadow:0 4px 16px rgba(0,94,168,0.06);padding:22px;border-radius:14px">
              
              <!-- Header -->
              <div style="display:flex;align-items:flex-start;justify-content:space-between;gap:16px;flex-wrap:wrap">
                <div>
                  <div style="font-weight:700;color:var(--navy);font-size:15.5px;display:flex;align-items:center;gap:10px">
                    <span class="spinner spinner-sm" style="border-top-color:var(--blue)"></span>
                    Generating Animated Course Content
                    <span class="badge badge-blue" style="font-size:10.5px;font-weight:700;letter-spacing:0.5px">LIVE PIPELINE</span>
                  </div>
                  <div style="font-size:12.5px;color:var(--gray-600);margin-top:4px">
                    Source: <strong>${escHtml(activeDoc?.filename || 'Document')}</strong>
                    ${autoDetail.plan_title ? ` • <em>${escHtml(autoDetail.plan_title)}</em>` : ''}
                  </div>
                </div>
                <div style="text-align:right">
                  <span style="font-size:26px;font-weight:800;color:var(--blue);line-height:1">${autoPercent}%</span>
                  <div style="font-size:11px;font-weight:600;color:var(--gray-500);text-transform:uppercase;letter-spacing:0.5px">Overall Progress</div>
                </div>
              </div>

              <!-- Animated Progress Bar -->
              <div style="margin:16px 0 8px;background:var(--gray-200);border-radius:999px;height:10px;overflow:hidden;position:relative">
                <div style="background:linear-gradient(90deg, #005ea8 0%, #0099ff 50%, #00d2ff 100%);height:100%;width:${autoPercent}%;border-radius:999px;transition:width 0.4s ease;box-shadow:0 0 10px rgba(0,153,255,0.4)"></div>
              </div>

              <!-- Current Activity Message -->
              <div style="display:flex;align-items:center;justify-content:space-between;font-size:13px;color:var(--navy);font-weight:600;margin-bottom:18px">
                <div style="display:flex;align-items:center;gap:8px">
                  <span style="color:var(--blue)">${Icons.sparkles}</span>
                  <span>${escHtml(autoMsg)}</span>
                </div>
                <span style="font-size:11.5px;color:var(--gray-500);font-weight:500">Auto-refreshing every 2.5s</span>
              </div>

              <!-- 4-Stage Visual Stepper -->
              <div style="display:grid;grid-template-columns:repeat(auto-fit, minmax(180px, 1fr));gap:10px;margin-bottom:14px">
                <div class="cc-stage-box ${stagePlanningClass}">
                  <div class="cc-stage-num">${isPlanningDone ? Icons.check : '1'}</div>
                  <div>
                    <div style="font-size:12.5px;font-weight:700">1. Course Planning</div>
                    <div style="font-size:11px;font-weight:500;opacity:0.85">Module syllabus &amp; topics</div>
                  </div>
                </div>

                <div class="cc-stage-box ${stageScriptingClass}">
                  <div class="cc-stage-num">${isScriptingDone ? Icons.check : '2'}</div>
                  <div>
                    <div style="font-size:12.5px;font-weight:700">2. Scripting Contracts</div>
                    <div style="font-size:11px;font-weight:500;opacity:0.85">video.json &amp; audio.json</div>
                  </div>
                </div>

                <div class="cc-stage-box ${stageVoiceClass}">
                  <div class="cc-stage-num">${isVoiceDone ? Icons.check : '3'}</div>
                  <div>
                    <div style="font-size:12.5px;font-weight:700">3. Narration &amp; Lip-Sync</div>
                    <div style="font-size:11px;font-weight:500;opacity:0.85">ElevenLabs &amp; Rhubarb</div>
                  </div>
                </div>

                <div class="cc-stage-box ${stageDoneClass}">
                  <div class="cc-stage-num">${isDoneState ? Icons.check : '4'}</div>
                  <div>
                    <div style="font-size:12.5px;font-weight:700">4. Ready / Review</div>
                    <div style="font-size:11px;font-weight:500;opacity:0.85">Saved to Training Videos</div>
                  </div>
                </div>
              </div>

              <!-- Individual Video Modules Breakdown (if planned) -->
              ${plannedVideos.length > 0 ? `
                <div style="margin-top:14px;background:var(--white);border:1px solid var(--gray-200);border-radius:var(--r-md);padding:14px 16px">
                  <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:8px">
                    <div style="font-size:12.5px;font-weight:700;color:var(--navy);text-transform:uppercase;letter-spacing:0.5px">
                      Course Modules (${plannedVideosDone}/${plannedVideos.length} Ready)
                    </div>
                    <span style="font-size:11.5px;color:var(--gray-500)">Generated in parallel</span>
                  </div>
                  <div style="display:flex;flex-direction:column;gap:6px">
                    ${plannedVideos.map((v, idx) => {
                      const isDone = v.status === 'succeeded' || v.status === 'needs_review';
                      const isWorking = v.status === 'scripting';
                      const isFailed = v.status === 'failed';
                      const modInfo = (autoDetail.modules || []).find(m => m.video_id === v.video_id);
                      const renderStatus = modInfo?.render_status;

                      let badgeHtml = '';
                      if (isDone) {
                        badgeHtml = `<span class="badge badge-green" style="display:inline-flex;align-items:center;gap:4px">${Icons.check} Ready</span>`;
                      } else if (isWorking) {
                        badgeHtml = `<span class="badge badge-blue" style="display:inline-flex;align-items:center;gap:4px"><span class="spinner spinner-sm"></span> Writing Script</span>`;
                      } else if (isFailed) {
                        badgeHtml = `<span class="badge badge-rose">Failed</span>`;
                      } else {
                        badgeHtml = `<span class="badge badge-gray">Queued</span>`;
                      }

                      let renderSubtext = '';
                      if (renderStatus === 'Processing') {
                        renderSubtext = '<span style="color:var(--blue);font-weight:600;font-size:11.5px"> • Rendering animated MP4 preview...</span>';
                      } else if (renderStatus === 'succeeded') {
                        renderSubtext = '<span style="color:var(--emerald);font-weight:600;font-size:11.5px"> • MP4 Preview ready</span>';
                      }

                      return `
                        <div class="cc-vid-live-item">
                          <div style="display:flex;align-items:center;gap:10px;min-width:0">
                            <span style="color:${isDone ? 'var(--emerald)' : (isWorking ? 'var(--blue)' : 'var(--gray-400)')}">
                              ${Icons.video}
                            </span>
                            <div style="min-width:0">
                              <div style="font-weight:600;color:var(--gray-900);white-space:nowrap;overflow:hidden;text-overflow:ellipsis">
                                Video ${v.video_index || (idx + 1)}: ${escHtml(v.title || 'Course Module')}
                              </div>
                              <div style="font-size:11.5px;color:var(--gray-500)">
                                ${v.duration_seconds ? Math.round(v.duration_seconds) + 's estimated duration' : 'Remotion vector animation + ElevenLabs audio'}
                                ${renderSubtext}
                              </div>
                            </div>
                          </div>
                          <div style="flex-shrink:0">
                            ${badgeHtml}
                          </div>
                        </div>
                      `;
                    }).join('')}
                  </div>
                </div>` : ''}

              <!-- Question progress item if active -->
              ${s.generatingQuestions ? `
                <div class="cc-progress-item" style="margin-top:12px">
                  <div class="cc-progress-icon">${Icons.questions}</div>
                  <div class="cc-progress-text">
                    <div style="font-weight:600">Generating Questions &amp; Rubrics</div>
                    <div style="font-size:12px;color:var(--gray-500)">Creating MCQs, True/False and Scenario questions with answer explanations…</div>
                  </div>
                  <span class="spinner spinner-sm"></span>
                </div>` : ''}

            </div>
          </div>

          <!-- GENERATION RESULTS DISPLAY -->
          <div id="cc-results-container" style="margin-top:20px">
            <!-- Video Result -->
            ${s.videoResult ? `
              <div class="card cc-result-card success" style="margin-bottom:16px;border:1.5px solid #86efac;box-shadow:0 4px 16px rgba(22,163,74,0.08)">
                <div class="card-header" style="background:#f0fdf4;border-bottom:1px solid #bbf7d0">
                  <div>
                    <div class="card-title" style="display:flex;align-items:center;gap:8px;color:#166534">
                      <span style="color:var(--emerald)">${Icons.checkCircle}</span> Animated Course Generated Successfully
                    </div>
                    <div class="card-subtitle" style="color:#15803d">
                      ${escHtml(s.videoResult.title || activeDoc?.filename || 'Course Videos')} — ${s.videoResult.count || (s.videoResult.modules || []).length} animated short videos ready
                    </div>
                  </div>
                  <button class="btn btn-primary btn-sm" onclick="renderAdmin('videos')">View in Training Videos →</button>
                </div>
                <div class="card-body">
                  <p class="cc-text" style="margin-bottom:12px;color:var(--gray-700)">
                    Each module has been created with Remotion vector animation (<code>video.json</code>), ElevenLabs voice narration (<code>audio.json</code>), and 2D presenter lip sync:
                  </p>
                  ${(s.videoResult.modules && s.videoResult.modules.length > 0) ? `
                    <div style="display:flex;flex-direction:column;gap:8px;margin-bottom:14px">
                      ${s.videoResult.modules.map((m, idx) => `
                        <div style="display:flex;align-items:center;justify-content:space-between;padding:10px 14px;background:var(--white);border:1px solid var(--gray-200);border-radius:var(--r-sm)">
                          <div style="display:flex;align-items:center;gap:10px">
                            <span style="color:var(--emerald)">${Icons.checkCircle}</span>
                            <div>
                              <div style="font-weight:600;font-size:13.5px">Video ${m.video || (idx + 1)}: ${escHtml(m.title)}</div>
                              <div style="font-size:11.5px;color:var(--gray-500)">
                                Status: <span class="badge badge-green" style="font-size:11px">Needs Review</span>
                                ${m.render_status ? ` • Render: <strong>${escHtml(m.render_status)}</strong>` : ''}
                              </div>
                            </div>
                          </div>
                          <div style="display:flex;align-items:center;gap:8px">
                            ${m.preview_video_url ? `
                              <a href="${m.preview_video_url}" target="_blank" class="btn btn-secondary btn-sm" style="display:inline-flex;align-items:center;gap:4px">
                                ${Icons.play} Preview
                              </a>
                            ` : ''}
                            <button class="btn btn-ghost btn-sm" onclick="renderAdmin('videos')">Inspect →</button>
                          </div>
                        </div>
                      `).join('')}
                    </div>
                  ` : ''}
                  <div style="font-size:12.5px;color:var(--gray-500)">
                    You can assign these videos to sales trainees from the <strong>Assignments</strong> section or review scripts in <strong>Training Videos</strong>.
                  </div>
                </div>
              </div>` : ''}

            ${s.videoError ? `
              <div class="info-box rose" style="margin-bottom:16px;display:flex;align-items:center;justify-content:space-between">
                <div><strong>Training Video Generation Failed:</strong> ${escHtml(s.videoError)}</div>
                <button class="btn btn-secondary btn-sm" onclick="executeGeneration(['video'])">Retry Video</button>
              </div>` : ''}

            <!-- Questions Result -->
            ${s.questionResult ? `
              <div class="card cc-result-card success">
                <div class="card-header">
                  <div>
                    <div class="card-title" style="display:flex;align-items:center;gap:8px">
                      <span style="color:var(--emerald)">${Icons.checkCircle}</span> Questions Generated
                    </div>
                    <div class="card-subtitle">${s.questionResult.added} questions created and saved to Question Validation under <strong>Pending Review</strong></div>
                  </div>
                  <button class="btn btn-primary btn-sm" onclick="openQuestionBank({ status: 'Needs Review' })">Review in Question Validation →</button>
                </div>
                <div class="card-body">
                  <div class="cc-preview-list">
                    ${(s.questionResult.questions || []).map(q => `
                      <div class="cc-preview-item">
                        <span class="badge badge-gray">${q.format === 'TrueFalse' ? 'True/False' : escHtml(q.question_type || q.type)}</span>
                        <span>${escHtml(q.prompt)}</span>
                      </div>`).join('')}
                  </div>
                </div>
              </div>` : ''}

            ${s.questionError ? `
              <div class="info-box rose" style="margin-bottom:16px;display:flex;align-items:center;justify-content:space-between">
                <div><strong>Question Generation Failed:</strong> ${escHtml(s.questionError)}</div>
                <button class="btn btn-secondary btn-sm" onclick="executeGeneration(['questions'])">Retry Questions</button>
              </div>` : ''}
          </div>
        </div>
      </div>

      <!-- SECTION 6: UPLOADED DOCUMENTS REPOSITORY TABLE -->
      <div class="card cc-workflow-card" id="cc-sec-doc-table">
        <div class="card-header">
          <div>
            <div class="card-title">Uploaded Document Library</div>
            <div class="card-subtitle">All documents uploaded and available as sources for AI content generation.</div>
          </div>
        </div>
        <div class="card-body" style="padding:0">
          <div class="table-wrap">
            <table class="data-table">
              <thead>
                <tr>
                  <th>Document</th>
                  <th>Linked Product</th>
                  <th>Channel</th>
                  <th>Status</th>
                  <th>Extracted Size</th>
                  <th>Uploaded</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                ${docs.length === 0 ? `
                  <tr><td colspan="7"><div class="empty-state"><div class="empty-icon">${Icons.emptyFolder}</div><div class="empty-title">No documents uploaded yet</div></div></td></tr>
                ` : docs.map(d => {
                  const policy = getPolicyForDocument(d.id);
                  const isCurrent = String(d.id) === String(activeDoc?.id);
                  return `
                    <tr class="${isCurrent ? 'tr-highlight' : ''}">
                      <td class="td-bold">
                        <div style="display:flex;align-items:center;gap:8px">
                          <span style="color:var(--blue)">${Icons.document}</span>
                          ${escHtml(d.filename)}
                          ${isCurrent ? '<span class="badge badge-blue">Active Source</span>' : ''}
                        </div>
                      </td>
                      <td>${escHtml(policy?.title || '—')}</td>
                      <td>${statusBadge(policy?.channel || 'HSBC')}</td>
                      <td>${statusBadge(d.status || 'Processed')}</td>
                      <td>${Math.round((d.extracted_text || '').length / 1024 * 10) / 10} KB</td>
                      <td>${fmtDate(d.created_at)}</td>
                      <td>
                        <button class="btn ${isCurrent ? 'btn-ghost' : 'btn-secondary'} btn-sm" onclick="switchSourceDocument(${d.id})">
                          ${isCurrent ? 'Selected' : 'Use as Source'}
                        </button>
                      </td>
                    </tr>`;
                }).join('')}
              </tbody>
            </table>
          </div>
        </div>
      </div>

    </div>`;

  setupDragAndDrop();
}

// ── File Selection & Drag-and-Drop ────────────────────────────
function setupDragAndDrop() {
  const zone = $('#cc-dropzone');
  if (!zone) return;

  ['dragenter', 'dragover'].forEach(name => {
    zone.addEventListener(name, (e) => {
      e.preventDefault();
      e.stopPropagation();
      zone.classList.add('dragover');
    });
  });

  ['dragleave', 'drop'].forEach(name => {
    zone.addEventListener(name, (e) => {
      e.preventDefault();
      e.stopPropagation();
      zone.classList.remove('dragover');
    });
  });

  zone.addEventListener('drop', (e) => {
    if (e.dataTransfer && e.dataTransfer.files.length) {
      handleCcFileSelect(e.dataTransfer.files);
    }
  });
}

function handleCcFileSelect(files) {
  if (!files || !files.length) return;
  const file = files[0];
  const allowed = ['.pdf', '.doc', '.docx', '.txt'];
  const ext = '.' + file.name.split('.').pop().toLowerCase();
  if (!allowed.includes(ext)) {
    toast('Please select a PDF, DOCX, or TXT file', 'error');
    return;
  }
  window._ccState.selectedFile = file;

  // Pre-fill content name if empty
  const nameInput = $('#cc-content-name');
  if (nameInput && !nameInput.value.trim()) {
    nameInput.value = file.name.replace(/\.[^/.]+$/, '').replace(/[-_]/g, ' ');
  }

  // Update dropzone UI
  const def = $('#cc-dropzone-default');
  const sel = $('#cc-dropzone-selected');
  if (def) def.style.display = 'none';
  if (sel) sel.style.display = 'flex';
  const fname = $('#cc-selected-filename');
  const fsize = $('#cc-selected-filesize');
  if (fname) fname.textContent = file.name;
  if (fsize) fsize.textContent = Math.round(file.size / 1024) + ' KB';
}

function clearCcFile() {
  window._ccState.selectedFile = null;
  const input = $('#cc-file-input');
  if (input) input.value = '';
  const def = $('#cc-dropzone-default');
  const sel = $('#cc-dropzone-selected');
  if (def) def.style.display = 'flex';
  if (sel) sel.style.display = 'none';
}

function toggleCcChannel(pill, channel) {
  const cb = pill.querySelector('input');
  if (cb) cb.checked = !cb.checked;
  pill.classList.toggle('checked', cb?.checked);
}

function toggleGenType(type) {
  if (type === 'video') {
    window._ccState.genVideo = !window._ccState.genVideo;
  } else if (type === 'questions') {
    window._ccState.genQuestions = !window._ccState.genQuestions;
  }
  renderCreateContent();
}

function switchSourceDocument(docId) {
  if (!docId) return;
  window._ccState.selectedDocId = parseInt(docId);
  _checkedInitialStatus = false;
  renderCreateContent();
  toast('Source document switched', 'info');
}

// ── Upload Document Action ────────────────────────────────────
async function handleCcUpload() {
  const s = window._ccState;
  if (!s.selectedFile) {
    toast('Please select a file to upload', 'error');
    return;
  }
  const contentName = ($('#cc-content-name')?.value || '').trim();
  if (!contentName) {
    toast('Please enter a Training Name', 'error');
    $('#cc-content-name')?.focus();
    return;
  }

  const channels = [...$$('.cc-chan-input:checked')].map(cb => cb.value);
  if (!channels.length) {
    toast('Select at least one channel', 'error');
    return;
  }

  s.uploading = true;
  s.uploadError = null;
  s.uploadSuccess = null;
  renderCreateContent();

  const formData = new FormData();
  formData.append('file', s.selectedFile);
  formData.append('content_name', contentName);
  formData.append('product_type', $('#cc-product-type')?.value || 'Term Insurance');
  formData.append('category', $('#cc-category')?.value || 'Product Training');
  formData.append('channel', channels.join(', '));
  const autoGen = $('#cc-upload-auto-gen')?.checked ? 'true' : 'false';
  formData.append('auto_generate', autoGen);

  const instructions = ($('#cc-upload-instructions')?.value || '').trim();
  if (instructions) {
    formData.append('additional_prompt', instructions);
  }

  try {
    const res = await apiForm('/documents/upload', formData);
    await loadData();
    s.selectedDocId = res.document_id;
    s.uploadSuccess = `"${res.filename || s.selectedFile.name}" processed successfully and ready for AI generation.`;
    s.selectedFile = null;
    toast('Document uploaded and processed', 'success');
    if (autoGen === 'true' && res.policy_id) {
      toast('Starting course planning and video generation in background...', 'success');
      startCourseProgressPolling(res.policy_id);
    }
  } catch (err) {
    s.uploadError = err.message || 'Upload failed. Please check the file and try again.';
    toast('Upload failed: ' + s.uploadError, 'error');
  } finally {
    s.uploading = false;
    renderCreateContent();
  }
}

// ── Generate Selected Content Action ──────────────────────────
async function executeGeneration(onlyTypes = null) {
  const s = window._ccState;
  const activeDoc = getActiveDocument();
  if (!activeDoc) {
    toast('Please upload or select a source document first', 'error');
    return;
  }
  const linkedPolicy = getPolicyForDocument(activeDoc.id);
  const policyId = linkedPolicy ? linkedPolicy.id : 0;

  const doVideo = onlyTypes ? onlyTypes.includes('video') : s.genVideo;
  const doQuestions = onlyTypes ? onlyTypes.includes('questions') : s.genQuestions;

  if (!doVideo && !doQuestions) {
    toast('Please select Video and/or Questions to generate', 'error');
    return;
  }

  // Validate video fields if video is selected
  let videoPayload = null;
  if (doVideo) {
    const topic = ($('#cc-vid-topic')?.value || '').trim() || `${linkedPolicy?.title || 'Product'} Overview and Benefits`;
    videoPayload = {
      policy_id: parseInt($('#cc-vid-policy')?.value || policyId),
      source_document_id: activeDoc.id,
      topic,
      instructions: ($('#cc-vid-instructions')?.value || '').trim(),
      channel: $('#cc-vid-channel')?.value || linkedPolicy?.channel || 'HSBC',
      voice: $('#cc-vid-voice')?.value || 'indian',
      render_video: $('#cc-vid-render')?.checked !== false,
    };
  }

  // Validate question fields if questions are selected
  let questionPayload = null;
  if (doQuestions) {
    const types = [...$$('.cc-q-type:checked')].map(cb => cb.value);
    if (!types.length) {
      toast('Select at least one question type', 'error');
      return;
    }
    const count = Math.max(1, Math.min(30, parseInt($('#cc-q-count')?.value) || 10));
    questionPayload = {
      policy_id: parseInt($('#cc-q-policy')?.value || policyId),
      source_document_id: activeDoc.id,
      channel: $('#cc-q-channel')?.value || linkedPolicy?.channel || 'HSBC',
      count,
      types,
      difficulty: $('#cc-q-difficulty')?.value || 'Medium',
      instructions: ($('#cc-q-instructions')?.value || '').trim(),
    };
  }

  // Reset errors for requested tasks
  if (doVideo) {
    s.generatingVideo = true;
    s.videoError = null;
  }
  if (doQuestions) {
    s.generatingQuestions = true;
    s.questionError = null;
  }
  renderCreateContent();

  // Run generation tasks in parallel
  const tasks = [];

  if (doVideo && videoPayload) {
    s.activeGenPolicyId = videoPayload.policy_id;
    s.generatingVideo = true;
    s.videoResult = null;
    tasks.push(
      (videoPayload.policy_id
        ? api(`/admin/policies/${videoPayload.policy_id}/regenerate-modules`, {
            method: 'POST',
            body: JSON.stringify({ modules: 6, channel: videoPayload.channel }),
          })
        : api('/content/module', {
            method: 'POST',
            body: JSON.stringify(videoPayload),
          })
      )
      .then(res => {
        toast('Animated course generation started', 'success');
        startCourseProgressPolling(videoPayload.policy_id);
      })
      .catch(err => {
        s.videoError = err.message || 'Course generation failed';
        s.generatingVideo = false;
        renderCreateContent();
      })
    );
  }

  if (doQuestions && questionPayload) {
    tasks.push(
      api('/questions/generate-batch', {
        method: 'POST',
        body: JSON.stringify(questionPayload),
      })
      .then(res => {
        s.questionResult = res;
        toast(`${res.added} questions generated`, 'success');
      })
      .catch(err => {
        s.questionError = err.message || 'Question generation failed';
      })
      .finally(() => {
        s.generatingQuestions = false;
      })
    );
  }

  await Promise.all(tasks);
  await loadData();
  renderCreateContent();
}
