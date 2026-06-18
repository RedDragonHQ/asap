from __future__ import annotations

import os
import unittest
from unittest.mock import patch

from asap.agents.review import evidence_sufficiency_reviewer as reviewer
from asap.agents.review.evidence_sufficiency_reviewer import (
    ReviewCritiqueOutput,
    ReviewDecisionAgent,
    ReviewOutput,
    _extract_risky_service_hints,
    _validate_review_output,
)
from asap.core.policy import DEFAULT_POLICY, PolicyError
from asap.core.protocol import (
    AgentTask,
    EvidenceCard,
    Finding,
    FindingDossier,
    ReviewDecision,
    RiskDecision,
    TaskScope,
)


def evidence_card() -> EvidenceCard:
    return EvidenceCard(
        evidence_id="E1",
        kind="network_exposure",
        observation="Governed nmap observed open TCP port 3389 on 192.168.1.10 with service family 'ms-wbt-server'.",
        source="governed_nmap_xml",
        source_quality="tool_output",
        confidence="medium",
        supports=["open_tcp_service_observed", "service_family_hint"],
        does_not_support=["exploitability", "confirmed_vulnerability", "cve_applicability"],
        raw_excerpt="192.168.1.10:3389/tcp ms-wbt-server",
        collected_by="evidence_collector",
    )


def review_output(summary: str = "review complete") -> ReviewOutput:
    dossier = FindingDossier(
        finding_id="F1",
        title="RDP exposure requires owner review",
        claim="Observed RDP exposure should be reviewed by the infrastructure owner.",
        status="likely",
        severity="MEDIUM",
        confidence="medium",
        evidence_ids=["E1"],
        missing_evidence=[],
        rationale="Governed nmap observed RDP exposure; this supports review, not exploitability proof.",
    )
    decision = ReviewDecision(
        finding_id="F1",
        outcome="likely",
        final_status="likely",
        final_severity="MEDIUM",
        final_confidence="medium",
        evidence_ids=["E1"],
        rationale="Evidence supports a conservative exposure review recommendation.",
        next_action="create_advisory_remediation_plan",
    )
    finding = Finding(
        finding_id="F1",
        title=dossier.title,
        severity="MEDIUM",
        confidence="medium",
        status="likely",
        evidence_ids=["E1"],
        rationale=decision.rationale,
    )
    risk = RiskDecision(
        overall_risk="MEDIUM",
        rationale="RDP exposure is review-worthy but not proof of compromise.",
        finding_dossiers=[dossier],
        review_decisions=[decision],
        confirmed_findings=[finding],
        disputed_findings=[],
    )
    return ReviewOutput(
        finding_dossiers=[dossier],
        review_decisions=[decision],
        findings=[finding],
        risk_decision=risk,
        summary=summary,
    )


class ReviewArchitectureTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.old_llm_mode = os.environ.get("ASAP_LLM_MODE")
        self.old_arch = os.environ.get("ASAP_REVIEW_ARCHITECTURE")

    def tearDown(self) -> None:
        self._restore("ASAP_LLM_MODE", self.old_llm_mode)
        self._restore("ASAP_REVIEW_ARCHITECTURE", self.old_arch)

    def _restore(self, key: str, value: str | None) -> None:
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value

    def task(self) -> AgentTask:
        return AgentTask(
            case_id="ASAP-REVIEW-TEST",
            intent="review_evidence",
            sender="leader",
            recipient="review_decision",
            scope=TaskScope(target="192.168.1.10"),
            inputs={"evidence": [evidence_card().to_dict()]},
        )

    async def test_adversarial_mode_runs_candidate_critique_and_adjudication(self) -> None:
        os.environ["ASAP_REVIEW_ARCHITECTURE"] = "adversarial"
        calls: list[str] = []

        async def fake_structured_completion(*, response_model, **kwargs):
            calls.append(response_model.__name__)
            if response_model is ReviewCritiqueOutput:
                return ReviewCritiqueOutput(
                    overclaims=["Do not treat RDP as compromise."],
                    missing_evidence=["authentication and ACL context"],
                    required_downgrades=[],
                    false_positive_concerns=["service may be intentionally restricted"],
                    adjudication_guidance="Keep as likely exposure review, not confirmed vulnerability.",
                )
            return review_output(summary=f"{len(calls)}")

        with patch.object(reviewer, "is_llm_enabled", return_value=True), patch.object(
            reviewer, "structured_completion", fake_structured_completion
        ):
            result = await ReviewDecisionAgent().run(self.task())

        self.assertEqual(result.status, "completed")
        self.assertEqual(calls, ["ReviewOutput", "ReviewCritiqueOutput", "ReviewOutput"])
        self.assertIn("Adversarial LLM reviewed evidence", result.summary)

    async def test_single_pass_escape_hatch_preserves_old_shape(self) -> None:
        os.environ["ASAP_REVIEW_ARCHITECTURE"] = "single_pass"
        calls: list[str] = []

        async def fake_structured_completion(*, response_model, **kwargs):
            calls.append(response_model.__name__)
            return review_output()

        with patch.object(reviewer, "is_llm_enabled", return_value=True), patch.object(
            reviewer, "structured_completion", fake_structured_completion
        ):
            result = await ReviewDecisionAgent().run(self.task())

        self.assertEqual(result.status, "completed")
        self.assertEqual(calls, ["ReviewOutput"])
        self.assertIn("Single-pass LLM reviewed evidence", result.summary)

    def test_risky_service_hints_are_advisory(self) -> None:
        hints = _extract_risky_service_hints([evidence_card().to_dict()])

        self.assertTrue(any("RDP / 3389" in hint for hint in hints))
        self.assertTrue(all("not exploitability proof" in hint for hint in hints))

    def test_validation_rejects_unknown_evidence_ids(self) -> None:
        output = review_output()
        output.review_decisions[0].evidence_ids = ["MISSING"]

        with self.assertRaises(PolicyError):
            _validate_review_output(output, DEFAULT_POLICY, [evidence_card().to_dict()])

    def test_validation_rejects_high_confirmed_banner_only_overclaim(self) -> None:
        output = review_output()
        output.finding_dossiers[0].status = "confirmed"
        output.finding_dossiers[0].severity = "HIGH"
        output.review_decisions[0].outcome = "confirmed"
        output.review_decisions[0].final_status = "confirmed"
        output.review_decisions[0].final_severity = "HIGH"

        with self.assertRaises(PolicyError):
            _validate_review_output(output, DEFAULT_POLICY, [evidence_card().to_dict()])


if __name__ == "__main__":
    unittest.main()
