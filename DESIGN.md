# DESIGN.md — ASAP Visual Design Contract

> Purpose: design guidance for `dashboard/` and `demo/` so future UI polish keeps ASAP's product narrative clear and avoids generic AI-dashboard styling.  
> Source inspiration: `external/awesome-design-md` for the DESIGN.md format and `external/open-design` for agentic design polish workflow.  
> This is a visual/UI contract, not the architecture document. Architecture remains in `design.md`.

---

## 1. Visual theme and atmosphere

ASAP should feel like a **security review room**, not a marketing scanner toy.

Target mood:

- enterprise security operations;
- audit-ready but not bureaucratic;
- calm, governed, and traceable;
- dense enough for repeated operator use;
- narrative enough for hackathon judges to understand quickly.

Design metaphor:

```text
case file + command center + evidence board
```

The page should answer, in order:

1. What case is this?
2. Which agents participated?
3. What happened in Band?
4. What evidence was collected?
5. What did Review decide?
6. Which report claims are traceable?
7. Where is the raw transcript proof?

---

## 2. Color palette and roles

Use a restrained dark operations palette. Accent colors are semantic, not decorative.

| Token | Suggested value | Role |
|---|---:|---|
| `--bg` | `#071019` | page background |
| `--panel` | `#0d1826` | primary cards / panels |
| `--panel-strong` | `#111f32` | active narrative panels |
| `--border` | `rgba(148,163,184,.20)` | default border |
| `--text` | `#e5edf7` | primary text |
| `--muted` | `#91a4bc` | secondary text |
| `--workflow` | `#5dd6ff` | Leader/routing/workflow |
| `--evidence` | `#69f0ae` | EvidenceCards / executed observations |
| `--review` | `#a78bfa` | ReviewDecision / adversarial review |
| `--limitation` | `#fbbf24` | limitations, needs-more-evidence, caution |
| `--blocked` | `#fb7185` | blocked, failed, rejected |

Rules:

- Do not use color just to make every card different.
- Use blue for workflow/routing, green for evidence, purple for review, yellow for limitations, red only for blocked/error.
- Prefer subtle borders and small glows over heavy glassmorphism.
- Keep background gradients restrained; avoid purple-blue glow blobs unless they communicate state.

---

## 3. Typography rules

ASAP can stay system-font based for reliability, but hierarchy must be intentional.

| Element | Guidance |
|---|---|
| Product hero | large, tight line-height, short sentence |
| Section heading | concise noun phrase: `Band room story`, `Evidence`, `Review decision`, `Traceability` |
| Eyebrow labels | uppercase, mono or semi-mono feel, strong letter spacing |
| Data labels | compact, muted, consistent width/alignment |
| Protocol/raw JSON | monospace, visually secondary, collapsible |

Copy rules:

- Prefer concrete protocol words over hype: `EvidenceCard`, `ReviewDecision`, `traceable claims`.
- Avoid generic adjectives: "powerful", "seamless", "revolutionary", "autonomous".
- Every visible claim should be tied to Band, evidence, review, safety, or extensibility.

---

## 4. Layout principles

### Primary page structure

```text
Hero / case status
→ Agent Mesh team strip
→ Band Room Story Cards
→ Evidence and Review narrative
→ Report claims / traceability
→ Raw transcript proof collapsed by default
```

### Dashboard density

The local dashboard is an operator/review console, so it can be dense. The public demo wrapper should be simpler and more narrative.

| Surface | Density | Priority |
|---|---|---|
| `dashboard/` live/static console | medium-high | case state, transcript parsing, evidence traceability |
| `demo/index.html` public wrapper | medium-low | product pitch, safety boundary, static console link, screenshots/video |

### Responsive behavior

- Desktop: use two-column layouts only when both columns are meaningful.
- Tablet/mobile: stack narrative sections; keep raw protocol details collapsed.
- Avoid horizontal scrolling for tables unless the content is explicitly raw/protocol.

---

## 5. Component styling

### Agent Mesh team strip

Agents should read like a coordinated review team, not unrelated cards.

Each agent chip/card should show:

- role class;
- Band handle;
- current/last status;
- capability summary;
- semantic accent by role.

Order:

```text
Leader → Evidence → Review → Remediation → Reporter
```

### Room Story Cards

Room Story Cards should be the primary human-readable proof of Band usage.

Each card should show:

- who spoke;
- who was addressed;
- what protocol event happened;
- why it matters;
- link/anchor to raw ASAP/1 transcript if available.

### Evidence cards

EvidenceCards must visually distinguish observation from finding.

Recommended labels:

- `supports`;
- `does not support`;
- `source`;
- `confidence`;
- `raw excerpt`.

### Review decisions

ReviewDecision cards should make downgrade/uncertainty visible.

Show:

- outcome;
- rationale;
- missing evidence;
- false-positive checks;
- report eligibility.

### Raw transcript

Raw ASAP/1 and JSON are audit proof, not the main story.

- Collapse by default.
- Use monospace.
- Preserve copyability.
- Keep it visually subordinate to story cards.

---

## 6. Motion and interaction

Use restrained motion for comprehension:

- hover/focus state on cards and buttons;
- disclosure open/close for raw transcript;
- small status transitions when snapshot data loads;
- no decorative floating blobs or continuous animation.

Respect reduced motion:

```css
@media (prefers-reduced-motion: reduce) {
  * { animation: none !important; transition: none !important; }
}
```

---

## 7. Anti-patterns / do not do

Avoid:

- generic three-card SaaS feature rows as the main dashboard;
- arbitrary purple-blue gradients;
- over-rounded cards everywhere;
- decorative glow that competes with evidence/status colors;
- presenting nmap output as a vulnerability finding;
- showing raw JSON before the human-readable story;
- making the public demo look like a live unauthenticated scanner;
- hiding the Band transcript proof.

---

## 8. Agent prompt guide for future UI polish

Use this prompt shape when doing the next UI pass:

```text
Polish the ASAP Case Review Console using DESIGN.md as the visual contract.
Preserve existing data parsing and protocol logic. Do not add runtime dependencies.
Make the page read as a case narrative: case status, agent mesh team strip,
Band Room Story Cards, evidence/review traceability, report claims, then raw
ASAP/1 transcript collapsed by default. Reduce generic AI-dashboard styling and
keep colors semantic.
```

Definition of done:

- A judge can understand Band's role within 20 seconds.
- An operator can still inspect evidence IDs, review decisions, and traceability.
- Raw transcript proof remains available but not visually dominant.
- The page does not imply public live scanning or autonomous exploitation.
