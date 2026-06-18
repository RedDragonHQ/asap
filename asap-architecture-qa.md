# ASAP Architecture Q&A — Remote Agents, Evidence Protocol, and Governance

> Date: 2026-06-17  
> Project: ASAP — Band-Native Security Review Mesh  
> Purpose: Preserve the architecture discussion behind the current implementation and next design steps.

---

## 1. Are the current Band agents deterministic workflow agents or LLM chat agents?

The agents use a **dual-LLM architecture** with two distinct LLM responsibilities:

### Agent-internal LLM (analysis)

Each worker agent calls DeepSeek via `asap/core/llm.py` for its core analytical work:

```text
AgentTask → role-specific prompt → DeepSeek structured output → Pydantic validation → protocol objects → WorkerResult
```

Evidence generates real EvidenceCards, Review builds FindingDossiers and ReviewDecisions, Remediation plans fixes, and Reporter writes narrative sections. All LLM output is validated against Pydantic protocol schemas. On failure, agents fall back to safe fixture data (`ASAP_LLM_MODE=mock` forces fixture mode).

### Band transport LLM (routing)

The online Band agents are **Band External / Remote Agents** backed by a locked LLM shell plus deterministic core:

```text
Band SDK Agent
→ LangGraphAdapter + DeepSeek locked prompt/tool surface
→ ASAP AgentCore tools
→ ASAP/1 Band messages
```

The transport LLM parses room messages, selects tools, and routes ASAP/1 blocks. It does NOT author evidence, review decisions, remediation plans, or report claims. Authoritative workflow output comes from AgentCore (which internally uses the agent-internal LLM for analysis).

ASAP also has a deterministic bridge path:

```text
ASAP/1 JSON block
→ band_codec.decode_band_messages()
→ AgentTask / WorkerResult / MessageEnvelope
→ BandAgentRuntime.handle_room_message()
→ AgentCore.run()
→ WorkerResult / next AgentTask / peer MessageEnvelope
→ ASAP/1 JSON block
```

This bridge can run through `run_agent --mode once` / `bridge` fallback, and it is now also exposed to online Band agents as an `asap_run_core` LangChain tool via `LangGraphAdapter(additional_tools=[...])`. Tool output is prefixed with `ASAP-CORE-EXECUTED ...` so humans can distinguish real core execution from LLM-written protocol-like text.

The online output contract is intentionally strict: agents should send tool output exactly through Band's `band_send_message` tool instead of adding free-form workflow prose or hand-writing ASAP/1 JSON. Human-readable text belongs in deterministic AgentCore/codec fields such as `WorkerResult.summary`, rendered as `Summary:`. Leader has a separate entry-boundary tool, `asap_prepare_start_case`, for converting human natural-language start requests into fenced ASAP/1 `AgentTask` blocks before calling `asap_run_core`.

---

## 2. What does “standard create_agent” mean here?

It means the Band SDK 1.0 `LangGraphAdapter` simple pattern calls LangChain's `create_agent` internally:

```python
def factory(band_tools):
    all_tools = band_tools + additional
    return create_agent(
        model=llm,
        tools=all_tools,
        checkpointer=checkpointer,
    )
```

This is a LangGraph-backed LangChain tool-calling agent. It is **ReAct-like** because the model can choose tools, observe results, and continue reasoning, but it is not a hand-written legacy prompt loop with explicit:

```text
Thought:
Action:
Observation:
Final:
```

In the current online path, the tools are Band SDK platform tools plus ASAP's mounted `asap_run_core` tool. Raw Kali wrappers are defined but not mounted into online agents. Governed nmap is different: it is integrated inside the Evidence AgentCore through `ScanIntent → nmap_planner → governed_nmap`, so agents never receive raw nmap flags as a tool surface.

---

## 3. Are agents created and destroyed for every message?

No at the process and SDK-agent layers.

The runtime model is:

```text
run_band_mesh starts one process-level runtime per ASAP role
→ each runtime creates one long-lived Band SDK Agent
→ each Agent keeps a WebSocket/REST connection to Band
→ messages are processed as room events
```

The LangGraph graph object may be rebuilt per message because the adapter calls `graph_factory(langchain_tools)` during `on_message`. However, room context is keyed by `room_id` through the checkpointer:

