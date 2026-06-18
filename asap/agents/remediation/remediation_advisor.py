"""Representative Action Planning / Remediation agent.

LLM-driven: DeepSeek generates context-specific remediation plans based on
reviewed findings and risk decisions. Advisory only — no auto-patching.
Falls back to template-based plans when LLM is unavailable.
"""
from __future__ import annotations

import json
import logging
from typing import Any

from pydantic import BaseModel, Field

from ...core.llm import is_llm_enabled, structured_completion
from ...core.protocol import AgentTask, Capability, RemediationItem, RemediationPlan
from ..base import AgentCore, cli_main

logger = logging.getLogger(__name__)

REMEDIATION_SYSTEM_PROMPT = """\
You are a remediation advisor for a security review workflow. Your role is to \
convert reviewed findings into advisory remediation plans. You do NOT execute \
any changes — your output is advisory only.

Rules:
- Only create fix plans for findings with outcome: confirmed or likely.
- For needs_more_evidence or not_confirmed findings, create VERIFICATION \
plans (collect more evidence), not fix plans.
- Priority: P0 (critical, immediate), P1 (high, urgent), P2 (medium), \
P3 (low), P4 (informational/verification only).
- Each RemediationItem needs:
  - finding_id: match to the review decision's finding_id
  - priority: P0-P4
  - recommendation: specific, actionable advice
  - owner_role: which team should handle this
  - implementation_steps: ordered list of concrete steps
  - validation_steps: how to verify the fix worked
  - automation_ready: false (this demo does not auto-execute)
  - future_automation_hook: name of the future automation entry point

Be specific to the finding. Don't give generic "review your configuration" \
advice — reference the actual evidence and risk from the review decisions."""

REMEDIATION_USER_TEMPLATE = """\
Case: {case_id}

Review decisions:
{review_json}

Findings:
{findings_json}

Generate advisory remediation items for these reviewed findings. \
Use the respond function."""


class RemediationOutput(BaseModel):
    """LLM structured output for remediation planning."""
    items: list[RemediationItem]
    summary: str = "Advisory remediation plan generated."
    notes: str = "No automatic remediation was executed. This plan is advisory."


def _build_fixture_plan(task: AgentTask) -> RemediationOutput:
    """Template-based fallback when LLM is unavailable."""
    review_decisions = task.inputs.get("review_decisions", [])
    findings = task.inputs.get("findings", [])
    items: list[RemediationItem] = []

    if review_decisions:
        for decision in review_decisions:
            finding_id = decision.get("finding_id", "F?") if isinstance(decision, dict) else "F?"
            outcome = decision.get("outcome", "unknown") if isinstance(decision, dict) else "unknown"
            if outcome in {"confirmed", "likely"}:
                items.append(RemediationItem(
                    finding_id=finding_id, priority="P3",
                    recommendation="Confirm service ownership and restrict externally exposed administrative services to approved networks where feasible.",
                    owner_role="Infrastructure / Network Team",
                    implementation_steps=[
                        "Confirm business owner for each exposed service.",
                        "Restrict administrative ports to VPN or trusted CIDRs when feasible.",
                        "Document accepted external exposure in the service inventory.",
                    ],
                    validation_steps=[
                        "Run a scoped external scan from an untrusted network.",
                        "Confirm only approved ports remain externally reachable.",
                    ],
                    automation_ready=False,
                    future_automation_hook="approval_gated_firewall_change_proposal",
                ))
            else:
                items.append(RemediationItem(
                    finding_id=finding_id, priority="P4",
                    recommendation="Collect missing evidence before proposing a fix; treat this as a verification task.",
                    owner_role="Security Engineering",
                    implementation_steps=[
                        "Collect the missing evidence listed in the Finding Dossier.",
                        "Ask a Review Agent to re-evaluate the dossier before any fix is proposed.",
                    ],
                    validation_steps=["Confirm a new ReviewDecision exists before including a fix in the final report."],
                    automation_ready=False,
                    future_automation_hook="evidence_collection_ticket",
                ))
    elif findings:
        for idx, finding in enumerate(findings, start=1):
            finding_id = finding.get("finding_id", f"F{idx}") if isinstance(finding, dict) else f"F{idx}"
            items.append(RemediationItem(
                finding_id=finding_id, priority="P2",
                recommendation="Review the finding and apply least-exposure controls.",
                owner_role="Security Engineering / Service Owner",
                implementation_steps=[
                    "Validate the finding with the evidence owner.",
                    "Choose the least-disruptive mitigation path.",
                    "Prepare a change ticket for human approval.",
                ],
                validation_steps=[
                    "Re-run the relevant evidence collection task.",
                    "Have the Review Agent confirm that the risk decision changed as expected.",
                ],
                automation_ready=False,
                future_automation_hook="approval_gated_patch_or_ticket_creation",
            ))
    else:
        items.append(RemediationItem(
            finding_id="UNREVIEWED", priority="P4",
            recommendation="No reviewed finding was supplied. Generate a verification plan instead of a fix plan.",
            owner_role="Security Engineering",
            implementation_steps=["Run evidence sufficiency review before planning remediation."],
            validation_steps=["Confirm reviewed findings exist."],
            automation_ready=False,
        ))

    return RemediationOutput(
        items=items,
        summary="Advisory remediation plan generated from reviewed decisions. No automatic changes executed.",
    )


class RemediationAdvisorAgent(AgentCore):
    name = "remediation_advisor"
    handle = "@ASAP-Remediation"
    agent_class = "action_planner"
    description = "Turns reviewed findings into advisory remediation plans without executing changes."
    capabilities = [
        Capability(name="fix_planning", description="Create prioritized mitigation plans", safety_level="delivery"),
        Capability(name="validation_steps", description="Define post-fix validation steps", safety_level="delivery"),
        Capability(
            name="future_patch_hook",
            description="Reserve an explicit approval-gated hook for future auto-remediation",
            safety_level="high_impact",
            requires_leader_approval=True,
        ),
    ]

    async def run(self, task: AgentTask):
        self.policy.validate_scope(task.scope)

        if is_llm_enabled():
            review_decisions = task.inputs.get("review_decisions", [])
            findings = task.inputs.get("findings", [])
            user_prompt = REMEDIATION_USER_TEMPLATE.format(
                case_id=task.case_id,
                review_json=json.dumps(review_decisions, indent=2, ensure_ascii=False),
                findings_json=json.dumps(findings, indent=2, ensure_ascii=False),
            )
            result = await structured_completion(
                system_prompt=REMEDIATION_SYSTEM_PROMPT,
                user_prompt=user_prompt,
                response_model=RemediationOutput,
            )
            if result is not None:
                plan = RemediationPlan(case_id=task.case_id, items=result.items, notes=result.notes)
                logger.info("LLM generated %d remediation items", len(result.items))
                # Build rich summary showing LLM remediation analysis
                item_summaries = "; ".join(
                    f"{item.finding_id}[{item.priority}]: {item.recommendation[:60]}"
                    for item in result.items[:4]
                )
                summary = f"LLM planned {len(result.items)} remediation items — {item_summaries}"
                return self._result(
                    task,
                    status="completed",
                    summary=summary,
                    remediation_plan=plan,
                )
            logger.warning("LLM returned None; falling back to fixture plan")

        # Fixture fallback
        fixture = _build_fixture_plan(task)
        plan = RemediationPlan(case_id=task.case_id, items=fixture.items, notes=fixture.notes)
        return self._result(
            task,
            status="completed",
            summary=fixture.summary,
            remediation_plan=plan,
        )


if __name__ == "__main__":
    cli_main(RemediationAdvisorAgent())
