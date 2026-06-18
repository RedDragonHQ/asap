"""Representative Review / Decision agent: Evidence Sufficiency Reviewer.

LLM-driven: DeepSeek performs evidence sufficiency analysis, builds finding
dossiers, challenges weak claims, and assigns risk ratings. The default LLM
path uses a layered candidate evaluator -> skeptic critic -> final adjudicator
architecture, with single-pass and fixture fallbacks for demo reliability.
"""
from __future__ import annotations

import json
import logging
import os
import re
from typing import Any

from pydantic import BaseModel, Field

from ...core.llm import is_llm_enabled, structured_completion
from ...core.policy import PolicyError, SafetyPolicy
from ...core.protocol import (
    AgentTask,
    Capability,
    ControlMapping,
    FalsePositiveCheck,
    Finding,
    FindingDossier,
    ReviewDecision,
    RiskDecision,
)
from ..base import AgentCore, cli_main

logger = logging.getLogger(__name__)

REVIEW_SYSTEM_PROMPT = """\
You are an evidence sufficiency reviewer for a security review workflow. \
Your role is to analyze evidence cards, build finding dossiers, challenge \
weak claims, and produce formal review decisions.

Core rules:
- Observation is NOT a finding. A scanner observation alone cannot confirm \
a vulnerability.
- No sufficient evidence → no confirmed finding.
- Unconfirmed finding → needs_more_evidence, not a fix plan.
- Generic banners/headers cannot support exact_version or cve_applicability.
- Downgrade claims based on heuristic, banner, or llm_inference source quality.
- HIGH/CRITICAL findings require evidence from direct_observation or \
authenticated_config sources.

For each FindingDossier:
- finding_id: F1, F2, etc.
- status must be one of: candidate, needs_more_evidence, likely, confirmed, \
disputed, false_positive, accepted_risk, remediated.
- severity must be one of: INFO, LOW, MEDIUM, HIGH, CRITICAL.
- confidence must be one of: low, medium, high.
- Include false_positive_checks with result: passed, failed, or unknown.
- Include control_mapping for SOC2 and CIS Controls where relevant.

For each ReviewDecision:
- Match finding_id to a dossier.
- outcome must be one of: confirmed, likely, not_confirmed, \
needs_more_evidence, false_positive, accepted_risk.
- Include clear rationale explaining WHY the evidence supports or does not \
support the claim.
- next_action should describe what should happen next.

RiskDecision:
- overall_risk: the highest confirmed/likely finding severity, or LOW if none.
- List all dossiers and decisions.
- confirmed_findings: findings with outcome confirmed or likely.
- disputed_findings: findings with outcome needs_more_evidence, \
not_confirmed, or false_positive."""

CANDIDATE_REVIEW_SYSTEM_PROMPT = REVIEW_SYSTEM_PROMPT + """

Architecture phase: candidate evaluator.
Build candidate dossiers from the evidence, but stay conservative. Risky service
hints can justify review recommendations; they do not prove exploitability."""

SKEPTIC_SYSTEM_PROMPT = """\
You are the skeptic critic inside ASAP's Review / Decision agent. Your job is to
try to refute candidate findings before they become review decisions.

Challenge:
- scanner observations promoted into vulnerability claims;
- open ports treated as exploitability proof;
- generic banners treated as exact versions;
- CVE applicability without exact target-specific version/module evidence;
- HIGH/CRITICAL outcomes based only on banner, heuristic, tool_output, or LLM inference;
- missing evidence IDs or traceability gaps.

Return critique only. Do not create final ReviewDecision objects."""

ADJUDICATOR_SYSTEM_PROMPT = REVIEW_SYSTEM_PROMPT + """

Architecture phase: final adjudicator.
You receive evidence, a candidate review, and a skeptic critique. Apply the
skeptic's downgrades, preserve traceability, and emit the final ReviewOutput.
When in doubt, choose needs_more_evidence / not_confirmed rather than confirmed."""

REVIEW_USER_TEMPLATE = """\
Case: {case_id}
Target: {target}

Risky-service hints from deterministic pre-pass:
{risky_hints}

Evidence cards received:
{evidence_json}

Analyze the evidence sufficiency. Build finding dossiers, make review \
decisions, and produce a risk assessment. Use the respond function."""

