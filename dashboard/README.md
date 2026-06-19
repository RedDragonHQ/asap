# ASAP Case Review Console

`dashboard/` implements ASAP's Case Review Console frontend. It is the product surface for reviewing Band-native case state, governed evidence, review decisions, remediation, report claims, transcript proof, and traceability. It also converts raw ASAP/1 room messages into human-readable story cards so viewers can understand the workflow without reading JSON.

It has three local/demo surfaces:

1. **Local private dashboard** — reads real Band rooms through localhost using read-only REST calls.
2. **Plan B local chatroom** — localhost-only fallback room that runs selected ASAP AgentCore roles and emits Case Review Console-compatible snapshots.
3. **Static demo export** — reads `data/demo-case.json` only, safe for public demo pages/screenshots.

The public demo must use the static/snapshot mode. Do not expose the live localhost dashboard, Plan B write endpoints, or Band credentials publicly.

## Local read-only mode

```bash
cd /home/kali/pro1/bandai
PYTHONPATH=/home/kali/pro1/bandai .venv/bin/python dashboard/server.py --port 8765
```

Open:

```text
http://127.0.0.1:8765/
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

## Plan B local chatroom

```bash
cd /home/kali/pro1/bandai
ASAP_LLM_MODE=mock ASAP_TOOL_MODE=mock PYTHONPATH=/home/kali/pro1/bandai .venv/bin/python dashboard/server.py --port 8765
```

Open:

```text
http://127.0.0.1:8765/chatroom.html
```

The chatroom lets you select loaded ASAP roles, send a human start request, and store a local session under:

```text
dashboard/data/local-sessions/
```

A Plan B session can be loaded in the normal Case Review Console:

```text
http://127.0.0.1:8765/index.html?local=<session_id>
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

## Static demo mode

```bash
cd /home/kali/pro1/bandai/dashboard
python3 -m http.server 8765
```

Open:

```text
http://127.0.0.1:8765/?static=1
```

This loads only:

```text
data/demo-case.json
```

## Refresh static snapshot from Band

Use this locally after recording or preparing a clean Band room:

```bash
cd /home/kali/pro1/bandai
PYTHONPATH=/home/kali/pro1/bandai .venv/bin/python dashboard/refresh_snapshot.py --list-rooms
PYTHONPATH=/home/kali/pro1/bandai .venv/bin/python dashboard/refresh_snapshot.py --chat-id <room_id> --out dashboard/data/demo-case.json
```

`refresh_snapshot.py` is read-only: it reads Band room metadata, participants, and messages, then decodes ASAP/1 blocks into a safe JSON snapshot.

## Safety boundary

- Internal dashboard: localhost, read-only Band REST, useful for us.
- Plan B chatroom: localhost-only POST endpoints, useful for private recording/interviews.
- Public demo: static snapshot only.
- Never put Band API keys or live action endpoints in browser code.
- Never expose live Band/DeepSeek/Kali tooling or Plan B write endpoints to public judges or the internet.