```text
configurable.thread_id = room_id
```

Because ASAP currently uses `InMemorySaver`, room memory persists only while the process is alive. Restarting the process loses in-memory room state unless Band transcript or a persistent store is used to reconstruct context.

---

## 4. What is AgentCore for?

`AgentCore` is ASAP's deterministic business logic interface:

```text
AgentTask → AgentCore.run() → WorkerResult
```

It lives in `asap/agents/base.py`. Every representative class implements it:

| Role | Core implementation | Deterministic responsibility |
|---|---|---|
| Leader | `agents/leader/case_governor.py` | Accept case, govern scope, route next tasks, hold authoritative state |
| Evidence | `agents/evidence/kali_external_scanner.py` | Emit scoped evidence cards, including governed ScanIntent/nmap observations, without risk claims |
| Review | `agents/review/evidence_sufficiency_reviewer.py` | Build dossiers, run skeptic critique, adjudicate evidence sufficiency, make review decisions |
| Remediation | `agents/remediation/remediation_advisor.py` | Produce advisory fix/verification plans without executing changes |
| Reporter | `agents/reporting/compliance_reporter.py` | Produce evidence-linked report claims and Markdown reports |

`AgentCore` prevents ASAP from being only multi-agent roleplay. LLMs can coordinate and explain, while `AgentCore` enforces typed inputs, typed outputs, and repeatable state transitions.

---

## 5. What is the bridge for?

The bridge connects Band room messages to `AgentCore.run()`.

It is implemented in:

- `asap/transports/band_codec.py` — encode/decode `ASAP/1` fenced JSON blocks.
- `asap/transports/band.py` — parse room text, dispatch to core, format outbound messages.

The bridge translates:

```text
Band room text containing ASAP/1 JSON
→ validated Pydantic protocol object
→ AgentCore.run()
→ outbound ASAP/1 Band-visible message(s)
```

For example, an `AgentTask` addressed to `evidence_collector` becomes a call to `EvidenceCollectorAgent.run()`, which returns a `WorkerResult` for Leader and a `MessageEnvelope` for Review.

---

## 6. Do we have a cross-agent evidence protocol?

Yes. ASAP's cross-cutting evidence protocol is:

```text
EvidenceCard → FindingDossier → ReviewDecision → RemediationPlan → ReportClaim
```

It is implemented with Pydantic protocol models in `asap/core/protocol.py`.

The rule is that an observation never becomes a final report claim until it can be traced through evidence and review:

1. `EvidenceCard` records an atomic observation.
2. `FindingDossier` packages a candidate claim with evidence IDs, missing evidence, and false-positive checks.
3. `ReviewDecision` formally decides whether the evidence supports the claim.
4. `RemediationPlan` proposes advisory action for reviewed findings.
5. `ReportClaim` is allowed into the final report only if it cites evidence and review decision IDs.

Key design rule:

```text
Observation is not a finding.
No sufficient evidence means no confirmed finding.
No traceability means no report claim.
```

---

## 7. How should exceptions be handled?

ASAP should treat failures as structured workflow states, not generic crashes or silent omissions.

`WorkerResult.status` supports:

| Status | Meaning | Handling |
|---|---|---|
| `completed` | Task finished normally | Leader can route next step |
| `needs_more_evidence` | Evidence insufficient, not a crash | Leader may route follow-up collection |
| `blocked` | Task understood but cannot proceed | Return to Leader for scope/routing decision |
| `needs_approval` | Possible but high-impact or gated | Emit `ApprovalRequest`; wait for human/Leader approval |
| `rejected` | Human/policy rejected | Record audit state; do not proceed |
| `failed` | Tool/runtime/parse exception | Return error summary to Leader; retry/degrade/close with limitation |

A tool failure can become an audit event or evidence of an attempted collection, but it must not be misread as target evidence. Example: an nmap timeout supports `tool_execution_attempted`; it does not support `port_closed`.

Current bridge behavior catches `AgentCore.run()` exceptions and converts them into `WorkerResult(status="failed")` for Leader instead of crashing the runtime.

---

## 8. How do we handle information gathering outputs with different formats?

