# Leader / Case Governor class

The Leader owns case state, scope, routing, approval gates, and closeout.

Representative implementation:

- `case_governor.py`

## Capability boundary

**Owns:**

- case creation and authoritative case state;
- scope and policy validation;
- routing to pluggable specialist agents;
- approval gates for high-impact actions;
- case closeout and critical-state acknowledgement.

**LLM use:**

- Leader `AgentCore` is deterministic.
- In online Band mode, the Leader may be wrapped by a locked LLM shell that only parses the human ChatOps entry request: `start_case` intent plus target/scope extraction.
- After that entry boundary, the locked shell must hand off to deterministic `AgentCore` and ASAP/1 codec output.

**Must not do:**

- collect evidence itself;
- review evidence or assign risk itself;
- plan remediation itself;
- write reports itself;
- hand-write authoritative ASAP/1 JSON;
- bypass human approval for high-impact actions.

Key invariant:

> Critical workflow state must return to the Leader.

The Leader may use the routing template to choose concrete agents, but it remains the governance authority.
