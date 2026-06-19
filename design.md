# ASAP Design — Agentic Security Assurance Protocol

> Band of Agents Hackathon / Track 3: Regulated & High-Stakes Workflows

ASAP — Agentic Security Assurance Protocol — is a leader-governed, peer-capable agent mesh for enterprise security review. It is not a fixed six-agent pipeline. It defines reusable agent classes that can be instantiated, swapped, duplicated, or upgraded on demand. Band is the collaboration layer that turns independently useful specialist agents into a governed and auditable workflow.

---

## 1. Design thesis

Standalone security agents are useful:

- a scanner can collect evidence;
- a reviewer can judge risk;
- a remediation planner can propose fixes;
- a reporter can write a document.

But without Band they remain isolated tools. A human or brittle workflow engine has to copy outputs, manage state, decide who should act next, preserve audit history, and escalate risk decisions.

ASAP uses Band to provide:

- agent discovery and recruitment;
- `@mention`-based routing;
- shared collaboration rooms;
- peer-to-peer clarification;
- human approval in the same room;
- visible transcript as audit trail;
- long-running case coordination.

---

## 2. Five pluggable agent classes

ASAP defines five classes, not exactly five agents. The hackathon demo uses one representative instance per class.

| Class | Representative implementation | Responsibility | Replaceable examples |
|---|---|---|---|
| Leader / Case Governor | `agents/leader/case_governor.py` | Scope, state, routing, approvals, closeout | security lead, procurement coordinator, legal case owner |
| Evidence / Data Collection | `agents/evidence/kali_external_scanner.py` | Facts, observations, evidence cards | Kali scanner, cloud config scanner, SAST, log collector |
| Review / Decision | `agents/review/evidence_sufficiency_reviewer.py` | Evidence sufficiency, false-positive challenge, risk decision | CVSS reviewer, legal reviewer, privacy reviewer |
| Action Planning / Remediation | `agents/remediation/remediation_advisor.py` | Fix plan, owners, validation steps, future automation hook | patch planner, Jira creator, runbook planner |
| Delivery / Reporting | `agents/reporting/compliance_reporter.py` | Audit-ready deliverables | SOC2 report, ISO27001 report, executive summary, SARIF export |

Current capability boundary:

| Class | LLM / intelligence boundary | Deterministic / protocol boundary | Forbidden responsibility |
|---|---|---|---|
| Leader / Case Governor | Locked LLM shell parses human `start_case` intent and target/scope at the Band entry boundary only | AgentCore validates scope and policy, routes tasks, gates approval, closes cases, emits ASAP/1 output | Evidence analysis, risk judgment, remediation planning, report writing, hand-authored ASAP/1 JSON |
| Evidence / Data Collection | DeepSeek analyzes target context, governed tool context, and non-executable ScanIntent context into EvidenceCards | ScanIntent policy/compiler enforces safe profiles; governed nmap XML execution is optional and emits EvidenceCards only | Vulnerability confirmation, exploitability claims, raw nmap flags, forbidden scan execution |
| Review / Decision | DeepSeek runs a layered candidate evaluator → skeptic critic → final adjudicator architecture for evidence sufficiency and false-positive challenge | ReviewDecision schema and SafetyPolicy gate which findings can become remediation/report inputs | Promoting observations or scanner hints to confirmed findings without sufficient evidence |
| Action Planning / Remediation | DeepSeek writes context-specific advisory fix or verification plans | RemediationPlan remains advisory; execution hooks are future and approval-gated | Auto-patching, direct system changes, fix plans for unconfirmed findings |
| Delivery / Reporting | DeepSeek writes narrative sections for auditors and executives | Deterministic code owns ReportClaims, IDs, evidence links, traceability, and file assembly | Inventing evidence, IDs, traceability chains, or unsupported report claims |

The same collaboration architecture can support other enterprise workflows because most regulated work follows this pattern:

```text
coordinate → collect evidence → review/decide → plan action → deliver/report
```

### Different concrete agent architectures

ASAP's shared contract is `AgentTask → AgentCore.run() → WorkerResult`, but concrete agents do not need to be internally identical. The MVP intentionally demonstrates multiple architectures behind one Band-visible protocol:

