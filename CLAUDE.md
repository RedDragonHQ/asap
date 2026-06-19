# CLAUDE.md — bandai / ASAP

> **Band of Agents Hackathon (2026-06-12 → 2026-06-19)**  
> **ASAP: Agentic Security Assurance Protocol / Band-Native Security Review Mesh**

This file is the **AI bootloader** for `bandai/`: stable architecture, routing rules, safety boundaries, and source-of-truth pointers. It is **not** the current status or task tracker.

---

## 0. Startup order / truth sources

When working in `bandai/`, use this order:

1. Read this file for stable invariants and safety boundaries.
2. Read `STATUS.md` for current phase, next actions, blockers, and validation commands.
3. Read `README.md` for public-facing explanation and quickstart.
4. Read `design.md` for long-form architecture and narrative.
5. Read `submission-plan.md` for demo video, static public URL, and submission checklist.
6. Read `DESIGN.md` only when doing dashboard/demo visual polish.
7. Read `hackathon-brief.md` only when checking official hackathon requirements.

Truth-source split:

| Question | Source |
|---|---|
| What is currently next / blocked / submission-critical? | `STATUS.md` |
| How should the project be explained publicly? | `README.md` |
| What is the architecture and design thesis? | `design.md` |
| What should the demo / video / public URL show? | `submission-plan.md` |
| What visual direction should dashboard/demo polish follow? | `DESIGN.md` |
| What are the hackathon requirements? | `hackathon-brief.md` |
| What stable constraints must AI obey when entering the project? | this `CLAUDE.md` |

If this file conflicts with `STATUS.md` about **current status / next action**, follow `STATUS.md` and tell the user the docs conflict.

---

## 1. Project one-liner

ASAP — **Agentic Security Assurance Protocol** — is a **Band-native, leader-governed security review mesh** where independently useful specialist agents collaborate through Band to produce auditable, human-reviewed enterprise security outcomes.

Core thesis:

> Standalone security agents are useful. Band makes them collaborative, governed, and auditable.

---

## 2. Stable architecture invariants

### Band is the collaboration layer

Band must be the actual workflow substrate, not a thin wrapper or final notification pipe. The demo should show agents delegating, handing off, clarifying, and preserving audit context through Band rooms / @mentions / transcript.

### Different agent architectures behind one protocol

ASAP agents share the same `AgentTask → AgentCore.run() → WorkerResult` contract, but concrete agents may use different internal architectures. The MVP should show this explicitly: Leader is deterministic governance, Evidence is a governed tool-using scanner, Review is an adversarial evaluator/critic/adjudicator, Remediation is advisory planning, and Reporter is deterministic traceability plus narrative generation.

### Mesh, not fixed linear pipeline

ASAP defines **five pluggable agent classes**, not exactly five hardcoded agents and not a fixed six-agent pipeline:

| Class | Representative implementation | Responsibility |
|---|---|---|
| Leader / Case Governor | `agents/leader/case_governor.py` | Scope, routing, approvals, deterministic report closeout |
| Evidence / Data Collection | `agents/evidence/kali_external_scanner.py` | Facts and observations as EvidenceCards, including governed ScanIntent/nmap evidence |
| Review / Decision | `agents/review/evidence_sufficiency_reviewer.py` | Evidence sufficiency, adversarial false-positive challenge, risk decision |
| Action Planning / Remediation | `agents/remediation/remediation_advisor.py` | Advisory fix and validation plan |
| Delivery / Reporting | `agents/reporting/compliance_reporter.py` | Audit-ready deliverables |

Current intelligence boundary:

- All five representative agents are configured for DeepSeek in the manifest.
- Evidence, Review, Remediation, and Reporting AgentCores call `asap/core/llm.py` directly for role-specific structured output, with safe fixture/template fallback.
- Evidence owns the governed scanner capability: natural-language scan/review context must become `ScanIntent`, pass the deterministic nmap planner/policy compiler, optionally execute through `governed_nmap`, and emit only `EvidenceCard`s.
- ASAP does not redistribute nmap. Real execution uses either a locally installed `nmap` binary (`ASAP_TOOL_MODE=local`) or an authorized Kali/MCP HTTP adapter (`ASAP_TOOL_MODE=http`); `mock` remains the safe default.
- Raw `kali_tools.nmap_scan()` is intentionally not exposed in agent tool lists; nmap execution is never a frontend action or a raw LLM-generated command.
- Review demonstrates a different internal agent architecture behind the same Band role: candidate evaluator → skeptic critic → final adjudicator → SafetyPolicy validation.
- Leader AgentCore is deterministic for policy, routing, approvals, and closeout. It may summarize completed reporter output, but it must not become a free-form planner that bypasses typed tasks or approval gates.
- Online Band Leader is still LLM-assisted: a locked shell may parse the human `start_case` request and target/scope, then must hand off to deterministic AgentCore and ASAP/1 output.
- No LLM may hand-write authoritative ASAP/1 JSON, invent evidence, promote observations to findings, execute remediation, or bypass Leader/human approval gates.

