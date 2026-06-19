# STATUS.md — bandai / ASAP 当前状态

> Last updated: 2026-06-19
> Project: ASAP — Agentic Security Assurance Protocol / Band-Native Security Review Mesh
> Hackathon: Band of Agents, Track 3: Regulated & High-Stakes Workflows
> Deadline: 2026-06-19
> Current phase: submission packaging / demo readiness

---

## AI START HERE

This file is the **current operational truth source** for AI work in `bandai/`.

- Stable architecture and safety invariants: `CLAUDE.md`
- Public project explanation and quickstart: `README.md`
- Long-form architecture narrative: `design.md`
- Submission strategy / video / public URL: `submission-plan.md`
- Hackathon requirements snapshot: `hackathon-brief.md`

If this file conflicts with `CLAUDE.md` about **current status / next action**, follow this file and flag the conflict.

---

## 0. Current goal

Prepare ASAP for hackathon submission as a **productized Band-native demo**, not a public live scanner SaaS.

Winning shape:

```text
product narrative + working Band demo evidence + static public surface + public GitHub repo
```

Current emphasis:

- Band is the real collaboration layer, not a final notification pipe.
- Five pluggable agent classes collaborate through Band.
- Evidence rigor prevents scanner overclaims.
- Public demo URL should be static for safety and cost control.
- Remaining work should package and explain the product; avoid broad architecture rewrites.
- Final public surface now uses rendered HTML pages with a shared topbar (Home / Introduction / Demo / Live Dashboard / Operator Room): `index.html` (root redirector), `demo/index.html` (landing), `introduction.html` (renders `README.md` via vendored marked.min.js), `dashboard/index.html?static=1` (Demo / static Case Review Console), `dashboard/index.html` (Live Dashboard, gated), `dashboard/live-dashboard.html` (Live Dashboard gate), `dashboard/operator-room.html` (Operator Room gate), and `dashboard/chatroom.html` (Plan B local chatroom, gated, now with topbar + theme toggle).

---

## 1. Current implementation state

| Module | Status | Notes |
|---|---|---|
| Protocol layer | ✅ Done | `EvidenceCard → FindingDossier → ReviewDecision → RemediationPlan → ReportClaim` |
| Five representative agent classes | ✅ Done | Leader, Evidence, Review, Remediation, Reporter |
| Agent-internal DeepSeek LLM | ✅ Done | Worker agents use `asap/core/llm.py`; fixture fallback exists |
| Routing | ✅ Done | `routes.yaml` + Router |
| Leader deterministic closeout | ✅ Basic version | Reporter result triggers final case summary with report path, traceable claim count, and limitations |
| Local transport | ✅ Done | `run_local_case.py` end-to-end works |
| Band transport | ✅ Done | 5-agent mesh can connect through Band |
| Band codec | ✅ Done | ASAP/1 fenced JSON round-trip |
| Unit tests | ✅ 35/35 known passing | Mock and LLM-compatible code path exist; parser/governed scanner/report tests included |
| Case Review Console | ✅ Submission-ready UI pass | `dashboard/index.html?static=1` renders the static Case Review Console with Linear/Carbon-inspired minimal enterprise security styling, theme toggle, Agent Mesh, room story, evidence/review panels, traceability, and protocol proof. |
| Static public wrapper | ✅ Submission-ready UI pass | Root `index.html` redirects to `demo/index.html`; `demo/index.html` is the public landing page; `introduction.html` renders `README.md` via vendored `dashboard/vendor/marked.min.js`; `dashboard/operator-room.html` and `dashboard/live-dashboard.html` are safe disabled-state gates. |
| ScanIntent MVP | ✅ Done | Natural language → structured ScanIntent → deterministic safe nmap profile |
| Governed nmap Evidence capability | ✅ Basic version | Loaded through Evidence AgentCore, not raw Band/Kali/frontend tool exposure; supports `ultra_fast`, `fast`, and `standard`; default dry-run/mock; real execution via local `nmap` or Kali/MCP HTTP plus `ASAP_ENABLE_NMAP_EXECUTION=1`; RFC1918 targets only; parsed observations become EvidenceCards |
| Review adversarial architecture | ✅ Basic version | Single Band role with candidate evaluator → skeptic critic → final adjudicator behind SafetyPolicy validation |
| SOC 2-style report template | ✅ Basic version | `soc2_security_exposure_review` renders scope, methodology, controls, evidence, findings, remediation, limitations, traceability |
| Clean Band demo room flow | ⏳ Submission-critical | Need one curated room showing Human → Leader → Evidence → Review → Remediation → Reporter → Leader closeout |
| Review agent Band verification | ⏳ Submission-critical | Need one verified run where Review participates, or a clear fallback explanation if Band rate limits/instability block it |
| Case Review Console snapshot | ⏳ Submission-critical | Refresh `dashboard/data/demo-case.json` from the final clean room |
| Submission package | ⏳ TODO | Video, static page polish, public repo readiness, final checklist |
| Agent Extension Kit | ✅ Basic version | `asap/extension_kit/SKILL.md` + `python -m asap.scaffold_agent` standardize new specialist scaffolding, prompts, tests, and manifest/routes snippets without Leader rewrites |
| Plan B local chatroom / Operator Room | ✅ Private-only gated surface | `dashboard/chatroom.html` (now with full topbar + theme toggle) remains localhost/private. Public nav routes to `dashboard/operator-room.html` gate unless `dashboard/ui-config.js` sets `showRealChatroomEntry: true`. |
| Live Dashboard nav entry | ✅ Private-only gated surface | New top-level nav item that routes real Band rooms through the existing Case Review Console. Public nav routes to `dashboard/live-dashboard.html` gate unless `dashboard/ui-config.js` sets `showLiveDashboardEntry: true`. The target is `dashboard/index.html` (no params) served by `dashboard/server.py`, which now reads from `PROJECT_ROOT` under a strict allowlist. |
| UI/design pass | ✅ Done for submission | Visual contract updated in `DESIGN.md`: Linear as primary reference, IBM/Carbon for enterprise rigor, HashiCorp for infra-tool feel; no runtime dependency added. |

