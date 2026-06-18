# ASAP Case Review Console

`dashboard/` implements ASAP's Case Review Console frontend. It is the product surface for reviewing Band-native case state, governed evidence, review decisions, remediation, report claims, transcript proof, and traceability. It also converts raw ASAP/1 room messages into human-readable story cards so viewers can understand the workflow without reading JSON.

It has two surfaces that share the same UI:

1. **Local private dashboard** — reads real Band rooms through localhost using read-only REST calls.
2. **Static demo export** — reads `data/demo-case.json` only, safe for public demo pages/screenshots.

The public demo must use the static/snapshot mode. Do not expose the live localhost dashboard or Band credentials publicly.

## Local read-only mode

```bash
cd /home/kali/pro1/bandai
PYTHONPATH=/home/kali/pro1/bandai .venv/bin/python dashboard/server.py --port 8765
```

Open:

```text
http://127.0.0.1:8765/
```

The server exposes only GET endpoints:

```text
GET /api/health
GET /api/agents
GET /api/rooms
GET /api/rooms/{chat_id}
GET /api/snapshot/{chat_id}
```

It intentionally has no POST endpoints and cannot create rooms, send Band messages, start cases, call DeepSeek, run nmap, or invoke any security tools. Governed nmap evidence appears only after the Evidence AgentCore has produced EvidenceCards. Local room-control ideas are tracked as a future mode; the current required mode is read-only room parsing plus dynamic agent roster.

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
- Public demo: static snapshot only.
- Never put Band API keys or live action endpoints in browser code.
- Never expose live Band/DeepSeek/Kali tooling to public judges or the internet.
