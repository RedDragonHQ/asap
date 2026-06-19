# ASAP Agent Extension Skill

> Pairing: this prompt/procedure uses `python -m asap.scaffold_agent` as the deterministic standardization tool for adding new ASAP specialist agents.

Use this skill when adding a new ASAP specialist under an existing agent class without rewriting Leader.

---

## 1. Extension contract

Every ASAP specialist must preserve the same transport-agnostic contract:

```text
AgentTask → AgentCore.run() → WorkerResult
```

The extension point is the concrete `AgentCore`, manifest entry, and route candidate. Do not change Leader just to add a new specialist.

---

## 2. Required decisions before running the tool

Decide these explicitly:

1. **Agent class**
   - `evidence_collector`
   - `review_decision`
   - `action_planner`
   - `delivery_reporter`
   - `leader_governor` only for governor variants; avoid unless intentionally changing case governance.
2. **Concrete name** — snake_case, e.g. `http_header_collector`.
3. **Band handle** — must start with `@ASAP-`, e.g. `@ASAP-HTTPHeaders`.
4. **Route intent** — usually inherited from the class:
   - Evidence → `collect_evidence`
   - Review → `review_evidence`
   - Remediation → `plan_remediation`
   - Reporting → `generate_report`
5. **Safety level**
   - `passive` for parsing/review-only work;
   - `active` for scoped collection;
   - `validation` for bounded verification;
   - `high_impact` only when Leader/human approval is mandatory;
   - `delivery` for report/ticket-like deliverables.
6. **Approval requirement** — set when the specialist can expand scope, validate exploit-like behavior, alter systems, or trigger external side effects.

---

## 3. Run the standardization tool

Dry-run first:

```bash
PYTHONPATH=/home/kali/pro1/bandai .venv/bin/python -m asap.scaffold_agent \
  --class evidence_collector \
  --name http_header_collector \
  --handle @ASAP-HTTPHeaders \
  --dry-run
```

Generate files after reviewing the plan:

```bash
PYTHONPATH=/home/kali/pro1/bandai .venv/bin/python -m asap.scaffold_agent \
  --class evidence_collector \
  --name http_header_collector \
  --handle @ASAP-HTTPHeaders \
  --write-snippets
```

The tool standardizes:

- module path;
- class name;
- prompt path;
- placeholder-safe `AgentCore` implementation;
- test stub;
- manifest snippet;
- route candidate snippet;
- safety-level defaults by agent class.

---

## 4. Registration workflow

After scaffolding, do not blindly promote the new specialist.

1. Review the generated `run()` placeholder and replace it with real specialist logic.
2. Check the prompt boundary in `asap/agents/<class>/prompts/<name>.md`.
3. Add the manifest snippet to the local or deployment manifest.
4. Add the route candidate deliberately:
   - default candidate only if it should replace the current representative implementation;
   - fallback candidate if it is optional or domain-specific;
   - approval-gated if it can do high-impact work.
5. Verify the Dashboard Agent Mesh still loads.

---

## 5. Safety rules

- Evidence specialists emit `EvidenceCard`s, not vulnerability claims.
- Review specialists decide evidence sufficiency; they do not launch unapproved scans.
- Remediation specialists are advisory unless a future approval-gated executor is explicitly added.
- Reporter specialists must not invent evidence, IDs, review decisions, remediation status, or traceability chains.
- No specialist receives raw security tooling just because it was scaffolded.
- Raw nmap flags, credential testing, brute force, exploit validation, data extraction, and destructive checks remain forbidden in the MVP.

---

## 6. Verification checklist

Run at least:

```bash
ASAP_LLM_MODE=mock PYTHONPATH=/home/kali/pro1/bandai .venv/bin/python -m unittest asap.tests.tests_extension_kit -v
ASAP_LLM_MODE=mock PYTHONPATH=/home/kali/pro1/bandai .venv/bin/python -m unittest discover -s asap/tests -v
```

For a fully implemented specialist, add a focused test that proves:

- `agent.card` matches manifest/route expectations;
- `run()` returns a valid `WorkerResult`;
- active/high-impact behavior is blocked or approval-gated by default;
- generated EvidenceCards / ReviewDecisions / RemediationPlans / ReportClaims respect the rigor protocol.

---

## 7. Example extension narrative

```text
We add `http_header_collector` as an Evidence specialist. The scaffold creates a safe AgentCore shell, prompt, and test. We then implement HTTP header collection, register it as a fallback candidate for `collect_evidence`, and let Leader route to it when the case requires HTTP evidence. Leader remains unchanged.
```
