"""Configuration helpers for ASAP.

The old prototype hardcoded six Band agents. The new architecture loads
representative instances from a manifest so deployments can swap or add agents
without changing code.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent
DEFAULT_MANIFEST = PROJECT_ROOT / "agent_manifest.example.json"
LOCAL_MANIFEST = PROJECT_ROOT / "agent_manifest.local.json"

try:
    from dotenv import load_dotenv
except ModuleNotFoundError:  # pragma: no cover - python-dotenv is optional at import time
    load_dotenv = None


def _load_simple_env(path: Path) -> None:
    """Load KEY=VALUE lines without printing secrets when python-dotenv is absent."""

    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def _load_project_env(path: Path) -> None:
    if load_dotenv is not None:
        load_dotenv(path, override=False)
    else:
        _load_simple_env(path)


_load_project_env(PROJECT_ROOT.parent / ".env")
_load_project_env(PROJECT_ROOT / ".env")

BAND_WS_URL = os.getenv("BAND_WS_URL", "wss://app.band.ai/api/v1/socket/websocket")
BAND_REST_URL = os.getenv("BAND_REST_URL", "https://app.band.ai")
DEEPSEEK_BASE_URL = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1")
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")


@dataclass(frozen=True)
class AgentInstanceConfig:
    name: str
    agent_class: str
    handle: str
    provider: str = "deepseek"
    band_agent_id_env: str | None = None
    band_api_key_env: str | None = None

    @property
    def band_agent_id(self) -> str:
        return os.getenv(self.band_agent_id_env or "", "")

    @property
    def band_api_key(self) -> str:
        return os.getenv(self.band_api_key_env or "", "")


def load_manifest(path: Path | None = None) -> dict[str, Any]:
    manifest_path = path or (LOCAL_MANIFEST if LOCAL_MANIFEST.exists() else DEFAULT_MANIFEST)
    return json.loads(manifest_path.read_text(encoding="utf-8"))


def load_agent_instances(path: Path | None = None) -> list[AgentInstanceConfig]:
    manifest = load_manifest(path)
    return [AgentInstanceConfig(**item) for item in manifest.get("agents", [])]


def get_instance(name: str, path: Path | None = None) -> AgentInstanceConfig:
    for instance in load_agent_instances(path):
        if instance.name == name:
            return instance
    raise KeyError(f"Agent instance {name!r} not found in manifest")