- Leader is a deterministic governor/router.
- Evidence is a governed tool-using collector with ScanIntent and nmap policy/compiler boundaries.
- Review is an adversarial evaluator/critic/adjudicator.
- Remediation is an advisory planner.
- Reporter is deterministic traceability assembly plus LLM narrative generation.

This is important for the Band of Agents framing: Band coordinates a mesh of differently shaped specialists, not five copies of the same chatbot prompt.

---

## 3. Topology: leader-governed, peer-capable mesh

ASAP is not a strict line:

```text
Leader → Scanner → Risk → Remediation → Report
```

The real topology is a hub-governed mesh:

```text
                              Human / Approver
                                      │
                                      ▼
                         ┌────────────────────────┐
                         │ Leader / Case Governor │
                         │ scope • state • policy │
                         │ approvals • closeout   │
                         └─────┬──────┬──────┬────┘
                               │      │      │
          ┌────────────────────┘      │      └────────────────────┐
          ▼                           ▼                           ▼
┌────────────────────┐     ┌────────────────────┐      ┌────────────────────┐
│ Evidence Agents    │◄───►│ Review Agents      │◄────►│ Remediation Agents │
│ scanner/log/SAST   │     │ risk/legal/policy  │      │ fix planner/ticket │
└─────────┬──────────┘     └─────────┬──────────┘      └─────────┬──────────┘
          │                          │                           │
          └────────────── Band shared room / @mentions ──────────┘
                                      │
                                      ▼
                            ┌───────────────────┐
                            │ Reporting Agents  │
                            │ SOC2/PDF/SARIF    │
                            └───────────────────┘
```

Rules:

1. Every agent can communicate with the Leader.
2. Worker agents may communicate with each other for clarification.
3. Critical state changes must return to the Leader.
4. Human approval is required for high-impact action.
5. Band transcript is part of the audit trail.
6. After Reporter completes, Leader emits deterministic closeout: report path, traceable claim count, and limitations. This is not free-form planning; it is case closure from typed reporter output.

Critical state includes scope changes, active scan expansion, exploit-like validation, HIGH/CRITICAL findings, human approval, report completion, and case closeout.

---

## 4. Routing layer

The Leader should not hardcode every concrete agent. ASAP includes a routing template:

```text
asap/routing/
├── route_schema.py
├── router.py
└── routes.yaml
```

Routing has two levels:

1. **Intent → agent class**
   - `collect_evidence` → Evidence / Data Collection
   - `review_evidence` → Review / Decision
   - `plan_remediation` → Action Planning / Remediation
   - `generate_report` → Delivery / Reporting

2. **Agent class → concrete implementation**
   - external domain/IP → `kali_external_scanner`
   - evidence sufficiency → `evidence_sufficiency_reviewer`
   - compliance audience → `compliance_reporter`

The Router returns a route decision. The Leader keeps final governance authority.

Route decision example:

```json
{
  "intent": "collect_evidence",
  "selected_agent": "evidence_collector",
  "agent_class": "evidence_collector",
  "reason": "Public domain/IP target with non-invasive external evidence scope.",
  "requires_approval": false,
  "fallback_agents": []
}
```

This lets us extend one layer by adding a concrete implementation and route rule rather than rewriting the Leader.

---

## 5. Cross-cutting rigor protocol

The evidence protocol is not a sixth agent class. It is a system-wide contract every class must respect:

```text
EvidenceCard → FindingDossier → ReviewDecision → RemediationPlan → ReportClaim
```

Meaning:

- `EvidenceCard` = atomic fact or observation.
- `FindingDossier` = candidate claim plus evidence package, missing evidence, and false-positive checks.
- `ReviewDecision` = formal decision about whether evidence supports the claim.
- `RemediationPlan` = advisory action plan for reviewed findings.
- `ReportClaim` = statement allowed to appear in the final report, traceable to evidence and review.

System rules:

1. **Observation is not a finding.**
2. **No sufficient evidence → no confirmed finding.**
3. **Unconfirmed finding → verification plan, not fix plan.**
4. **No traceability → no report claim.**
5. **High-impact action → Leader/human approval.**

This prevents the toy failure mode where a scanner says “maybe vulnerable,” the risk agent believes it, and the reporter publishes it as fact.

---

## 6. Evidence normalization, conflicts, and exceptions