SKEPTIC_USER_TEMPLATE = """\
Case: {case_id}
Target: {target}

Risky-service hints from deterministic pre-pass:
{risky_hints}

Evidence cards:
{evidence_json}

Candidate ReviewOutput:
{candidate_json}

Critique the candidate output. Identify overclaims, missing evidence, required
downgrades, false-positive concerns, and adjudication guidance. Use the respond
function."""

ADJUDICATOR_USER_TEMPLATE = """\
Case: {case_id}
Target: {target}

Risky-service hints from deterministic pre-pass:
{risky_hints}

Evidence cards:
{evidence_json}

Candidate ReviewOutput:
{candidate_json}

Skeptic critique:
{critique_json}

Produce the final conservative ReviewOutput. Use the respond function."""


class ReviewOutput(BaseModel):
    """LLM structured output for evidence sufficiency review."""
    finding_dossiers: list[FindingDossier]
    review_decisions: list[ReviewDecision]
    findings: list[Finding] = Field(default_factory=list)
    risk_decision: RiskDecision
    summary: str = "Evidence sufficiency review completed."


class ReviewCritiqueOutput(BaseModel):
    """Skeptic-critic structured output used by the adversarial review path."""

    overclaims: list[str] = Field(default_factory=list)
    missing_evidence: list[str] = Field(default_factory=list)
    required_downgrades: list[str] = Field(default_factory=list)
    false_positive_concerns: list[str] = Field(default_factory=list)
    adjudication_guidance: str = "Apply conservative evidence sufficiency rules."


def _evidence_to_dict(item: Any) -> dict[str, Any]:
    if hasattr(item, "to_dict"):
        return item.to_dict()
    if hasattr(item, "model_dump"):
        return item.model_dump(mode="json", exclude_none=True)
    return item if isinstance(item, dict) else {}


def _evidence_id_set(evidence: list[Any]) -> set[str]:
    return {
        str(item.get("evidence_id"))
        for item in (_evidence_to_dict(entry) for entry in evidence)
        if item.get("evidence_id")
    }


def _evidence_by_id(evidence: list[Any]) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for entry in evidence:
        item = _evidence_to_dict(entry)
        evidence_id = item.get("evidence_id")
        if evidence_id:
            result[str(evidence_id)] = item
    return result


def _has_strong_source(evidence_ids: list[str], evidence_index: dict[str, dict[str, Any]]) -> bool:
    return any(
        evidence_index.get(eid, {}).get("source_quality") in {"direct_observation", "authenticated_config"}
        for eid in evidence_ids
    )


def _has_cve_applicability_support(evidence_ids: list[str], evidence_index: dict[str, dict[str, Any]]) -> bool:
    support_tokens = {"exact_version", "cve_applicability", "affected_version_range", "target_version_matches"}
    for eid in evidence_ids:
        item = evidence_index.get(eid, {})
        supports = set(item.get("supports") or [])
        if supports & support_tokens:
            return True
    return False


def _mentions_cve(*values: str) -> bool:
    return any(re.search(r"\bCVE-?\d{4}-?\d+\b|\bCVE\b", value or "", re.IGNORECASE) for value in values)


