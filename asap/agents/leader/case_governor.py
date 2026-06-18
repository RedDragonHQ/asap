"""Leader / Case Governor agent class."""
from __future__ import annotations

from ...core.protocol import AgentTask, Capability, WorkerResult
from ..base import AgentCore, cli_main


class LeaderAgent(AgentCore):
    name = "leader"
    handle = "@ASAP-Leader"
    agent_class = "leader_governor"
    description = "Owns case state, scope, routing, approval gates, and closeout."
    capabilities = [
        Capability(name="case_governance", description="Create and govern security review cases"),
        Capability(name="task_routing", description="Route work to pluggable specialist agents"),
        Capability(name="approval_gate", description="Escalate high-impact decisions to humans"),
    ]

    async def run(self, task: AgentTask) -> WorkerResult:
        self.policy.validate_scope(task.scope)
        intent = task.intent

        if intent == "start_case":
            scanner_task = AgentTask(
                case_id=task.case_id,
                intent="collect_evidence",
                sender=self.name,
                recipient="evidence_collector",
                scope=task.scope,
                inputs={
                    "requested_evidence": [
                        "dns",
                        "whois",
                        "scan_intent_planning",
                        "governed_nmap_scan",
                        "http_headers",
                    ]
                },
            )
            return self._result(
                task,
                status="completed",
                summary="Case accepted. Leader assigned governed evidence collection through the Evidence AgentCore.",
                next_tasks=[scanner_task],
            )

        if intent == "handle_worker_result":
            worker_status = task.inputs.get("status")
            worker_result = task.inputs.get("worker_result", {})
            case_context = task.inputs.get("case_context", {})
            worker_sender = worker_result.get("sender") if isinstance(worker_result, dict) else None

            if worker_status == "needs_more_evidence":
                followup = AgentTask(
                    case_id=task.case_id,
                    intent="collect_additional_evidence",
                    sender=self.name,
                    recipient="evidence_collector",
                    scope=task.scope,
                    inputs=task.inputs.get("requested_task", {}),
                )
                return self._result(
                    task,
                    status="completed",
                    summary="Leader routed a follow-up evidence request.",
                    next_tasks=[followup],
                )

            if worker_sender == "evidence_collector" and worker_result.get("evidence"):
                review_task = AgentTask(
                    case_id=task.case_id,
                    intent="review_evidence",
                    sender=self.name,
                    recipient="review_decision",
                    scope=task.scope,
                    inputs={"evidence": worker_result.get("evidence", [])},
                    context_refs=[worker_result.get("result_id", "")],
                )
                return self._result(
                    task,
                    status="completed",
                    summary="Leader accepted evidence and routed it for evidence sufficiency review.",
                    next_tasks=[review_task],
                )

            if worker_sender == "review_decision" and worker_result.get("review_decisions"):
                remediation_task = AgentTask(
                    case_id=task.case_id,
                    intent="plan_remediation",
                    sender=self.name,
                    recipient="remediation_advisor",
                    scope=task.scope,
                    inputs={
                        "evidence": case_context.get("evidence", []),
                        "finding_dossiers": worker_result.get("finding_dossiers", []),
                        "findings": worker_result.get("findings", []),
                        "review_decisions": worker_result.get("review_decisions", []),
                    },
                    context_refs=[worker_result.get("result_id", "")],
                )
                return self._result(
                    task,
                    status="completed",
                    summary="Leader accepted review decisions and routed advisory remediation planning.",
                    next_tasks=[remediation_task],
                )

            if worker_sender == "remediation_advisor" and worker_result.get("remediation_plan"):
                reporting_task = AgentTask(
                    case_id=task.case_id,
                    intent="generate_report",
                    sender=self.name,
                    recipient="compliance_reporter",
                    scope=task.scope,
                    inputs={
                        "output_dir": "asap/reports/band-demo",
                        "evidence": case_context.get("evidence", []),
                        "risk_decision": case_context.get("risk_decision", {}),
                        "remediation_plan": worker_result.get("remediation_plan", {}),
                        "transcript": case_context.get("transcript", []),
                    },
                    context_refs=[worker_result.get("result_id", "")],
                )
                return self._result(
                    task,
                    status="completed",
                    summary="Leader accepted remediation plan and routed audit-ready reporting.",
                    next_tasks=[reporting_task],
                )

            if worker_sender == "compliance_reporter" and worker_result.get("report_path"):
                report_claims = worker_result.get("report_claims", []) or []
                report_path = worker_result.get("report_path")
                claim_count = len(report_claims) if isinstance(report_claims, list) else 0
                limitation = (
                    "Limitations: governed nmap observations are evidence of exposed services only; "
                    "no exploit validation, credential testing, data extraction, or automatic remediation was performed."
                )
                summary = (
                    f"Case {task.case_id} closed. Report: {report_path}. "
                    f"Traceable claims: {claim_count}. {limitation}"
                )
                return WorkerResult(
                    case_id=task.case_id,
                    task_id=task.task_id,
                    sender=self.name,
                    recipient="human",
                    status="completed",
                    summary=summary,
                    report_claims=[],
                    report_path=report_path,
                )

            return self._result(
                task,
                status="completed",
                summary="Leader acknowledged worker result and kept case state authoritative.",
            )

        return self._result(
            task,
            status="blocked",
            summary=f"Leader does not know how to handle intent: {intent}",
            blocker="Unsupported leader intent",
        )


if __name__ == "__main__":
    cli_main(LeaderAgent())
