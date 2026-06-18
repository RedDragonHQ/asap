"""Build a UI-friendly dynamic ASAP agent roster."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from asap.agents import load_agent_class
from asap.config import load_agent_instances


def build_agent_roster(manifest_path: Path | None = None) -> list[dict[str, Any]]:
    """Load configured ASAP agents and their AgentCore cards.

    The roster is manifest-driven: adding a new configured agent to the manifest
    makes it appear in the dashboard without changing frontend code.
    """

    roster: list[dict[str, Any]] = []
    for instance in load_agent_instances(manifest_path):
        item: dict[str, Any] = {
            "name": instance.name,
            "handle": instance.handle,
            "manifest_agent_class": instance.agent_class,
            "provider": instance.provider,
            "band_agent_id_env": instance.band_agent_id_env,
            "band_agent_id_present": bool(instance.band_agent_id),
            "band_api_key_present": bool(instance.band_api_key),
            "configured": False,
            "capabilities": [],
        }
        try:
            core = load_agent_class(instance.name)()
            card = core.card.to_dict()
        except Exception as exc:  # pragma: no cover - defensive UI metadata path
            item.update({"error": f"{type(exc).__name__}: {exc}"})
        else:
            item.update(
                {
                    "configured": True,
                    "handle": card.get("handle") or instance.handle,
                    "agent_class": card.get("agent_class") or instance.agent_class,
                    "description": card.get("description") or "",
                    "capabilities": card.get("capabilities") or [],
                }
            )
        roster.append(item)
    return roster