def _validate_review_output(
    output: ReviewOutput,
    policy: SafetyPolicy,
    evidence: list[Any] | None = None,
) -> ReviewOutput:
    evidence_index = _evidence_by_id(evidence or [])
    known_evidence_ids = set(evidence_index)
    dossiers = {dossier.finding_id: dossier for dossier in output.finding_dossiers}

    def validate_evidence_ids(owner: str, evidence_ids: list[str]) -> None:
        if not known_evidence_ids:
            return
        missing = [eid for eid in evidence_ids if eid not in known_evidence_ids]
        if missing:
            raise PolicyError(f"{owner} cites unknown evidence IDs: {', '.join(missing)}")

    for dossier in output.finding_dossiers:
        validate_evidence_ids(f"FindingDossier {dossier.finding_id}", dossier.evidence_ids)
        policy.validate_finding_dossier(dossier)
    for decision in output.review_decisions:
        dossier = dossiers.get(decision.finding_id)
        if dossier is None:
            raise PolicyError(f"ReviewDecision {decision.decision_id} has no matching dossier {decision.finding_id}")
        validate_evidence_ids(f"ReviewDecision {decision.decision_id}", decision.evidence_ids)
        policy.validate_review_decision(decision, dossier)
        if (
            decision.outcome in {"confirmed", "likely"}
            and decision.final_severity in {"HIGH", "CRITICAL"}
            and evidence_index
            and not _has_strong_source(decision.evidence_ids, evidence_index)
        ):
            raise PolicyError(
                f"ReviewDecision {decision.decision_id} cannot elevate HIGH/CRITICAL without direct or authenticated evidence"
            )
        if (
            decision.outcome in {"confirmed", "likely"}
            and _mentions_cve(dossier.title, dossier.claim, dossier.rationale, decision.rationale)
            and evidence_index
            and not _has_cve_applicability_support(decision.evidence_ids, evidence_index)
        ):
            raise PolicyError(
                f"ReviewDecision {decision.decision_id} cannot confirm CVE applicability without exact-version/applicability evidence"
            )
    return output


RISKY_SERVICE_HINTS: tuple[tuple[str, tuple[str, ...], str], ...] = (
    ("Telnet / 23", (r"\b23/tcp\b", r"\btelnet\b"), "legacy cleartext remote access; recommend disabling or restricting."),
    ("FTP / 21", (r"\b21/tcp\b", r"\bftp\b"), "legacy cleartext file transfer; verify need and restrict."),
    ("SMB / 445", (r"\b445/tcp\b", r"\bsmb\b", r"microsoft-ds"), "lateral-movement-sensitive service; review segmentation and patching."),
    ("RDP / 3389", (r"\b3389/tcp\b", r"\brdp\b", r"ms-wbt-server"), "sensitive remote administration exposure; restrict to management paths."),
    ("VNC / 5900", (r"\b5900/tcp\b", r"\bvnc\b"), "sensitive remote console exposure; verify auth and network ACL."),
    ("Redis / 6379", (r"\b6379/tcp\b", r"\bredis\b"), "data service exposure; verify authentication and binding."),
    ("MongoDB / 27017", (r"\b27017/tcp\b", r"\bmongodb\b", r"\bmongo\b"), "database exposure; verify authentication and network ACL."),
    ("Elasticsearch / 9200", (r"\b9200/tcp\b", r"elasticsearch"), "search/data service exposure; verify authentication and binding."),
    ("Docker API / 2375", (r"\b2375/tcp\b", r"docker"), "high-risk management API exposure; restrict immediately if unauthenticated."),
    ("Kubernetes API / 6443", (r"\b6443/tcp\b", r"kubernetes"), "sensitive control-plane exposure; verify auth and network path."),
    ("MySQL / 3306", (r"\b3306/tcp\b", r"\bmysql\b"), "database exposure; verify network ACL and auth requirements."),
    ("PostgreSQL / 5432", (r"\b5432/tcp\b", r"postgres", r"postgresql"), "database exposure; verify network ACL and auth requirements."),
    ("MSSQL / 1433", (r"\b1433/tcp\b", r"\bmssql\b", r"ms-sql"), "database exposure; verify network ACL and auth requirements."),
)


def _extract_risky_service_hints(evidence: list[Any]) -> list[str]:
    """Extract non-authoritative risky-service review hints from evidence cards."""

    haystack_parts: list[str] = []
    for entry in evidence:
        item = _evidence_to_dict(entry)
        if not item:
            continue
        source = str(item.get("source") or "")
        kind = str(item.get("kind") or "")
        supports = " ".join(item.get("supports") or [])
        if "nmap" not in source and kind != "network_exposure" and "service_family_hint" not in supports:
            continue
        haystack_parts.extend([
            str(item.get("observation") or ""),
            str(item.get("raw_excerpt") or ""),
            supports,
        ])
    haystack = "\n".join(haystack_parts).lower()
    if not haystack:
        return []

    hints: list[str] = []
    for label, patterns, interpretation in RISKY_SERVICE_HINTS:
        if any(re.search(pattern, haystack, re.IGNORECASE) for pattern in patterns):
            hints.append(f"{label}: {interpretation} This is a review hint, not exploitability proof.")
    return hints