ASAP treats raw tool output as evidence input, not as an already-reviewed finding. Different information-gathering tools naturally emit incompatible formats: nmap port tables, DNS records, HTTP headers, nuclei templates, SAST findings, logs, tickets, and human notes. ASAP normalizes them only to the `EvidenceCard` layer.

The rule is:

```text
raw artifact preserved → normalized EvidenceCard → reviewed FindingDossier → ReviewDecision
```

Each `EvidenceCard` keeps enough provenance to avoid overclaiming:

- `source` and `source_quality` identify where the observation came from.
- `raw_excerpt` preserves the relevant original output without flooding every downstream prompt.
- `supports` states what this observation can support.
- `does_not_support` states what it cannot support.
- `confidence` captures source/observation confidence, not final exploitability.

ASAP does **not** force every source into a generic vulnerability schema. A DNS record, a SAST finding, and a service banner can all be evidence, but only Review agents decide whether they support a finding.

External web/search access follows the same rule. It should not be a free tool available to every agent. If DeepSeek/API-backed search or another web search backend is used, it should be modeled as Leader-authorized Evidence collection, such as `collect_reference_evidence`, and its output should become `EvidenceCard(kind="reference_advisory")` or similar. Search results can support facts like "this CVE exists" or "the vendor says versions before X are affected"; they do **not** prove the assessed target is vulnerable without target-specific evidence and ReviewDecision traceability.

When sources conflict, ASAP preserves all evidence instead of overwriting one source with another. Conflicts are handled as review conditions:

1. Keep every conflicting `EvidenceCard` with source provenance.
2. Build or update a `FindingDossier` with missing evidence and false-positive checks.
3. Default to `needs_more_evidence`, `not_confirmed`, or `false_positive` unless the Review agent can justify a stronger decision.
4. Route follow-up collection through the Leader if the missing evidence is in scope.
5. Require Leader/human approval if resolving the conflict needs active validation or other high-impact action.

Example:

```text
nmap hints nginx; headers are generic; nuclei template matches Apache.
→ preserve all three observations
→ FindingDossier marks source inconsistency
→ ReviewDecision downgrades CVE applicability to needs_more_evidence
→ Reporter may say reviewed but not confirmed, not vulnerable
```

Tool and runtime failures are also structured outcomes, not silent failures. `WorkerResult.status` distinguishes:

- `completed` — task finished normally.
- `needs_more_evidence` — evidence is insufficient, not a tool crash.
- `blocked` — understood but cannot proceed due to scope, unsupported intent, or missing authorization.
- `needs_approval` — possible but requires Leader/human approval first.
- `rejected` — explicitly denied by human or policy.
- `failed` — runtime/tool exception, timeout, or parse failure.

A failed tool attempt can itself become audit evidence, but it must not be treated as target-state evidence. For example, an nmap timeout supports `tool_execution_attempted`; it does not support `port_closed` or `service_absent`.

---

## 7. False-positive handling

ASAP treats false positives as a first-class review problem.

A finding may be downgraded or rejected when:

- exact version is not confirmed;
- a banner only proves product family, not CVE applicability;
- a tool output is heuristic or low confidence;
- evidence does not reproduce;
- the action required to validate exceeds scope;
- compensating controls or business context change risk.

Example:

```text
Evidence: "Server header indicates nginx"
Supports: server_family
Does not support: exact_version, cve_applicability, exploitability
ReviewDecision: needs_more_evidence / not_confirmed
Report wording: reviewed but not confirmed
```

This is the Review / Decision class's core responsibility. The representative implementation is `evidence_sufficiency_reviewer.py`; additional concrete reviewers can be added later:

- `false_positive_reviewer.py`
- `cvss_risk_reviewer.py`
- `compliance_policy_reviewer.py`
- `privacy_reviewer.py`

---

## 8. Runtime layers: LLM reasoning, AgentCore, and ASAP/1 bridge

ASAP has three runtime layers:

```text
Band Remote Agent process
  → Agent-internal LLM reasoning (DeepSeek via core/llm.py)
  → ASAP AgentCore (protocol + policy enforcement)
  → Band SDK transport + ASAP/1 bridge
```

### Agent-internal LLM reasoning

