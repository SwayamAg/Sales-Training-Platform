/* ═══════════════════════════════════════════════════════════════════════════════
   CANARA HSBC LIFE — AI INSURANCE SALES ROLEPLAY PORTAL & RESULTS DASHBOARD
   Local-first roleplay with simulated Indian buyer personas, sequential
   3-dimension rubric evaluation (Empathy, Persuasion, Product Knowledge),
   and local RAG policy claim verification with document citations.
═══════════════════════════════════════════════════════════════════════════════ */

let _scenariosCatalog = [];
let _scenarioFilter = 'All';

async function renderRoleplayPortal() {
    $('#main-content').innerHTML = `
        <div style="display:flex; flex-direction:column; align-items:center; justify-content:center; padding:80px 20px; gap:16px;">
            <div class="spinner" style="width:42px; height:42px;"></div>
            <div style="font-size:16px; font-weight:700; color:var(--navy-700);">Loading Roleplay Scenarios...</div>
            <div style="font-size:13px; color:var(--gray-500);">Connecting to local Ollama inference service...</div>
        </div>
    `;

    try {
        const [scenarios, attempts, health] = await Promise.all([
            api('/roleplay/scenarios'),
            api('/roleplay/attempts'),
            api('/roleplay/health').catch(() => ({ ok: false, active_model: 'gemma4:e2b-it-qat' }))
        ]);
        _scenariosCatalog = scenarios || [];
        renderRoleplayPortalView(scenarios, attempts || [], health);
    } catch (err) {
        toast('Failed to load roleplay portal: ' + err.message, 'error');
        $('#main-content').innerHTML = `
            <div class="info-box red" style="margin:40px auto; max-width:620px;">
                <strong>Error loading roleplay scenarios</strong>: ${escHtml(err.message)}
                <div style="margin-top:12px;">
                    <button class="btn btn-primary btn-sm" onclick="renderRoleplayPortal()">Retry</button>
                </div>
            </div>
        `;
    }
}