def _format_risky_hints(evidence: list[Any]) -> str:
    hints = _extract_risky_service_hints(evidence)
    if not hints:
        return "No deterministic risky-service hints detected."
    return "\n".join(f"- {hint}" for hint in hints)


def _build_fixture_review(task: AgentTask, evidence: list[dict]) -> ReviewOutput:
    """Safe conservative review fallback when LLM is unavailable or invalid."""
    evidence_ids = [item.get("evidence_id", "unknown") for item in evidence if isinstance(item, dict)]
    network_evidence = [
        item for item in evidence
        if isinstance(item, dict) and item.get("kind") == "network_exposure"
    ]
    scanner_evidence = [
        item for item in evidence
        if isinstance(item, dict) and item.get("source") == "governed_nmap_xml"
    ]
    banner_or_service_hint_evidence = [
        item for item in evidence
        if isinstance(item, dict)
        and (
            item.get("kind") in {"http_headers", "network_exposure"}
            or "service_family_hint" in (item.get("supports") or [])
            or "http_service_present" in (item.get("supports") or [])
        )
    ]
    risky_hints = _extract_risky_service_hints(evidence)

    exposure_title = "Externally or internally exposed services require ownership review"
    exposure_claim = "Observed open services should be reviewed by the infrastructure owner."
    exposure_status = "likely" if network_evidence else "needs_more_evidence"
    exposure_severity = "MEDIUM" if risky_hints else "LOW" if network_evidence else "INFO"
    exposure_confidence = "medium" if network_evidence else "low"
    exposure_rationale = (
        "Governed scanner evidence observed open services. This supports an exposure review recommendation, not an exploitability claim."
        if network_evidence else
        "No open service evidence was supplied. Keep this as a verification item rather than a confirmed finding."
    )
    if risky_hints:
        exposure_rationale += " Risky-service hints were detected and should guide review, but they are not vulnerability proof."

    exposure_dossier = FindingDossier(
        finding_id="F1",
        title=exposure_title,
        claim=exposure_claim,
        status=exposure_status,
        severity=exposure_severity,
        confidence=exposure_confidence,
        evidence_ids=evidence_ids or ["E2"],
        missing_evidence=[] if network_evidence else ["scanner evidence with observed open services"],
        false_positive_checks=[
            FalsePositiveCheck(
                check="service_observed",
                result="passed" if network_evidence else "unknown",
                reason="Governed scanner or fixture evidence reports reachable services." if network_evidence else "No open-service evidence was supplied.",
            ),
            FalsePositiveCheck(
                check="exploitability_not_assumed",
                result="passed",
                reason="Open services and risky-service hints are treated as review inputs, not exploitability proof.",
            ),
        ],
        control_mapping=[
            ControlMapping(
                framework="SOC2", control="CC6.6",
                rationale="Logical access and network exposure should be restricted to authorized users and services.",
            ),
            ControlMapping(
                framework="CIS Controls", control="12.2",
                rationale="Network infrastructure should maintain approved exposure and segmentation.",
            ),
        ],
        rationale=exposure_rationale,
    )
    weak_cve_dossier = FindingDossier(
        finding_id="D1",
        title="No confirmed CVE claim from generic HTTP headers or service banners",
        claim="A specific web-server CVE may apply.",
        status="needs_more_evidence",
        severity="INFO",
        confidence="high",
        evidence_ids=[item.get("evidence_id", "E?") for item in banner_or_service_hint_evidence] or evidence_ids[:1] or ["unknown"],
        missing_evidence=["exact product version", "affected module confirmation", "CVE applicability check"],
        false_positive_checks=[
            FalsePositiveCheck(
                check="version_confirmed", result="failed",
                reason="No exact product version was observed in the non-invasive evidence set.",
            ),
            FalsePositiveCheck(
                check="cve_applicability_confirmed", result="failed",
                reason="A generic banner/header cannot establish CVE applicability.",
            ),
        ],
        rationale="The evidence supports service presence only. It does not support a confirmed vulnerability claim.",
    )

    cve_evidence_ids = weak_cve_dossier.evidence_ids
    exposure_outcome = "likely" if network_evidence else "needs_more_evidence"
    exposure_decision = ReviewDecision(
        finding_id="F1", outcome=exposure_outcome,
        final_status=exposure_status,
        final_severity=exposure_severity,
        final_confidence=exposure_confidence,
        evidence_ids=exposure_dossier.evidence_ids,
        rationale=exposure_rationale,
        next_action="create_advisory_remediation_plan" if network_evidence else "collect_scanner_evidence",
    )
    weak_cve_decision = ReviewDecision(
        finding_id="D1", outcome="needs_more_evidence", final_status="needs_more_evidence",
        final_severity="INFO", final_confidence="high",
        evidence_ids=cve_evidence_ids,
        rationale="Version and applicability evidence are missing; downgrade the CVE claim.",
        next_action="report_as_reviewed_not_confirmed",
    )

    findings: list[Finding] = []
    confirmed_findings: list[Finding] = []
    disputed_findings: list[Finding] = []
    exposure_finding = Finding(
        finding_id="F1", title=exposure_dossier.title,
        severity=exposure_severity, confidence=exposure_confidence,
        status="likely" if network_evidence else "disputed",
        evidence_ids=exposure_dossier.evidence_ids,
        rationale=exposure_decision.rationale,
    )
    findings.append(exposure_finding)
    if network_evidence:
        confirmed_findings.append(exposure_finding)
    else:
        disputed_findings.append(exposure_finding)

    disputed = Finding(
        finding_id="D1", title=weak_cve_dossier.title,
        severity="INFO", confidence="high", status="disputed",
        evidence_ids=cve_evidence_ids,
        rationale=weak_cve_decision.rationale,
    )
    findings.append(disputed)
    disputed_findings.append(disputed)

    risk = RiskDecision(
        overall_risk=exposure_severity if network_evidence else "INFO",
        rationale="The case contains exposure observations but no confirmed vulnerability. Weak CVE evidence is explicitly downgraded through evidence sufficiency review.",
        finding_dossiers=[exposure_dossier, weak_cve_dossier],
        review_decisions=[exposure_decision, weak_cve_decision],
        confirmed_findings=confirmed_findings,
        disputed_findings=disputed_findings,
        requires_human_approval=False,
        requested_more_evidence=not network_evidence,
    )

    return ReviewOutput(
        finding_dossiers=[exposure_dossier, weak_cve_dossier],
        review_decisions=[exposure_decision, weak_cve_decision],
        findings=findings,
        risk_decision=risk,
        summary="Evidence sufficiency review completed. Scanner exposure evidence reviewed conservatively; CVE/exploit claims downgraded unless supported.",
    )


