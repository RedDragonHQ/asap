# DESIGN.md — ASAP Visual Design Contract

> Purpose: design guidance for `dashboard/` and `demo/` so final UI polish makes ASAP read as a serious enterprise security workflow tool, not a generic AI dashboard.
> Source inspiration: `external/awesome-design-md/design-md/linear.app/DESIGN.md` as the primary visual base, plus `ibm/DESIGN.md` for Carbon-like enterprise rigor and `hashicorp/DESIGN.md` for infrastructure-tool confidence.
> This is a visual/UI contract, not the architecture document. Architecture remains in `design.md`.

---

## 1. Visual thesis

ASAP should feel like an **enterprise security workflow console built by practitioners**.

Target mood:

- minimal security style;
- precise, clean, and low-decoration;
- human-readable and machine-readable at the same time;
- high-security / high-rigor enterprise workflow;
- extensible specialist-agent infrastructure;
- obviously not a flashy “does everything” agent toy.

Design metaphor:

```text
Linear product console + IBM/Carbon audit structure + HashiCorp infrastructure-tool confidence
```

The interface should communicate:

```text
specialized enterprise security process tool
not public scanner
not autonomous pentest replacement
not generic agent dashboard
```

A security engineer should look at the page and think: “this was made by someone who understands enterprise review workflow.”

---

## 2. Reference stack

### Primary reference: Linear

Use `external/awesome-design-md/design-md/linear.app/DESIGN.md` as the main visual base.

Borrow:

- near-black canvas;
- charcoal surface ladder;
- 1px hairline borders;
- minimal shadow;
- tight, refined typography;
- scarce accent color;
- product UI itself as the protagonist;
- no atmospheric gradients, no spotlight cards, no decorative chroma.

### Secondary reference: IBM / Carbon

Use `external/awesome-design-md/design-md/ibm/DESIGN.md` for enterprise rigor.

Borrow:

- flat information architecture;
- audit-table / case-file density;
- precise labels;
- square or near-square UI geometry;
- thin rules and structured rows;
- restrained semantic status colors.

Do **not** switch ASAP to a white IBM page. Borrow the rigor, not the light canvas.

### Supporting reference: HashiCorp

Use `external/awesome-design-md/design-md/hashicorp/DESIGN.md` for infrastructure-tool feel.

Borrow:

- dark infrastructure-product confidence;
- 8px-ish button/card geometry;
- surface lift instead of shadow;
- role colors as identity tokens, not decoration.

### Explicit non-reference

Do **not** use the local `sentry/DESIGN.md` / Sentri-inspired playful language for ASAP. Its lime highlights, sticker/mascot energy, and playful violet personality are the opposite of ASAP’s enterprise security process positioning.

---

## 3. Color system

Use a Linear-like near-black system. Semantic colors exist, but must be scarce.

| Token | Suggested value | Role |
|---|---:|---|
| `--canvas` | `#010102` | page background |
| `--surface-1` | `#0f1011` | main panels / cards |
| `--surface-2` | `#141516` | lifted panels / active cards |
| `--surface-3` | `#18191a` | nested protocol surfaces |
| `--hairline` | `#23252a` | default border |
| `--hairline-strong` | `#34343a` | active/focus border |
| `--ink` | `#f7f8f8` | primary text |
| `--ink-muted` | `#d0d6e0` | secondary text |
| `--ink-subtle` | `#8a8f98` | metadata, timestamps, helper copy |
| `--accent` | `#5e6ad2` | primary action / protocol focus |
| `--success` | `#27a644` | executed / completed / evidence OK |
| `--review` | `#8b7cf6` | review token only |
| `--warning` | `#f1c21b` | limitations / needs-more-evidence |
| `--danger` | `#da1e28` | blocked / failed / rejected |

Rules:

- The page should be mostly black / charcoal / gray.
- Do not create colorful feature cards.
- Do not use blue-green-purple-yellow as equal large surfaces.
- Use role colors only as tiny status chips, left rules, dots, or protocol labels.
- Avoid decorative gradients entirely; if a background needs depth, use surface lift and hairlines.
- Shadows should be minimal or absent; depth comes from surface ladder.

---

## 4. Typography

Use system sans for reliability, but imitate Linear/Carbon hierarchy.

| Element | Guidance |
|---|---|
| Hero | large, tight line-height, negative tracking, serious product claim |
| Section heading | concise noun phrase, no hype |
| Labels | compact, precise, mostly sentence case or small caps depending context |
| Metadata | muted, aligned, scannable |
| Protocol / IDs | monospace, compact, copyable |
| Body copy | short, concrete, security-process vocabulary |

Copy rules:

- Prefer: `governed`, `traceable`, `evidence`, `review`, `approval`, `case`, `protocol`, `enterprise security workflow`.
- Avoid: `powerful`, `seamless`, `magical`, `revolutionary`, `autonomous everything`.
- Every visible claim should tie to Band, evidence rigor, review, traceability, safety, or extensibility.
- The product should sound specialized and serious, not broad and promotional.

---

## 5. Layout principles

### Dashboard structure

```text
Compact case header
→ Agent Mesh status strip
→ Band Room Story / audit log
→ Evidence + Review inspection panels
→ Traceability chain
→ Raw ASAP/1 transcript / protocol proof
```

The dashboard is a **case console**, not a landing page.

Rules:

- Prefer dense rows and panels over big marketing cards.
- Use a fixed/left case navigator only if it helps scanning.
- Agent Mesh should feel like a status strip / operations roster, not unrelated cards.
- Band Room Story should read like an audit log or case timeline.
- Evidence and Review should feel like inspection panes.
- Raw protocol should remain available and visibly machine-readable, but it should not dominate the human story.

### Public demo wrapper

`demo/index.html` should be a restrained devtool landing page:

```text
hero claim
→ product preview / case-file panel
→ 3–4 proof rows
→ ChatOps flow
→ static safety boundary
```

It must not look like a public scanner or broad AI-agent marketplace.

---

## 6. Component styling

### Panels / cards

- Background: `surface-1` or `surface-2`.
- Border: 1px hairline.
- Radius: 6–10px for most UI, 12px maximum for large preview panels.
- Shadow: none or extremely subtle.
- Avoid glassmorphism and blurred translucent panels.

### Agent Mesh

Agents should read as a coordinated enterprise review team.

Order:

```text
Leader → Evidence → Review → Remediation → Reporter
```

Each agent item should show:

- class / role;
- Band handle;
- compact capability text;
- tiny role token color.

No big colorful cards.

### Room Story / audit log

Story cards should be closer to audit log entries than marketing cards.

Each entry should show:

- actor;
- addressed agent / protocol event;
- concise summary;
- chips for ASAP/1 object kinds;
- optional raw excerpt disclosure.

### Evidence cards

EvidenceCards must visually distinguish **observation** from **finding**.

Show:

- evidence ID;
- source;
- confidence;
- supports;
- does not support;
- raw excerpt.

### Review decisions

ReviewDecision cards should make downgrade/uncertainty visible.

Show:

- decision ID;
- outcome;
- rationale;
- missing evidence / false-positive checks;
- next action;
- report eligibility.

### Raw transcript / protocol

- Monospace.
- Compact.
- Copyable.
- Collapsed raw body by default.
- ASAP/1 blocks visible as protocol proof.

---

## 7. Runtime UI switches

Dashboard and demo pages may load `dashboard/ui-config.js` before the UI shell.

Current public-demo defaults:

```js
window.ASAP_UI_CONFIG = {
  defaultTheme: 'dark',
  enableThemeToggle: true,
  showRealChatroomEntry: false,
}
```

Rules:

- `defaultTheme` may be `dark` or `light`.
- `enableThemeToggle` controls whether the small header theme toggle is rendered.
- `showRealChatroomEntry: false` means public/demo navigation should route Operator Room to a safe disabled-state page, not the real localhost Plan B chatroom.
- Turning `showRealChatroomEntry` on is for private recording/operator use only; public static demos should keep it false.
- Do not link directly to raw `.md` files from the public nav; use rendered HTML pages such as `introduction.html`.

---

## 8. Anti-patterns / do not do

Avoid:

- generic three-card SaaS dashboard styling;
- purple-blue gradient blobs;
- colorful equal-weight role cards;
- heavy glassmorphism;
- over-rounded cards and pill CTAs everywhere;
- decorative glow competing with evidence/status;
- playful mascot / sticker / lime-highlight design;
- presenting nmap output as a vulnerability finding;
- showing raw JSON before the human-readable case story;
- making the public demo look like a live unauthenticated scanner;
- broad “AI can do anything” positioning.

---

## 9. Agent prompt guide for future UI polish

Use this prompt shape:

```text
Polish the ASAP dashboard/demo using DESIGN.md as the visual contract.
Use Linear as the primary visual reference: near-black canvas, charcoal
surface ladder, 1px hairlines, minimal shadow, scarce accent. Borrow
IBM/Carbon rigor for dense enterprise audit structure and HashiCorp’s
infrastructure-tool confidence. Preserve existing data parsing and protocol
logic. Do not add runtime dependencies. Make ASAP read as a minimal,
serious enterprise security workflow console built by practitioners.
```

Definition of done:

- A security engineer can understand the workflow within 20 seconds.
- A judge can see Band’s role without reading raw JSON.
- A machine-readable ASAP/1 protocol trail remains visible.
- Evidence, Review, Remediation, and Report are visually distinguishable without decorative color overload.
- The page does not imply public live scanning, autonomous exploitation, or “everything-agent” breadth.
