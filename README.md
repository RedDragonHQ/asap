# ASAP — Agentic Security Assurance Protocol

> **ASAP = Agentic Security Assurance Protocol.**
>
> **Standalone security agents are useful. Band makes them collaborative, governed, and auditable.**

ASAP is a leader-governed, peer-capable agent mesh for enterprise security review. Five pluggable agent classes collaborate through Band: task routing, peer clarification, approval escalation, shared room context, and audit trail. It is intentionally narrow: a serious enterprise security assurance workflow, not a public vulnerability scanner or autonomous pentest replacement.

## How it works

```text
@ASAP-Leader start a non-invasive security review for scanme.nmap.org
  → Leader validates scope, routes to Evidence
  → Evidence collects observations (LLM-driven analysis)
  → Review challenges weak claims, builds finding dossiers (LLM-driven)
  → Remediation plans advisory fixes (LLM-driven)
  → Reporter generates audit-ready report (LLM narrative + deterministic traceability)
  → Leader closes case
```

Worker agents call DeepSeek for real analytical work. The online Leader uses a locked LLM shell only to understand the human ChatOps start request, then hands off to deterministic AgentCore. The protocol layer enforces rigor: no sufficient evidence → no confirmed finding → no report claim.

## Five pluggable agent classes

ASAP defines **capability classes**, not a fixed linear pipeline. The demo instantiates one representative implementation per class; future deployments can swap, duplicate, or specialize them through the manifest and router.

| Class                             | Representative implementation                    | Owns                                                                         | LLM / intelligence boundary                                                                                    | Deterministic / protocol boundary                                                                                                                         | Must not do                                                                                                                     |
| --------------------------------- | ------------------------------------------------ | ---------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------- |
| **Leader / Case Governor**        | `agents/leader/case_governor.py`                 | Case state, scope, routing, approval gates, deterministic closeout           | Locked LLM parses human `start_case` intent and target/scope at the Band entry boundary only                   | AgentCore validates scope/policy, routes `AgentTask`s, handles approvals, emits ASAP/1 output, and summarizes completed reporter output                   | Perform evidence analysis, review risk, plan fixes, write reports, hand-write ASAP/1 JSON, or bypass typed tasks/approval gates |
| **Evidence / Data Collection**    | `agents/evidence/kali_external_scanner.py`       | Scoped observations as `EvidenceCard`s, including governed nmap observations | DeepSeek analyzes target context and governed tool/ScanIntent context; ScanIntent LLM output is non-executable | Policy/compiler validates scan intent; optional governed nmap XML execution maps parsed observations into EvidenceCards; raw `nmap` flags are not exposed | Claim vulnerabilities, infer exploitability, execute public/aggressive scans, or accept raw nmap flags                          |
| **Review / Decision**             | `agents/review/evidence_sufficiency_reviewer.py` | `FindingDossier`, `ReviewDecision`, risk decision                            | DeepSeek runs layered candidate evaluation, skeptic critique, and final adjudication                           | Protocol enforces evidence IDs, outcomes, confidence, and report eligibility                                                                              | Treat observations as confirmed findings without sufficient evidence                                                            |
| **Remediation / Action Planning** | `agents/remediation/remediation_advisor.py`      | Advisory `RemediationPlan` and validation steps                              | DeepSeek plans context-specific fixes or verification tasks from reviewed findings                             | Protocol marks actions advisory; future execution hooks stay approval-gated                                                                               | Auto-patch, execute changes, or create fix plans for unconfirmed findings                                                       |
| **Reporting / Delivery**          | `agents/reporting/compliance_reporter.py`        | Audit-ready report narrative and deliverable                                 | DeepSeek writes executive summary, finding narratives, and remediation commentary                              | Deterministic code owns report claims, IDs, evidence links, traceability, and file assembly                                                               | Invent claims, IDs, evidence links, or traceability chains                                                                      |

Current LLM status: all five representative agents are configured for DeepSeek in the manifest. Four worker AgentCores call `asap/core/llm.py` directly; Leader's AgentCore is deterministic, while the online Band Leader uses a locked LLM shell only for the human entry boundary.

## Layered extensibility / different agent architectures

ASAP uses one Band-visible protocol but does not require every agent to have the same internal architecture. The current representative set intentionally shows different shapes:

- **Leader** is deterministic governance and routing.
- **Evidence** is a governed tool-using collector: natural-language scan context becomes `ScanIntent`, then deterministic nmap policy/compiler output, optional governed XML execution, and finally `EvidenceCard`s.
- **Review** is an adversarial evaluator: candidate dossier generation, skeptic critique of scanner/banner overclaims, and final adjudication before policy validation.
- **Remediation** is advisory planning.
- **Reporter** is deterministic traceability plus LLM narrative.

This keeps `AgentTask → AgentCore.run() → WorkerResult` stable while letting deployments swap or specialize concrete agent architectures.

### Agent Extension Kit

ASAP includes a small extension kit for adding new specialists without rewriting Leader:

```bash
PYTHONPATH=/home/kali/pro1/bandai .venv/bin/python -m asap.scaffold_agent \
  --class evidence_collector \
  --name http_header_collector \
  --handle @ASAP-HTTPHeaders \
  --dry-run
```

