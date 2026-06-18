from __future__ import annotations

import unittest

from asap.core.protocol import (
    AgentTask,
    EvidenceCard,
    Finding,
    RemediationItem,
    RemediationPlan,
    ReportClaim,
    ReviewDecision,
    RiskDecision,
    TaskScope,
    WorkerResult,
)
from asap.transports.band_codec import encode_agent_task, encode_worker_result
from dashboard.case_snapshot import build_case_snapshot


class DashboardSnapshotTests(unittest.TestCase):
    def test_snapshot_merges_asap_blocks_into_case_view(self) -> None:
        scope = TaskScope(target="scanme.nmap.org")
        start = AgentTask(case_id="ASAP-TEST-DASH", intent="start_case", sender="human", recipient="leader", scope=scope)
        evidence_task = AgentTask(
            case_id="ASAP-TEST-DASH",
            intent="collect_evidence",
            sender="leader",
            recipient="evidence_collector",
            scope=scope,
        )
        evidence = EvidenceCard(
            evidence_id="EV-1",
            kind="http_header",
            observation="HTTP service exposes an outdated-looking banner.",
            source="mock_kali",
            confidence="medium",
            supports=["F-1"],
        )
        evidence_result = WorkerResult(
            case_id="ASAP-TEST-DASH",
            task_id=evidence_task.task_id,
            sender="evidence_collector",
            recipient="leader",
            status="completed",
            summary="Collected one external evidence card.",
            evidence=[evidence],
        )
        review = ReviewDecision(
            finding_id="F-1",
            outcome="likely",
            final_status="likely",
            final_severity="LOW",
            final_confidence="medium",
            evidence_ids=["EV-1"],
            rationale="Banner evidence is weak but useful for advisory review.",
            next_action="Verify package versions before claiming vulnerability.",
        )
        risk = RiskDecision(overall_risk="LOW", rationale="No exploit validation; advisory only.", review_decisions=[review])
        finding = Finding(
            finding_id="F-1",
            title="Potential outdated HTTP service",
            severity="LOW",
            confidence="medium",
            status="likely",
            evidence_ids=["EV-1"],
            rationale="Supported by banner evidence only.",
        )
        review_result = WorkerResult(
            case_id="ASAP-TEST-DASH",
            task_id="TASK-REVIEW",
            sender="review_decision",
            recipient="leader",
            status="completed",
            summary="Reviewed evidence and downgraded weak claims.",
            review_decisions=[review],
            findings=[finding],
            risk_decision=risk,
        )
        remediation_plan = RemediationPlan(
            case_id="ASAP-TEST-DASH",
            items=[
                RemediationItem(
                    finding_id="F-1",
                    priority="P3",
                    recommendation="Verify and patch the HTTP service if outdated.",
                    owner_role="Infrastructure owner",
                    implementation_steps=["Check package inventory", "Patch if required"],
                    validation_steps=["Re-check banner and version inventory"],
                )
            ],
        )
        remediation_result = WorkerResult(
            case_id="ASAP-TEST-DASH",
            task_id="TASK-REMEDIATION",
            sender="remediation_advisor",
            recipient="leader",
            status="completed",
            summary="Created advisory remediation plan.",
            remediation_plan=remediation_plan,
        )
        report_result = WorkerResult(
            case_id="ASAP-TEST-DASH",
            task_id="TASK-REPORT",
            sender="compliance_reporter",
            recipient="leader",
            status="completed",
            summary="Generated traceable report.",
            report_path="asap/reports/local-demo/ASAP-TEST-DASH.md",
            report_claims=[
                ReportClaim(
                    claim_id="RC-1",
                    finding_id="F-1",
                    statement="The HTTP service may require patch verification.",
                    evidence_ids=["EV-1"],
                    review_decision_id=review.decision_id,
                    remediation_item_ids=["F-1"],
                )
            ],
        )

        messages = [
            {"id": "m1", "content": encode_agent_task(start), "sender_name": "Human", "sender_type": "User"},
            {"id": "m2", "content": encode_agent_task(evidence_task), "sender_name": "ASAP-Leader", "sender_type": "Agent"},
            {"id": "m3", "content": encode_worker_result(evidence_result), "sender_name": "ASAP-Evidence", "sender_type": "Agent"},
            {"id": "m4", "content": encode_worker_result(review_result), "sender_name": "ASAP-RiskReviewer", "sender_type": "Agent"},
            {"id": "m5", "content": encode_worker_result(remediation_result), "sender_name": "ASAP-Remediation", "sender_type": "Agent"},
            {"id": "m6", "content": encode_worker_result(report_result), "sender_name": "ASAP-Reporter", "sender_type": "Agent"},
        ]

        snapshot = build_case_snapshot(
            room={"id": "room-1", "title": "ASAP Demo", "task_id": "ASAP-TEST-DASH"},
            participants=[],
            messages=messages,
            mode="sample",
        )

        self.assertEqual(snapshot["console"]["name"], "Case Review Console")
        self.assertIn("Governed ScanIntent/nmap evidence", snapshot["console"]["capabilities"])
        self.assertTrue(snapshot["cards"])
        self.assertTrue(any(card["type"] == "evidence" for card in snapshot["cards"]))
        self.assertTrue(any(card["type"] == "review" for card in snapshot["cards"]))
        self.assertTrue(any(card["type"] == "report" for card in snapshot["cards"]))
        self.assertEqual(snapshot["case"]["case_id"], "ASAP-TEST-DASH")
        self.assertEqual(snapshot["case"]["target"], "scanme.nmap.org")
        self.assertEqual(snapshot["case"]["status"], "report_completed")
        self.assertEqual(len(snapshot["evidence"]), 1)
        self.assertEqual(len(snapshot["review"]["review_decisions"]), 1)
        self.assertEqual(len(snapshot["remediation"]["items"]), 1)
        self.assertEqual(len(snapshot["report"]["claims"]), 1)
        self.assertEqual(snapshot["traceability"][0]["evidence"][0]["evidence_id"], "EV-1")
        statuses = {item["key"]: item["status"] for item in snapshot["timeline"]}
        self.assertEqual(statuses["evidence"], "complete")
        self.assertEqual(statuses["review"], "complete")
        self.assertEqual(statuses["remediation"], "complete")
        self.assertEqual(statuses["report"], "complete")

    def test_room_without_asap_blocks_still_renders(self) -> None:
        snapshot = build_case_snapshot(
            room={"id": "room-empty", "title": "Empty Room"},
            participants=[{"id": "p1", "name": "ASAP-Leader", "type": "Agent", "role": "member", "status": "active"}],
            messages=[{"id": "m1", "content": "hello", "sender_name": "Human", "sender_type": "User"}],
            mode="sample",
        )

        self.assertEqual(snapshot["case"]["case_id"], "room-empty")
        self.assertEqual(snapshot["case"]["status"], "waiting")
        self.assertEqual(snapshot["timeline"][0]["status"], "pending")
        self.assertEqual(snapshot["transcript"][0]["asap"], [])


if __name__ == "__main__":
    unittest.main()
