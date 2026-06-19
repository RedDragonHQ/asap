# ASAP Submission Plan — Product Demo, Video, and Public Surface

> Project: ASAP — Agentic Security Assurance Protocol / Band-Native Security Review Mesh
> Hackathon: Band of Agents / Track 3: Regulated & High-Stakes Workflows
> Decision date: 2026-06-17

---

## 1. What judges should understand quickly

ASAP should be submitted as a **productized demo**, not as a pure architecture paper and not as a public scanner SaaS.

Winning shape:

```text
product narrative + working demo evidence + clear Band usage
```

Core message:

> ASAP is a Band-native security review team. A user mentions the Leader in a Band room, and the Leader coordinates evidence collection, review, remediation planning, and reporting through specialist agents with an auditable transcript.

The strongest judging angle is not raw exploitation depth. It is enterprise workflow rigor:

- Band is the actual collaboration layer.
- The Leader governs scope, routing, approvals, and closeout.
- Worker agents are independently useful and replaceable.
- Evidence is reviewed before it becomes a claim.
- The final report is traceable to evidence and review decisions.

---

## 2. Primary product UX: ChatOps through the Leader

ASAP's primary interaction should stay simple:

```text
@ASAP-Leader start a non-invasive security review for scanme.nmap.org
```

Users should not have to operate five bots or a complex dashboard. The product shape is closer to:

- a Slack incident-response bot;
- a GitHub review bot;
- a Linear triage bot;
- a governed agent team inside an existing workspace.

Flow:

```text
Human @ Leader
→ Leader validates scope and routes work
→ Evidence collects scoped observations
→ Review challenges evidence and downgrades weak claims
→ Remediation creates advisory next steps
→ Reporter produces traceable report output
→ Leader emits deterministic closeout with report path, traceable claim count, and limitations
```

The user-facing command surface is the Leader. Other agents participate through Band room handoffs and peer clarification.

---

## 3. Public demo URL strategy

The public demo URL does **not** need to expose live local agents.

For safety and cost control, do not publish an endpoint that lets strangers trigger the local Band workspace, DeepSeek-backed agents, Kali tooling, or future scanner actions.

Recommended public surface:

```text
static landing page + recorded Band workflow + screenshots + GitHub + local reproduction commands
```

The page may say:

```text
Live agent workspace is private for safety and cost control. The public demo includes a recorded Band workflow, architecture, screenshots, GitHub, and reproducible local instructions.
```

This is appropriate for a regulated/high-stakes security workflow because:

- it avoids burning the maintainer's API tokens;
- it avoids exposing Band credentials or local agent processes;
- it prevents unauthenticated users from triggering security workflows;
- it keeps the demo focused on governance and auditability, not open-ended public scanning.

The real frontend product surface is the Case Review Console under `bandai/dashboard/`. The final static submission surface is:

```text
bandai/index.html                  # redirects to demo/index.html
bandai/demo/index.html             # public landing / cover-friendly page
bandai/introduction.html           # rendered product + architecture explanation
bandai/dashboard/index.html?static=1
bandai/dashboard/operator-room.html # safe disabled-state Operator Room
```

That wrapper should point to the static Case Review Console snapshot rather than duplicate the frontend or expose a live scanner. Do not link public nav directly to raw Markdown; use rendered HTML pages.

Minimum contents:

1. one-sentence product pitch;
2. pain point and target user;
3. “How it works” ChatOps flow;
4. architecture diagram;
5. embedded/linked demo video;
6. Band room screenshots showing handoffs;
7. final report screenshot/sample, preferably the `soc2_security_exposure_review` report;
8. Case Review Console screenshot showing timeline, governed evidence, adversarial review decisions, and traceability;
9. GitHub link and local quickstart;
10. safety note that live workspace access is private and governed nmap execution is RFC1918/private-target opt-in only.

---

## 4. Video storyboard

Do not submit only a raw Band room recording. Use the Band room as proof inside a product narrative.

Recommended structure:

1. **Problem, 20–30s**
   - Enterprise security review is not just scanning.
   - It needs evidence, review, false-positive control, approvals, remediation planning, and auditability.

2. **Solution, 20–30s**
   - ASAP is a Leader-governed, peer-capable security review mesh inside Band.
   - Five pluggable agent classes; Band provides shared room, routing surface, handoff channel, and transcript.

3. **Band collaboration proof, 30–60s**
   - Show a Band room, not necessarily full-screen for the whole video.
   - Human mentions Leader.
   - Leader routes an `AgentTask`.
   - Evidence/Review/Remediation/Reporter handoffs are visible.
   - ASAP/1 fenced JSON blocks and/or `ASAP-CORE-EXECUTED ...` markers show real core execution.

4. **Rigor proof, 30–45s**
   - Show `EvidenceCard → FindingDossier → ReviewDecision → RemediationPlan → ReportClaim`.
   - Show governed nmap context entering only as EvidenceCards, not raw findings.
   - Show Review using candidate evaluation, skeptic critique, and final adjudication to downgrade unsupported scanner/banner claims.
   - Emphasize: observation is not a finding; no traceability means no report claim.

5. **Output, 20–30s**
   - Show the SOC 2-style final report or report sample.
   - Show the Case Review Console static snapshot as the product frontend.
   - Point out evidence IDs, review decision IDs, remediation references, control mapping, and the non-attestation/safety limitations.

6. **Why Band / business value, 20–30s**
   - Without Band: isolated agents and manual copy/paste.
   - With Band: visible coordination, human approval surface, auditable transcript, replaceable specialists.

7. **Close, 10–15s**
   - Public demo page is static for safety.
   - Repo contains local quickstart and Band runtime.

