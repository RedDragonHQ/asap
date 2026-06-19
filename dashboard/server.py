#!/usr/bin/env python3
"""Local ASAP dashboard server.

Default dashboard endpoints are read-only and only parse Band/local snapshots.
Plan B local chatroom endpoints are explicitly localhost-only POST endpoints for
private recording/interview sessions; they run the same ASAP AgentCore protocol
and can export snapshots into the Case Review Console.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import mimetypes
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from dashboard.agent_roster import build_agent_roster
from dashboard.band_readonly import BandReadOnlyClient, BandReadOnlyError
from dashboard.case_snapshot import build_case_snapshot, room_list_snapshot
from dashboard.local_chat import DEFAULT_ROLES, LocalChatError, LocalChatStore

DASHBOARD_ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = DASHBOARD_ROOT.parent


class DashboardServer(ThreadingHTTPServer):
    def __init__(self, server_address: tuple[str, int], handler_class: type[BaseHTTPRequestHandler], *, manifest: str | None = None):
        super().__init__(server_address, handler_class)
        self.manifest = Path(manifest) if manifest else None
        self.local_chat = LocalChatStore(DASHBOARD_ROOT / "data" / "local-sessions", manifest_path=self.manifest)


class DashboardHandler(BaseHTTPRequestHandler):
    server: DashboardServer

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002 - BaseHTTPRequestHandler API
        print(f"{self.address_string()} - {format % args}")

    def do_POST(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler API
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        try:
            if not self._is_local_request():
                self._send_json(HTTPStatus.FORBIDDEN, {"error": "Local chatroom writes are localhost-only."})
                return
            if path == "/api/local-chat/sessions":
                self._handle_local_chat_create()
            elif path.startswith("/api/local-chat/sessions/") and path.endswith("/messages"):
                session_id = path.removeprefix("/api/local-chat/sessions/").removesuffix("/messages").strip("/")
                self._handle_local_chat_message(session_id)
            else:
                self._send_json(
                    HTTPStatus.METHOD_NOT_ALLOWED,
                    {
                        "error": "Write operations are limited to localhost Plan B local chatroom endpoints.",
                        "allowed_post_paths": [
                            "/api/local-chat/sessions",
                            "/api/local-chat/sessions/{session_id}/messages",
                        ],
                    },
                )
        except LocalChatError as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc), "mode": "local_chatroom"})
        except Exception as exc:  # pragma: no cover - defensive UI server guard
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": f"{type(exc).__name__}: {exc}", "mode": "local_chatroom"})

    def do_PUT(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler API
        self._send_json(HTTPStatus.METHOD_NOT_ALLOWED, {"error": "PUT is not supported."})

    def do_DELETE(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler API
        self._send_json(HTTPStatus.METHOD_NOT_ALLOWED, {"error": "DELETE is not supported."})

    def do_GET(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler API
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        query = parse_qs(parsed.query)
        try:
            if path == "/api/health":
                self._handle_health()
            elif path == "/api/agents":
                self._handle_agents()
            elif path == "/api/rooms":
                self._handle_rooms(query)
            elif path.startswith("/api/rooms/"):
                chat_id = path.removeprefix("/api/rooms/").strip("/")
                self._handle_room(chat_id, query)
            elif path == "/api/local-chat/agents":
                self._handle_local_chat_agents()
            elif path == "/api/local-chat/sessions":
                self._handle_local_chat_sessions()
            elif path.startswith("/api/local-chat/sessions/") and path.endswith("/snapshot"):
                session_id = path.removeprefix("/api/local-chat/sessions/").removesuffix("/snapshot").strip("/")
                self._handle_local_chat_snapshot(session_id)
            elif path.startswith("/api/local-chat/sessions/"):
                session_id = path.removeprefix("/api/local-chat/sessions/").strip("/")
                self._handle_local_chat_session(session_id)
            elif path.startswith("/api/snapshot/"):
                chat_id = path.removeprefix("/api/snapshot/").strip("/")
                self._handle_room(chat_id, query, force_download=True)
            else:
                self._serve_static(path)
        except BandReadOnlyError as exc:
            self._send_json(HTTPStatus.BAD_GATEWAY, {"error": str(exc), "read_only": True})
        except Exception as exc:  # pragma: no cover - defensive UI server guard
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": f"{type(exc).__name__}: {exc}", "read_only": True})

    def _client(self) -> BandReadOnlyClient:
        return BandReadOnlyClient(manifest_path=self.server.manifest)

    def _handle_health(self) -> None:
        client = self._client()
        status = client.credential_status()
        status.update(
            {
                "ok": bool(status["reader_key_present"]),
                "band_reader_available": bool(status["reader_key_present"]),
                "local_chatroom_available": True,
                "mode": "local_readonly_plus_chatroom",
                "write_operations_enabled": "local_chatroom_only",
                "safety": "Dashboard reads Band/local transcripts. Plan B chatroom writes are localhost-only and run ASAP AgentCore, not raw tools.",
            }
        )
        self._send_json(HTTPStatus.OK, status)

    def _handle_agents(self) -> None:
        self._send_json(
            HTTPStatus.OK,
            {"agents": build_agent_roster(self.server.manifest), "read_only": True},
        )

    def _handle_local_chat_agents(self) -> None:
        roles = []
        roster_by_name = {agent["name"]: agent for agent in build_agent_roster(self.server.manifest)}
        for name, instance in self.server.local_chat.available_instances().items():
            agent = roster_by_name.get(name, {})
            roles.append(
                {
                    "name": name,
                    "handle": instance.handle,
                    "agent_class": instance.agent_class,
                    "description": agent.get("description") or name,
                    "default": name in DEFAULT_ROLES,
                    "capabilities": agent.get("capabilities", []),
                }
            )
        self._send_json(HTTPStatus.OK, {"roles": roles, "mode": "local_chatroom", "localhost_only": True})

    def _handle_local_chat_sessions(self) -> None:
        sessions = self.server.local_chat.list_sessions()
        summaries = [
            {
                "id": session["id"],
                "case_id": session.get("case_id"),
                "title": session.get("title"),
                "mode": session.get("mode"),
                "roles": session.get("roles", []),
                "created_at": session.get("created_at"),
                "updated_at": session.get("updated_at"),
                "message_count": len(session.get("messages", [])),
            }
            for session in sessions
        ]
        self._send_json(HTTPStatus.OK, {"sessions": summaries, "rooms": self.server.local_chat.list_rooms(), "mode": "local_chatroom"})

    def _handle_local_chat_session(self, session_id: str) -> None:
        self._send_json(HTTPStatus.OK, {"session": self.server.local_chat.get_session(session_id), "mode": "local_chatroom"})

    def _handle_local_chat_snapshot(self, session_id: str) -> None:
        self._send_json(HTTPStatus.OK, self.server.local_chat.snapshot(session_id))

    def _handle_local_chat_create(self) -> None:
        payload = self._read_json_body()
        roles = payload.get("roles") if isinstance(payload.get("roles"), list) else None
        title = str(payload.get("title") or "Local ASAP chatroom")
        session = self.server.local_chat.create_session(title=title, roles=roles)
        self._send_json(HTTPStatus.CREATED, {"session": session, "snapshot": self.server.local_chat.snapshot_from_session(session), "mode": "local_chatroom"})

    def _handle_local_chat_message(self, session_id: str) -> None:
        payload = self._read_json_body()
        content = str(payload.get("content") or "")
        session = self.server.local_chat.append_human_message_only(session_id, content)
        threading.Thread(
            target=self._complete_local_chat_route,
            args=(session_id, content),
            daemon=True,
        ).start()
        self._send_json(HTTPStatus.ACCEPTED, {"session": session, "snapshot": self.server.local_chat.snapshot_from_session(session), "mode": "local_chatroom", "processing": True})

    def _complete_local_chat_route(self, session_id: str, content: str) -> None:
        asyncio.run(self.server.local_chat.complete_agent_route(session_id, content))

    def _handle_rooms(self, query: dict[str, list[str]]) -> None:
        page_size = _int_param(query, "page_size", 20)
        page = _int_param(query, "page", 1)

        async def load() -> list[dict[str, object]]:
            client = self._client()
            rooms = await client.list_rooms(page=page, page_size=page_size)
            return room_list_snapshot(rooms)

        self._send_json(HTTPStatus.OK, {"rooms": asyncio.run(load()), "read_only": True})

    def _handle_room(self, chat_id: str, query: dict[str, list[str]], *, force_download: bool = False) -> None:
        if not chat_id:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Missing chat id."})
            return
        if chat_id.startswith("local:"):
            session_id = chat_id.removeprefix("local:")
            snapshot = self.server.local_chat.snapshot(session_id)
            if force_download:
                self._send_json_download(snapshot, filename=f"asap-local-{session_id}.json")
            else:
                self._send_json(HTTPStatus.OK, snapshot)
            return
        page_size = _int_param(query, "page_size", 100)

        async def load() -> dict[str, object]:
            client = self._client()
            room, participants, messages = await client.room_snapshot(chat_id, page_size=page_size)
            return build_case_snapshot(room, participants, messages, mode="local_readonly")

        payload = asyncio.run(load())
        if force_download:
            safe_name = chat_id.replace("/", "_")
            self._send_json_download(payload, filename=f"asap-{safe_name}.json")
        else:
            self._send_json(HTTPStatus.OK, payload)

    _STATIC_ALLOWED_FILES = frozenset({"index.html", "introduction.html", "README.md"})
    _STATIC_ALLOWED_PREFIXES = ("dashboard/", "demo/", "submission/")

    def _serve_static(self, path: str) -> None:
        if path in {"", "/"}:
            path = "/index.html"
        relative = path.lstrip("/")
        if any(part.startswith(".") for part in relative.split("/") if part):
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})
            return
        if relative.endswith(".py"):
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})
            return
        allowed = (
            relative in self._STATIC_ALLOWED_FILES
            or any(relative.startswith(prefix) for prefix in self._STATIC_ALLOWED_PREFIXES)
        )
        if not allowed:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})
            return
        candidate = (PROJECT_ROOT / relative).resolve()
        project_root = PROJECT_ROOT.resolve()
        try:
            candidate.relative_to(project_root)
        except ValueError:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})
            return
        if not candidate.is_file():
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})
            return
        self._write_file(candidate)

    def _write_file(self, candidate: Path) -> None:
        content = candidate.read_bytes()
        mime_type = mimetypes.guess_type(candidate.name)[0] or "application/octet-stream"
        if candidate.suffix == ".js":
            mime_type = "text/javascript"
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", f"{mime_type}; charset=utf-8" if mime_type.startswith("text/") else mime_type)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def _read_json_body(self) -> dict[str, object]:
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length <= 0:
            return {}
        raw = self.rfile.read(length)
        try:
            payload = json.loads(raw.decode("utf-8"))
        except json.JSONDecodeError as exc:
            raise LocalChatError("Request body must be valid JSON.") from exc
        if not isinstance(payload, dict):
            raise LocalChatError("Request body must be a JSON object.")
        return payload

    def _is_local_request(self) -> bool:
        host, _port = self.client_address
        return host in {"127.0.0.1", "::1", "localhost"}

    def _send_json(self, status: HTTPStatus, payload: object) -> None:
        body = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_json_download(self, payload: object, *, filename: str) -> None:
        body = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.end_headers()
        self.wfile.write(body)


def _int_param(query: dict[str, list[str]], name: str, default: int) -> int:
    raw = (query.get(name) or [str(default)])[0]
    try:
        return max(1, int(raw))
    except ValueError:
        return default


def main() -> None:
    parser = argparse.ArgumentParser(description="Run local read-only ASAP dashboard")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--manifest", help="Optional ASAP agent manifest path")
    args = parser.parse_args()

    server = DashboardServer((args.host, args.port), DashboardHandler, manifest=args.manifest)
    print(f"ASAP dashboard: http://{args.host}:{args.port}/")
    print(f"ASAP local chatroom: http://{args.host}:{args.port}/chatroom.html")
    print("Mode: local read-only dashboard plus localhost-only Plan B chatroom. Public/static mode remains read-only.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping dashboard server.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