---

## 2. Do not do right now

Until the hackathon submission is packaged, do **not** spend effort on:

- broad architecture rewrites;
- turning ASAP into a public live scanner;
- adding aggressive scan capability beyond the governed RFC1918 nmap MVP;
- exposing local Band / DeepSeek / Kali endpoints to strangers;
- replacing the five-agent story with a fixed pipeline story;
- claiming autonomous exploitation depth or PentAGI replacement;
- auto-remediation or patch execution;
- raw LLM-generated shell command execution;
- building a full arbitrary chat product;
- making optional polish block the demo video / static page / repo submission.

---

## 3. 2026-06-19 next-action order

### A. Primary submission path — do first

1. **Clean final Band demo room**
   - Show: Human → Leader → Evidence → Review → Remediation → Reporter → Leader closeout.
   - Show ASAP/1 blocks or `ASAP-CORE-EXECUTED ...` markers to prove deterministic core execution.
   - Evidence should mention governed ScanIntent/nmap context.
   - Review should visibly mention adversarial evidence sufficiency review.

2. **Verify Review participation or document fallback**
   - Previous Band run had Review agent instability / rate-limit crash.
   - Target outcome: one verified run where Review participates.
   - Acceptable fallback if time-constrained: explain in video/docs that local E2E and report prove Review core execution, while Band rate limits affected the live room.

3. **Refresh Case Review Console snapshot**
   - Use `dashboard/refresh_snapshot.py` against the chosen clean demo room.
   - Update `dashboard/data/demo-case.json`.
   - Static mode should show timeline, governed evidence, review decisions, remediation, report claims, transcript proof, and traceability.

4. **Polish static public surface without changing security boundary**
   - Target wrapper: `bandai/demo/index.html`.
   - It should remain a thin static landing page around the Case Review Console and safety/product narrative.
   - It must not expose POST endpoints, Band writes, DeepSeek calls, Kali tools, or live scanner controls.

5. **Demo video**
   - Follow `submission-plan.md` storyboard.
   - Do not submit raw Band room footage only; wrap it in product narrative.
   - Explicitly say the public demo is static because the live workspace is private and governed.

6. **Public GitHub repo readiness**
   - Ensure `.env`, `agent_manifest.local.json`, runtime reports, and secrets are not committed.
   - Use `.env.example` / README quickstart for reproduction.
   - Keep curated sample reports only if safe and intentional.

### B. Optional high-value additions — only after the primary path is safe

1. **Agent Extension Kit** — basic proof completed
   - Goal: demonstrate that adding a new specialist does not require rewriting Leader.
   - Implemented as a paired prompt/tool skill:
     - procedure: `asap/extension_kit/SKILL.md`;
     - standardization tool: `python -m asap.scaffold_agent`.
   - Suggested command shape:
     ```bash
     PYTHONPATH=/home/kali/pro1/bandai .venv/bin/python -m asap.scaffold_agent \
       --class evidence_collector \
       --name http_header_collector \
       --handle @ASAP-HTTPHeaders \
       --dry-run
     ```
   - Output:
     - `asap/agents/<class>/<name>.py` skeleton;
     - role prompt skeleton;
     - manifest snippet;
     - `routes.yaml` snippet;
     - test stub;
     - optional snippet files with `--write-snippets`.
   - Safer MVP: print snippets instead of auto-mutating manifest/routes.
   - Stretch only if needed later: manifest `core_path` support with fallback to built-in registry.

2. **Plan B: local-only chatroom** — basic version completed
   - Goal: private recording/operator/interview aid, not public product surface.
   - Implemented as `dashboard/chatroom.html` plus localhost-only `/api/local-chat/*` endpoints.
   - Lets us select loaded ASAP agent roles and send a local human chat message.
   - Runs ASAP AgentCore roles through ASAP/1-compatible local session messages.
   - Session snapshots load into the existing Case Review Console with `index.html?local=<session_id>`.
   - Boundaries:
     - localhost only;
     - static/public mode has no POST;
     - no Band writes;
     - no arbitrary raw tool surface;
     - no raw nmap flags;
     - target still goes through AgentCore policy.