The scaffold is the deterministic standardization tool: it creates a safe AgentCore skeleton, prompt, test stub, and manifest/router snippets. The paired procedure lives in `asap/extension_kit/SKILL.md`, which explains how to choose the class, route intent, safety level, approval boundary, and verification steps.

## Cross-cutting rigor protocol

```text
EvidenceCard → FindingDossier → ReviewDecision → RemediationPlan → ReportClaim
```

1. Observation is not a finding.
2. No sufficient evidence → no confirmed finding.
3. Unconfirmed finding → verification plan, not fix plan.
4. No traceability → no report claim.
5. High-impact action → Leader/human approval.

## Architecture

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

## Agent reasoning model

Each worker agent uses DeepSeek via `asap/core/llm.py`:

```text
AgentTask → role-specific prompt → DeepSeek structured output → Pydantic validation → protocol objects → WorkerResult
```

On LLM failure, agents fall back to safe fixture data. `ASAP_LLM_MODE=mock` forces fixture mode for reliable offline demos.

### MVP intranet scan capability

ASAP includes a governed intranet exposure review path. DeepSeek may map natural-language requests into a constrained `ScanIntent`; it must not directly generate executable `nmap` commands.

```text
"review 192.168.1.0/24 with a safe intranet scan"
  → ScanIntent(profile="safe_intranet_inventory", target="192.168.1.0/24")
  → deterministic policy/compiler
  → allowlisted nmap profile
  → optional governed nmap XML execution
  → deterministic EvidenceCard[]
  → ReviewDecision → RemediationPlan → SOC 2-style report
```

This keeps the high-risk boundary explainable: LLM understands intent, while code enforces private-target scope, CIDR size, safe profiles, and forbidden actions. The nmap capability is loaded into the Evidence / Data Collection AgentCore as governed ScanIntent/nmap evidence; it is not a raw user-facing nmap tool, not mounted into generic Band tools, and not called directly by the frontend. ASAP does **not** redistribute nmap; real execution uses either a locally installed `nmap` binary or an authorized Kali/MCP HTTP adapter. By default the scanner stays in mock/dry-run mode. Real nmap XML execution is available only behind explicit opt-in (`ASAP_ENABLE_NMAP_EXECUTION=1`) and `ASAP_TOOL_MODE=local` or `ASAP_TOOL_MODE=http`, and only for authorized RFC1918 private IP/CIDR/host-list targets. MVP scanning is non-invasive: host discovery and lightweight TCP/service inventory only; no raw flags, credential testing, brute force, exploit validation, UDP, OS detection, full-port, or aggressive scans.

Governed profiles now include demo-friendly speed tiers:

| Tier | Single private host | Private CIDR / host list |
|---|---|---|
| `ultra_fast` | top 25 TCP ports, no version detection, short timeout | host discovery + top 20 TCP ports on live hosts, no version detection |
| `fast` | top 100 TCP ports, no version detection, short timeout | host discovery + top 50 TCP ports on live hosts, no version detection |
| `standard` | top 1000 TCP ports with `--version-light` | host discovery + top 200 TCP ports with `--version-light` |

`ultra_fast` is intended for live demos and smoke tests. It is still governed evidence collection: faster output does not become a vulnerability claim.

Mapping-only eval, no nmap execution:

```bash
ASAP_LLM_MODE=mock PYTHONPATH=/home/kali/pro1/bandai .venv/bin/python -m asap.evals.scan_intent_eval
```

## Local quickstart

```bash
cd /home/kali/pro1/bandai

# LLM mode (default)
PYTHONPATH=/home/kali/pro1/bandai .venv/bin/python -m asap.run_local_case --target scanme.nmap.org

# Mock mode (no API calls) with SOC 2-style report
ASAP_LLM_MODE=mock PYTHONPATH=/home/kali/pro1/bandai .venv/bin/python -m asap.run_local_case --target scanme.nmap.org --compliance-template soc2_security_exposure_review

# Real governed nmap only after confirming an authorized RFC1918 target
# Local mode requires nmap installed on this machine.
ASAP_LLM_MODE=mock ASAP_TOOL_MODE=local ASAP_ENABLE_NMAP_EXECUTION=1 PYTHONPATH=/home/kali/pro1/bandai .venv/bin/python -m asap.run_local_case --target 192.168.1.10 --compliance-template soc2_security_exposure_review

# Kali/MCP mode uses the configured HTTP bridge instead of a local nmap subprocess.
ASAP_LLM_MODE=mock ASAP_TOOL_MODE=http ASAP_ENABLE_NMAP_EXECUTION=1 PYTHONPATH=/home/kali/pro1/bandai .venv/bin/python -m asap.run_local_case --target 192.168.1.10 --compliance-template soc2_security_exposure_review

# Unit tests
ASAP_LLM_MODE=mock PYTHONPATH=/home/kali/pro1/bandai .venv/bin/python -m unittest discover -s asap/tests -v
```

### Environment variables