Normalize only to the `EvidenceCard` layer.

Security sources are heterogeneous:

```text
nmap: ports/services
whois: registration
DNS: records
HTTP: headers/body snippets
nuclei: template matches
SAST: file/line/rule
logs: timestamped events
human input: business context
```

ASAP should preserve raw artifacts and create compact evidence cards:

```text
raw artifact preserved
→ normalized EvidenceCard
→ reviewed FindingDossier
→ ReviewDecision
```

A good `EvidenceCard` should include:

- `source`
- `source_quality`
- `raw_excerpt`
- `supports`
- `does_not_support`
- `confidence`

ASAP should not force every source into a generic vulnerability schema. Only the Review class decides whether evidence supports a finding.

External web/search access follows the same rule. We should not give every agent unrestricted networking/search. If DeepSeek/API-backed search is used, it should be a Leader-authorized Evidence capability, for example `collect_reference_evidence`, not a free-form global tool. Its outputs should become reference evidence cards such as:

```python
EvidenceCard(
    kind="reference_advisory",
    source="vendor_or_cve_database",
    source_quality="external_reference",
    observation="Vendor says versions before X are affected.",
    supports=["cve_reference_exists", "affected_version_range"],
    does_not_support=["target_version_matches", "exploitability_on_target"],
)
```

Search can establish reference facts; it cannot prove the assessed target is vulnerable without target-specific evidence and ReviewDecision traceability. Reporter should not search directly, because that would introduce unreviewed claims into the final deliverable.

Current implementation includes a governed nmap mapper path inside the Evidence AgentCore:

```text
ScanIntent → nmap_planner.validate_and_compile()
→ governed_nmap.execute_scan_plan()
→ nmap_xml.parse_nmap_xml()
→ governed_nmap.build_nmap_evidence_cards()
```

ASAP does not redistribute nmap. The runner backend is selected by `ASAP_TOOL_MODE`: `mock`/unset keeps a dry-run governance record, `local` executes a locally installed `nmap` binary through subprocess, and `http` uses the Kali/MCP HTTP bridge. Both real backends still require `ASAP_ENABLE_NMAP_EXECUTION=1` and the same compiled allowlist policy.

Raw `kali_tools.nmap_scan()` remains a low-level wrapper and must stay absent from generic agent tool lists. The governed path is the scanner capability boundary.

Future implementations can add explicit mappers such as:

```text
map_whois_to_evidence_cards()
map_nuclei_to_evidence_cards()
map_sast_to_evidence_cards()
```

---

## 9. How do we handle conflicts between scanning sources?

Conflicts are review conditions, not automatic failures.

ASAP should:

1. Preserve every conflicting `EvidenceCard` with source provenance.
2. Build a `FindingDossier` that records inconsistency and missing evidence.
3. Add false-positive checks such as `source_consistency` or `version_confirmed`.
4. Default to `needs_more_evidence`, `not_confirmed`, or `false_positive` unless stronger evidence exists.
5. Route follow-up evidence through Leader if still in scope.
6. Require approval if resolving the conflict needs high-impact validation.

Example:

```text
nmap hints nginx; HTTP headers are generic; nuclei template matches Apache.
→ preserve all observations
→ FindingDossier marks source inconsistency
→ ReviewDecision downgrades CVE applicability
→ Reporter says reviewed but not confirmed, not vulnerable
```

This keeps reports honest and prevents scanner overclaims.

---

## 10. What are the five classes and their safety responsibilities?

| Class | Security responsibility | Must not do |
|---|---|---|
| Leader / Case Governor | Own scope, authorization, routing, approvals, closeout, and authoritative state | Directly fabricate evidence or bypass approval gates |
| Evidence / Data Collection | Collect scoped facts and evidence cards with provenance | Confirm vulnerabilities or assign final risk |
| Review / Decision | Judge evidence sufficiency, false positives, severity, and next action | Launch unapproved scans or write final reports directly |
| Action Planning / Remediation | Produce advisory fix plans, owners, validation steps, and future automation hooks | Patch systems, change configs, or execute remediation in the demo |
| Delivery / Reporting | Produce traceable deliverables from evidence, decisions, approvals, and transcript | Publish unsupported claims or omit traceability |