---

## 5. What to show in the Band room

The goal is to answer the judge's implicit question:

> Where is Band in this project?

Show enough to prove Band is not a final notification pipe:

```text
Human @ Leader
Leader @ Evidence
Evidence @ Review
Review → Leader
Leader @ Remediation
Leader @ Reporter
```

Use the structured protocol as visible proof:

- `ASAP/1 AgentTask` for delegation;
- `ASAP/1 WorkerResult` for outputs;
- `ASAP/1 MessageEnvelope` for peer clarification;
- `ASAP-CORE-EXECUTED runtime_agent=... tool=asap_run_core` when online agents actually ran the deterministic core.

Deterministic output rule:

```text
Online Band agents use a locked LLM shell. The shell may understand narrow human intent and choose tools, but it must not author workflow prose or ASAP/1 JSON. Authoritative workflow output comes from AgentCore/codec fields such as Summary and serialized ASAP/1 blocks. Deterministic adapter mode is a fallback, not the primary product story.
```

Leader is the only exception at the entry boundary. For a human natural-language start request, Leader uses `asap_prepare_start_case` to create a fenced ASAP/1 `AgentTask`, then passes that block to `asap_run_core`. After that, the same exact-tool-output rule applies.

If a live Band message lacks `ASAP-CORE-EXECUTED` and contains hand-written-looking report JSON, treat it as suspect until verified against logs or the deterministic core output.

---

## 6. Optional additions if the primary submission path is already safe

These are useful because they strengthen the product story, but they must not block the required video/static page/GitHub submission.

### Agent Extension Kit — strongest optional addition

ASAP's extensibility claim becomes more concrete if the repo shows a simple path for adding a new specialist without rewriting Leader. The best lightweight version is a scaffold/helper plus docs, not a broad runtime registry rewrite.

Suggested demo story:

```text
Adding a new specialist means creating a concrete AgentCore, giving it a Band handle, and adding manifest/router snippets. Leader still routes by capability class and policy.
```

Suggested command shape:

```bash
python -m asap.scaffold_agent \
  --class evidence_collector \
  --name http_header_collector \
  --handle @ASAP-HTTPHeaders
```

Safe MVP behavior:

- use `asap/extension_kit/SKILL.md` as the prompt/procedure;
- use `python -m asap.scaffold_agent` as the deterministic standardization tool;
- generate a skeleton core file and prompt;
- print manifest and `routes.yaml` snippets;
- generate a test stub;
- optionally write snippet files with `--write-snippets`;
- do **not** silently rewrite routing or credentials.

Stretch behavior, only if time remains:

- support manifest `core_path` entries, falling back to the built-in registry.

### Plan B: local-only chatroom

A private local chatroom helps recording and interviews, but it is not the public product surface and not a Band replacement. The implemented Plan B lets us choose loaded ASAP agent roles, send a local human message, run ASAP AgentCore roles through ASAP/1-compatible session messages, and load the resulting session in the Case Review Console.

Implemented surface:

```text
dashboard/chatroom.html
POST /api/local-chat/sessions
POST /api/local-chat/sessions/{session_id}/messages
GET  /api/local-chat/sessions/{session_id}/snapshot
index.html?local=<session_id>
```

Boundaries:

- localhost/private recording only;
- no static/public POST endpoint;
- no Band writes;
- no arbitrary raw tool surface;
- target still goes through AgentCore policy;
- no raw nmap flags;
- unloaded roles pause the route instead of being silently simulated.

### UI/design polish

Use external design references as inspiration, not runtime dependencies:

- `external/awesome-design-md` — curated `DESIGN.md` visual directions;
- `external/open-design` — agentic design workflow and polish skills such as frontend design / impeccable design polish.

Polish target:

- preserve existing dashboard parsing and protocol data;
- make the page read as a case narrative rather than a raw JSON dashboard;
- move Room Story Cards / agent handoff story up front;
- render Agent Mesh as a team strip;
- collapse raw transcript by default;
- reduce generic AI-dashboard tells: arbitrary glow gradients, over-rounded cards, decorative noise, and unstructured color use.

---

## 7. Submission checklist

### Basic information copy

Recommended title:

```text
ASAP: Agentic Security Assurance Protocol
```

Recommended short description:

```text
ASAP is an Agentic Security Assurance Protocol that turns Band rooms into governed enterprise security reviews with evidence, adversarial review, advisory remediation, and traceable reporting.
```

### Media artifacts

Recommended local artifacts:

```text
submission/cover.html          # browser-rendered cover image source
submission/slides.html         # browser-rendered pitch deck source
submission/asap-pitch-deck.pdf # exported slide presentation
```

Cover direction: 16:9, near-black Linear-style surface, title + full name + protocol chain. Slide deck should stay short and explain: problem, solution, Band workflow, protocol rigor, multiple agent architectures, safety boundary, final demo.

Required submission artifacts:

- project title;
- short description;
- long description;
- tags/categories;
- cover image;
- video presentation;
- slide presentation;
- public GitHub repository;
- demo application URL.

Recommended ASAP-specific artifacts:

- static public demo page;
- demo video with Band room segment;
- screenshot of final report;
- architecture diagram;
- README with local quickstart;
- safety note explaining why live workspace access is private;
- sample SOC 2-style report under a curated path if safe to publish.

---

## 8. Wording to avoid

Avoid:

```text
fixed six-agent pipeline
pure scanner
autonomous pentest replacement
public vulnerability scanner
we auto-remediate systems
```

Prefer:

```text
Band-native security review mesh
Leader-governed workflow
pluggable agent classes
ChatOps-style security review
human-approved high-impact actions
auditable evidence-to-report traceability
```