| Variable | Default | Description |
|---|---|---|
| `DEEPSEEK_API_KEY` | *(required for LLM)* | DeepSeek API key |
| `DEEPSEEK_BASE_URL` | `https://api.deepseek.com/v1` | API base URL |
| `ASAP_LLM_MODE` | `llm` | `llm` = DeepSeek; `mock` = fixtures |
| `ASAP_TOOL_MODE` | `mock` | `mock` = dry-run/no execution; `local` = local subprocess `nmap`; `http` = Kali MCP/HTTP transport |
| `ASAP_ENABLE_NMAP_EXECUTION` | unset | Set to `1` with `ASAP_TOOL_MODE=local` or `ASAP_TOOL_MODE=http` to enable governed nmap execution for authorized RFC1918 targets |
| `ASAP_NMAP_BIN` | `nmap` | Optional local nmap executable path/name for `ASAP_TOOL_MODE=local` |
| `KALI_MCP_BASE` | `http://127.0.0.1:8080` | Kali MCP/HTTP bridge base URL for `ASAP_TOOL_MODE=http` |

## Band mode

```bash
# Start 5-agent mesh (long-running, retry on disconnect)
PYTHONPATH=/home/kali/pro1/bandai .venv/bin/python -m asap.run_band_mesh

# Bridge mode (process one message, for debugging)
PYTHONPATH=/home/kali/pro1/bandai .venv/bin/python -m asap.run_agent leader --mode once --message-file msg.txt
```

Band agents are External / Remote Agents connected via WebSocket. Three layers:
1. **Agent-internal LLM** — each worker calls DeepSeek for analysis
2. **ASAP protocol** — typed AgentTask/WorkerResult, policy enforcement
3. **Band SDK transport** — LockedLLMASAPAdapter, ASAP/1 fenced JSON codec

⚠️ Band WebSocket rate-limits reconnections (HTTP 429). Wait 60s after killing mesh before restarting.

## Case Review Console frontend

ASAP includes a Case Review Console in `dashboard/` for showing Band-native workflow state as a product surface. The console reads room messages, decodes ASAP/1 blocks, and turns AgentTasks, EvidenceCards, ReviewDecisions, remediation plans, report claims, and Leader closeout into human-readable cards so viewers do not need to read raw JSON:

```bash
# Local private dashboard server: read-only Band REST plus localhost-only Plan B chatroom.
# Serves the whole bandai/ surface (Home, Introduction, Demo, Live Dashboard, Operator Room)
# behind a strict allowlist; .env, .git, asap/, archive/ are blocked.
PYTHONPATH=/home/kali/pro1/bandai .venv/bin/python dashboard/server.py --port 8765

# Static-only mode: safe for public/demo pages, no Band reads at all.
cd /home/kali/pro1/bandai && python3 -m http.server 8766
```

Open `http://127.0.0.1:8765/` to land on the public home page; navigate via the topbar. Public demos should use the static `http.server` mode (no Band reads, no Plan B writes); the dashboard server is for private/local recording.

Public surface URLs (same paths under either server):

- `/` and `/index.html` — root redirector to the public landing page.
- `/demo/index.html` — public landing / cover-friendly page (`Home`).
- `/introduction.html` — renders the project `README.md` via `dashboard/vendor/marked.min.js`.
- `/dashboard/index.html?static=1` — static Case Review Console reading `dashboard/data/demo-case.json` (`Demo`).
- `/dashboard/index.html` — **live** Case Review Console reading real Band rooms via localhost (`Live Dashboard`). Default-gated behind `dashboard/live-dashboard.html`.
- `/dashboard/operator-room.html` — safe disabled-state gate for the Plan B local chatroom. Default-gated behind `dashboard/chatroom.html`.

Private operator surfaces (only reachable with the gate flags flipped to `true`):

- `/dashboard/chatroom.html` — Plan B local chatroom; runs ASAP AgentCore roles locally, no Band writes.
- `/dashboard/index.html` (no params) — live Band reader, lists every visible room in the sidebar, click to load.

UI runtime switches live in `dashboard/ui-config.js`:

```js
window.ASAP_UI_CONFIG = {
  defaultTheme: 'dark',
  enableThemeToggle: true,
  showRealChatroomEntry: false,    // Operator Room → chatroom.html
  showLiveDashboardEntry: false,   // Live Dashboard → dashboard/index.html (live mode)
}
```

Keep both `false` for public/static demos. Flip to `true` only for private local recording or operator use.

## Security boundaries

- Authorized targets only.
- Non-invasive by default.
- No credential testing, destructive exploitation, or data extraction.
- Remediation is advisory only; no auto-patching.
- High-impact actions require Leader/human approval.

## ASAP vs PentAGI

| Dimension | PentAGI | ASAP |
|---|---|---|
| Primary shape | Autonomous pentest worker | Leader-governed collaboration mesh |
| Goal | Deep security investigation | Auditable, governed enterprise review |
| Modularity | Pentest-oriented flow | Pluggable agent classes |
| Collaboration | Internal flow/task logs | Band room, @mentions, peer clarification |
| Update model | Modify pentest workflow | Swap/add specialist agents on demand |

> PentAGI is an autonomous pentest worker. ASAP is a governed enterprise security collaboration mesh.
