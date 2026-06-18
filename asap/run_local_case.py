#!/usr/bin/env python3
"""Run a local ASAP smoke case without Band.

This proves each agent class is independently useful. Band mode uses the same
protocol objects but replaces this local in-process transport with Band routing.
"""
from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

from asap.core.protocol import AgentTask, TaskScope
from asap.routing import Router
from asap.transports.local import LocalTransport


async def run_case(target: str, case_id: str, output_dir: Path, compliance_template: str, scope_note: str | None = None) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    transport = LocalTransport(output_dir / f"{case_id}.transcript.jsonl")
    router = Router()
    scope = TaskScope(target=target, notes=scope_note)

    leader_route = router.route("start_case")
    start = AgentTask(
        case_id=case_id,
        intent="start_case",
        sender="human",
        recipient=leader_route.selected_agent,
        scope=scope,
        inputs={"business_context": "hackathon demo, non-invasive authorized review"},
    )
    leader_result = await transport.send(start)

    evidence_route = router.route("collect_evidence")
    evidence_task = leader_result.next_tasks[0].model_copy(update={"recipient": evidence_route.selected_agent})
    evidence_result = await transport.send(evidence_task)

    review_route = router.route("review_evidence")
    review_task = AgentTask(
        case_id=case_id,
        intent="review_evidence",
        sender="leader",
        recipient=review_route.selected_agent,
        scope=scope,
        inputs={"evidence": [item.to_dict() for item in evidence_result.evidence]},
    )
    review_result = await transport.send(review_task)

    remediation_route = router.route("plan_remediation")
    remediation_task = AgentTask(
        case_id=case_id,
        intent="plan_remediation",
        sender="leader",
        recipient=remediation_route.selected_agent,
        scope=scope,
        inputs={
            "evidence": [item.to_dict() for item in evidence_result.evidence],
            "finding_dossiers": [item.to_dict() for item in review_result.finding_dossiers],
            "findings": [item.to_dict() for item in review_result.findings],
            "review_decisions": [item.to_dict() for item in review_result.review_decisions],
        },
    )
    remediation_result = await transport.send(remediation_task)

    reporter_route = router.route("generate_report")
    reporter_task = AgentTask(
        case_id=case_id,
        intent="generate_report",
        sender="leader",
        recipient=reporter_route.selected_agent,
        scope=scope,
        inputs={
            "output_dir": str(output_dir),
            "evidence": [item.to_dict() for item in evidence_result.evidence],
            "risk_decision": review_result.risk_decision.to_dict() if review_result.risk_decision else {},
            "remediation_plan": remediation_result.remediation_plan.to_dict() if remediation_result.remediation_plan else {},
            "transcript": transport.transcript.read_all(),
            "compliance_template": compliance_template,
        },
    )
    report_result = await transport.send(reporter_task)

    summary = {
        "case_id": case_id,
        "target": target,
        "routes": {
            "leader": leader_route.to_dict(),
            "evidence": evidence_route.to_dict(),
            "review": review_route.to_dict(),
            "remediation": remediation_route.to_dict(),
            "reporting": reporter_route.to_dict(),
        },
        "transcript": str(transport.transcript.path),
        "report": report_result.report_path,
        "compliance_template": compliance_template,
        "note": "Local transport proves independent agent capabilities; Band transport provides collaboration/governance/audit room.",
    }
    print(json.dumps(summary, indent=2, ensure_ascii=False))


def main() -> None:
    parser = argparse.ArgumentParser(description="Run local ASAP representative mesh")
    parser.add_argument("--target", default="scanme.nmap.org")
    parser.add_argument("--case-id", default="ASAP-DEMO-001")
    parser.add_argument("--output-dir", default="asap/reports/local-demo")
    parser.add_argument("--compliance-template", default="soc2_security_exposure_review")
    parser.add_argument("--scope-note", default=None, help="Optional natural-language scan/review request; raw nmap flags are not accepted")
    args = parser.parse_args()
    asyncio.run(run_case(args.target, args.case_id, Path(args.output_dir), args.compliance_template, args.scope_note))


if __name__ == "__main__":
    main()
