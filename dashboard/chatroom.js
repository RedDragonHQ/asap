const chatState = {
  roles: [],
  sessions: [],
  session: null,
  snapshot: null,
};

const $ = (id) => document.getElementById(id);
const POLL_INTERVAL_MS = 1200;
const MAX_POLL_ATTEMPTS = 120;

function escapeHtml(value) {
  return String(value ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#039;');
}

async function fetchJson(url, options = {}) {
  const response = await fetch(url, { cache: 'no-store', ...options });
  if (!response.ok) {
    let detail = `${response.status} ${response.statusText}`;
    try {
      const payload = await response.json();
      detail = payload.error || detail;
    } catch (_) {}
    throw new Error(detail);
  }
  return response.json();
}

async function postJson(url, payload) {
  return fetchJson(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
}

async function bootChatroom() {
  await loadRoles();
  await loadSessions();
  $('newSession').addEventListener('click', createSession);
  $('refreshSessions').addEventListener('click', loadSessions);
  $('messageForm').addEventListener('submit', sendMessage);
}

async function loadRoles() {
  try {
    const payload = await fetchJson('/api/local-chat/agents');
    chatState.roles = payload.roles || [];
    renderRoles();
  } catch (error) {
    $('roleList').innerHTML = `<div class="error">Could not load roles: ${escapeHtml(error.message)}</div>`;
  }
}

async function loadSessions() {
  try {
    const payload = await fetchJson('/api/local-chat/sessions');
    chatState.sessions = payload.sessions || [];
    renderSessions();
  } catch (error) {
    $('sessionList').innerHTML = `<div class="error">Could not load sessions: ${escapeHtml(error.message)}</div>`;
  }
}

function renderRoles() {
  if (!chatState.roles.length) {
    $('roleList').innerHTML = '<div class="empty">No ASAP roles available.</div>';
    return;
  }
  $('roleList').innerHTML = chatState.roles.map((role) => `
    <label class="role-option">
      <input type="checkbox" value="${escapeHtml(role.name)}" ${role.default ? 'checked' : ''} />
      <span>
        <strong>${escapeHtml(role.handle || role.name)}</strong>
        <em>${escapeHtml(role.agent_class || role.name)}</em>
        <small>${escapeHtml(role.description || '')}</small>
      </span>
    </label>
  `).join('');
}

function selectedRoles() {
  return [...document.querySelectorAll('#roleList input[type="checkbox"]:checked')].map((input) => input.value);
}

function renderSessions() {
  if (!chatState.sessions.length) {
    $('sessionList').innerHTML = '<div class="empty">No local sessions yet.</div>';
    return;
  }
  $('sessionList').innerHTML = chatState.sessions.map((session) => `
    <button class="room-item" data-session-id="${escapeHtml(session.id)}" type="button">
      <span class="room-title">${escapeHtml(session.title || session.id)}</span>
      <span class="room-meta">${escapeHtml(session.case_id || session.id)} · ${session.message_count ?? (session.messages || []).length} messages</span>
    </button>
  `).join('');
  [...document.querySelectorAll('#sessionList .room-item')].forEach((button) => {
    button.addEventListener('click', () => loadSession(button.dataset.sessionId));
  });
}

async function createSession() {
  const title = $('sessionTitle').value || 'ASAP local review';
  const roles = selectedRoles();
  try {
    const payload = await postJson('/api/local-chat/sessions', { title, roles });
    setSession(payload.session, payload.snapshot);
    await loadSessions();
  } catch (error) {
    renderSystemError(error.message);
  }
}

async function loadSession(sessionId) {
  try {
    const sessionPayload = await fetchJson(`/api/local-chat/sessions/${encodeURIComponent(sessionId)}`);
    const snapshot = await fetchJson(`/api/local-chat/sessions/${encodeURIComponent(sessionId)}/snapshot`);
    setSession(sessionPayload.session, snapshot);
  } catch (error) {
    renderSystemError(error.message);
  }
}

async function sendMessage(event) {
  event.preventDefault();
  if (!chatState.session) {
    await createSession();
  }
  const content = $('messageInput').value.trim();
  if (!content || !chatState.session) return;

  const existingMessages = chatState.session.messages || [];
  $('messageInput').value = '';
  renderMessages([
    ...existingMessages,
    {
      id: 'pending-human-message',
      content,
      sender_id: 'human',
      sender_name: 'Human Operator',
      sender_type: 'Human',
    },
    {
      id: 'pending-agent-route',
      content: 'Processing local AgentCore route in the background. This transcript will refresh automatically.',
      sender_id: 'operator_room',
      sender_name: 'Operator Room',
      sender_type: 'System',
    },
  ]);

  try {
    const payload = await postJson(`/api/local-chat/sessions/${encodeURIComponent(chatState.session.id)}/messages`, { content });
    setSession(payload.session, payload.snapshot);
    await loadSessions();
    pollSessionUntilIdle(chatState.session.id);
  } catch (error) {
    renderSystemError(error.message);
  }
}

function setSession(session, snapshot) {
  chatState.session = session;
  chatState.snapshot = snapshot;
  $('activeSession').textContent = session?.id || '—';
  const status = session?.processing ? ' · processing…' : '';
  $('sessionMeta').textContent = session ? `${session.title || 'Untitled'} · roles: ${(session.roles || []).join(', ')}${status}` : 'No session';
  $('consoleLink').href = session ? `index.html?local=${encodeURIComponent(session.id)}` : 'index.html';
  renderMessages(session?.messages || []);
  renderSnapshotPreview(snapshot);
}

function renderMessages(messages) {
  if (!messages.length) {
    $('chatMessages').innerHTML = '<div class="empty">No messages yet. Send a human start request to begin.</div>';
    return;
  }
  $('chatMessages').innerHTML = messages.map((message) => {
    const raw = String(message.content || '');
    const compact = raw.length > 1200 ? `${raw.slice(0, 1200)}…` : raw;
    const isHuman = message.sender_type === 'Human';
    return `
      <article class="chat-message ${isHuman ? 'human-message' : 'agent-message'}">
        <div class="story-head">
          <span>${escapeHtml(message.sender_name || message.sender_id || 'unknown')}</span>
          <div>${message.recipient ? `<em>to ${escapeHtml(message.recipient)}</em>` : ''}<em>${escapeHtml(message.sender_type || 'message')}</em></div>
        </div>
        <pre>${escapeHtml(compact)}</pre>
      </article>
    `;
  }).join('');
  $('chatMessages').scrollTop = $('chatMessages').scrollHeight;
}

async function pollSessionUntilIdle(sessionId, attempt = 0) {
  if (!sessionId || attempt >= MAX_POLL_ATTEMPTS) return;
  await new Promise((resolve) => setTimeout(resolve, POLL_INTERVAL_MS));
  try {
    const sessionPayload = await fetchJson(`/api/local-chat/sessions/${encodeURIComponent(sessionId)}`);
    const snapshot = await fetchJson(`/api/local-chat/sessions/${encodeURIComponent(sessionId)}/snapshot`);
    setSession(sessionPayload.session, snapshot);
    await loadSessions();
    if (sessionPayload.session?.processing) {
      pollSessionUntilIdle(sessionId, attempt + 1);
    }
  } catch (error) {
    renderSystemError(error.message);
  }
}

function renderSnapshotPreview(snapshot) {
  if (!snapshot) {
    $('snapshotPreview').textContent = 'No snapshot yet.';
    return;
  }
  const preview = {
    mode: snapshot.mode,
    case: snapshot.case,
    timeline: snapshot.timeline,
    evidence_count: snapshot.evidence?.length || 0,
    review_decision_count: snapshot.review?.review_decisions?.length || 0,
    report_claim_count: snapshot.report?.claims?.length || 0,
    card_count: snapshot.cards?.length || 0,
  };
  $('snapshotPreview').textContent = JSON.stringify(preview, null, 2);
}

function renderSystemError(message) {
  const current = $('chatMessages').innerHTML;
  $('chatMessages').innerHTML = `${current}<div class="error">${escapeHtml(message)}</div>`;
}

bootChatroom();
