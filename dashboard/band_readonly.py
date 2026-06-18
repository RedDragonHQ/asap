"""Read-only Band REST helpers for the local ASAP dashboard."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from asap.config import BAND_REST_URL, AgentInstanceConfig, get_instance, load_agent_instances


def drop_unsupported_proxy_env() -> None:
    """Remove proxy env vars with schemes httpx rejects.

    The local shell may define values such as ``socks://127.0.0.1:7890``.
    httpx accepts explicit ``socks5://`` only when SOCKS support is installed,
    and the dashboard does not need the unsupported proxy value to read Band.
    """

    for key in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
        value = os.environ.get(key, "")
        if value.lower().startswith("socks://"):
            os.environ.pop(key, None)


class BandReadOnlyError(RuntimeError):
    """Raised when the dashboard cannot read Band state."""


class BandReadOnlyClient:
    """Small wrapper around thenvoi_rest's read-only chat endpoints."""

    def __init__(self, *, manifest_path: Path | None = None, agent_name: str = "leader") -> None:
        self.manifest_path = manifest_path
        self.agent_name = agent_name
        self.instance = self._load_instance(agent_name, manifest_path)
        self.client: Any | None = None

    def _load_instance(self, agent_name: str, manifest_path: Path | None) -> AgentInstanceConfig:
        try:
            return get_instance(agent_name, manifest_path)
        except KeyError as exc:
            raise BandReadOnlyError(f"Agent {agent_name!r} not found in manifest.") from exc

    def credential_status(self) -> dict[str, Any]:
        instances = load_agent_instances(self.manifest_path)
        return {
            "rest_url": BAND_REST_URL,
            "reader_agent": self.agent_name,
            "reader_id_env": self.instance.band_agent_id_env,
            "reader_key_env": self.instance.band_api_key_env,
            "reader_id_present": bool(self.instance.band_agent_id),
            "reader_key_present": bool(self.instance.band_api_key),
            "agents": [
                {
                    "name": item.name,
                    "handle": item.handle,
                    "agent_class": item.agent_class,
                    "id_env": item.band_agent_id_env,
                    "key_env": item.band_api_key_env,
                    "id_present": bool(item.band_agent_id),
                    "key_present": bool(item.band_api_key),
                }
                for item in instances
            ],
        }

    def _ensure_client(self) -> Any:
        if self.client is not None:
            return self.client
        if not self.instance.band_api_key:
            raise BandReadOnlyError(
                f"Missing Band API key for {self.instance.name}. Set {self.instance.band_api_key_env}."
            )
        drop_unsupported_proxy_env()
        try:
            from thenvoi_rest import AsyncRestClient
        except ModuleNotFoundError as exc:  # pragma: no cover - dependency is in the project venv
            raise BandReadOnlyError("thenvoi_rest is not installed; install band-sdk dependencies first.") from exc
        self.client = AsyncRestClient(api_key=self.instance.band_api_key, base_url=BAND_REST_URL)
        return self.client

    async def list_rooms(self, *, page: int = 1, page_size: int = 20) -> list[Any]:
        client = self._ensure_client()
        response = await client.agent_api_chats.list_agent_chats(page=page, page_size=page_size)
        return list(response.data)

    async def get_room(self, chat_id: str) -> Any:
        client = self._ensure_client()
        response = await client.agent_api_chats.get_agent_chat(chat_id)
        return response.data

    async def list_participants(self, chat_id: str) -> list[Any]:
        client = self._ensure_client()
        response = await client.agent_api_participants.list_agent_chat_participants(chat_id)
        return list(response.data)

    async def list_messages(self, chat_id: str, *, page: int = 1, page_size: int = 100) -> list[Any]:
        client = self._ensure_client()
        response = await client.agent_api_messages.list_agent_messages(
            chat_id,
            status="all",
            page=page,
            page_size=page_size,
        )
        return list(response.data)

    async def room_snapshot(self, chat_id: str, *, page_size: int = 100) -> tuple[Any, list[Any], list[Any]]:
        room = await self.get_room(chat_id)
        participants = await self.list_participants(chat_id)
        messages = await self.list_messages(chat_id, page_size=page_size)
        return room, participants, messages
