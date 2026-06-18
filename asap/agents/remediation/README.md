# Action Planning / Remediation class

Remediation agents convert reviewed findings into advisory action plans. They do not execute changes in this demo.

Representative implementation:

- `remediation_advisor.py`

## Capability boundary

**Owns:**

- advisory `RemediationPlan` output;
- prioritized remediation or verification items;
- owner role assignment;
- implementation and validation steps;
- future automation hook labels.

**LLM use:**

- DeepSeek plans context-specific remediation for confirmed/likely findings and verification plans for unconfirmed findings.
- Structured output is validated against remediation protocol models.
- If LLM fails, the agent falls back to template-based advisory plans.

**Must not do:**

- execute changes;
- auto-patch systems;
- create fix plans for findings that only need more evidence;
- bypass approval gates for future automation hooks;
- claim remediation has been applied.

Key invariant:

> Unconfirmed finding → verification plan, not fix plan.

Future execution or auto-patch agents must be approval-gated by Leader/human policy.
