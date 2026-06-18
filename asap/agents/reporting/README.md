# Delivery / Reporting class

Reporting agents produce audit-ready deliverables from evidence, finding dossiers, review decisions, remediation plans, approvals, and transcript records.

Representative implementation:

- `compliance_reporter.py`

## Capability boundary

**Owns:**

- audit-ready report assembly;
- SOC 2 Security selected-control exposure review template;
- executive summary and finding narrative sections;
- report file generation;
- presentation of evidence, decisions, remediation, and transcript context.

**LLM use:**

- DeepSeek writes narrative sections: executive summary, finding narratives, and remediation commentary.
- Deterministic code owns `ReportClaim` creation, IDs, evidence links, review-decision links, SOC 2-style sections, traceability validation, and file assembly.
- If LLM fails, the report falls back to deterministic/template text.

**Must not do:**

- invent evidence;
- invent IDs or traceability chains;
- publish unreviewed claims as findings;
- claim vulnerabilities that Review did not confirm or mark likely;
- execute delivery side effects beyond writing the report artifact.

Key invariant:

> No traceability → no report claim.

Every report claim must cite evidence IDs and a review decision ID.