function renderRoleplayPortalView(scenarios, attempts, health) {
    const isModelLive = health && health.ok;
    const modelTag = (health && health.active_model) || 'gemma4:e2b-it-qat';
    const statusColor = isModelLive ? 'var(--emerald)' : 'var(--amber)';
    const statusBg = isModelLive ? '#ecfdf5' : '#fffbeb';
    const statusBorder = isModelLive ? '#a7f3d0' : '#fef3c7';

    const filtered = _scenarioFilter === 'All'
        ? scenarios
        : scenarios.filter(s => s.difficulty === _scenarioFilter || s.category === _scenarioFilter);

    $('#main-content').innerHTML = `
        <div style="max-width:1200px; margin:0 auto; padding:24px 20px 60px;">
            <!-- Header Banner -->
            <div class="roleplay-portal-head">
                <div style="display:flex; justify-content:space-between; align-items:flex-start; flex-wrap:wrap; gap:16px;">
                    <div>
                        <div style="font-size:12px; font-weight:800; text-transform:uppercase; letter-spacing:2px; color:var(--chsl-blue); margin-bottom:6px;">Canara HSBC Life · Sales Training Platform</div>
                        <h1 style="font-size:28px; font-weight:800; margin:0 0 8px 0; color:white;">AI Insurance Sales Roleplay</h1>
                        <p style="font-size:14px; opacity:0.85; max-width:660px; margin:0; line-height:1.5;">
                            Practice consultative insurance selling with simulated Indian buyers. Address realistic objections and receive evidence-based scores for Empathy, Persuasion, and Product Knowledge.
                        </p>
                    </div>
                    
                    <div style="display:flex; flex-direction:column; align-items:flex-end; gap:10px;">
                        <div style="background:${statusBg}; border:1px solid ${statusBorder}; padding:6px 14px; border-radius:20px; display:inline-flex; align-items:center; gap:8px;">
                            <span style="display:inline-block; width:8px; height:8px; border-radius:50%; background:${statusColor};"></span>
                            <span style="font-size:12px; font-weight:700; color:${isModelLive ? '#065f46' : '#92400e'};">
                                ${isModelLive ? 'Local LLM Connected' : 'Checking Ollama'} (${modelTag})
                            </span>
                        </div>
                        <div style="display:flex; gap:8px;">
                            <button class="btn btn-secondary btn-sm" onclick="showIngestPdfModal()" style="display:inline-flex; align-items:center; gap:6px; background:rgba(255,255,255,0.1); color:white; border-color:rgba(255,255,255,0.25);">
                                ${Icons.book || '📖'} Policy Documents Knowledge Base
                            </button>
                        </div>
                    </div>
                </div>
            </div>

            <!-- Filter Tabs -->
            <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:20px; flex-wrap:wrap; gap:12px;">
                <div style="display:flex; gap:8px;">
                    ${['All', 'Beginner', 'Intermediate', 'Advanced'].map(f => `
                        <button class="btn btn-sm ${f === _scenarioFilter ? 'btn-primary' : 'btn-secondary'}" 
                                onclick="setScenarioFilterTab('${f}')" 
                                style="border-radius:20px; font-weight:600; padding:6px 16px;">
                            ${f}
                        </button>
                    `).join('')}
                </div>
                <div style="font-size:13px; color:var(--gray-500); font-weight:600;">
                    Showing ${filtered.length} of ${scenarios.length} Scenarios
                </div>
            </div>

            <!-- Scenarios Grid -->
            <div class="scenario-grid">
                ${filtered.map(s => {
                    const diffClass = s.difficulty === 'Beginner' ? 'diff-beginner' : (s.difficulty === 'Intermediate' ? 'diff-intermediate' : 'diff-advanced');
                    const isFemale = isFemaleLeadName(s.customer_name);
                    const avatarBg = isFemale ? 'linear-gradient(135deg, #ec4899, #f472b6)' : 'linear-gradient(135deg, #3b82f6, #60a5fa)';
                    const initials = s.customer_name.split(' ').map(p => p[0]).join('').slice(0, 2);
                    const incomeLakhs = (s.annual_income / 100000).toFixed(1);
                    const pastAttempts = attempts.filter(a => a.scenario_id === s.id);
                    const bestScore = pastAttempts.length ? Math.max(...pastAttempts.map(a => a.overall_score || 0)) : null;

                    return `
                        <div class="scenario-card">
                            <div>
                                <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:14px;">
                                    <span style="font-size:11px; font-weight:700; color:var(--blue); background:var(--blue-light); padding:4px 10px; border-radius:6px; text-transform:uppercase;">
                                        ${escHtml(s.category)}
                                    </span>
                                    <span class="difficulty-pill ${diffClass}">
                                        ${escHtml(s.difficulty)}
                                    </span>
                                </div>

                                <div style="display:flex; align-items:center; gap:12px; margin-bottom:12px;">
                                    <div style="width:50px; height:50px; border-radius:50%; background:${avatarBg}; color:white; display:flex; align-items:center; justify-content:center; font-size:18px; font-weight:800; flex-shrink:0;">
                                        ${initials}
                                    </div>
                                    <div>
                                        <div style="font-size:17px; font-weight:800; color:var(--navy-700);">${escHtml(s.customer_name)}</div>
                                        <div style="font-size:12px; color:var(--gray-500);">${s.customer_age} yrs · ${escHtml(s.customer_location)}</div>
                                        <div style="font-size:11px; color:var(--gray-600);">${escHtml(s.customer_occupation)}</div>
                                    </div>
                                </div>

                                <div style="font-size:13px; font-weight:600; color:var(--navy-800); margin-bottom:10px; line-height:1.4;">
                                    ${escHtml(s.title)}
                                </div>

                                <div style="display:flex; flex-direction:column; gap:6px; background:var(--gray-50); border:1px solid var(--gray-200); padding:10px 12px; border-radius:10px; margin-bottom:14px; font-size:12px;">
                                    <div style="display:flex; justify-content:space-between;">
                                        <span style="color:var(--gray-500);">Annual Income:</span>
                                        <span style="font-weight:700; color:var(--navy-700);">₹${incomeLakhs}L / yr</span>
                                    </div>
                                    <div style="display:flex; justify-content:space-between;">
                                        <span style="color:var(--gray-500);">Monthly Budget:</span>
                                        <span style="font-weight:700; color:var(--emerald);">₹${(s.monthly_budget || 4000).toLocaleString('en-IN')}/mo</span>
                                    </div>
                                    <div style="display:flex; justify-content:space-between;">
                                        <span style="color:var(--gray-500);">Existing Plan:</span>
                                        <span style="font-weight:600; color:var(--gray-700); text-align:right; max-width:160px; text-overflow:ellipsis; overflow:hidden; white-space:nowrap;">
                                            ${escHtml(s.existing_coverage)}
                                        </span>
                                    </div>
                                </div>

                                <div style="margin-bottom:14px;">
                                    <div style="font-size:10px; text-transform:uppercase; letter-spacing:0.8px; color:var(--gray-400); font-weight:700; margin-bottom:4px;">Primary Objection</div>
                                    <div style="background:#fffbeb; border-left:3px solid var(--amber); padding:6px 10px; border-radius:0 6px 6px 0; font-size:12px; color:#92400e; font-style:italic; line-height:1.4;">
                                        "${(s.objections && s.objections[0]) ? escHtml(s.objections[0]) : escHtml(s.concerns)}"
                                    </div>
                                </div>

                                <div style="margin-bottom:16px;">
                                    <div style="font-size:10px; text-transform:uppercase; letter-spacing:0.8px; color:var(--gray-400); font-weight:700; margin-bottom:4px;">Learning Goals</div>
                                    <ul style="margin:0; padding-left:16px; font-size:11.5px; color:var(--gray-600); line-height:1.5;">
                                        ${(s.learning_objectives || []).slice(0, 2).map(o => `<li>${escHtml(o)}</li>`).join('')}
                                    </ul>
                                </div>
                            </div>

                            <div>
                                ${bestScore !== null ? `
                                    <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:10px; padding:6px 10px; background:#f0fdf4; border-radius:8px; font-size:12px;">
                                        <span style="color:#15803d; font-weight:600;">Best Score:</span>
                                        <span style="color:#15803d; font-weight:800;">${bestScore}% (${pastAttempts.length} attempt${pastAttempts.length > 1 ? 's' : ''})</span>
                                    </div>
                                ` : ''}

                                <button class="btn btn-primary" onclick="startScenarioRoleplaySession(${s.id})" style="width:100%; display:flex; align-items:center; justify-content:center; gap:8px;">
                                    ${Icons.mic || '🎙️'} Start Roleplay Session
                                </button>
                            </div>
                        </div>
                    `;
                }).join('')}
            </div>

            <!-- Roleplay History & Score Comparison Table -->
            <div style="background:white; border:1px solid var(--gray-200); border-radius:20px; padding:28px; box-shadow:0 4px 20px rgba(0,0,0,0.03);">
                <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:20px; flex-wrap:wrap; gap:8px;">
                    <div>
                        <h2 style="font-size:18px; font-weight:800; color:var(--navy-700); margin:0 0 4px 0;">Roleplay History & Score Comparison</h2>
                        <div style="font-size:13px; color:var(--gray-500);">Review previous sessions, compare skill progressions, and inspect coach feedback.</div>
                    </div>
                </div>

                ${attempts.length === 0 ? `
                    <div style="text-align:center; padding:36px 20px; background:var(--gray-50); border-radius:14px; border:1px dashed var(--gray-300);">
                        <div style="width:48px; height:48px; border-radius:50%; background:var(--blue-light); color:var(--blue); display:flex; align-items:center; justify-content:center; margin:0 auto 12px;">
                            ${Icons.mic || '🎙️'}
                        </div>
                        <div style="font-size:15px; font-weight:700; color:var(--navy-700);">No Practice Sessions Yet</div>
                        <div style="font-size:13px; color:var(--gray-500); max-width:400px; margin:6px auto 0;">
                            Select any scenario from the catalog above to hold your first multi-turn roleplay call with the local AI customer.
                        </div>
                    </div>
                ` : `
                    <div style="overflow-x:auto;">
                        <table class="table" style="width:100%; font-size:13px;">
                            <thead>
                                <tr style="background:var(--gray-50); color:var(--navy-700); text-align:left;">
                                    <th style="padding:12px 14px;">Scenario & Customer</th>
                                    <th style="padding:12px 14px;">Date</th>
                                    <th style="padding:12px 14px;">Duration</th>
                                    <th style="padding:12px 14px; text-align:center;">Empathy</th>
                                    <th style="padding:12px 14px; text-align:center;">Persuasion</th>
                                    <th style="padding:12px 14px; text-align:center;">Product Knowledge</th>
                                    <th style="padding:12px 14px; text-align:center;">Overall</th>
                                    <th style="padding:12px 14px; text-align:center;">Action</th>
                                </tr>
                            </thead>
                            <tbody>
                                ${attempts.map(a => {
                                    const dateStr = a.created_at ? new Date(a.created_at).toLocaleDateString('en-IN', {month:'short', day:'numeric', hour:'2-digit', minute:'2-digit'}) : '—';
                                    const mins = Math.floor((a.duration_seconds || 0) / 60);
                                    const secs = (a.duration_seconds || 0) % 60;
                                    const overallColor = a.overall_score >= 75 ? 'var(--emerald)' : (a.overall_score >= 50 ? 'var(--blue)' : 'var(--amber)');

                                    return `
                                        <tr style="border-bottom:1px solid var(--gray-100);">
                                            <td style="padding:14px;">
                                                <div style="font-weight:700; color:var(--navy-700);">${escHtml(a.scenario_title)}</div>
                                                <div style="font-size:12px; color:var(--gray-500);">${escHtml(a.customer_name)}</div>
                                                ${a.critical_misinformation_flag ? `<span class="claim-badge incorrect" style="margin-top:4px;">⚠️ Misinformation Flag</span>` : ''}
                                            </td>
                                            <td style="padding:14px; color:var(--gray-600);">${dateStr}</td>
                                            <td style="padding:14px; color:var(--gray-600); font-variant-numeric:tabular-nums;">${mins}m ${secs}s</td>
                                            <td style="padding:14px; text-align:center; font-weight:700; color:#8b5cf6;">${a.empathy_score || 0}%</td>
                                            <td style="padding:14px; text-align:center; font-weight:700; color:#3b82f6;">${a.persuasion_score || 0}%</td>
                                            <td style="padding:14px; text-align:center; font-weight:700; color:#10b981;">${a.product_knowledge_score || 0}%</td>
                                            <td style="padding:14px; text-align:center;">
                                                <span style="font-size:14px; font-weight:800; color:${overallColor}; background:${overallColor}14; padding:4px 10px; border-radius:12px;">
                                                    ${a.overall_score || 0}%
                                                </span>
                                            </td>
                                            <td style="padding:14px; text-align:center;">
                                                <div style="display:inline-flex; gap:6px;">
                                                    <button class="btn btn-secondary btn-sm" onclick="viewRoleplayReport(${a.session_id})" title="View Full Report">
                                                        View Report
                                                    </button>
                                                    <button class="btn btn-ghost btn-sm" onclick="startScenarioRoleplaySession(${a.scenario_id})" title="Practice this scenario again">
                                                        Retry
                                                    </button>
                                                </div>
                                            </td>
                                        </tr>
                                    `;
                                }).join('')}
                            </tbody>
                        </table>
                    </div>
                `}
            </div>
        </div>
    `;
}

