const state = {
  mode: 'detecting',
  rooms: [],
  agents: [],
  snapshot: null,
  showRaw: false,
  activeRoomId: null,
  autoRefreshTimer: null,
};

const $ = (id) => document.getElementById(id);

function escapeHtml(value) {
  return String(value ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#039;');
}

function titleCase(value) {
  return String(value || 'unknown').replaceAll('_', ' ').replace(/\b\w/g, (c) => c.toUpperCase());
}

function renderList(values, emptyLabel = 'none') {
  const items = values || [];
  if (!items.length) return escapeHtml(emptyLabel);
  return items.map((value) => `<span class="tag">${escapeHtml(value)}</span>`).join('');
}

function summarizeRawExcerpt(value) {
  const raw = String(value || '').trim();
  if (!raw) return '';
  const summary = raw.length > 420 ? `${raw.slice(0, 420)}…` : raw;
  return `<details class="raw-excerpt"><summary>Raw excerpt</summary><pre>${escapeHtml(summary)}</pre></details>`;
}

async function fetchJson(url) {
  const response = await fetch(url, { cache: 'no-store' });
  if (!response.ok) {
    throw new Error(`${response.status} ${response.statusText}`);
  }
  return response.json();
}

async function boot() {
  const params = new URLSearchParams(window.location.search);
  const localSession = params.get('local');
  if (localSession) {
    await loadLocalSnapshot(localSession);
    return;
  }
  if (params.get('static') === '1') {
    await loadStaticSnapshot();
    return;
  }

  try {
    const health = await fetchJson('/api/health');
    if (!health.ok) {
      throw new Error('Band credentials are not configured');
    }
    state.mode = 'local';
    setMode('LIVE READ-ONLY MODE', 'Auto-refreshes Band transcript through localhost. No write operations are exposed.', 'safe');
    await loadAgents({ local: true });
    await loadRooms();
    startAutoRefresh(() => loadRooms({ keepActive: true, quiet: true }), 3500);
  } catch (error) {
    console.warn('Falling back to static snapshot:', error);
    await loadStaticSnapshot();
  }
}

async function loadStaticSnapshot() {
  state.mode = 'static';
  setMode('STATIC DEMO SNAPSHOT', 'Loads data/demo-case.json only. Safe for public demo pages.', 'static');
  const snapshot = await fetchJson('data/demo-case.json');
  await loadAgents({ local: false });
  state.rooms = [snapshotToRoom(snapshot)];
  renderRooms();
  renderSnapshot(snapshot);
}

async function loadLocalSnapshot(sessionId) {
  state.mode = 'local-chatroom';
  setMode('OPERATOR ROOM SNAPSHOT', 'Auto-refreshes a localhost-only Operator Room session through the same Case Review Console parser.', 'static');
  const snapshot = await fetchJson(`/api/local-chat/sessions/${encodeURIComponent(sessionId)}/snapshot`);
  await loadAgents({ local: true });
  state.rooms = [snapshotToRoom(snapshot)];
  state.activeRoomId = snapshot.source?.chat_id || `local:${sessionId}`;
  renderRooms();
  renderSnapshot(snapshot);
  startAutoRefresh(() => loadLocalSnapshot(sessionId), 1800);
}

async function loadAgents({ local }) {
  try {
    const payload = local ? await fetchJson('/api/agents') : await fetchJson('data/agents.json');
    state.agents = payload.agents || [];
  } catch (error) {
    console.warn('Could not load dynamic agents:', error);
    state.agents = [];
  }
  renderAgents();
}

async function loadRooms({ keepActive = false, quiet = false } = {}) {
  if (!quiet) {
    $('roomList').innerHTML = '<div class="loading">Loading Band rooms...</div>';
  }
  try {
    const payload = await fetchJson('/api/rooms?page_size=30');
    state.rooms = payload.rooms || [];
    renderRooms();
    if (state.rooms.length) {
      const roomId = keepActive && state.activeRoomId
        ? state.activeRoomId
        : state.rooms[0].id;
      await loadRoom(roomId, { quiet });
    } else {
      $('roomList').innerHTML = '<div class="empty">No rooms visible to the dashboard reader agent.</div>';
    }
  } catch (error) {
    $('roomList').innerHTML = `<div class="error">Could not load rooms: ${escapeHtml(error.message)}</div>`;
  }
}

async function loadRoom(chatId, { quiet = false } = {}) {
  if (state.mode === 'static') {
    renderSnapshot(state.snapshot);
    return;
  }
  state.activeRoomId = chatId;
  setActiveRoom(chatId);
  if (!quiet) {
    renderLoadingSnapshot(chatId);
  }
  try {
    const snapshot = await fetchJson(`/api/rooms/${encodeURIComponent(chatId)}?page_size=150`);
    renderSnapshot(snapshot);
  } catch (error) {
    $('transcript').innerHTML = `<div class="error">Could not load room ${escapeHtml(chatId)}: ${escapeHtml(error.message)}</div>`;
  }
}

function setMode(label, text, kind) {
  $('modeBadge').textContent = label;
  $('modeBadge').className = `badge ${kind}`;
  $('modeText').textContent = text;
}

function startAutoRefresh(callback, intervalMs = 3500) {
  if (state.autoRefreshTimer) {
    window.clearInterval(state.autoRefreshTimer);
  }
  state.autoRefreshTimer = window.setInterval(() => {
    callback().catch((error) => console.warn('Auto-refresh failed:', error));
  }, intervalMs);
}

function snapshotToRoom(snapshot) {
  return {
    id: snapshot?.source?.chat_id || 'static-demo',
    title: snapshot?.source?.room_title || snapshot?.case?.case_id || 'Static demo case',
    task_id: snapshot?.case?.case_id,
    updated_at: snapshot?.generated_at,
  };
}

function renderRooms() {
  const list = $('roomList');
  if (!state.rooms.length) {
    list.innerHTML = '<div class="empty">No rooms loaded.</div>';
    return;
  }
  list.innerHTML = state.rooms.map((room, index) => `
    <button class="room-item ${index === 0 ? 'active' : ''}" data-room-id="${escapeHtml(room.id)}" type="button">
      <span class="room-title">${escapeHtml(room.title || room.task_id || room.id)}</span>
      <span class="room-meta">${escapeHtml(room.task_id || room.id)}</span>
    </button>
  `).join('');

  [...list.querySelectorAll('.room-item')].forEach((button) => {
    button.addEventListener('click', () => loadRoom(button.dataset.roomId));
  });
}

function agentRoleClass(agent) {
  const value = `${agent.agent_class || ''} ${agent.manifest_agent_class || ''} ${agent.name || ''}`.toLowerCase();
  if (value.includes('evidence')) return 'agent-evidence';
  if (value.includes('review') || value.includes('risk')) return 'agent-review';
  if (value.includes('remediation') || value.includes('action')) return 'agent-remediation';
  if (value.includes('report') || value.includes('delivery')) return 'agent-reporting';
  return 'agent-leader';
}

function renderAgents() {
  const list = $('agentList');
  if (!list) return;
  if (!state.agents.length) {
    list.innerHTML = '<div class="empty compact-empty">No agent roster loaded.</div>';
    return;
  }
  list.innerHTML = state.agents.map((agent) => `
    <article class="agent-card ${agentRoleClass(agent)} ${agent.configured === false ? 'unconfigured' : ''}">
      <span class="agent-handle">${escapeHtml(agent.handle || agent.name)}</span>
      <strong>${escapeHtml(titleCase(agent.agent_class || agent.manifest_agent_class || agent.name))}</strong>
      <p>${escapeHtml(agent.description || agent.name || '')}</p>
      <div class="agent-capabilities">
        ${(agent.capabilities || []).slice(0, 3).map((cap) => `<span class="tag">${escapeHtml(cap.name || cap)}</span>`).join('')}
      </div>
    </article>
  `).join('');
}

function setActiveRoom(chatId) {
  [...document.querySelectorAll('.room-item')].forEach((button) => {
    button.classList.toggle('active', button.dataset.roomId === chatId);
  });
}

function renderLoadingSnapshot(chatId) {
  $('caseId').textContent = chatId;
  $('caseTarget').textContent = 'Target: loading...';
  $('caseStatus').textContent = 'Loading';
  $('caseStage').textContent = 'Stage: loading';
  $('timeline').innerHTML = '<div class="loading">Parsing ASAP/1 transcript...</div>';
}

function renderSnapshot(snapshot) {
  state.snapshot = snapshot;
  const caseInfo = snapshot.case || {};
  $('caseId').textContent = caseInfo.case_id || '—';
  $('caseTarget').textContent = `Target: ${caseInfo.target || 'unknown'}`;
  $('caseStatus').textContent = titleCase(caseInfo.status || 'waiting');
  $('caseStage').textContent = `Stage: ${titleCase(caseInfo.stage || 'created')}`;
  $('sourceRoom').textContent = snapshot.source?.room_title || snapshot.source?.chat_id || 'Snapshot';
  $('generatedAt').textContent = `Generated: ${snapshot.generated_at || 'unknown'}`;

  renderTimeline(snapshot.timeline || []);
  renderCards(snapshot.cards || []);
  renderEvidence(snapshot.evidence || []);
  renderReview(snapshot.review || {});
  renderRemediation(snapshot.remediation || {});
  renderReport(snapshot.report || {});
  renderTraceability(snapshot.traceability || []);
  renderTranscript(snapshot.transcript || []);
}

function renderTimeline(timeline) {
  $('timeline').innerHTML = timeline.map((item) => `
    <div class="stage ${escapeHtml(item.status)}">
      <div class="stage-dot"></div>
      <div>
        <strong>${escapeHtml(item.label)}</strong>
        <span>${escapeHtml(item.agent)}</span>
        <p>${escapeHtml(item.summary || item.status)}</p>
      </div>
    </div>
  `).join('') || '<div class="empty">No ASAP timeline yet.</div>';
}

function renderCards(cards) {
  $('roomCards').innerHTML = cards.map((card) => {
    const details = Object.entries(card.details || {})
      .filter(([, value]) => value !== null && value !== undefined && value !== '')
      .map(([key, value]) => `<div><span>${escapeHtml(titleCase(key))}</span><strong>${escapeHtml(value)}</strong></div>`)
      .join('');
    const items = (card.items || []).slice(0, 5).map((item) => `
      <div class="story-item">
        <strong>${escapeHtml(item.claim_id || item.finding_id || item.priority || item.title || item.recommendation || 'item')}</strong>
        <p>${escapeHtml(item.statement || item.recommendation || item.rationale || '')}</p>
      </div>
    `).join('');
    return `
      <article class="story-card ${escapeHtml(card.type || 'event')}">
        <div class="story-head">
          <span>${escapeHtml(card.agent || 'ASAP')}</span>
          <div>${(card.chips || []).map((chip) => `<em>${escapeHtml(chip)}</em>`).join('')}</div>
        </div>
        <h3>${escapeHtml(card.title || 'Workflow event')}</h3>
        <p>${escapeHtml(card.summary || '')}</p>
        ${details ? `<div class="story-details">${details}</div>` : ''}
        ${card.supports?.length ? `<div class="field-block"><span>Supports</span>${renderList(card.supports)}</div>` : ''}
        ${card.does_not_support?.length ? `<div class="field-block"><span>Does not support</span>${renderList(card.does_not_support)}</div>` : ''}
        ${items}
        ${summarizeRawExcerpt(card.raw_excerpt)}
      </article>
    `;
  }).join('') || '<div class="empty">No human-readable room cards captured yet.</div>';
}

function renderEvidence(items) {
  $('evidenceList').innerHTML = items.map((item) => `
    <div class="mini-card">
      <span class="chip">${escapeHtml(item.evidence_id)}</span>
      <strong>${escapeHtml(item.kind || 'evidence')}</strong>
      <p>${escapeHtml(item.observation)}</p>
      <small>Source: ${escapeHtml(item.source)} · Quality: ${escapeHtml(item.source_quality || 'unknown')} · Confidence: ${escapeHtml(item.confidence)}</small>
      <div class="field-block"><span>Supports</span>${renderList(item.supports)}</div>
      <div class="field-block"><span>Does not support</span>${renderList(item.does_not_support)}</div>
      ${summarizeRawExcerpt(item.raw_excerpt)}
    </div>
  `).join('') || '<div class="empty">No evidence cards captured yet.</div>';
}

function renderDossiers(dossiers) {
  if (!dossiers.length) return '';
  return `<div class="review-subsection"><h4>Finding dossiers / false-positive checks</h4>${dossiers.map((dossier) => `
    <div class="mini-card nested">
      <span class="chip">${escapeHtml(dossier.finding_id)}</span>
      <strong>${escapeHtml(dossier.title || dossier.claim || 'Finding dossier')}</strong>
      <p>${escapeHtml(dossier.rationale || '')}</p>
      <small>Status: ${escapeHtml(dossier.status)} · Severity: ${escapeHtml(dossier.severity)} · Confidence: ${escapeHtml(dossier.confidence)}</small>
      <div class="field-block"><span>Evidence</span>${renderList(dossier.evidence_ids)}</div>
      <div class="field-block"><span>Missing evidence</span>${renderList(dossier.missing_evidence)}</div>
      ${(dossier.false_positive_checks || []).map((check) => `
        <div class="check-row ${escapeHtml(check.result)}">
          <strong>${escapeHtml(check.check)} · ${escapeHtml(check.result)}</strong>
          <p>${escapeHtml(check.reason)}</p>
        </div>
      `).join('')}
    </div>
  `).join('')}</div>`;
}

function renderReview(review) {
  const decisions = review.review_decisions || [];
  const dossiers = review.finding_dossiers || [];
  const risk = review.risk_decision;
  const riskHtml = risk ? `<div class="mini-card accent"><strong>Overall risk: ${escapeHtml(risk.overall_risk)}</strong><p>${escapeHtml(risk.rationale)}</p></div>` : '';
  const decisionsHtml = decisions.map((item) => `
    <div class="mini-card">
      <span class="chip">${escapeHtml(item.decision_id)}</span>
      <strong>${escapeHtml(item.finding_id)} · ${escapeHtml(item.outcome)}</strong>
      <p>${escapeHtml(item.rationale)}</p>
      <small>Final: ${escapeHtml(item.final_status)} · ${escapeHtml(item.final_severity)} · ${escapeHtml(item.final_confidence)}</small>
      <div class="field-block"><span>Evidence</span>${renderList(item.evidence_ids)}</div>
      <small>Next: ${escapeHtml(item.next_action)}</small>
    </div>
  `).join('') || '<div class="empty">No review decisions captured yet.</div>';
  $('reviewList').innerHTML = riskHtml + decisionsHtml + renderDossiers(dossiers);
}

function renderRemediation(plan) {
  const items = plan.items || [];
  const notes = plan.notes ? `<p class="notes">${escapeHtml(plan.notes)}</p>` : '';
  $('remediationList').innerHTML = notes + (items.map((item) => `
    <div class="mini-card">
      <span class="chip priority">${escapeHtml(item.priority)}</span>
      <strong>${escapeHtml(item.recommendation)}</strong>
      <p>Owner: ${escapeHtml(item.owner_role)}</p>
      <small>Validate: ${(item.validation_steps || []).map(escapeHtml).join(' · ') || 'not specified'}</small>
    </div>
  `).join('') || '<div class="empty">No remediation plan captured yet.</div>');
}

function renderReport(report) {
  const claims = report.claims || [];
  const path = report.report_path ? `<p class="notes">Report path: <code>${escapeHtml(report.report_path)}</code></p>` : '';
  $('reportList').innerHTML = path + (claims.map((claim) => `
    <div class="mini-card">
      <span class="chip">${escapeHtml(claim.claim_id)}</span>
      <strong>${escapeHtml(claim.finding_id)}</strong>
      <p>${escapeHtml(claim.statement)}</p>
      <small>Evidence: ${(claim.evidence_ids || []).map(escapeHtml).join(', ')}</small>
    </div>
  `).join('') || '<div class="empty">No report claims captured yet.</div>');
}

function renderTraceability(items) {
  $('traceability').innerHTML = items.map((item) => `
    <div class="trace-row">
      <div><span>Evidence</span><strong>${escapeHtml((item.evidence || []).map((e) => e.evidence_id).join(', ') || '—')}</strong></div>
      <div><span>Review</span><strong>${escapeHtml(item.review_decision?.decision_id || item.finding_id || '—')}</strong></div>
      <div><span>Remediation</span><strong>${escapeHtml(item.remediation?.priority || 'Advisory')}</strong></div>
      <div><span>Report</span><strong>${escapeHtml(item.claim_id || '—')}</strong></div>
      <p>${escapeHtml(item.statement || '')}</p>
    </div>
  `).join('') || '<div class="empty">Traceability appears when report claims are captured.</div>';
}

function renderTranscript(items) {
  $('transcript').innerHTML = items.map((item) => {
    const hasCoreMarker = String(item.content || '').includes('ASAP-CORE-EXECUTED');
    const marker = hasCoreMarker ? '<span class="core-marker">ASAP-CORE-EXECUTED</span>' : '';
    const asap = (item.asap || []).map((block) => `
      <div class="asap-block ${hasCoreMarker ? 'core-executed' : ''}">
        <span class="chip">${escapeHtml(block.kind)}</span>
        <strong>${escapeHtml(block.case_id || '')}</strong>
        <p>${escapeHtml(block.summary || `${block.sender || 'unknown'} → ${block.recipient || 'unknown'}`)}</p>
      </div>
    `).join('');
    const raw = state.showRaw ? `<pre>${escapeHtml(item.content || '')}</pre>` : '';
    return `
      <article class="message ${hasCoreMarker ? 'core-executed-message' : ''}">
        <div class="message-head"><strong>${escapeHtml(item.sender || 'unknown')}</strong><span>${marker}${escapeHtml(item.sender_type || '')}</span></div>
        ${asap || '<p class="muted">No ASAP/1 block in this message.</p>'}
        ${raw}
      </article>
    `;
  }).join('') || '<div class="empty">No transcript loaded.</div>';
}

$('refreshRooms').addEventListener('click', () => {
  const params = new URLSearchParams(window.location.search);
  const localSession = params.get('local');
  if (state.mode === 'local') {
    loadRooms();
  } else if (localSession) {
    loadLocalSnapshot(localSession);
  } else {
    loadStaticSnapshot();
  }
});

$('toggleRaw').addEventListener('click', () => {
  state.showRaw = !state.showRaw;
  $('toggleRaw').textContent = state.showRaw ? 'Hide raw text' : 'Show raw text';
  renderTranscript(state.snapshot?.transcript || []);
});

boot().catch((error) => {
  setMode('ERROR', error.message, 'error');
  $('roomList').innerHTML = `<div class="error">${escapeHtml(error.message)}</div>`;
});