Each worker agent (Evidence, Review, Remediation, Reporter) uses DeepSeek through `asap/core/llm.py` for its core analytical work. The LLM receives a role-specific system prompt and task context, then produces structured JSON output via OpenAI-compatible tool calling. The JSON is validated against Pydantic protocol schemas (EvidenceCard, FindingDossier, ReviewDecision, RemediationPlan). On LLM failure (API error, malformed output, validation error), agents fall back to safe fixture data.

```text
AgentTask → build prompt → DeepSeek → JSON → Pydantic.validate → protocol objects → WorkerResult
```

Review is the intentionally different worker architecture. Instead of a single undifferentiated pass, it can run:

```text
EvidenceCard[]
  → candidate evaluator builds initial FindingDossiers
  → skeptic critic challenges scanner/banner/CVE overclaims
  → final adjudicator applies downgrades and emits ReviewDecisions
  → SafetyPolicy validation
```

The LLM does the intelligence (understanding the human entry request, analyzing targets, evaluating evidence, planning remediation, writing narratives). The protocol does the rigor (schema validation, traceability enforcement, policy checks). Leader is LLM-assisted only at the Band human-entry boundary: a locked shell may parse `start_case` intent and target/scope, but Leader's AgentCore remains deterministic for policy validation, routing, approvals, closeout, and ASAP/1 protocol output.

`ASAP_LLM_MODE` controls the behavior:
- `llm` (default): call DeepSeek, fall back to fixtures on failure
- `mock`: skip LLM entirely, use fixtures (for reliable offline demos)

### AgentCore and protocol enforcement

`AgentCore` is ASAP's business layer. Every concrete core accepts an `AgentTask` and returns a `WorkerResult`:

```text
AgentTask → AgentCore.run() → WorkerResult
```

That contract is used by local smoke tests, Band bridge, and SDK tool integration. AgentCore enforces policy validation (scope authorization, forbidden actions), calls the LLM for analysis, and wraps results in typed protocol objects.

### Band SDK transport

The online Band agents are External / Remote Agents created in Band Dashboard and run from this repository. `run_band_mesh` starts one long-running process per representative agent. Each process connects to Band over the SDK and uses a role-specific prompt.

The SDK path uses Band SDK 1.0's `band.Agent` plus `band.adapters.LangGraphAdapter`. In the simple adapter pattern, Band builds a LangChain/LangGraph `create_agent` graph with Band platform tools and any additional tools supplied by ASAP. This is a tool-calling / ReAct-like graph agent, not a hand-written `Thought/Action/Observation` prompt loop. The process and SDK `Agent` are long-lived; the LangGraph graph may be recreated per message, while room state is carried by the checkpointer keyed by `room_id`.

The `ASAP/1` bridge serializes protocol objects into Band-visible fenced JSON blocks:

````text
@agent-handle
ASAP/1 AgentTask case=... from=... to=... id=...
```json
{"schema":"asap.band.v1","kind":"AgentTask","payload":{...}}
```
````

These blocks can represent `AgentTask`, `WorkerResult`, `MessageEnvelope`, `ApprovalRequest`, and `ApprovalDecision`. They give Band rooms a machine-readable audit trail. Current online agents can chat through the SDK and have an `asap_run_core` LangChain tool mounted through `LangGraphAdapter(additional_tools=[...])`; `run_agent --mode once` remains available as a deterministic bridge fallback. Real tool output is prefixed with `ASAP-CORE-EXECUTED ...`; natural-language explanation should stay short and non-authoritative, while fenced ASAP/1 JSON remains the workflow record.

Local mode:

- proves each agent class is independently useful;
- validates protocol shape;
- supports fast testing without Band credentials.

Band mode:

- provides the real collaboration layer;
- routes tasks and peer clarification through `@mentions`;
- makes workflow state visible to humans;
- records transcript for audit;
- supports approval and escalation.

This distinction is the project’s core proof: agents can work alone, but Band turns them into a governed enterprise team.

---

## 9. Deadlock prevention, control drift, and token discipline

ASAP is intentionally leader-governed to avoid common multi-agent failure modes.

**Communication deadlock** happens when workers endlessly ask each other for clarification without advancing the case. ASAP prevents this by making worker-to-worker messages advisory and routing critical state transitions back through the Leader.