function setScenarioFilterTab(diff) {
    _scenarioFilter = diff;
    renderRoleplayPortal();
}

async function startScenarioRoleplaySession(scenarioId) {
    try {
        const res = await api('/roleplay/sessions', {
            method: 'POST',
            body: JSON.stringify({ scenario_id: scenarioId, user_id: App.user ? App.user.id : 1 })
        });

        _roleplayState.sessionId = res.session_id;
        _roleplayState.scenario = res.scenario;
        _roleplayState.lead = {
            id: res.scenario.id,
            name: res.scenario.customer_name,
            age: res.scenario.customer_age,
            location: res.scenario.customer_location,
            segment: res.scenario.category || 'Term Insurance',
            annual_income: res.scenario.annual_income,
            cibil_score: 750,
            family_profile: res.scenario.family_profile,
            vehicle_profile: 'N/A',
        };
        _roleplayState.history = [];
        _roleplayState.isRecording = false;
        _roleplayState.callStartTime = Date.now();

        if (_roleplayState.recognition) _roleplayState.recognition.stop();
        if (window._currentAudio) { window._currentAudio.pause(); window._currentAudio = null; }
        if ('speechSynthesis' in window) window.speechSynthesis.cancel();

        renderRoleplayUI();

        // Customer opening line
        const initMsg = res.initial_message || 'Hello? Who is this?';
        const msgId = appendMessageToTranscript('customer', initMsg, true);
        await speakText(initMsg, _roleplayState.lead, msgId);

    } catch(err) {
        toast('Failed to start scenario session: ' + err.message, 'error');
    }
}

