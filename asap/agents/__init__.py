"""Pluggable ASAP agent classes.

Outer package names represent agent classes; inner modules are concrete
representative implementations. Imports are lazy so each implementation can run
standalone with `python -m asap.agents.<class>.<implementation>`.
"""
from __future__ import annotations

from importlib import import_module
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .base import AgentCore

AGENT_CLASS_PATHS = {
    "leader": "asap.agents.leader.case_governor:LeaderAgent",
    "evidence_collector": "asap.agents.evidence.kali_external_scanner:EvidenceCollectorAgent",
    "review_decision": "asap.agents.review.evidence_sufficiency_reviewer:ReviewDecisionAgent",
    "remediation_advisor": "asap.agents.remediation.remediation_advisor:RemediationAdvisorAgent",
    "compliance_reporter": "asap.agents.reporting.compliance_reporter:ComplianceReporterAgent",
}


def load_agent_class(name: str) -> type["AgentCore"]:
    path = AGENT_CLASS_PATHS[name]
    module_name, class_name = path.split(":", 1)
    module = import_module(module_name)
    return getattr(module, class_name)


def load_agent_classes() -> dict[str, type["AgentCore"]]:
    return {name: load_agent_class(name) for name in AGENT_CLASS_PATHS}


__all__ = ["AGENT_CLASS_PATHS", "load_agent_class", "load_agent_classes"]