**Control drift** happens when a worker starts doing another class's job: scanners make risk decisions, reviewers launch scans, remediation agents patch systems, or reporters publish unsupported claims. ASAP prevents this with typed task intents and typed result statuses.

Operational rules:

1. The Leader is the only authoritative case-state owner.
2. `MessageEnvelope` is for clarification; `AgentTask` is for work assignment; `WorkerResult` is for completion or blocker state.
3. Critical state changes return to the Leader: scope changes, active scan expansion, high-risk claims, approval requests, report completion, and closeout.
4. Every worker result must end in a terminal status: `completed`, `needs_more_evidence`, `blocked`, `needs_approval`, `rejected`, or `failed`.
5. Follow-up evidence requests should be bounded by case-level budgets: max hops, max peer clarifications, and max follow-ups per finding.
6. If a loop budget is exhausted, the Leader closes that branch with a limitation rather than letting agents keep talking.

Token discipline follows the same typed protocol:

- pass evidence IDs and compact summaries downstream;
- keep raw artifacts as excerpts or references;
- do not broadcast the entire room transcript to every worker;
- send only the fields required for the next task intent;
- let Reporter consume a compact transcript at the end.

`AgentCore` helps because it constrains input/output shape, but it is not a full state machine yet. A complete production version should add `CaseState` with hop counters, open task tracking, pending approvals, evidence/finding indexes, and transcript compaction.

---

## 10. Remediation Advisor boundary

ASAP includes an Action Planning / Remediation class because enterprise security review does not end at “finding discovered.” The demo implementation is advisory only.

It can:

- propose mitigation steps;
- assign owner roles;
- define validation steps;
- mark future automation hooks.

It cannot in this version:

- patch production systems;
- change cloud/firewall config;
- open tickets automatically;
- execute scripts.

Future automatic remediation belongs behind explicit Leader and human approval.

---

## 11. Security boundaries

- Authorized targets only.
- Non-invasive by default.
- No credential testing.
- No destructive exploitation.
- No data extraction.
- Exploit-like validation and auto-remediation require approval.
- Tool failures are audit events, not silent failures.

The demo uses safe fixtures/mock mode for reliability and safety.

---

## 12. Code layout

```text
asap/
├── core/
│   ├── protocol.py          # EvidenceCard, FindingDossier, ReviewDecision, etc.
│   ├── policy.py            # scope + traceability policy
│   ├── state.py             # local transcript
│   └── llm.py               # shared DeepSeek client + structured output
├── routing/
│   ├── route_schema.py
│   ├── router.py
│   └── routes.yaml
├── agents/
│   ├── leader/
│   │   └── case_governor.py
│   ├── evidence/
│   │   └── kali_external_scanner.py
│   ├── review/
│   │   └── evidence_sufficiency_reviewer.py
│   ├── remediation/
│   │   └── remediation_advisor.py
│   └── reporting/
│       └── compliance_reporter.py
├── transports/
│   ├── local.py
│   ├── band.py              # Band SDK runtime + structured bridge
│   └── band_codec.py        # ASAP/1 fenced JSON codec
├── tests/
│   ├── tests_band_codec.py
│   └── tests_band_runtime.py
├── run_agent.py             # one remote agent / once bridge
├── run_band_mesh.py         # representative Band mesh
└── run_local_case.py
```

Outer agent folders are classes. Inner modules are concrete implementations. Prompts live next to the class implementation folder.

---

## 13. PentAGI comparison

ASAP does not try to beat PentAGI on autonomous pentesting depth. They solve different problems.

| Dimension | PentAGI | ASAP |
|---|---|---|
| Primary shape | Autonomous pentest worker | Leader-governed collaboration mesh |
| Goal | Run deep security investigation | Make enterprise security review collaborative, auditable, and governed |
| Control | Internal flow/task tree | Band room + Leader state + human approval |
| Modularity | Pentest-oriented flow | Pluggable agent classes and capability modules |
| Updates | Modify pentest workflow/tools | Swap/upgrade/recruit specialist agents on demand |
| Visibility | Flow logs and task tree | Band transcript, @mentions, peer clarifications, approvals |
| Best use | Autonomous testing under authorization | Regulated security review and compliance workflows |

Pitch:

> PentAGI is an autonomous pentest worker. ASAP is a governed enterprise security collaboration mesh. Band turns standalone specialists into a reviewable, steerable, and auditable team.

---

## 14. Demo flow

1. Human starts a security review in Band by mentioning Leader.
2. Leader creates case state and uses Router to choose the Evidence agent.
3. Evidence Collector returns evidence cards and can ask Review Agent for clarification.
4. Review Agent builds Finding Dossiers, performs false-positive checks, and downgrades weak claims.
5. Leader keeps authoritative state and handles blockers.
6. Remediation Advisor creates advisory fix/verification plans only for reviewed findings.
7. Compliance Reporter generates an evidence-linked report with traceable report claims.
8. Leader closes the case deterministically, points to the report/transcript, counts traceable claims, and records limitations.

The local smoke test mirrors this with `LocalTransport`; the final demo uses Band for the same collaboration pattern.

---

## 15. Submission narrative

One-sentence version:

> ASAP is a Band-native, leader-governed security review mesh where independently useful specialist agents collaborate through Band to produce auditable, human-reviewed enterprise security outcomes.

Video emphasis:

- Band is not a wrapper.
- Agent classes are pluggable.
- Leader governs state and approvals.
- Workers can clarify peer-to-peer.
- Evidence rigor prevents false-positive overclaims.
- Reports cite evidence and decisions.
- PentAGI is complementary; ASAP is the governed enterprise collaboration layer.

---

## 16. MVP capability upgrade: governed intranet exposure review

ASAP now includes a basic governed intranet exposure review path. It can take a natural-language request such as:

```text
@ASAP-Leader review 192.168.1.0/24 with a safe intranet scan
```

and turn it into a governed workflow:

```text
Natural language request
  → structured ScanIntent
  → deterministic policy validation
  → controlled nmap command profile
  → explicit opt-in governed nmap XML execution
  → parsed service observations
  → EvidenceCard[]
  → ReviewDecision / RemediationPlan / ReportClaim
```

### 16.1 Key safety design: LLM maps intent, code compiles commands

DeepSeek must not directly author executable `nmap` commands. The LLM's role is only to map human language into a constrained schema such as `ScanIntent`:

```json
{
  "target": "192.168.1.0/24",
  "target_type": "private_cidr",
  "profile": "safe_intranet_inventory",
  "requested_actions": ["host_discovery", "tcp_top_ports", "service_detection_light"],
  "needs_confirmation": false,
  "forbidden_actions_detected": [],
  "rationale": "User requested a safe internal exposure review."
}
```

A deterministic policy/compiler then generates the actual `nmap` commands from an allowlisted profile. ASAP does not redistribute nmap; real execution is still explicit opt-in through either a local nmap subprocess (`ASAP_TOOL_MODE=local`) or the Kali/MCP HTTP adapter (`ASAP_TOOL_MODE=http`), plus `ASAP_ENABLE_NMAP_EXECUTION=1`, and only RFC1918 private targets are executable. This matters for a regulated workflow because the system can explain and enforce:

- allowed target forms;
- maximum CIDR size;
- safe scan profiles;
- forbidden flags/actions;
- when human confirmation is required.

Raw LLM-generated shell commands are not an acceptable execution boundary for ASAP.

### 16.2 MVP scan policy

Default scope:

- single RFC1918 IP;
- comma-separated RFC1918 host list;
- RFC1918 CIDR up to `/24` by default.

Anything larger than `/24`, public internet targets, or aggressive scan requests is blocked by the MVP execution policy. Public targets may still produce a policy/evidence record, but no nmap execution occurs.

Allowed MVP actions:

- `host_discovery`;
- `tcp_top_ports`;
- `service_detection_light`;
- optional `http_header_check` for discovered HTTP(S) services.

MVP speed tiers are encoded as deterministic profiles, not raw user flags:

| Tier | Intended use | Single host profile | CIDR / host-list profile |
|---|---|---|---|
| `ultra_fast` | live demo / smoke test | top 25 TCP ports, no version detection, short timeout | discovery + top 20 TCP ports on live hosts |
| `fast` | quick exposure triage | top 100 TCP ports, no version detection | discovery + top 50 TCP ports on live hosts |
| `standard` | default governed review | top 1000 TCP ports with light service detection | discovery + top 200 TCP ports with light service detection |