async function renderRoleplayResultsDashboard(report, callDuration) {
    const overallScore = report.overall_score !== undefined ? report.overall_score : (report.score_percent || 0);
    const overallGrade = overallScore >= 80 ? 'A' : (overallScore >= 65 ? 'B' : (overallScore >= 45 ? 'C' : 'D'));
    const gradeColor = overallScore >= 80 ? '#10b981' : (overallScore >= 65 ? '#3b82f6' : (overallScore >= 45 ? '#f59e0b' : '#ef4444'));
    
    const empScore = report.empathy_score !== undefined ? report.empathy_score : (report.empathy || 0);
    const persScore = report.persuasion_score !== undefined ? report.persuasion_score : (report.persuasion || 0);
    const prodScore = report.product_knowledge_score !== undefined ? report.product_knowledge_score : (report.product_knowledge || 0);

    const mins = Math.floor((callDuration || report.duration_seconds || 0) / 60);
    const secs = (callDuration || report.duration_seconds || 0) % 60;
    const custName = report.customer_name || (_roleplayState.lead ? _roleplayState.lead.name : 'Customer');
    const scenarioTitle = report.scenario_title || 'Consultative Sales Call';

    const verifiedClaims = report.verified_claims || [];
    const incorrectClaims = report.incorrect_claims || [];
    const unverifiedClaims = report.unverified_claims || [];

    // Attempt comparison
    const scenarioId = report.scenario_id || (_roleplayState.scenario ? _roleplayState.scenario.id : null);
    let comparisonHtml = '';
    if (scenarioId) {
        try {
            const pastAttempts = await api(`/roleplay/attempts?scenario_id=${scenarioId}`);
            const otherAttempts = (pastAttempts || []).filter(a => a.session_id !== report.session_id);
            if (otherAttempts.length > 0) {
                const prev = otherAttempts[0];
                const prevReliable = prev.evaluation_reliable !== false;
                const delta = overallScore - prev.overall_score;
                const deltaStr = delta >= 0 ? `+${delta.toFixed(1)}%` : `${delta.toFixed(1)}%`;
                const deltaColor = delta >= 0 ? 'var(--emerald)' : 'var(--amber)';

                comparisonHtml = `
                    <div style="background:var(--gray-50); border:1px solid var(--gray-200); border-radius:14px; padding:16px 20px; margin-bottom:24px; display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:12px;">
                        <div>
                            <div style="font-size:11px; text-transform:uppercase; letter-spacing:1px; color:var(--gray-400); font-weight:700;">Attempt Progression</div>
                            <div style="font-size:14px; font-weight:700; color:var(--navy-700);">Previous Score: ${prev.overall_score.toFixed(1)}% · Current Score: ${overallScore.toFixed(1)}%</div>
                            ${!prevReliable ? `
                                <div style="font-size:12px; color:#b45309; margin-top:4px; display:flex; align-items:center; gap:4px;">
                                    <span>⚠️</span> <span>Historical baseline is flagged as uncalibrated (prior evaluation failure). Comparison should not be treated as confirmed progress.</span>
                                </div>
                            ` : ''}
                        </div>
                        <div style="background:white; border:1px solid var(--gray-200); padding:6px 14px; border-radius:20px; font-weight:800; font-size:14px; color:${deltaColor};">
                            ${delta >= 0 ? '▲' : '▼'} ${deltaStr} vs Previous
                        </div>
                    </div>
                `;
            }
        } catch(e) {
            console.warn('Could not load attempt comparison:', e);
        }
    }

    function renderMetricDetails(breakdownObj) {
        if (!breakdownObj || Object.keys(breakdownObj).length === 0) {
            return '<div style="font-size:12px; color:var(--gray-400); padding:8px 0;">No metric breakdown available for this dimension.</div>';
        }
        return Object.entries(breakdownObj).map(([name, data]) => {
            const label = name.replace(/_/g, ' ').replace(/\b\w/g, l => l.toUpperCase());
            const isUnassessable = Boolean(data.unassessable || data.rating === null || data.rating === undefined);
            const rating = !isUnassessable ? Number(data.rating) : null;
            const pct = rating !== null ? (rating / 5) * 100 : null;
            const quoteVerified = data.quote_verified;

            return `
                <div class="rp-metric-row">
                    <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:6px;">
                        <div>
                            <span style="font-weight:700; color:var(--navy-700); font-size:13px;">${escHtml(label)}</span>
                            <span style="font-size:11px; color:var(--gray-400); margin-left:6px;">(Weight: ${data.weight_percent || 20}%)</span>
                        </div>
                        <div style="font-weight:800; font-size:13px; color:var(--navy-800);">
                            ${isUnassessable ? `
                                <span style="background:#f1f5f9; color:#64748b; padding:2px 8px; border-radius:12px; font-size:11px; font-weight:700; border:1px solid #cbd5e1;">Unassessable</span>
                            ` : `
                                ${rating} / 5 <span style="font-size:11px; color:var(--gray-500); font-weight:500;">(${pct.toFixed(0)}%)</span>
                            `}
                        </div>
                    </div>
                    ${isUnassessable ? '' : `
                        <div style="height:6px; background:var(--gray-200); border-radius:3px; overflow:hidden; margin-bottom:8px;">
                            <div style="height:100%; width:${pct}%; background:${pct >= 70 ? 'var(--emerald)' : (pct >= 40 ? 'var(--blue)' : 'var(--amber)')}; border-radius:3px;"></div>
                        </div>
                    `}
                    <div style="font-size:12.5px; color:var(--gray-600); line-height:1.5;">${escHtml(data.explanation || '')}</div>
                    ${data.recommendation ? `
                        <div style="font-size:12px; color:var(--blue-dark); margin-top:4px;">
                            <span style="font-weight:600;">Recommendation:</span> ${escHtml(data.recommendation)}
                        </div>
                    ` : ''}
                    ${data.quote && data.quote !== 'No specific direct quote captured.' ? `
                        <div style="margin-top:6px; background:#f1f5f9; padding:6px 10px; border-radius:6px; font-size:12px; color:var(--navy-700);">
                            <span style="font-weight:600;">Evidence Quote:</span> "${escHtml(data.quote)}"
                            ${quoteVerified ? `<span style="color:#059669; font-weight:700; margin-left:6px;">✓ Verified in transcript</span>` : ''}
                        </div>
                    ` : ''}
                </div>
            `;
        }).join('');
    }

    $('#main-content').innerHTML = `
        <div style="max-width:980px; margin:28px auto 60px; padding:0 20px;">
            <!-- Header Banner -->
            <div style="background:linear-gradient(135deg, #1e293b, #334155); border-radius:20px; padding:32px; margin-bottom:24px; display:flex; justify-content:space-between; align-items:center; color:white; box-shadow:0 10px 25px rgba(0,0,0,0.06); flex-wrap:wrap; gap:16px;">
                <div>
                    <div style="font-size:12px; text-transform:uppercase; letter-spacing:2px; opacity:0.7; margin-bottom:6px;">Roleplay Performance Scorecard</div>
                    <div style="font-size:24px; font-weight:800; margin-bottom:4px;">${escHtml(scenarioTitle)}</div>
                    <div style="font-size:13px; opacity:0.6;">Customer: ${escHtml(custName)} · Duration: ${mins}m ${secs}s · Status: Complete</div>
                </div>
                <div style="text-align:center;">
                    <div style="width:84px; height:84px; border-radius:50%; background:rgba(255,255,255,0.08); border:3px solid ${gradeColor}; display:flex; align-items:center; justify-content:center; flex-direction:column; margin:0 auto;">
                        <div style="font-size:30px; font-weight:900; color:${gradeColor};">${overallGrade}</div>
                    </div>
                    <div style="font-size:14px; font-weight:800; margin-top:6px;">${overallScore.toFixed(1)} / 100</div>
                    <div style="font-size:10px; opacity:0.5;">Overall Score</div>
                </div>
            </div>

            ${comparisonHtml}

            <!-- Critical Misinformation Flag Banner -->
            ${report.critical_misinformation_flag ? `
                <div class="misinformation-banner">
                    <span style="font-size:28px; line-height:1;">⚠️</span>
                    <div>
                        <div style="font-size:15px; font-weight:800; color:#b91c1c;">Critical Misinformation Alert Detected</div>
                        <div style="font-size:13px; color:#991b1b; margin-top:3px; line-height:1.5;">
                            One or more statements contradicted verified Canara HSBC policy terms or legal guidelines. Financial service regulations require absolute accuracy on exclusions, guaranteed returns, and waiting periods. Inspect the Product Claims section below.
                        </div>
                    </div>
                </div>
            ` : ''}

            <!-- Three Prominent Scores Out of 100 -->
            <div style="display:grid; grid-template-columns:repeat(3, 1fr); gap:16px; margin-bottom:24px;">
                <!-- Empathy -->
                <div class="rp-score-card">
                    <div style="width:40px; height:40px; border-radius:10px; background:#f3e8ff; color:#8b5cf6; display:flex; align-items:center; justify-content:center; margin-bottom:12px;">
                        ${Icons.user || '👤'}
                    </div>
                    <div style="font-size:11px; text-transform:uppercase; letter-spacing:1px; color:var(--gray-400); font-weight:700;">Empathy Score</div>
                    <div style="font-size:32px; font-weight:900; color:#8b5cf6; margin:4px 0;">${empScore.toFixed(0)}<span style="font-size:16px; font-weight:600; color:var(--gray-400);">/100</span></div>
                    <div style="font-size:11px; color:var(--gray-500);">Weight: 30% · Listening & rapport</div>
                </div>

                <!-- Persuasion -->
                <div class="rp-score-card">
                    <div style="width:40px; height:40px; border-radius:10px; background:#eff6ff; color:#3b82f6; display:flex; align-items:center; justify-content:center; margin-bottom:12px;">
                        ${Icons.sparkle || '⚡'}
                    </div>
                    <div style="font-size:11px; text-transform:uppercase; letter-spacing:1px; color:var(--gray-400); font-weight:700;">Persuasion Effectiveness</div>
                    <div style="font-size:32px; font-weight:900; color:#3b82f6; margin:4px 0;">${persScore.toFixed(0)}<span style="font-size:16px; font-weight:600; color:var(--gray-400);">/100</span></div>
                    <div style="font-size:11px; color:var(--gray-500);">Weight: 35% · Objection handling</div>
                </div>

                <!-- Product Knowledge -->
                <div class="rp-score-card">
                    <div style="width:40px; height:40px; border-radius:10px; background:#ecfdf5; color:#10b981; display:flex; align-items:center; justify-content:center; margin-bottom:12px;">
                        ${Icons.book || '📖'}
                    </div>
                    <div style="font-size:11px; text-transform:uppercase; letter-spacing:1px; color:var(--gray-400); font-weight:700;">Product Knowledge</div>
                    <div style="font-size:32px; font-weight:900; color:#10b981; margin:4px 0;">${prodScore.toFixed(0)}<span style="font-size:16px; font-weight:600; color:var(--gray-400);">/100</span></div>
                    <div style="font-size:11px; color:var(--gray-500);">Weight: 35% · Factual policy accuracy</div>
                </div>
            </div>

            <!-- Metric Level Breakdowns Accordions -->
            <div style="background:white; border:1px solid var(--gray-200); border-radius:18px; padding:24px; margin-bottom:24px; box-shadow:0 4px 16px rgba(0,0,0,0.03);">
                <h3 style="font-size:16px; font-weight:800; color:var(--navy-700); margin:0 0 16px 0;">Metric-Level Rubric Breakdown</h3>

                <div style="display:flex; flex-direction:column; gap:20px;">
                    <div>
                        <div style="font-size:13px; font-weight:800; color:#7e22ce; text-transform:uppercase; letter-spacing:0.8px; margin-bottom:10px;">1. Empathy Metrics (30% Overall)</div>
                        ${renderMetricDetails(report.empathy_breakdown)}
                    </div>

                    <div>
                        <div style="font-size:13px; font-weight:800; color:#1d4ed8; text-transform:uppercase; letter-spacing:0.8px; margin-bottom:10px;">2. Persuasion Effectiveness Metrics (35% Overall)</div>
                        ${renderMetricDetails(report.persuasion_breakdown)}
                    </div>

                    <div>
                        <div style="font-size:13px; font-weight:800; color:#047857; text-transform:uppercase; letter-spacing:0.8px; margin-bottom:10px;">3. Product Knowledge Metrics (35% Overall)</div>
                        ${renderMetricDetails(report.product_breakdown)}
                    </div>
                </div>
            </div>

            <!-- Grounded Product Claims Verification Table -->
            <div style="background:white; border:1px solid var(--gray-200); border-radius:18px; padding:24px; margin-bottom:24px; box-shadow:0 4px 16px rgba(0,0,0,0.03);">
                <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:14px; flex-wrap:wrap; gap:8px;">
                    <h3 style="font-size:16px; font-weight:800; color:var(--navy-700); margin:0;">
                        Policy Claim Verification & Document Citations
                    </h3>
                    <span style="font-size:11px; color:var(--gray-500); background:var(--gray-100); padding:3px 8px; border-radius:6px;">
                        Grounded with Local RAG
                    </span>
                </div>

                ${(verifiedClaims.length === 0 && incorrectClaims.length === 0 && unverifiedClaims.length === 0) ? `
                    <div style="padding:16px; background:var(--gray-50); border-radius:10px; font-size:13px; color:var(--gray-500); text-align:center;">
                        No explicit numerical or policy claims were made in this dialogue. Always reference specific policy benefits and eligibility criteria.
                    </div>
                ` : `
                    <div style="display:flex; flex-direction:column; gap:10px;">
                        ${incorrectClaims.map(c => `
                            <div style="background:#fef2f2; border:1px solid #fecaca; border-radius:10px; padding:12px 14px;">
                                <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:4px; flex-wrap:wrap; gap:4px;">
                                    <span class="claim-badge incorrect">Demonstrably Incorrect Claim</span>
                                    <span style="font-size:11px; font-weight:700; color:#b91c1c;">Source: ${escHtml(c.doc_name || 'Policy Norms')} (p. ${c.page || 1})</span>
                                </div>
                                <div style="font-size:13px; font-weight:600; color:#991b1b; margin-bottom:4px;">"${escHtml(c.statement)}"</div>
                                <div style="font-size:12px; color:#7f1d1d; line-height:1.4;">${escHtml(c.issue)}</div>
                            </div>
                        `).join('')}

                        ${verifiedClaims.map(c => `
                            <div style="background:#f0fdf4; border:1px solid #bbf7d0; border-radius:10px; padding:12px 14px;">
                                <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:4px; flex-wrap:wrap; gap:4px;">
                                    <span class="claim-badge verified">Supported & Verified Claim</span>
                                    <span style="font-size:11px; font-weight:700; color:#15803d;">Citation: ${escHtml(c.doc_name)} (p. ${c.page})</span>
                                </div>
                                <div style="font-size:13px; font-weight:600; color:#166534; margin-bottom:4px;">"${escHtml(c.statement)}"</div>
                                <div style="font-size:12px; color:#14532d; line-height:1.4;">${escHtml(c.verified_fact)}</div>
                            </div>
                        `).join('')}

                        ${unverifiedClaims.map(c => `
                            <div style="background:#fffbeb; border:1px solid #fde68a; border-radius:10px; padding:12px 14px;">
                                <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:4px; flex-wrap:wrap; gap:4px;">
                                    <span class="claim-badge unverified">Unverified Claim</span>
                                    <span style="font-size:11px; color:#b45309;">No exact passage match</span>
                                </div>
                                <div style="font-size:13px; font-weight:600; color:#92400e; margin-bottom:4px;">"${escHtml(c.statement)}"</div>
                                <div style="font-size:12px; color:#78350f; line-height:1.4;">${escHtml(c.reason)}</div>
                            </div>
                        `).join('')}
                    </div>
                `}
            </div>

            <!-- Strengths & Improvements Row -->
            <div style="display:grid; grid-template-columns:1fr 1fr; gap:16px; margin-bottom:24px;">
                <div style="background:white; border:1px solid var(--gray-200); border-radius:16px; padding:20px;">
                    <div style="font-size:13px; font-weight:800; color:#047857; margin-bottom:10px; display:flex; align-items:center; gap:6px;">
                        <span>✓</span> Key Strengths Demonstrated
                    </div>
                    ${(report.strengths && report.strengths.length > 0) ? `
                        <ul style="margin:0; padding-left:18px; font-size:13px; color:var(--gray-700); line-height:1.6;">
                            ${report.strengths.map(s => `<li>${escHtml(s)}</li>`).join('')}
                        </ul>
                    ` : `
                        <div style="font-size:12.5px; color:var(--gray-500); font-style:italic;">
                            No consultative strengths demonstrated in this session. Review priority recommendations.
                        </div>
                    `}
                </div>

                <div style="background:white; border:1px solid var(--gray-200); border-radius:16px; padding:20px;">
                    <div style="font-size:13px; font-weight:800; color:#b45309; margin-bottom:10px; display:flex; align-items:center; gap:6px;">
                        <span>💡</span> Priority Improvement Areas
                    </div>
                    ${(report.improvements && report.improvements.length > 0) ? `
                        <ul style="margin:0; padding-left:18px; font-size:13px; color:var(--gray-700); line-height:1.6;">
                            ${report.improvements.map(i => `<li>${escHtml(i)}</li>`).join('')}
                        </ul>
                    ` : `
                        <div style="font-size:12.5px; color:var(--gray-500); font-style:italic;">
                            No critical development gaps identified.
                        </div>
                    `}
                </div>
            </div>

            <!-- AI Coach Feedback Narrative -->
            <div style="background:white; border:1px solid var(--gray-200); border-radius:16px; padding:22px; margin-bottom:24px;">
                <div style="display:flex; align-items:center; gap:8px; margin-bottom:10px;">
                    <div style="width:32px; height:32px; border-radius:8px; background:linear-gradient(135deg, #3b82f6, #8b5cf6); display:flex; align-items:center; justify-content:center; color:white; font-size:14px; font-weight:700;">
                        AI
                    </div>
                    <div style="font-size:14px; font-weight:800; color:var(--navy-700);">AI Coach Summary Feedback</div>
                </div>
                <div style="font-size:13.5px; line-height:1.7; color:var(--gray-700); white-space:pre-wrap;">
                    ${escHtml(report.coach_feedback || report.feedback || '')}
                </div>
            </div>

            <!-- Complete Transcript with Coaching Suggestions -->
            <div style="background:white; border:1px solid var(--gray-200); border-radius:18px; overflow:hidden; margin-bottom:28px;">
                <div style="background:var(--gray-50); padding:16px 20px; border-bottom:1px solid var(--gray-200); font-weight:800; color:var(--navy-700); font-size:14px; display:flex; align-items:center; gap:8px;">
                    <span>💬</span> Complete Conversation Transcript & Turn Coaching
                </div>
                <div style="padding:20px; display:flex; flex-direction:column; gap:14px;">
                    ${(() => {
                        const historyList = report.transcript || _roleplayState.history || [];
                        const suggestions = report.suggested_responses || [];
                        let agentIdx = 0;

                        return historyList.map(msg => {
                            const isTrainee = msg.role === 'trainee' || msg.role === 'agent';
                            const bubbleBg = isTrainee ? '#eff6ff' : '#f8fafc';
                            const bubbleColor = isTrainee ? '#1e40af' : '#1e293b';
                            const align = isTrainee ? 'flex-end' : 'flex-start';
                            const speakerName = isTrainee ? 'You (Sales Rep)' : custName;
                            const sug = isTrainee ? (suggestions[agentIdx++] || null) : null;
                            const isPraise = sug && (sug.feedback_type === 'praise' || sug.feedback_type === 'positive');

                            return `
                                <div style="display:flex; flex-direction:column; align-items:${align}; width:100%;">
                                    <div style="background:${bubbleBg}; color:${bubbleColor}; padding:10px 14px; border-radius:12px; max-width:85%; font-size:13.5px; line-height:1.55; border:1px solid ${isTrainee ? '#bfdbfe' : '#e2e8f0'};">
                                        <b>${escHtml(speakerName)}:</b> ${escHtml(msg.content)}
                                    </div>
                                    ${sug ? (isPraise ? `
                                        <div style="margin-top:6px; background:#f0fdf4; border:1px solid #bbf7d0; border-radius:8px; padding:10px 12px; max-width:85%; font-size:12.5px; text-align:left; align-self:flex-end;">
                                            <div style="font-weight:700; color:#15803d; margin-bottom:2px;">✓ Effective Response Technique:</div>
                                            <div style="color:#166534; margin-bottom:2px;">${escHtml(sug.reason || sug.suggested_text)}</div>
                                        </div>
                                    ` : `
                                        <div style="margin-top:6px; background:#fffbeb; border:1px solid #fde68a; border-radius:8px; padding:10px 12px; max-width:85%; font-size:12.5px; text-align:left; align-self:flex-end;">
                                            <div style="font-weight:700; color:#b45309; margin-bottom:2px;">Suggested Alternative:</div>
                                            <div style="color:#92400e; font-style:italic; margin-bottom:4px;">"${escHtml(sug.suggested_text || sug.suggested_better_text || '')}"</div>
                                            <div style="font-size:11.5px; color:#78350f;"><b>Why:</b> ${escHtml(sug.reason || '')}</div>
                                        </div>
                                    `) : ''}
                                </div>
                            `;
                        }).join('');
                    })()}
                </div>
            </div>

            <!-- Footer Actions -->
            <div style="display:flex; justify-content:space-between; align-items:center;">
                <button class="btn btn-secondary" onclick="renderRoleplayPortal()" style="display:flex; align-items:center; gap:8px;">
                    ${Icons.grid || '▦'} Back to Scenarios Catalog
                </button>
                <button class="btn btn-primary" onclick="startScenarioRoleplaySession(${report.scenario_id || (_roleplayState.scenario ? _roleplayState.scenario.id : 1)})" style="display:flex; align-items:center; gap:8px;">
                    ${Icons.sync || '🔄'} Retry This Scenario
                </button>
            </div>
        </div>
    `;
}

