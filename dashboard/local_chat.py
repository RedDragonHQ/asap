"""Local Plan B chatroom for ASAP protocol-compatible demo sessions.

Band remains the primary collaboration substrate. This module provides a
localhost-only fallback chatroom that records Band-like messages and can export
them through the same Case Review Console snapshot builder.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import uuid4

from asap.config import AgentInstanceConfig, load_agent_instances
from asap.transports.band import BandAgentRuntime, BandCaseStore, BandDirectory, BandOutboundMessage
from asap.transports.band_codec import decode_band_messages
from dashboard.case_snapshot import build_case_snapshot, room_list_snapshot, utc_now

DEFAULT_ROLES = ["leader", "evidence_collector", "review_decision", "remediation_advisor", "compliance_reporter"]
MAX_LOCAL_CHAT_HOPS = 40


class LocalChatError(ValueError):
    """Raised when a local chat session request is invalid."""


@dataclass(frozen=True)
class LocalChatStore:
    data_dir: Path
    manifest_path: Path | None = None

    def __post_init__(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)

    def available_instances(self) -> dict[str, AgentInstanceConfig]:
        return {instance.name: instance for instance in load_agent_instances(self.manifest_path)}

    def list_sessions(self) -> list[dict[str, Any]]:
        sessions = [self._read(path) for path in sorted(self.data_dir.glob("*.json"))]
        sessions.sort(key=lambda item: item.get("updated_at") or item.get("created_at") or "", reverse=True)
        return sessions

    def list_rooms(self) -> list[dict[str, Any]]:
        rooms = []
        for session in self.list_sessions():
            rooms.append(
                {
                    "id": f"local:{session['id']}",
                    "title": f"Plan B · {session.get('title') or session['id']}",
                    "task_id": session.get("case_id") or session["id"],
                    "inserted_at": session.get("created_at"),
                    "updated_at": session.get("updated_at"),
                }
            )
        return room_list_snapshot(rooms)

    def create_session(self, *, title: str | None = None, roles: list[str] | None = None) -> dict[str, Any]:
        selected_roles = self._validate_roles(roles or DEFAULT_ROLES)
        now = utc_now()
        session_id = f"LC-{uuid4().hex[:8]}"
        session = {
            "id": session_id,
            "case_id": session_id,
            "title": title or "Local ASAP chatroom",
            "mode": "local_chatroom",
            "roles": selected_roles,
            "created_at": now,
            "updated_at": now,
            "messages": [],
        }
        self._write(session)
        return session

    def get_session(self, session_id: str) -> dict[str, Any]:
        return self._read(self._path(session_id))

    async def append_human_message(self, session_id: str, content: str) -> dict[str, Any]:
        session = self.append_human_message_only(session_id, content)
        return await self.complete_agent_route(session_id, content)

    def append_human_message_only(self, session_id: str, content: str) -> dict[str, Any]:
        if not content.strip():
            raise LocalChatError("Message content is required.")
        session = self.get_session(session_id)
        clean_content = content.strip()
        self._append_message(session, sender="human", sender_type="Human", content=clean_content)
        session["processing"] = True
        session["updated_at"] = utc_now()
        self._write(session)
        return session

    async def complete_agent_route(self, session_id: str, content: str) -> dict[str, Any]:
        session = self.get_session(session_id)
        try:
            await self._run_loaded_agents(session, content.strip())
            session.pop("last_error", None)
        except Exception as exc:  # pragma: no cover - defensive operator UX guard
            session["last_error"] = f"{type(exc).__name__}: {exc}"
            self._append_system_message(session, f"Agent route failed: {type(exc).__name__}: {exc}")
        finally:
            session["processing"] = False
            session["updated_at"] = utc_now()
            self._write(session)
        return session

    def snapshot(self, session_id: str) -> dict[str, Any]:
        session = self.get_session(session_id)
        return self.snapshot_from_session(session)

    def snapshot_from_session(self, session: dict[str, Any]) -> dict[str, Any]:
        room = {
            "id": f"local:{session['id']}",
            "title": f"Plan B · {session.get('title') or session['id']}",
            "task_id": session.get("case_id") or session["id"],
            "inserted_at": session.get("created_at"),
            "updated_at": session.get("updated_at"),
        }
        participants = self._participants(session.get("roles", []))
        return build_case_snapshot(room, participants, session.get("messages", []), mode="local_chatroom")

    def _validate_roles(self, roles: list[str]) -> list[str]:
        available = self.available_instances()
        cleaned: list[str] = []
        for role in roles:
            role = str(role).strip()
            if not role:
                continue
            if role not in available:
                raise LocalChatError(f"Unknown ASAP agent role: {role}")
            if role not in cleaned:
                cleaned.append(role)
        if not cleaned:
            raise LocalChatError("At least one agent role must be selected.")
        return cleaned

    async def _run_loaded_agents(self, session: dict[str, Any], content: str) -> None:
        roles = self._validate_roles(session.get("roles", []))
        instances = self.available_instances()
        directory = BandDirectory.from_instances(list(instances.values()))
        runtimes = {
            role: BandAgentRuntime(instances[role], directory=directory, case_store=BandCaseStore())
            for role in roles
        }

        queue: list[tuple[str, str, str]] = []
        decoded = decode_band_messages(content)
        if decoded:
            for wire in decoded:
                recipient = getattr(wire.model, "recipient", None)
                if recipient in runtimes:
                    queue.append((recipient, content, "human"))
        elif "leader" in runtimes:
            outbounds = await runtimes["leader"].handle_human_start_request(content)
            self._append_outbounds(session, generated_by="leader", outbounds=outbounds, queue=queue, loaded_roles=roles)
        else:
            self._append_system_message(session, "No Leader role is loaded. Select Leader or send an ASAP/1 block addressed to a loaded agent.")

        hops = 0
        while queue and hops < MAX_LOCAL_CHAT_HOPS:
            hops += 1
            recipient, inbound_text, generated_by = queue.pop(0)
            runtime = runtimes.get(recipient)
            if runtime is None:
                self._append_system_message(session, f"Route paused: {recipient} is not loaded in this local chatroom session.")
                continue
            outbounds = await runtime.handle_room_message(inbound_text, sender_handle=generated_by, room_id=session["id"])
            self._append_outbounds(session, generated_by=recipient, outbounds=outbounds, queue=queue, loaded_roles=roles)

        if queue:
            self._append_system_message(session, "Local chatroom stopped processing because the hop limit was reached.")

    def _append_outbounds(
        self,
        session: dict[str, Any],
        *,
        generated_by: str,
        outbounds: list[BandOutboundMessage],
        queue: list[tuple[str, str, str]],
        loaded_roles: list[str],
    ) -> None:
        for outbound in outbounds:
            content = f"ASAP-CORE-EXECUTED runtime_agent={generated_by} tool=local_chatroom\n\n{outbound.text}"
            sender = self._sender_from_content(content) or generated_by
            self._append_message(session, sender=sender, sender_type="Agent", content=content, recipient=outbound.recipient)
            if outbound.recipient in loaded_roles and outbound.recipient != generated_by:
                queue.append((outbound.recipient, content, sender))
            elif outbound.recipient not in {"human", generated_by}:
                self._append_system_message(session, f"Route paused: {outbound.recipient} is not loaded in this local chatroom session.")

    def _sender_from_content(self, content: str) -> str | None:
        decoded = decode_band_messages(content)
        if not decoded:
            return None
        payload = decoded[0].payload
        sender = payload.get("sender") or payload.get("requested_by") or payload.get("decided_by")
        return str(sender) if sender else None

    def _append_system_message(self, session: dict[str, Any], content: str) -> None:
        self._append_message(session, sender="local_chatroom", sender_type="System", content=content)

    def _append_message(
        self,
        session: dict[str, Any],
        *,
        sender: str,
        sender_type: str,
        content: str,
        recipient: str | None = None,
    ) -> None:
        now = utc_now()
        session.setdefault("messages", []).append(
            {
                "id": f"MSG-{uuid4().hex[:8]}",
                "content": content,
                "message_type": "local_chat",
                "sender_id": sender,
                "sender_name": sender,
                "sender_type": sender_type,
                "recipient": recipient,
                "inserted_at": now,
                "updated_at": now,
                "metadata": {"source": "local_chatroom"},
            }
        )

    def _participants(self, roles: list[str]) -> list[dict[str, Any]]:
        instances = self.available_instances()
        participants = [
            {
                "id": "human",
                "name": "Human Operator",
                "handle": "@human",
                "type": "Human",
                "role": "operator",
                "status": "active",
            }
        ]
        for role in roles:
            instance = instances.get(role)
            participants.append(
                {
                    "id": role,
                    "name": role,
                    "handle": instance.handle if instance else role,
                    "type": "Agent",
                    "role": instance.agent_class if instance else role,
                    "status": "loaded",
                }
            )
        return participants

    def _path(self, session_id: str) -> Path:
        if not re.fullmatch(r"LC-[a-f0-9]{8}", session_id):
            raise LocalChatError("Invalid local chat session id.")
        return self.data_dir / f"{session_id}.json"

    def _read(self, path_or_session_id: Path | str) -> dict[str, Any]:
        path = self._path(path_or_session_id) if isinstance(path_or_session_id, str) else path_or_session_id
        if not path.exists():
            raise LocalChatError("Local chat session not found.")
        return json.loads(path.read_text(encoding="utf-8"))

    def _write(self, session: dict[str, Any]) -> None:
        self._path(session["id"]).write_text(json.dumps(session, ensure_ascii=False, indent=2), encoding="utf-8")