Worker agents may clarify with each other, but critical state changes return to the Leader.

### Rigor protocol

Every workflow claim should move through the typed protocol:

```text
EvidenceCard → FindingDossier → ReviewDecision → RemediationPlan → ReportClaim
```

Rules:

- Observation is not a finding.
- No sufficient evidence → no confirmed finding.
- Unconfirmed finding → verification plan, not fix plan.
- No traceability → no report claim.
- High-impact action → Leader / human approval.

### LLM / protocol split

LLM does intelligence; protocol does rigor.

| Layer | Responsibility | Code |
|---|---|---|
| Agent-internal LLM | Worker intelligence: analyze targets, evidence, remediation, report narrative | `asap/core/llm.py` + worker agent `run()` methods |
| Leader locked LLM shell | Narrow human-entry parsing only: `start_case` intent and target/scope extraction | `asap/transports/band.py` |
| AgentCore / protocol | Deterministic governance, Pydantic validation, traceability, policy, typed WorkerResult, routing/approval output | `asap/core/` + agent cores |
| Band transport / ASAP/1 bridge | Band runtime, tool bridge, fenced ASAP/1 message exchange | `asap/transports/band.py` + `band_codec.py` |

Leader is not a pure "no LLM" agent in Band mode: the online Leader may use a locked LLM shell to understand the human ChatOps start request. That shell must not author evidence, review decisions, remediation, reports, or hand-written ASAP/1 JSON; authoritative workflow output comes from deterministic AgentCore/codec execution.

Do not merge agent analysis and Band message routing into the same unconstrained LLM responsibility.

---

## 3. ScanIntent / nmap safety invariant

ASAP may support governed intranet exposure review, but the execution boundary is deterministic:

```text
natural-language request
  → structured ScanIntent
  → deterministic policy/compiler
  → allowlisted nmap profile
  → parsed observations
  → EvidenceCard[]
```

Hard rules:

- DeepSeek may parse intent/profile/target into `ScanIntent`.
- DeepSeek must not directly generate executable `nmap` shell commands.
- The Evidence / Data Collection AgentCore is the only layer that loads governed nmap capability.
- Code must enforce target scope, CIDR limits, safe profiles, and forbidden actions.
- Raw `kali_tools.nmap_scan()` must remain unmounted from public/frontend/Band tool surfaces; the compiled `governed_nmap` path is the execution boundary.
- Review must treat open services as observations, not breach/exploit proof.

Default MVP allowed actions:

- host discovery;
- top TCP ports;
- light service detection;
- optional HTTP header check.

Governed speed tiers:

- `ultra_fast` — demo/smoke-test profile; top 25 single-host or top 20 post-discovery CIDR ports, no version detection;
- `fast` — quick exposure triage; top 100 single-host or top 50 post-discovery CIDR ports, no version detection;
- `standard` — default review; current light service detection with top 1000 single-host or top 200 post-discovery CIDR ports.

Forbidden MVP actions:

- credential testing;
- brute force;
- exploit validation;
- destructive checks;
- data extraction;
- NSE vuln/brute/auth/exploit scripts;
- broad UDP scanning;
- raw `-A`, `-O`, `-p-`, `-T5`, high `--min-rate`, or `-p-` full-port profiles.

---

## 4. Public demo boundary

The public demo URL should be a **static product surface**, not a live unauthenticated scanner or local agent trigger.

Recommended public surface:

```text
static landing page + recorded Band workflow + screenshots + GitHub + local reproduction commands
```

Do not expose endpoints that let strangers trigger:

- Band workspace actions;
- DeepSeek-backed agents;
- Kali tooling;
- future scanner execution;
- credentialed API calls.

Live Band agents are for private demo / recording context. Public navigation shows both an `Operator Room` link (Plan B local chatroom) and a `Live Dashboard` link (real Band rooms reader). Both default-route to safe gate pages (`dashboard/operator-room.html` and `dashboard/live-dashboard.html`) unless `dashboard/ui-config.js` flips `showRealChatroomEntry: true` and/or `showLiveDashboardEntry: true` for private/operator use.