class ReviewDecisionAgent(AgentCore):
    name = "review_decision"
    handle = "@ASAP-RiskReviewer"
    agent_class = "review_decision"
    description = "Runs adversarial evidence review, challenges weak claims, assigns risk, and requests escalation when needed."
    capabilities = [
        Capability(name="candidate_evaluation", description="Build initial finding dossiers from evidence"),
        Capability(name="skeptic_critique", description="Challenge scanner/banner overclaims and missing evidence"),
        Capability(name="final_adjudication", description="Produce conservative ReviewDecisions after critique"),
        Capability(name="risk_rating", description="Assign risk ratings and confidence"),
        Capability(name="approval_escalation", description="Request Leader/human approval for high-risk actions"),
    ]

    async def _run_single_pass_review(self, task: AgentTask, evidence: list[Any]) -> ReviewOutput | None:
        evidence_json = json.dumps(evidence, indent=2, ensure_ascii=False)
        user_prompt = REVIEW_USER_TEMPLATE.format(
            case_id=task.case_id,
            target=task.scope.target,
            risky_hints=_format_risky_hints(evidence),
            evidence_json=evidence_json,
        )
        result = await structured_completion(
            system_prompt=REVIEW_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            response_model=ReviewOutput,
        )
        if result is None:
            return None
        return _validate_review_output(result, self.policy, evidence)

    async def _run_adversarial_review(self, task: AgentTask, evidence: list[Any]) -> ReviewOutput | None:
        evidence_json = json.dumps(evidence, indent=2, ensure_ascii=False)
        risky_hints = _format_risky_hints(evidence)
        candidate_prompt = REVIEW_USER_TEMPLATE.format(
            case_id=task.case_id,
            target=task.scope.target,
            risky_hints=risky_hints,
            evidence_json=evidence_json,
        )
        candidate = await structured_completion(
            system_prompt=CANDIDATE_REVIEW_SYSTEM_PROMPT,
            user_prompt=candidate_prompt,
            response_model=ReviewOutput,
        )
        if candidate is None:
            return None

        candidate_json = json.dumps(candidate.model_dump(mode="json", exclude_none=True), indent=2, ensure_ascii=False)
        critique = await structured_completion(
            system_prompt=SKEPTIC_SYSTEM_PROMPT,
            user_prompt=SKEPTIC_USER_TEMPLATE.format(
                case_id=task.case_id,
                target=task.scope.target,
                risky_hints=risky_hints,
                evidence_json=evidence_json,
                candidate_json=candidate_json,
            ),
            response_model=ReviewCritiqueOutput,
        )
        if critique is None:
            return None

        final = await structured_completion(
            system_prompt=ADJUDICATOR_SYSTEM_PROMPT,
            user_prompt=ADJUDICATOR_USER_TEMPLATE.format(
                case_id=task.case_id,
                target=task.scope.target,
                risky_hints=risky_hints,
                evidence_json=evidence_json,
                candidate_json=candidate_json,
                critique_json=json.dumps(critique.model_dump(mode="json", exclude_none=True), indent=2, ensure_ascii=False),
            ),
            response_model=ReviewOutput,
        )
        if final is None:
            return None
        final.summary = f"Adversarial evidence review completed. Skeptic guidance: {critique.adjudication_guidance}"
        return _validate_review_output(final, self.policy, evidence)

    def _result_from_review(self, task: AgentTask, result: ReviewOutput, architecture: str):
        logger.info(
            "%s review: %d dossiers, %d decisions, overall_risk=%s",
            architecture,
            len(result.finding_dossiers),
            len(result.review_decisions),
            result.risk_decision.overall_risk,
        )
        decision_summaries = "; ".join(
            f"{d.finding_id}:{d.outcome}({d.final_severity})"
            for d in result.review_decisions[:5]
        )
        summary = (
            f"{architecture} reviewed evidence: {len(result.finding_dossiers)} dossiers, "
            f"overall_risk={result.risk_decision.overall_risk} — {decision_summaries}"
        )
        return self._result(
            task,
            status="completed",
            summary=summary,
            finding_dossiers=result.finding_dossiers,
            review_decisions=result.review_decisions,
            findings=result.findings,
            risk_decision=result.risk_decision,
        )

    async def run(self, task: AgentTask):
        self.policy.validate_scope(task.scope)
        evidence = task.inputs.get("evidence", [])

        if is_llm_enabled():
            architecture = os.getenv("ASAP_REVIEW_ARCHITECTURE", "adversarial").strip().lower()
            if architecture != "single_pass":
                try:
                    result = await self._run_adversarial_review(task, evidence)
                except PolicyError as exc:
                    logger.warning("Adversarial review violated policy; falling back to single-pass review: %s", exc)
                    result = None
                if result is not None:
                    return self._result_from_review(task, result, "Adversarial LLM")
                logger.warning("Adversarial review returned None; falling back to single-pass review")

            try:
                result = await self._run_single_pass_review(task, evidence)
            except PolicyError as exc:
                logger.warning("Single-pass review violated policy; falling back to deterministic review: %s", exc)
                result = None
            if result is not None:
                return self._result_from_review(task, result, "Single-pass LLM")
            logger.warning("LLM review returned None; falling back to fixture review")

        # Fixture fallback
        normalized_evidence = [_evidence_to_dict(item) for item in evidence]
        fixture = _validate_review_output(_build_fixture_review(task, normalized_evidence), self.policy, normalized_evidence)
        return self._result(
            task,
            status="completed",
            summary=fixture.summary,
            finding_dossiers=fixture.finding_dossiers,
            review_decisions=fixture.review_decisions,
            findings=fixture.findings,
            risk_decision=fixture.risk_decision,
        )


if __name__ == "__main__":
    cli_main(ReviewDecisionAgent())
