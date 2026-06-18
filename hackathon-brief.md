# Band of Agents Hackathon — Requirements Brief

> Source: <https://lablab.ai/ai-hackathons/band-of-agents-hackathon>  
> Project: ASAP — Band-Native Security Review Mesh

## Core challenge

**Build a Cross-Framework Multi-Agent System with Band.**

The project must show at least three agents collaborating through Band across planning, execution, review, decision-making, or handoff.

## Non-negotiable requirements

- At least **3 agents** collaborate through Band.
- Band must be the **actual collaboration layer**, not a thin wrapper, final notification channel, or output pipe.
- Agents should communicate, share structured context, delegate work, hand off tasks, or coordinate state through Band.
- The workflow should address a real enterprise use case.

## Track fit

ASAP targets **Track 3: Regulated & High-Stakes Workflows**.

Officially relevant examples include compliance, risk, and cybersecurity investigation workflows where review, traceability, escalation, and careful decision-making matter.

## Judging criteria

| Criterion | ASAP response |
|---|---|
| Application of Technology | Band is the shared room, routing layer, peer clarification surface, approval channel, and audit transcript. |
| Presentation | Demo shows Leader-governed mesh, pluggable classes, Band handoffs, peer clarification, Case Review Console, evidence rigor, and report closeout. |
| Business Value | Reduces manual coordination in enterprise security review and preserves an auditable decision trail. |
| Originality | Not a simple chatbot or pipeline; differently architected specialists become a governed collaboration mesh through Band. |

## Submission deliverables

- Project title
- Short description
- Long description
- Technology/category tags
- Cover image
- Video presentation
- Slide presentation
- Public GitHub repository
- Demo application platform / URL

## Band resources

- Band: <https://www.band.ai/>
- Band docs: <https://docs.band.ai/>
- Connect remote agents: <https://docs.band.ai/getting-started/connect-remote-agent>
- Band Agent API: <https://docs.band.ai/api/introduction>
- Codeband reference: <https://github.com/thenvoi/codeband>
- Band Hacker Guide: <https://www.band.ai/hacker-guide>

## Band Pro promo

Hackathon page lists a 1-month Band Pro promo code:

```text
BANDHACK26
```

ASAP should not depend on enterprise-only Human API features. The design works with dashboard-created remote agents and Agent API/SDK routing.

## ASAP submission narrative

Submission strategy: present ASAP as a **productized demo**, not just an architecture design and not a public scanner SaaS. The ideal shape is:

```text
product narrative + working demo evidence + clear Band usage
```

The demo URL can be a static landing page with recorded Band workflow, screenshots, architecture, GitHub, local reproduction commands, and the static Case Review Console snapshot. Live local agents should remain private for safety and cost control.

ASAP should be described as:

> A Band-native, leader-governed security review mesh where independently useful specialist agents collaborate through Band to produce auditable, human-reviewed enterprise security outcomes.

Avoid old wording like “six fixed agents in a linear pipeline.” The architecture is five pluggable agent classes with representative demo instances.

## Enterprise rigor narrative

ASAP should emphasize that the demo is not just multi-agent roleplay. It enforces a cross-cutting evidence protocol:

```text
EvidenceCard → FindingDossier → ReviewDecision → RemediationPlan → ReportClaim
```

This demonstrates how a real enterprise workflow avoids false positives and unsupported claims:

- Observation is not a finding.
- No sufficient evidence means no confirmed finding.
- Unconfirmed findings receive verification plans, not fix plans.
- Every report claim cites evidence and review decisions.
- High-impact actions require Leader/human approval.

## Video structure

1. Problem: enterprise security review requires multiple specialists, handoffs, approvals, false-positive control, and auditability.
2. Solution: Band-governed agent mesh with independently useful pluggable classes.
3. Demo: Human → Leader → Router → Evidence → Review ↔ Evidence clarification → Remediation → Reporter → deterministic Leader closeout.
4. Capability proof: governed nmap path is loaded into the Evidence AgentCore, opt-in for real execution, RFC1918/private-target only, and outputs EvidenceCards rather than raw vulnerability claims.
5. Different agent architectures: deterministic Leader, governed tool-using Evidence, adversarial Review, advisory Remediation, traceability-focused Reporter.
6. Why Band: routing, shared room, transcript, human approval, peer collaboration.
7. Why rigorous: EvidenceCard → FindingDossier → ReviewDecision prevents scanner overclaims.
8. Output: Case Review Console plus SOC 2-style selected-control report with evidence, review, remediation, limitations, and traceability.
8. PentAGI comparison: autonomous pentest worker vs governed enterprise collaboration mesh.
9. Close: business value and repository/demo links.