This class model also applies to code audit automation:

| ASAP class | Code audit equivalent |
|---|---|
| Leader | Scope repository/PR, decide files and rules, route work |
| Evidence | Collect diff, AST/SAST findings, dependency alerts, test output |
| Review | Decide which findings are real, exploitable, or blocking |
| Remediation | Propose patch plan, owner, validation steps |
| Reporter | Produce PR comments, SARIF, audit report, executive summary |

The abstraction is not security-scanner-specific. It generalizes to regulated workflows that follow:

```text
coordinate → collect evidence → review/decide → plan action → deliver/report
```

---

## 11. How do we prevent communication deadlock and control drift?

**Communication deadlock** occurs when workers keep asking each other questions without advancing the case.

**Control drift** occurs when agents perform work outside their class: scanners make risk decisions, reviewers launch scans, remediation agents patch systems, or reporters publish unsupported claims.

ASAP's control rules:

1. Leader is the only authoritative case-state owner.
2. Workers may clarify peer-to-peer, but critical state changes return to Leader.
3. `MessageEnvelope` is for clarification.
4. `AgentTask` is for work assignment.
5. `WorkerResult` is for terminal task state.
6. Every worker result must have a terminal status.
7. Follow-up loops should have budgets: max hops, max clarifications, max follow-ups per finding.
8. Budget exhaustion becomes a limitation in the report, not an endless conversation.

`AgentCore` helps because it constrains every worker to a typed input/output contract. The current bridge also ignores messages not addressed to the current agent, which prevents every agent from reacting to every room message.

A fuller production system should add:

```text
CaseState
open_tasks
closed_tasks
pending_approvals
hop_count
peer_clarification_count
followup_count_per_finding
evidence_index
finding_index
transcript_compaction
```

---

## 12. How do we save tokens?

ASAP saves tokens by passing structured summaries instead of unbounded chat history.

Rules:

- Pass evidence IDs and compact observations downstream.
- Keep raw artifacts as `raw_excerpt` or external references.
- Do not broadcast full Band transcript to every worker.
- Send only fields required by the next `AgentTask.intent`.
- Let Reporter consume compact transcript context near the end.
- Close unresolved branches with limitations instead of looping.

The typed protocol itself is a token control mechanism: agents exchange `AgentTask`, `WorkerResult`, and evidence IDs instead of restating the whole case each turn.

---

## 13. How does ASAP demonstrate different agent architectures?

ASAP uses one stable Band/protocol contract:

```text
AgentTask → AgentCore.run() → WorkerResult
```

but concrete agents can have different internal architectures behind that contract:

| Agent | Internal architecture |
|---|---|
| Leader | Deterministic governor/router with approval gates |
| Evidence | Governed tool-using collector; ScanIntent and deterministic nmap compiler produce EvidenceCards |
| Review | Adversarial evaluator: candidate review → skeptic critique → final adjudication |
| Remediation | Advisory planner with no execution authority |
| Reporter | Traceability compiler plus narrative generator |

This proves extensibility without adding routing complexity before the demo. A future deployment can replace one concrete reviewer or collector while preserving Band identity, ASAP/1 messages, and Leader governance.

---

## 14. Current implementation state and next step

Current online agents are live and now have access to the deterministic core through a mounted LangChain tool.

Current state:

```text
Band SDK online agents: live
Role prompts: active
Band platform tools: available through SDK
ASAP/1 codec: implemented
AgentCore bridge: implemented for once/bridge fallback
Custom asap_run_core tool: mounted through LangGraphAdapter(additional_tools=[...])
Raw Kali wrappers: defined, not mounted into online agents
Governed nmap: integrated inside Evidence AgentCore
```

Recommended next implementation step:

```text
Test ASAP/1 blocks in the live Band room
→ confirm agents call asap_run_core rather than manually rewriting JSON
→ keep Kali tools mock-mode by default
→ later mount role-specific Kali/reference tools after the core loop is stable
```

This merges the online Band remote agent layer with the deterministic ASAP core layer while keeping manual bridge fallback available.

---

## 15. Why multi-agent instead of one agent with many skills?

