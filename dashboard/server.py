#!/usr/bin/env python3
"""Local read-only ASAP dashboard server.

This server is intentionally GET-only. It reads Band rooms through the Leader's
Band REST credentials and serves a local dashboard; it never creates rooms,
sends messages, starts cases, calls DeepSeek, or invokes security tools.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import mimetypes
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from dashboard.agent_roster import build_agent_roster
from dashboard.band_readonly import BandReadOnlyClient, BandReadOnlyError
from dashboard.case_snapshot import build_case_snapshot, room_list_snapshot

DASHBOARD_ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = DASHBOARD_ROOT.parent


class DashboardServer(ThreadingHTTPServer):
    def __init__(self, server_address: tuple[str, int], handler_class: type[BaseHTTPRequestHandler], *, manifest: str | None = None):
        super().__init__(server_address, handler_class)
        self.manifest = Path(manifest) if manifest else None


class DashboardHandler(BaseHTTPRequestHandler):
    server: DashboardServer

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002 - BaseHTTPRequestHandler API
        print(f"{self.address_string()} - {format % args}")

    def do_POST(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler API
        self._send_json(
            HTTPStatus.METHOD_NOT_ALLOWED,
            {
                "error": "Dashboard is read-only. POST/write operations are intentionally disabled.",
                "allowed_methods": ["GET"],
            },
        )

    def do_PUT(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler API
        self.do_POST()

    def do_DELETE(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler API
        self.do_POST()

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
                "mode": "local_readonly",
                "write_operations_enabled": False,
                "safety": "GET-only dashboard: reads Band transcripts, cannot trigger agents.",
            }
        )
        self._send_json(HTTPStatus.OK, status)

    def _handle_agents(self) -> None:
        self._send_json(
            HTTPStatus.OK,
            {"agents": build_agent_roster(self.server.manifest), "read_only": True},
        )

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
        page_size = _int_param(query, "page_size", 100)

        async def load() -> dict[str, object]:
            client = self._client()
            room, participants, messages = await client.room_snapshot(chat_id, page_size=page_size)
            return build_case_snapshot(room, participants, messages, mode="local_readonly")

        body = json.dumps(asyncio.run(load()), ensure_ascii=False, indent=2).encode("utf-8")
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        if force_download:
            safe_name = chat_id.replace("/", "_")
            self.send_header("Content-Disposition", f'attachment; filename="asap-{safe_name}.json"')
        self.end_headers()
        self.wfile.write(body)

    def _serve_static(self, path: str) -> None:
        if path in {"", "/"}:
            path = "/index.html"
        relative = path.lstrip("/")
        candidate = (DASHBOARD_ROOT / relative).resolve()
        if not str(candidate).startswith(str(DASHBOARD_ROOT.resolve())) or not candidate.is_file():
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})
            return
        content = candidate.read_bytes()
        mime_type = mimetypes.guess_type(candidate.name)[0] or "application/octet-stream"
        if candidate.suffix == ".js":
            mime_type = "text/javascript"
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", f"{mime_type}; charset=utf-8" if mime_type.startswith("text/") else mime_type)
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def _send_json(self, status: HTTPStatus, payload: dict[str, object]) -> None:
        body = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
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
    print("Mode: local read-only. GET-only; no Band writes, no DeepSeek calls, no scanner calls.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping dashboard server.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
