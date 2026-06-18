# Review / Decision class

Review agents turn evidence into rigorously reviewed findings. They own the EvidenceCard → FindingDossier → ReviewDecision gate.

Representative implementation:

- `evidence_sufficiency_reviewer.py`

## Capability boundary

**Owns:**

- evidence sufficiency analysis;
- false-positive challenge;
- `FindingDossier` construction;
- `ReviewDecision` and risk decision output;
- downgrade / missing-evidence rationale.

**LLM use:**

- DeepSeek evaluates evidence cards through a layered architecture: candidate evaluator → skeptic critic → final adjudicator.
- The candidate pass groups evidence into candidate findings.
- The skeptic pass challenges scanner/banner overclaims, missing evidence, and false-positive risks.
- The final adjudicator produces `FindingDossier`, `ReviewDecision`, compact findings, and `RiskDecision` objects.
- Structured output is validated against protocol models and SafetyPolicy.
- If LLM fails, the agent falls back to single-pass review or a safe fixture review that downgrades weak CVE claims.

**Must not do:**

- treat scanner output or banner hints as confirmed vulnerabilities by itself;
- treat risky-service hints as exploitability proof;
- confirm HIGH/CRITICAL findings without strong evidence;
- plan remediation directly;
- write report claims directly;
- bypass Leader/human approval for high-impact follow-up.

Key invariant:

> No sufficient evidence → no confirmed finding.

Additional concrete reviewers can be added here, such as CVSS reviewers, false-positive reviewers, legal reviewers, and compliance policy reviewers.
