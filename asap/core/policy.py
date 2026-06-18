"""Safety and evidence-rigor policy for ASAP security review workflows."""
from __future__ import annotations

from dataclasses import dataclass

from .protocol import AgentTask, ApprovalRequest, FindingDossier, ReportClaim, ReviewDecision, TaskScope


class PolicyError(ValueError):
    """Raised when a task violates scope, authorization, or evidence-rigor policy."""


@dataclass(frozen=True)
class SafetyPolicy:
    """Minimal governed policy used by local and Band transports."""

    name: str = "default-non-invasive"

    def validate_scope(self, scope: TaskScope) -> None:
        if not scope.authorized:
            raise PolicyError(f"Target {scope.target!r} is not marked as authorized")
        forbidden = set(scope.forbidden_actions or [])
        if "destructive_exploit" not in forbidden:
            raise PolicyError("Scope must explicitly forbid destructive exploitation")

    def action_requires_approval(self, action: str, scope: TaskScope) -> bool:
        if action in scope.approval_required_for:
            return True
        return action in {"active_fingerprinting", "exploit_validation", "configuration_change", "auto_patch"}

    def require_approval(self, task: AgentTask, action: str, reason: str) -> ApprovalRequest | None:
        self.validate_scope(task.scope)
        if not self.action_requires_approval(action, task.scope):
            return None
        return ApprovalRequest(
            case_id=task.case_id,
            requested_by=task.recipient,
            action=action,
            reason=reason,
            risk_level="HIGH",
        )

    def validate_finding_dossier(self, dossier: FindingDossier) -> None:
        if dossier.status in {"confirmed", "likely"} and not dossier.evidence_ids:
            raise PolicyError(f"Finding {dossier.finding_id} cannot be {dossier.status} without evidence IDs")
        if dossier.status == "confirmed" and dossier.confidence == "low":
            raise PolicyError(f"Finding {dossier.finding_id} cannot be confirmed with low confidence")

    def validate_review_decision(self, decision: ReviewDecision, dossier: FindingDossier) -> None:
        if decision.finding_id != dossier.finding_id:
            raise PolicyError("ReviewDecision finding_id must match FindingDossier")
        if decision.outcome == "confirmed" and not decision.evidence_ids:
            raise PolicyError("Confirmed ReviewDecision must cite evidence IDs")
        if decision.outcome == "confirmed" and dossier.status not in {"likely", "confirmed"}:
            raise PolicyError("Cannot confirm a dossier that was not elevated beyond candidate/needs_more_evidence")

    def validate_report_claim(self, claim: ReportClaim) -> None:
        if not claim.evidence_ids:
            raise PolicyError("ReportClaim must cite at least one evidence ID")
        if not claim.review_decision_id:
            raise PolicyError("ReportClaim must cite a ReviewDecision")


DEFAULT_POLICY = SafetyPolicy()
