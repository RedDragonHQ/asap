"""Representative Delivery / Reporting agent.

LLM-driven: DeepSeek generates the report narrative (executive summary,
finding descriptions). Structured traceability (claims, IDs, evidence links)
stays deterministic — LLM never authors IDs or traceability chains.
Falls back to template-based report when LLM is unavailable.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path

from pydantic import BaseModel, Field

from ...core.llm import is_llm_enabled, structured_completion
from ...core.protocol import AgentTask, Capability, ReportClaim
from ..base import AgentCore, cli_main
from .compliance_templates import ComplianceTemplate, get_template

logger = logging.getLogger(__name__)

REPORTER_SYSTEM_PROMPT = """\
You are a compliance reporter for a security review workflow. Your role is \
to generate the narrative sections of an audit-ready security report.

Rules:
- You write narrative text ONLY: executive summary, finding descriptions, \
and remediation commentary.
- You do NOT generate IDs, evidence links, or traceability chains — those \
are handled by deterministic code.
- Be precise and professional. This report may be reviewed by compliance \
auditors (SOC2, CIS Controls).
- Clearly distinguish between confirmed findings, likely findings, and \
findings that need more evidence.
- Do not claim vulnerabilities that were not confirmed by review decisions.
- Reference finding IDs (F1, F2, etc.) and evidence IDs (E1, E2, etc.) \
in your narrative to maintain traceability.
- State that this is a compliance-style review, not a formal SOC 2 attestation.

Output sections:
- executive_summary: 2-4 sentences summarizing the review scope, overall \
risk, and key outcomes.
- finding_narratives: a dict mapping finding_id → 1-3 sentences describing \
that finding for the report body.
- remediation_commentary: 1-2 sentences of overall remediation guidance."""

REPORTER_USER_TEMPLATE = """\
Case: {case_id}
Target: {target}
Scope: {description}
Compliance template: {template_name}

Overall risk: {overall_risk}

Evidence summary:
{evidence_summary}

Review decisions:
{decisions_summary}

Remediation plan summary:
{remediation_summary}

