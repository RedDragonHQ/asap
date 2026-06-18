"""Compliance-style report templates for ASAP deliverables."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class ComplianceControl:
    framework: str
    control_id: str
    title: str
    audit_question: str


@dataclass(frozen=True)
class ComplianceTemplate:
    template_id: str
    name: str
    framework: str
    sections: list[str]
    controls: list[ComplianceControl] = field(default_factory=list)
    limitations: list[str] = field(default_factory=list)


SOC2_SECURITY_EXPOSURE_REVIEW = ComplianceTemplate(
    template_id="soc2_security_exposure_review",
    name="SOC 2 Security Selected-Control Exposure Review",
    framework="SOC 2 Trust Services Criteria — Security",
    sections=[
        "Scope, authorization, and target boundary",
        "Methodology and scanner safety controls",
        "SOC 2 selected-control mapping",
        "Evidence register",
        "Findings and review decisions",
        "Advisory remediation and validation plan",
        "Limitations and non-attestation statement",
        "Traceability and audit trail",
    ],
    controls=[
        ComplianceControl(
            framework="SOC 2",
            control_id="CC6.6",
            title="Logical access and boundary protection",
            audit_question="Are exposed services understood, authorized, and restricted to appropriate access paths?",
        ),
        ComplianceControl(
            framework="SOC 2",
            control_id="CC7.1",
            title="Security monitoring and anomaly detection",
            audit_question="Does the organization monitor system components for security-relevant exposure and anomalies?",
        ),
        ComplianceControl(
            framework="SOC 2",
            control_id="CC7.2",
            title="Monitoring changes and security events",
            audit_question="Are changes in service exposure reviewed and routed for appropriate follow-up?",
        ),
    ],
    limitations=[
        "This deliverable is not a SOC 2 audit opinion or attestation report.",
        "The review is limited to the authorized scope and evidence supplied to ASAP agents.",
        "Open service observations do not prove exploitability or CVE applicability without additional evidence.",
        "No automatic remediation or configuration change was executed by ASAP.",
    ],
)

TEMPLATES = {
    SOC2_SECURITY_EXPOSURE_REVIEW.template_id: SOC2_SECURITY_EXPOSURE_REVIEW,
}


def get_template(template_id: str) -> ComplianceTemplate:
    return TEMPLATES.get(template_id, SOC2_SECURITY_EXPOSURE_REVIEW)


def default_template() -> ComplianceTemplate:
    return SOC2_SECURITY_EXPOSURE_REVIEW