3. **UI/design polish pass**
   - Use `external/awesome-design-md` as a source of DESIGN.md visual directions and `external/open-design` as a design-workflow reference.
   - Do not pull either project in as a runtime dependency.
   - Preserve dashboard data parsing and protocol logic.
   - Highest-value tweaks:
     - move Room Story Cards / case narrative above raw protocol details;
     - show Agent Mesh as a horizontal team strip;
     - collapse raw transcript by default;
     - reduce visual noise and generic AI-dashboard styling;
     - keep colors semantic: workflow blue, evidence green, review purple, limitation yellow, blocked/error red.

---

## 4. Validation commands

Run from `/home/kali/pro1/bandai`.

```bash
# Unit tests, stable mock path
ASAP_LLM_MODE=mock PYTHONPATH=/home/kali/pro1/bandai .venv/bin/python -m unittest discover -s asap/tests -v

# Local end-to-end, mock mode
ASAP_LLM_MODE=mock PYTHONPATH=/home/kali/pro1/bandai .venv/bin/python -m asap.run_local_case --target scanme.nmap.org

# Local end-to-end, LLM mode if DeepSeek credentials are available
PYTHONPATH=/home/kali/pro1/bandai .venv/bin/python -m asap.run_local_case --target scanme.nmap.org

# ScanIntent mapping-only eval; does not execute nmap
ASAP_LLM_MODE=mock PYTHONPATH=/home/kali/pro1/bandai .venv/bin/python -m asap.evals.scan_intent_eval

# Local mock E2E report; no real scan, SOC 2-style template
ASAP_LLM_MODE=mock ASAP_TOOL_MODE=mock PYTHONPATH=/home/kali/pro1/bandai .venv/bin/python -m asap.run_local_case --target scanme.nmap.org --case-id ASAP-MVP-MOCK --output-dir asap/reports/local-demo --compliance-template soc2_security_exposure_review

# Real governed scanner only after confirming an authorized RFC1918 target
ASAP_LLM_MODE=mock ASAP_TOOL_MODE=http ASAP_ENABLE_NMAP_EXECUTION=1 PYTHONPATH=/home/kali/pro1/bandai .venv/bin/python -m asap.run_local_case --target <authorized-private-ip-or-cidr> --case-id ASAP-MVP-NMAP --output-dir asap/reports/local-demo --compliance-template soc2_security_exposure_review

# Dashboard snapshot refresh; read-only Band REST
PYTHONPATH=/home/kali/pro1/bandai .venv/bin/python dashboard/refresh_snapshot.py --list-rooms
PYTHONPATH=/home/kali/pro1/bandai .venv/bin/python dashboard/refresh_snapshot.py --chat-id <room_id> --out dashboard/data/demo-case.json

# Static submission surface, from bandai/ root
python3 -m http.server 8766
# Open:
# http://127.0.0.1:8766/                              # auto-redirects to demo/index.html
# http://127.0.0.1:8766/introduction.html             # rendered README.md
# http://127.0.0.1:8766/dashboard/index.html?static=1 # static Demo
# http://127.0.0.1:8766/dashboard/live-dashboard.html # Live Dashboard gate (safe)
# http://127.0.0.1:8766/dashboard/operator-room.html  # Operator Room gate (safe)

# Live (private) surface served by dashboard server
PYTHONPATH=/home/kali/pro1/bandai .venv/bin/python dashboard/server.py --port 8765
# After flipping showLiveDashboardEntry / showRealChatroomEntry to true in dashboard/ui-config.js:
# http://127.0.0.1:8765/dashboard/index.html          # Live Dashboard — real Band rooms in sidebar
# http://127.0.0.1:8765/dashboard/chatroom.html       # Plan B local chatroom
```

Band / dashboard commands are in `README.md`. Use them only when preparing or recording the demo.

---

## 5. Submission narrative reminders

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

One-sentence pitch:

> ASAP is a Band-native, leader-governed security review mesh where independently useful specialist agents collaborate through Band to produce auditable, human-reviewed enterprise security outcomes.

---

## 6. Current safety boundary for public demo

The public demo URL should be a **static page** with recorded workflow evidence, screenshots, architecture, GitHub link, and local reproduction commands.

Do not publish an unauthenticated endpoint that can trigger:

- local Band workspace actions;
- DeepSeek-backed agents;
- Kali tooling;
- future scanner execution;
- credentialed API calls.

Use live Band agents only in private demo / recording context.

---

## 7. Artifact hygiene notes

Runtime outputs are ignored by `.gitignore`:

- `asap/reports/`
- `reports/`
- `asap/state/`
- `state/`

Before public repo submission, keep only curated sample artifacts that support the demo narrative. Move obsolete local regressions, empty reports, failed Band pings, and duplicate generated transcripts into `archive/` rather than deleting them outright.