For a small automation task, one agent with many tools/skills can be simpler. ASAP is not that shape. ASAP is a regulated, auditable collaboration workflow where separation of duties, independent state, visible handoffs, and role-bounded authority are part of the product.

A single agent with N skills is a monolith:

```text
one identity
one conversation state
one policy boundary
one failure domain
one audit voice
internal tool dispatch hidden from the collaboration room
```

That can execute tasks, but it does not demonstrate an enterprise review process. It is hard to show who collected evidence, who challenged it, who approved escalation, who generated the report, and where a claim changed from observation to reviewed decision.

ASAP uses multiple agents because each class is a separate accountability boundary:

| Concern | One agent + skills | ASAP multi-agent mesh |
|---|---|---|
| Identity | One actor | Leader, Evidence, Review, Remediation, Reporter each visible in Band |
| Separation of duties | Prompt-internal convention | Role-specific remote agent, prompt, core, and permissions |
| Audit trail | Tool calls buried in one transcript | Band room shows handoffs, peer clarification, approvals, and results |
| Least privilege | One agent can see/use everything unless carefully gated | Tools can be mounted per role; dangerous actions stay Leader-approved |
| False-positive control | Same agent may collect and judge its own evidence | Review agent independently challenges Evidence output |
| Control drift | Easy for one agent to do every job | Typed `AgentTask` / `WorkerResult` keeps class responsibilities explicit |
| Fault isolation | One confused agent corrupts the whole workflow | Worker failure returns structured state to Leader |
| Parallelism and replacement | Harder to replace one internal skill bundle at runtime | Add/swap a scanner, reviewer, or reporter without rewriting the mesh |
| Hackathon fit | Weak fit: Band becomes a UI wrapper | Strong fit: at least 3 agents collaborate through Band |

Skills/tools are still useful inside a role. For example, an Evidence agent may have `dig_lookup`, `whois_lookup`, and `nmap_scan`; a Review agent may have reference lookup or false-positive checks. But those tools are not substitutes for agents. They are capabilities inside an accountability boundary.

The right decomposition is therefore:

```text
Agent = accountable collaborator with identity, state, role, and policy boundary
Tool/skill = capability used by that collaborator
Band = collaboration room and audit surface connecting collaborators
```

This matters most for ASAP's core claim: Band turns standalone specialists into a governed, auditable team. If ASAP were one agent with many skills, Band would mostly be a chat UI around a monolithic orchestrator. That would be technically simpler, but it would undercut the hackathon requirement and the enterprise-governance story.

A single-agent design would be acceptable only when the workflow is low-risk, sequential, and does not need visible handoffs, peer review, human approval, or independent auditability. ASAP intentionally targets the opposite case.

---

## 16. Why were agents using hardcoded fixtures instead of LLM reasoning?

A prior implementation removed all LLM calls from agent `run()` methods and replaced them with hardcoded fixture data. The root cause was a **design conflation** of two distinct LLM responsibilities:

1. **Agent-internal reasoning**: analyzing targets, evaluating evidence, planning remediation, writing report narratives.
2. **Band transport message handling**: parsing room messages, routing protocol objects, calling `asap_run_core`.

The earlier agent prompts focused entirely on Band message routing rules ("do not rewrite payloads", "do not hand-write JSON", "send tool output exactly") but contained **no instructions for security analysis**. When the LLM had nothing analytical to do, it either hallucinated protocol objects, ignored the schema, or generated free-form text instead of structured output. The response was to remove the LLM entirely rather than fix the prompt/responsibility split.

The fix separates the two concerns:

```text
Band transport LLM (transports/band.py)
  → parses room messages, selects tools, routes ASAP/1 blocks
  → uses locked prompt focused on protocol compliance

Agent-internal LLM (core/llm.py)
  → analyzes targets, builds evidence cards, reviews sufficiency,
    plans remediation, writes report narratives
  → uses role-specific analytical prompts
  → structured output via OpenAI tool calling + Pydantic validation
  → fixture fallback on failure
```

This ensures each LLM call has one clear responsibility: the transport LLM handles routing, the agent-internal LLM handles analysis, and the protocol layer enforces rigor through typed schemas and policy validation regardless of which LLM produced the content.
