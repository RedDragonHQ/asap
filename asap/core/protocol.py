"""Shared ASAP protocol objects.

These models are the contract between independently useful agents. They are
transport-agnostic: local tests, Band messages, and future enterprise runtimes all
use the same envelopes.

The core rigor rule is cross-cutting, not a sixth agent class:

    EvidenceCard -> FindingDossier -> ReviewDecision -> RemediationPlan -> ReportClaim

No observation becomes a report claim unless it can be traced through this chain.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, Field


AgentClassName = Literal[
    "leader_governor",
    "evidence_collector",
    "review_decision",
    "action_planner",
    "delivery_reporter",
]

SafetyLevel = Literal["passive", "active", "validation", "high_impact", "delivery"]
ResultStatus = Literal[
    "completed",
    "needs_more_evidence",
    "blocked",
    "needs_approval",
    "rejected",
    "failed",
]
RiskLevel = Literal["INFO", "LOW", "MEDIUM", "HIGH", "CRITICAL"]
Confidence = Literal["low", "medium", "high"]
FindingStatus = Literal[
    "candidate",
    "needs_more_evidence",
    "likely",
    "confirmed",
    "disputed",
    "false_positive",
    "accepted_risk",
    "remediated",
]
ReviewOutcome = Literal[
    "confirmed",
    "likely",
    "not_confirmed",
    "needs_more_evidence",
    "false_positive",
    "accepted_risk",
]
SourceQuality = Literal[
    "direct_observation",
    "authenticated_config",
    "tool_output",
    "banner",
    "heuristic",
    "llm_inference",
]


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class ASAPModel(BaseModel):
    """Base model with JSON-friendly dump helper."""

    def to_dict(self) -> dict[str, Any]:
        return self.model_dump(mode="json", exclude_none=True)


class Capability(ASAPModel):
    name: str
    description: str
    safety_level: SafetyLevel = "passive"
    requires_leader_approval: bool = False


class AgentCard(ASAPModel):
    agent_id: str
    handle: str
    agent_class: AgentClassName
    description: str
    capabilities: list[Capability] = Field(default_factory=list)


class TaskScope(ASAPModel):
    target: str
    description: str = "Non-invasive external security review"
    authorized: bool = True
    allowed_actions: list[str] = Field(
        default_factory=lambda: [
            "dns_lookup",
            "whois_lookup",
            "scan_intent_planning",
            "governed_nmap_scan",
            "http_header_check",
        ]
    )
    forbidden_actions: list[str] = Field(
        default_factory=lambda: [
            "credential_testing",
            "data_extraction",
            "destructive_exploit",
            "raw_nmap_flags",
            "exploit_validation",
        ]
    )
    approval_required_for: list[str] = Field(
        default_factory=lambda: ["active_fingerprinting", "exploit_validation", "configuration_change", "auto_patch"]
    )
    frameworks: list[str] = Field(default_factory=lambda: ["SOC2", "CIS Controls"])
    audience: Literal["technical", "executive", "compliance"] = "compliance"
    notes: str | None = None


class EvidenceCard(ASAPModel):
    """Atomic observation.

    Observation is not a finding. Evidence must state what it supports and what
    it does not support so Review agents can avoid overclaiming.
    """

    evidence_id: str
    kind: str
    observation: str
    source: str
    source_quality: SourceQuality = "tool_output"
    confidence: Confidence = "medium"
    supports: list[str] = Field(default_factory=list)
    does_not_support: list[str] = Field(default_factory=list)
    raw_excerpt: str | None = None
    risk_claim: str | None = None
    collected_by: str | None = None


class FalsePositiveCheck(ASAPModel):
    check: str
    result: Literal["passed", "failed", "unknown"]
    reason: str


class ControlMapping(ASAPModel):
    framework: str
    control: str
    rationale: str


class FindingDossier(ASAPModel):
    """Candidate finding plus the evidence package that supports or weakens it."""

    finding_id: str
    title: str
    claim: str
    status: FindingStatus = "candidate"
    severity: RiskLevel = "INFO"
    confidence: Confidence = "low"
    evidence_ids: list[str] = Field(default_factory=list)
    missing_evidence: list[str] = Field(default_factory=list)
    false_positive_checks: list[FalsePositiveCheck] = Field(default_factory=list)
    control_mapping: list[ControlMapping] = Field(default_factory=list)
    rationale: str = "Candidate finding pending evidence sufficiency review."


class ReviewDecision(ASAPModel):
    decision_id: str = Field(default_factory=lambda: f"RD-{uuid4().hex[:8]}")
    finding_id: str
    outcome: ReviewOutcome
    final_status: FindingStatus
    final_severity: RiskLevel
    final_confidence: Confidence
    evidence_ids: list[str] = Field(default_factory=list)
    rationale: str
    next_action: str


class Finding(ASAPModel):
    """Backward-compatible compact finding view used by simple agents."""

    finding_id: str
    title: str
    severity: RiskLevel
    confidence: Confidence
    status: Literal["confirmed", "likely", "informational", "disputed", "false_positive"]
    evidence_ids: list[str] = Field(default_factory=list)
    rationale: str


class RiskDecision(ASAPModel):
    overall_risk: RiskLevel
    rationale: str
    finding_dossiers: list[FindingDossier] = Field(default_factory=list)
    review_decisions: list[ReviewDecision] = Field(default_factory=list)
    confirmed_findings: list[Finding] = Field(default_factory=list)
    disputed_findings: list[Finding] = Field(default_factory=list)
    requires_human_approval: bool = False
    requested_more_evidence: bool = False


class RemediationItem(ASAPModel):
    finding_id: str
    priority: Literal["P0", "P1", "P2", "P3", "P4"]
    recommendation: str
    owner_role: str
    implementation_steps: list[str] = Field(default_factory=list)
    validation_steps: list[str] = Field(default_factory=list)
    automation_ready: bool = False
    future_automation_hook: str | None = None


class RemediationPlan(ASAPModel):
    case_id: str
    items: list[RemediationItem] = Field(default_factory=list)
    notes: str = "No automatic remediation was executed. This plan is advisory."


class ReportClaim(ASAPModel):
    """Traceable claim that may appear in the final report."""

    claim_id: str = Field(default_factory=lambda: f"RC-{uuid4().hex[:8]}")
    finding_id: str
    statement: str
    evidence_ids: list[str]
    review_decision_id: str
    remediation_item_ids: list[str] = Field(default_factory=list)
    approval_id: str | None = None


class ApprovalRequest(ASAPModel):
    approval_id: str = Field(default_factory=lambda: f"APP-{uuid4().hex[:8]}")
    case_id: str
    requested_by: str
    action: str
    reason: str
    risk_level: RiskLevel = "HIGH"
    status: Literal["pending", "approved", "rejected"] = "pending"


class ApprovalDecision(ASAPModel):
    approval_id: str
    case_id: str
    decided_by: str
    decision: Literal["approved", "rejected"]
    rationale: str
    decided_at: str = Field(default_factory=utc_now)


class AgentTask(ASAPModel):
    task_id: str = Field(default_factory=lambda: f"TASK-{uuid4().hex[:8]}")
    case_id: str
    intent: str
    sender: str
    recipient: str
    scope: TaskScope
    inputs: dict[str, Any] = Field(default_factory=dict)
    context_refs: list[str] = Field(default_factory=list)
    created_at: str = Field(default_factory=utc_now)


class MessageEnvelope(ASAPModel):
    message_id: str = Field(default_factory=lambda: f"MSG-{uuid4().hex[:8]}")
    case_id: str
    sender: str
    recipient: str
    intent: str
    payload: dict[str, Any] = Field(default_factory=dict)
    requires_leader_ack: bool = False
    created_at: str = Field(default_factory=utc_now)


class WorkerResult(ASAPModel):
    result_id: str = Field(default_factory=lambda: f"RES-{uuid4().hex[:8]}")
    case_id: str
    task_id: str
    sender: str
    recipient: str = "leader"
    status: ResultStatus
    summary: str
    evidence: list[EvidenceCard] = Field(default_factory=list)
    finding_dossiers: list[FindingDossier] = Field(default_factory=list)
    review_decisions: list[ReviewDecision] = Field(default_factory=list)
    findings: list[Finding] = Field(default_factory=list)
    risk_decision: RiskDecision | None = None
    remediation_plan: RemediationPlan | None = None
    report_claims: list[ReportClaim] = Field(default_factory=list)
    report_path: str | None = None
    next_tasks: list[AgentTask] = Field(default_factory=list)
    blocker: str | None = None
    approval_request: ApprovalRequest | None = None
    messages: list[MessageEnvelope] = Field(default_factory=list)
    created_at: str = Field(default_factory=utc_now)


class AuditEvent(ASAPModel):
    event_id: str = Field(default_factory=lambda: f"EVT-{uuid4().hex[:8]}")
    case_id: str
    actor: str
    event_type: str
    summary: str
    payload: dict[str, Any] = Field(default_factory=dict)
    created_at: str = Field(default_factory=utc_now)


class StateChange(ASAPModel):
    case_id: str
    actor: str
    from_state: str
    to_state: str
    reason: str
    created_at: str = Field(default_factory=utc_now)