Even detailed-looking results remain observations. Fast and ultra-fast profiles are explicitly incomplete and should produce limitations in the EvidenceCards/report if needed.

Forbidden MVP actions:

- credential testing;
- brute force;
- exploit validation;
- destructive checks;
- data extraction;
- NSE vuln/brute/auth/exploit scripts;
- broad UDP scanning;
- raw `-A`, `-O`, `-p-`, `-T5`, or high `--min-rate` profiles.

### 16.3 Suggested nmap compiler profiles

MVP should prefer two-stage safe scanning for intranet ranges:

```bash
# Stage 1: host discovery with XML output for parsing
nmap -sn -oX - <target>

# Stage 2: lightweight service inventory on discovered RFC1918 live hosts
nmap -sT -sV --version-light -T3 --top-ports 200 --open --max-retries 2 --host-timeout 60s -oX - <live_hosts>
```

For a single host review:

```bash
nmap -sT -sV --version-light -T3 --top-ports 1000 --open --max-retries 2 --host-timeout 60s -oX - <host>
```

These commands are examples of profiles the compiler may produce. The implementation executes only compiled `NmapCommand.args` after allowlist validation; the LLM selects intent/profile and never writes final flags.

### 16.4 Agent MVP responsibilities

| Agent | MVP capability |
|---|---|
| Leader | Parse/accept requested scope, enforce private-target and size policy, route safe intranet review tasks. |
| Evidence | Convert approved `ScanIntent` into allowlisted nmap profiles, optionally execute governed nmap XML through explicit opt-in, parse XML output, emit EvidenceCards for live hosts/open services/service fingerprints. |
| Review | Classify observed services into informational/review-recommended/risky exposure, downgrade unsupported claims, produce FindingDossiers and ReviewDecisions. |
| Remediation | Produce advisory-only network/service-hardening recommendations and validation steps; never execute changes. |
| Reporter | Generate traceable claims only from reviewed findings, linking EvidenceCard → ReviewDecision → RemediationItem → ReportClaim, using the `soc2_security_exposure_review` compliance-style template for the MVP. |

### 16.5 Current implementation files

| Capability | Implementation |
|---|---|
| ScanIntent mapping | `asap/tools/scan_intent_llm.py` |
| Policy/compiler and safe nmap profiles | `asap/tools/nmap_planner.py` |
| Governed nmap execution gate | `asap/tools/governed_nmap.py` |
| Nmap XML parser | `asap/tools/nmap_xml.py` |
| Evidence integration | `asap/agents/evidence/kali_external_scanner.py` |
| Conservative judgment | `asap/agents/review/evidence_sufficiency_reviewer.py` |
| SOC 2-style report template | `asap/agents/reporting/compliance_templates.py` |
| Report renderer | `asap/agents/reporting/compliance_reporter.py` |

### 16.6 MVP risky-service map

The first deterministic Review pass should include a small risky-service map before LLM wording/rationale. These are **review hints**, not vulnerability confirmations: they can seed candidate dossiers and skeptic questions, but Review must still downgrade unsupported exploitability or CVE claims.

| Service / port | Default interpretation |
|---|---|
| Telnet / 23 | high-risk legacy service; recommend disabling or restricting. |
| FTP / 21 | legacy cleartext exposure; verify need and restrict. |
| SMB / 445 | lateral-movement-sensitive; expected in some intranets but review segmentation and patching. |
| RDP / 3389 | sensitive remote-admin exposure; restrict to management network/VPN. |
| VNC / 5900 | sensitive remote-console exposure; verify auth and network ACL. |
| Redis / 6379 | risky data service exposure; verify authentication and binding. |
| MongoDB / 27017 | risky data service exposure; verify auth and network ACL. |
| Elasticsearch / 9200 | risky search/data service exposure; verify auth and binding. |
| Docker API / 2375 | high-risk management API exposure; restrict immediately. |
| Kubernetes API / 6443 | sensitive control-plane exposure; verify auth and network path. |
| MySQL / 3306, PostgreSQL / 5432, MSSQL / 1433 | database exposure; verify network ACL and auth requirements. |

Review must not turn these observations into breach/exploit claims without additional approved evidence.
