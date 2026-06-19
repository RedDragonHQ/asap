# ASAP Case Review Console

`dashboard/` implements ASAP's Case Review Console frontend. It is the product surface for reviewing Band-native case state, governed evidence, review decisions, remediation, report claims, transcript proof, and traceability. It also converts raw ASAP/1 room messages into human-readable story cards so viewers can understand the workflow without reading JSON.

The same `dashboard/index.html` serves two modes depending on URL params:

- `?static=1` → **Demo** — loads `data/demo-case.json` only; safe for public submission pages.
- no params → **Live Dashboard** — reads real Band rooms through localhost via the dashboard server's read-only REST.

Two private gated surfaces are reachable only when their respective `dashboard/ui-config.js` flag is `true`:

- **Live Dashboard** (`dashboard/index.html`, no params) — gated by `showLiveDashboardEntry`; default-routes to `dashboard/live-dashboard.html` gate page.
- **Operator Room** / Plan B local chatroom (`dashboard/chatroom.html`) — gated by `showRealChatroomEntry`; default-routes to `dashboard/operator-room.html` gate page.

The public demo must keep both flags `false`. The static demo never reads Band; the gates expose no POST endpoints, no Band writes, no DeepSeek calls, and no Kali tooling.

## Local read-only mode (Live Dashboard + Operator Room)

```bash
cd /home/kali/pro1/bandai
PYTHONPATH=/home/kali/pro1/bandai .venv/bin/python dashboard/server.py --port 8765
```

The server hosts the whole `bandai/` surface through a strict allowlist. Allowed prefixes: `dashboard/`, `demo/`, `submission/`. Allowed root files: `index.html`, `introduction.html`, `README.md`. Everything else (`.env`, `.git/`, `asap/`, `archive/`, dotfiles, `.py`) returns 404.

Open:

```text
http://127.0.0.1:8765/                              # Home (redirects to demo landing)
http://127.0.0.1:8765/introduction.html             # README.md rendered via dashboard/vendor/marked.min.js
http://127.0.0.1:8765/dashboard/index.html?static=1 # Demo (static Case Review Console)
http://127.0.0.1:8765/dashboard/index.html          # Live Dashboard (real Band rooms)
http://127.0.0.1:8765/dashboard/chatroom.html       # Operator Room (Plan B local chatroom)
```

The dashboard reader exposes GET endpoints:

```text
GET /api/health
GET /api/agents
GET /api/rooms
GET /api/rooms/{chat_id}
GET /api/snapshot/{chat_id}
```

These read Band rooms and local snapshots only. They cannot send Band messages, expose Band credentials, or give the browser raw tool access. Governed nmap evidence appears only after the Evidence AgentCore has produced EvidenceCards.

## Plan B local chatroom (Operator Room)

The same server hosts the Plan B local chatroom at `/dashboard/chatroom.html`. After flipping `showRealChatroomEntry: true` in `ui-config.js`, the Operator Room nav link routes there. The chatroom lets you select loaded ASAP roles, send a human start request, and store a local session under `dashboard/data/local-sessions/`. A Plan B session can be loaded in the normal Case Review Console:

```text
http://127.0.0.1:8765/dashboard/index.html?local=<session_id>
```

Plan B write endpoints are localhost-only:

```text
POST /api/local-chat/sessions
POST /api/local-chat/sessions/{session_id}/messages
```

Boundary:

- It is for private recording/interviews, not public hosting.
- It runs ASAP AgentCore roles locally and records ASAP/1-compatible messages.
- It does not write to Band.
- It does not expose arbitrary raw commands or raw nmap flags.
- Use `ASAP_LLM_MODE=mock ASAP_TOOL_MODE=mock` for safe deterministic demos unless explicitly testing LLM/local tool behavior.

## Static demo mode (public submission)

```bash
cd /home/kali/pro1/bandai
python3 -m http.server 8766
```

Open `http://127.0.0.1:8766/dashboard/index.html?static=1`. This loads only `data/demo-case.json` and never calls `/api/...`. With both `ui-config.js` flags at `false`, the Live Dashboard and Operator Room nav items route to their safe gate pages.

## Refresh static snapshot from Band

Use this locally after recording or preparing a clean Band room:

```bash
cd /home/kali/pro1/bandai
PYTHONPATH=/home/kali/pro1/bandai .venv/bin/python dashboard/refresh_snapshot.py --list-rooms
PYTHONPATH=/home/kali/pro1/bandai .venv/bin/python dashboard/refresh_snapshot.py --chat-id <room_id> --out dashboard/data/demo-case.json
```

`refresh_snapshot.py` is read-only: it reads Band room metadata, participants, and messages, then decodes ASAP/1 blocks into a safe JSON snapshot.

## UI runtime config (`ui-config.js`)

```js
window.ASAP_UI_CONFIG = {
  defaultTheme: 'dark',
  enableThemeToggle: true,
  showRealChatroomEntry: false,    // Operator Room → chatroom.html when true
  showLiveDashboardEntry: false,   // Live Dashboard → dashboard/index.html when true
};
```

Both flags default to `false` for safe public submission. Flip to `true` only for private local recording / operator use. `ui-shell.js` also auto-syncs the topbar `aria-current` highlight based on URL + `static=1` query.

## Safety boundary

- Internal dashboard: localhost, read-only Band REST, useful for us.
- Plan B chatroom: localhost-only POST endpoints, useful for private recording/interviews.
- Public demo: static snapshot only, both gate flags `false`.
- Never put Band API keys or live action endpoints in browser code.
- Never expose live Band/DeepSeek/Kali tooling or Plan B write endpoints to public judges or the internet.