The dashboard server (`dashboard/server.py`) serves the whole `bandai/` surface through a strict allowlist: only `index.html`, `introduction.html`, `README.md`, and content under `dashboard/`, `demo/`, `submission/` is reachable. `.env`, `.git`, `asap/`, `archive/`, dotfiles, and `.py` files are blocked. `introduction.html` renders `README.md` at load time via vendored `dashboard/vendor/marked.min.js` — there is no second hand-written introduction document to drift out of sync.

---

## 5. Repository map

```text
bandai/
├── CLAUDE.md                    # AI bootloader: stable invariants + truth-source pointers
├── STATUS.md                    # AI-facing current status and next actions
├── README.md                    # public-facing project intro + quickstart
├── index.html                   # root redirect to demo/index.html
├── introduction.html            # renders README.md at load time via dashboard/vendor/marked.min.js
├── design.md                    # long-form architecture narrative
├── submission-plan.md           # video / demo URL / submission plan
├── DESIGN.md                    # dashboard/demo visual direction for polish passes
├── hackathon-brief.md           # official requirement snapshot
├── asap-architecture-qa.md      # architecture Q&A
├── dashboard/                   # local Band reader (Live Dashboard) + Plan B local chatroom + static snapshot + gate pages
├── reports/                     # generated or curated report artifacts
└── asap/
    ├── core/
    │   ├── protocol.py          # EvidenceCard, FindingDossier, ReviewDecision, etc.
    │   ├── policy.py            # scope + traceability policy
    │   ├── state.py             # local transcript
    │   └── llm.py               # DeepSeek client + structured output
    ├── routing/                 # routes.yaml + Router
    ├── agents/                  # 5 agent classes + prompts
    ├── transports/              # local.py + band.py + band_codec.py
    ├── tools/kali_tools.py      # Kali MCP wrapper
    ├── evals/                   # ScanIntent and other evals
    ├── tests/                   # unit tests
    ├── run_local_case.py        # local end-to-end test
    ├── run_agent.py             # single Band agent / once bridge
    └── run_band_mesh.py         # 5-agent Band mesh
```

---

## 6. Commands pointer

Use `STATUS.md` for the current validation commands. Use `README.md` for public quickstart and Band/dashboard commands.

Common stable commands from `/home/kali/pro1/bandai`:

```bash
# Unit tests, mock mode
ASAP_LLM_MODE=mock PYTHONPATH=/home/kali/pro1/bandai .venv/bin/python -m unittest discover -s asap/tests -v

# Local end-to-end, mock mode
ASAP_LLM_MODE=mock PYTHONPATH=/home/kali/pro1/bandai .venv/bin/python -m asap.run_local_case --target scanme.nmap.org

# ScanIntent mapping-only eval; does not execute nmap
ASAP_LLM_MODE=mock PYTHONPATH=/home/kali/pro1/bandai .venv/bin/python -m asap.evals.scan_intent_eval
```

Band WebSocket rate-limits reconnections. After killing the mesh, wait at least **60 seconds** before restarting; retry delay is already configured around 30 seconds.

---

## 7. Environment variables

Secrets live outside committed docs. Do not commit `.env`.

Important variables:

```text
DEEPSEEK_API_KEY=sk-...          # DeepSeek API key
DEEPSEEK_BASE_URL=https://api.deepseek.com/v1
ASAP_LLM_MODE=llm                # llm | mock
ASAP_TOOL_MODE=mock              # mock | local | http
ASAP_ENABLE_NMAP_EXECUTION=1     # required for real governed nmap in local/http mode
ASAP_NMAP_BIN=nmap               # optional local nmap binary path/name
BAND_LEADER_ID=...               # Band agent UUIDs + API keys
BAND_LEADER_KEY=...
BAND_EVIDENCE_ID=...
BAND_EVIDENCE_KEY=...
...                              # see sanitized example if present
```

Before public repo publication, ensure real credentials are not committed and provide a sanitized `.env.example` if needed.

---

## 8. Submission wording guardrails

Prefer:

```text
Band-native security review mesh
Leader-governed workflow
pluggable agent classes
ChatOps-style security review
human-approved high-impact actions
auditable evidence-to-report traceability
```

Avoid:

```text
fixed six-agent pipeline
pure scanner
autonomous pentest replacement
public vulnerability scanner
we auto-remediate systems
```

PentAGI comparison:

> PentAGI is an autonomous pentest worker. ASAP is a governed enterprise security collaboration mesh.

---

## 9. Security boundaries

- Authorized targets only.
- Non-invasive by default.
- No credential testing.
- No brute force.
- No destructive exploitation.
- No data extraction.
- Remediation is advisory only; no automatic patching.
- High-impact actions require Leader / human approval.
- Tool failures are audit events, not proof of target state.
