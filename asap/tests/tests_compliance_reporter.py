from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from asap.agents.reporting.compliance_reporter import ComplianceReporterAgent
from asap.core.protocol import AgentTask, TaskScope


class ComplianceReporterTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.old_llm_mode = os.environ.get("ASAP_LLM_MODE")
        os.environ["ASAP_LLM_MODE"] = "mock"

    def tearDown(self) -> None:
        if self.old_llm_mode is None:
            os.environ.pop("ASAP_LLM_MODE", None)
        else:
            os.environ["ASAP_LLM_MODE"] = self.old_llm_mode

    async def test_soc2_template_report_contains_traceable_sections(self) -> None:
        evidence = [
            {
                "evidence_id": "E1",
                "kind": "target_scope",
                "observation": "Assessment target is 192.168.1.10.",
                "source": "case_brief",
                "source_quality": "direct_observation",
                "confidence": "high",
                "supports": ["target_in_scope"],
                "does_not_support": ["vulnerability_presence"],
            },
            {
                "evidence_id": "E2",
                "kind": "network_exposure",
                "observation": "Governed nmap observed open TCP port 22 on 192.168.1.10 with service family ssh.",
                "source": "governed_nmap_xml",
                "source_quality": "tool_output",
                "confidence": "medium",
                "supports": ["open_tcp_service_observed", "service_family_hint"],
                "does_not_support": ["exploitability", "confirmed_vulnerability", "cve_applicability"],
                "raw_excerpt": "192.168.1.10:22/tcp ssh",
            },
        ]
        risk = {
            "overall_risk": "LOW",
            "finding_dossiers": [
                {
                    "finding_id": "F1",
                    "title": "Exposed SSH requires ownership review",
                    "claim": "Observed SSH exposure should be reviewed.",
                    "status": "likely",
                    "severity": "LOW",
                    "confidence": "medium",
                    "evidence_ids": ["E2"],
                    "missing_evidence": [],
                    "false_positive_checks": [
                        {"check": "service_observed", "result": "passed", "reason": "nmap observed an open service"}
                    ],
                    "control_mapping": [
                        {"framework": "SOC 2", "control": "CC6.6", "rationale": "Boundary exposure should be reviewed."}
                    ],
                    "rationale": "Open service observation supports exposure review only.",
                },
                {
                    "finding_id": "D1",
                    "title": "No confirmed CVE claim from banner",
                    "claim": "A specific CVE may apply.",
                    "status": "needs_more_evidence",
                    "severity": "INFO",
                    "confidence": "high",
                    "evidence_ids": ["E2"],
                    "missing_evidence": ["exact affected version"],
                    "false_positive_checks": [
                        {"check": "cve_applicability_confirmed", "result": "failed", "reason": "banner is insufficient"}
                    ],
                    "control_mapping": [],
                    "rationale": "CVE applicability is not confirmed.",
                },
            ],
            "review_decisions": [
                {
                    "decision_id": "RD-1",
                    "finding_id": "F1",
                    "outcome": "likely",
                    "final_status": "likely",
                    "final_severity": "LOW",
                    "final_confidence": "medium",
                    "evidence_ids": ["E2"],
                    "rationale": "Exposure review is supported; exploitability is not proven.",
                    "next_action": "create_advisory_remediation_plan",
                },
                {
                    "decision_id": "RD-2",
                    "finding_id": "D1",
                    "outcome": "needs_more_evidence",
                    "final_status": "needs_more_evidence",
                    "final_severity": "INFO",
                    "final_confidence": "high",
                    "evidence_ids": ["E2"],
                    "rationale": "Exact version and CVE applicability are missing.",
                    "next_action": "report_as_reviewed_not_confirmed",
                },
            ],
        }
        remediation = {
            "items": [
                {
                    "finding_id": "F1",
                    "priority": "P3",
                    "recommendation": "Confirm owner and restrict SSH to trusted access paths.",
                    "owner_role": "Infrastructure Team",
                    "implementation_steps": ["Confirm business owner", "Restrict access where feasible"],
                    "validation_steps": ["Re-run governed scan"],
                    "automation_ready": False,
                    "future_automation_hook": "approval_gated_firewall_change_proposal",
                }
            ],
            "notes": "No automatic remediation was executed.",
        }

        with tempfile.TemporaryDirectory() as tmpdir:
            task = AgentTask(
                case_id="ASAP-REPORT-TEST",
                intent="generate_report",
                sender="leader",
                recipient="compliance_reporter",
                scope=TaskScope(target="192.168.1.10"),
                inputs={
                    "output_dir": tmpdir,
                    "evidence": evidence,
                    "risk_decision": risk,
                    "remediation_plan": remediation,
                    "transcript": [],
                    "compliance_template": "soc2_security_exposure_review",
                },
            )

            result = await ComplianceReporterAgent().run(task)
            report = Path(result.report_path).read_text(encoding="utf-8")

        self.assertEqual(result.status, "completed")
        self.assertIn("## Compliance template", report)
        self.assertIn("SOC 2 selected-control mapping", report)
        self.assertIn("## Evidence register", report)
        self.assertIn("## Findings and review decisions", report)
        self.assertIn("## Advisory remediation and validation plan", report)
        self.assertIn("## Limitations and non-attestation statement", report)
        self.assertIn("## Traceability and audit trail", report)
        self.assertIn("RD-1", report)
        self.assertIn("RD-2", report)
        self.assertIn("not a SOC 2 audit opinion", report)
        self.assertTrue(result.report_claims)
        for claim in result.report_claims:
            self.assertTrue(claim.evidence_ids)
            self.assertTrue(claim.review_decision_id)
        self.assertIn("needs more evidence before confirmation", report)


if __name__ == "__main__":
    unittest.main()