Generate the report narrative sections. Use the respond function."""


class ReporterNarrative(BaseModel):
    """LLM-generated narrative sections for the report."""

    executive_summary: str
    finding_narratives: dict[str, str] = Field(default_factory=dict)
    remediation_commentary: str = ""


def _csv(values: list[str]) -> str:
    return ", ".join(values) if values else "—"


def _decision_by_finding(review_decisions: list[dict]) -> dict[str, dict]:
    return {decision.get("finding_id", ""): decision for decision in review_decisions if decision.get("finding_id")}


def _remediation_by_finding(items: list[dict]) -> dict[str, dict]:
    return {item.get("finding_id", ""): item for item in items if item.get("finding_id")}


def _control_status(decision: dict | None) -> str:
    if not decision:
        return "no linked decision"
    outcome = decision.get("outcome")
    if outcome in {"confirmed", "likely"}:
        return "reviewed issue"
    if outcome == "needs_more_evidence":
        return "needs more evidence"
    if outcome == "false_positive":
        return "false positive"
    if outcome == "not_confirmed":
        return "not confirmed"
    return str(outcome or "reviewed")


def _build_claim_statement(decision: dict) -> str:
    outcome = decision.get("outcome")
    finding_id = decision.get("finding_id", "unknown")
    rationale = decision.get("rationale", "")
    if outcome in {"confirmed", "likely"}:
        return f"Reviewed finding {finding_id} is {outcome}: {rationale}"
    if outcome == "needs_more_evidence":
        return f"Reviewed finding {finding_id} needs more evidence before confirmation: {rationale}"
    return f"Reviewed finding {finding_id} has outcome {outcome}: {rationale}"


def _build_report_lines(
    task: AgentTask,
    evidence: list[dict],
    risk: dict,
    remediation: dict,
    transcript: list,
    claims: list[ReportClaim],
    narrative: ReporterNarrative | None,
    template: ComplianceTemplate,
) -> list[str]:
    """Assemble the full compliance-style report from deterministic structure + LLM narrative."""

    review_decisions = risk.get("review_decisions", []) if isinstance(risk, dict) else []
    dossiers = risk.get("finding_dossiers", []) if isinstance(risk, dict) else []
    remed_items = remediation.get("items", []) if isinstance(remediation, dict) else []
    decisions_by_finding = _decision_by_finding(review_decisions)
    remediation_by_finding = _remediation_by_finding(remed_items)

    lines = [
        f"# ASAP Security Review Report — {task.case_id}",
        "",
        "## Compliance template",
        f"- Template: `{template.template_id}` — {template.name}",
        f"- Framework: {template.framework}",
        "- Report status: draft, agent-generated, human review recommended",
        "- Attestation status: not a SOC 2 audit opinion or attestation report",
        "",
        "## Executive summary",
    ]

    if narrative and narrative.executive_summary:
        lines.append(narrative.executive_summary)
    else:
        lines.extend([
            f"- Target: `{task.scope.target}`",
            f"- Scope: {task.scope.description}",
            f"- Overall risk: {risk.get('overall_risk', 'UNKNOWN') if isinstance(risk, dict) else 'UNKNOWN'}",
            "- Automatic remediation executed: no",
            "- Report rule: no traceability → no report claim",
        ])

    lines.extend([
        "",
        "## Scope, authorization, and target boundary",
        f"- Authorized target: `{task.scope.target}`",
        f"- Scope description: {task.scope.description}",
        f"- Authorized flag: {task.scope.authorized}",
        f"- Allowed actions: {_csv(task.scope.allowed_actions)}",
        f"- Forbidden actions: {_csv(task.scope.forbidden_actions)}",
        f"- Approval required for: {_csv(task.scope.approval_required_for)}",
        f"- Audience: {task.scope.audience}",
        f"- Frameworks requested: {_csv(task.scope.frameworks)}",
    ])
    if task.scope.notes:
        lines.append(f"- Scope notes: {task.scope.notes}")

    lines.extend([
        "",
        "## Methodology and scanner safety controls",
        "- Natural-language scan requests are mapped to structured ScanIntent objects.",
        "- ScanIntent is compiled by deterministic policy code before any command exists.",
        "- Real nmap execution is explicit opt-in and limited to authorized RFC1918 private targets in the MVP.",
        "- Raw user or LLM-generated nmap flags are not executable.",
        "- Open services are evidence observations, not vulnerability confirmations.",
        "- Remediation is advisory only; no automatic patching or configuration changes are executed.",
    ])

    lines.extend(["", "## SOC 2 selected-control mapping"])
    lines.append("| Control | Audit question | Related findings | Evidence | Review status |")
    lines.append("|---|---|---|---|---|")
    for control in template.controls:
        related_dossiers = [
            dossier for dossier in dossiers
            if any(
                mapping.get("framework") == control.framework and mapping.get("control") == control.control_id
                for mapping in dossier.get("control_mapping", [])
            )
        ]
        if related_dossiers:
            finding_ids = [dossier.get("finding_id", "F?") for dossier in related_dossiers]
            evidence_ids = sorted({eid for dossier in related_dossiers for eid in dossier.get("evidence_ids", [])})
            statuses = sorted({_control_status(decisions_by_finding.get(fid)) for fid in finding_ids})
        else:
            finding_ids = []
            evidence_ids = []
            statuses = ["no exception from supplied evidence"] if evidence else ["no evidence supplied"]
        lines.append(
            f"| {control.framework} {control.control_id} — {control.title} "
            f"| {control.audit_question} | {_csv(finding_ids)} | {_csv(evidence_ids)} | {_csv(statuses)} |"
        )

    lines.extend(["", "## Evidence register"])
    if evidence:
        for item in evidence:
            eid = item.get("evidence_id", "E?")
            kind = item.get("kind", "evidence")
            obs = item.get("observation", "")
            lines.append(f"### `{eid}` {kind}")
            lines.append(f"- Observation: {obs}")
            lines.append(f"- Source: {item.get('source', 'unknown')} ({item.get('source_quality', 'unknown')})")
            lines.append(f"- Confidence: {item.get('confidence', 'unknown')}")
            supports = item.get("supports") or []
            does_not = item.get("does_not_support") or []
            if supports:
                lines.append(f"- Supports: {_csv(supports)}")
            if does_not:
                lines.append(f"- Does not support: {_csv(does_not)}")
            if item.get("raw_excerpt"):
                lines.append(f"- Raw excerpt: `{str(item.get('raw_excerpt'))[:500]}`")
            if item.get("risk_claim"):
                lines.append(f"- Evidence boundary: {item.get('risk_claim')}")
    else:
        lines.append("- No evidence cards were supplied to the reporter.")

    lines.extend(["", "## Findings and review decisions"])
    if dossiers:
        lines.append("| Finding | Status | Severity | Confidence | Evidence | Review outcome | Owner/Priority |")
        lines.append("|---|---|---|---|---|---|---|")
        for dossier in dossiers:
            fid = dossier.get("finding_id", "F?")
            decision = decisions_by_finding.get(fid, {})
            item = remediation_by_finding.get(fid, {})
            owner_priority = "—"
            if item:
                owner_priority = f"{item.get('owner_role', 'owner?')} / {item.get('priority', 'P?')}"
            lines.append(
                f"| `{fid}` {dossier.get('title', '')} | {dossier.get('status', 'unknown')} "
                f"| {dossier.get('severity', 'INFO')} | {dossier.get('confidence', 'low')} "
                f"| {_csv(dossier.get('evidence_ids', []))} "
                f"| {decision.get('outcome', 'no decision')} "
                f"| {owner_priority} |"
            )
        for dossier in dossiers:
            fid = dossier.get("finding_id", "F?")
            lines.extend(["", f"### `{fid}` {dossier.get('title', '')}"])
            lines.append(f"- Claim: {dossier.get('claim', '')}")
            lines.append(f"- Rationale: {dossier.get('rationale', '')}")
            missing = dossier.get("missing_evidence") or []
            if missing:
                lines.append(f"- Missing evidence: {_csv(missing)}")
            checks = dossier.get("false_positive_checks") or []
            if checks:
                lines.append("- False-positive checks:")
                for check in checks:
                    lines.append(f"  - {check.get('check', 'check')}: {check.get('result', 'unknown')} — {check.get('reason', '')}")
            mappings = dossier.get("control_mapping") or []
            if mappings:
                lines.append("- Control mappings:")
                for mapping in mappings:
                    lines.append(f"  - {mapping.get('framework')} {mapping.get('control')}: {mapping.get('rationale')}")
            if narrative and fid in narrative.finding_narratives:
                lines.append(f"\n> {narrative.finding_narratives[fid]}")
    else:
        lines.append("No finding dossiers supplied.")

    if review_decisions:
        lines.extend(["", "### Review decisions"])
        for decision in review_decisions:
            lines.append(
                f"- `{decision.get('decision_id', 'RD?')}` for `{decision.get('finding_id', 'F?')}`: "
                f"{decision.get('outcome')} / {decision.get('final_severity')} / {decision.get('final_confidence')} — "
                f"{decision.get('rationale', '')} Next: {decision.get('next_action', '')}"
            )

    lines.extend(["", "## Advisory remediation and validation plan"])
    if remed_items:
        for item in remed_items:
            lines.append(f"### `{item.get('finding_id', 'F?')}` [{item.get('priority', 'P?')}] {item.get('owner_role', 'Owner unknown')}")
            lines.append(f"- Recommendation: {item.get('recommendation', '')}")
            implementation = item.get("implementation_steps", [])
            if implementation:
                lines.append("- Implementation steps:")
                for step in implementation:
                    lines.append(f"  - {step}")
            validation = item.get("validation_steps", [])
            if validation:
                lines.append("- Validation steps:")
                for step in validation:
                    lines.append(f"  - {step}")
            lines.append(f"- Automation ready: {item.get('automation_ready', False)}")
            if item.get("future_automation_hook"):
                lines.append(f"- Future approval-gated automation hook: `{item.get('future_automation_hook')}`")
    else:
        lines.append("No remediation items supplied.")

    if narrative and narrative.remediation_commentary:
        lines.extend(["", f"> {narrative.remediation_commentary}"])

    lines.extend(["", "## Limitations and non-attestation statement"])
    for limitation in template.limitations:
        lines.append(f"- {limitation}")
    lines.extend([
        "- `needs_more_evidence` decisions are verification items, not confirmed vulnerability findings.",
        "- Tool failures or blocked scans are audit events, not proof of target security state.",
    ])

    lines.extend(["", "## Traceability and audit trail"])
    if claims:
        lines.append("| Claim | Finding | Evidence | Review decision | Remediation refs | Statement |")
        lines.append("|---|---|---|---|---|---|")
        for claim in claims:
            lines.append(
                f"| `{claim.claim_id}` | `{claim.finding_id}` | {_csv(claim.evidence_ids)} "
                f"| `{claim.review_decision_id}` | {_csv(claim.remediation_item_ids)} | {claim.statement} |"
            )
    else:
        lines.append("- No claims met the evidence + review traceability threshold.")
    lines.extend([
        "",
        "### Audit trail",
        "This report is generated from structured agent outputs. In Band mode, the Band room transcript is the visible collaboration trail.",
        f"- Local transcript records included: {len(transcript)}",
    ])

    return lines


class ComplianceReporterAgent(AgentCore):
    name = "compliance_reporter"
    handle = "@ASAP-Reporter"
    agent_class = "delivery_reporter"
    description = "Produces audit-ready deliverables from transcript, evidence, decisions, and remediation plans."
    capabilities = [
        Capability(name="compliance_report", description="Write evidence-linked compliance reports", safety_level="delivery"),
        Capability(name="executive_summary", description="Summarize outcomes for leadership", safety_level="delivery"),
        Capability(name="technical_appendix", description="Preserve evidence and audit trail details", safety_level="delivery"),
    ]

    async def run(self, task: AgentTask):
        self.policy.validate_scope(task.scope)
        output_dir = Path(task.inputs.get("output_dir", "reports"))
        output_dir.mkdir(parents=True, exist_ok=True)
        report_path = output_dir / f"{task.case_id}.md"
        template = get_template(task.inputs.get("compliance_template", "soc2_security_exposure_review"))

        evidence = task.inputs.get("evidence", [])
        risk = task.inputs.get("risk_decision", {})
        remediation = task.inputs.get("remediation_plan", {})
        transcript = task.inputs.get("transcript", [])

        review_decisions = risk.get("review_decisions", []) if isinstance(risk, dict) else []
        claims: list[ReportClaim] = []
        for decision in review_decisions:
            outcome = decision.get("outcome")
            if outcome not in {"confirmed", "likely", "needs_more_evidence"}:
                continue
            evidence_ids = decision.get("evidence_ids", [])
            if not evidence_ids:
                continue
            claim = ReportClaim(
                finding_id=decision.get("finding_id", "unknown"),
                statement=_build_claim_statement(decision),
                evidence_ids=evidence_ids,
                review_decision_id=decision.get("decision_id", "unknown"),
                remediation_item_ids=[decision.get("finding_id", "unknown")],
            )
            self.policy.validate_report_claim(claim)
            claims.append(claim)

        narrative: ReporterNarrative | None = None
        if is_llm_enabled():
            evidence_summary = "\n".join(
                f"- {item.get('evidence_id', '?')}: {item.get('kind', '?')} — {item.get('observation', '')[:120]}"
                for item in evidence
            ) if evidence else "No evidence."

            decisions_summary = "\n".join(
                f"- {d.get('finding_id', '?')}: {d.get('outcome', '?')} ({d.get('final_severity', '?')}) — {d.get('rationale', '')[:100]}"
                for d in review_decisions
            ) if review_decisions else "No review decisions."

            remed_items = remediation.get("items", []) if isinstance(remediation, dict) else []
            remediation_summary = "\n".join(
                f"- {r.get('finding_id', '?')} [{r.get('priority', '?')}]: {r.get('recommendation', '')[:100]}"
                for r in remed_items
            ) if remed_items else "No remediation items."

            user_prompt = REPORTER_USER_TEMPLATE.format(
                case_id=task.case_id,
                target=task.scope.target,
                description=task.scope.description,
                template_name=template.name,
                overall_risk=risk.get("overall_risk", "UNKNOWN") if isinstance(risk, dict) else "UNKNOWN",
                evidence_summary=evidence_summary,
                decisions_summary=decisions_summary,
                remediation_summary=remediation_summary,
            )
            narrative = await structured_completion(
                system_prompt=REPORTER_SYSTEM_PROMPT,
                user_prompt=user_prompt,
                response_model=ReporterNarrative,
            )
            if narrative:
                logger.info("LLM generated report narrative for %s", task.case_id)
            else:
                logger.warning("LLM returned None; using template report")

        lines = _build_report_lines(task, evidence, risk, remediation, transcript, claims, narrative, template)
        report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

        if narrative:
            summary = f"LLM wrote {template.template_id} report for {task.case_id}: {narrative.executive_summary[:150]}"
        else:
            summary = f"{template.name} generated at {report_path} ({len(claims)} traceable claims)"

        return self._result(
            task,
            status="completed",
            summary=summary,
            report_claims=claims,
            report_path=str(report_path),
        )


if __name__ == "__main__":
    cli_main(ComplianceReporterAgent())
