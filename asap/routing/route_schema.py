"""Routing schema for selecting concrete agents from pluggable classes."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class RouteModel(BaseModel):
    def to_dict(self) -> dict[str, Any]:
        return self.model_dump(mode="json", exclude_none=True)


class RouteCondition(RouteModel):
    target_types: list[str] = Field(default_factory=list)
    allowed_actions: list[str] = Field(default_factory=list)
    evidence_types: list[str] = Field(default_factory=list)
    frameworks: list[str] = Field(default_factory=list)
    audience: list[str] = Field(default_factory=list)


class RouteCandidate(RouteModel):
    name: str
    when: RouteCondition = Field(default_factory=RouteCondition)
    safety_level: Literal["passive", "active", "validation", "high_impact", "delivery"] = "passive"
    requires_approval: bool = False
    reason: str = ""


class RouteRule(RouteModel):
    intent: str
    agent_class: str
    candidates: list[RouteCandidate]


class RouteDecision(RouteModel):
    intent: str
    selected_agent: str
    agent_class: str
    reason: str
    requires_approval: bool = False
    fallback_agents: list[str] = Field(default_factory=list)
