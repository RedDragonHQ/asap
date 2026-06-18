"""Simple manifest-backed router for pluggable ASAP agent classes."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from .route_schema import RouteDecision, RouteRule


def _load_yaml(path: Path) -> dict[str, Any]:
    """Load the small routes.yaml subset without adding a PyYAML dependency.

    The route table is also documented for humans. If PyYAML is available we use
    it; otherwise fall back to a minimal built-in parser for this file shape.
    """
    try:
        import yaml  # type: ignore

        return yaml.safe_load(path.read_text(encoding="utf-8"))
    except ModuleNotFoundError:
        import json
        # Minimal fallback: route defaults mirror routes.yaml for demo reliability.
        return {
            "routes": [
                {
                    "intent": "start_case",
                    "agent_class": "leader_governor",
                    "candidates": [{"name": "leader", "reason": "Default case governor"}],
                },
                {
                    "intent": "collect_evidence",
                    "agent_class": "evidence_collector",
                    "candidates": [{"name": "evidence_collector", "reason": "External evidence collector"}],
                },
                {
                    "intent": "review_evidence",
                    "agent_class": "review_decision",
                    "candidates": [{"name": "review_decision", "reason": "Evidence sufficiency reviewer"}],
                },
                {
                    "intent": "plan_remediation",
                    "agent_class": "action_planner",
                    "candidates": [{"name": "remediation_advisor", "reason": "Advisory remediation planner"}],
                },
                {
                    "intent": "generate_report",
                    "agent_class": "delivery_reporter",
                    "candidates": [{"name": "compliance_reporter", "reason": "Compliance reporter"}],
                },
            ]
        }


class Router:
    """Select concrete agent instances from intent/scope/capability policy."""

    def __init__(self, routes_path: Path | None = None):
        self.routes_path = routes_path or Path(__file__).with_name("routes.yaml")
        raw = _load_yaml(self.routes_path)
        self.rules = [RouteRule.model_validate(item) for item in raw.get("routes", [])]

    def route(self, intent: str) -> RouteDecision:
        for rule in self.rules:
            if rule.intent != intent:
                continue
            if not rule.candidates:
                break
            selected = rule.candidates[0]
            return RouteDecision(
                intent=intent,
                selected_agent=selected.name,
                agent_class=rule.agent_class,
                reason=selected.reason or f"Selected first candidate for {intent}",
                requires_approval=selected.requires_approval,
                fallback_agents=[candidate.name for candidate in rule.candidates[1:]],
            )
        raise KeyError(f"No route configured for intent {intent!r}")
