# DESIGN.md — nlp.az · Mətnin sentiment analizi

Design brief for the sentiment demo page. Every UI change follows this file. It applies the guidance from Anthropic's
`frontend-design` skill and "Prompting for frontend aesthetics" cookbook, adapted to the nlp.az brand.

## Purpose
- **Who:** visitors of nlp.az (professors, students, partners at ADA University and KiberTech), on laptops and phones, often during a presentation.
- **One job:** type an Azerbaijani sentence, see instantly whether it is **Müsbət / Neytral / Mənfi**, and how sure the model is.
- **Tone:** a precise instrument from a research lab, warm and trustworthy, not a startup landing page.

## Brand anchors (measured on the live sites, Dec 2026)
| Source | What we take |
|---|---|
| nlp.az (hub) | cream paper `#FEFAF2`, beige surface `#F6F0E5`, ink `#17140D`, Raleway, indigo icon bubble `#6F6FD0` with orange glyph `#E0A040`, partner logos (KiberTech, ADA) |
| mirza.az | Manrope 800 display, JetBrains Mono for small labels, indigo `#4441C4` → violet `#8342F4`, soft radial glows |
| anlat.az | huge Azerbaijani headline with one highlighted phrase in the accent color |

## Tokens
| Token | Hex | Role |
|---|---|---|
| `--paper` | `#FEFAF2` | page background |
| `--surface` | `#F6F0E5` | instrument panel, quiet blocks |
| `--ink` | `#17140D` | text |
| `--ink-2` | `#5A5346` | secondary text (≥ 7:1 on paper) |
| `--indigo` | `#4441C4` | primary action, highlighted phrase, focus ring |
| `--amber` | `#E0A040` | decorative accent only (never text) |
| `--neg` / `--neu` / `--pos` | `#B8322A` / `#5B6178` / `#1E7A55` | sentiment semantics (all ≥ 4.5:1 on paper) |

## Type roles
- **Display:** Manrope 800 — headline and the verdict word. Big jumps: verdict ≈ 4× body size.
- **Body:** Raleway 400/600 — the nlp.az hub font.
- **Data:** JetBrains Mono 500 — percentages, character counter, latency, metrics.
- Checked: ə ğ ı İ ö ü ç ş render in all three fonts. Manrope has no capital **Ə** (U+018F): avoid it in display text; the stack falls back to Raleway.

## Layout (desktop ≥ 960 px)
```
nlp.az ←                                   [KiberTech] [ADA]
Cümlənin [əhval-ruhiyyəsini]                (left aligned, 2-3 lines)
bir anda öyrənin
one-line explanation
┌──────────────── instrument panel ─────────────────────────┐
│ Cümlə                         │ Nəticə                       │
│ [ textarea ............ ]     │  MÜSBƏT        əminlik 87%   │
│ 0 / 500   Ctrl+Enter [Analiz et]│ Mənfi ──────●──── Müsbət     │
│ Nümunələr: [chip] [chip] ...  │  Mənfi  ▓░░░  4%             │
│                               │  Neytral ▓▓░  9%             │
│                               │  Müsbət ▓▓▓▓ 87%             │
└───────────────────────────────┴──────────────────────────────┘
Necə işləyir — short text + 4 key figures in mono (no card grid)
footer
```
Mobile: one column; result panel below the textarea; button full width.

## Signature element: the mood meter
- When a result arrives: the verdict word appears large in its sentiment color, a marker slides along the Mənfi → Müsbət spectrum
  (position = 0.5 + (p_pos − p_neg) / 2), three bars fill in sequence, and the page's background glow shifts toward the sentiment color.
- Everything else stays quiet.

## Motion
- One staggered entrance on load (header, headline, panel, about).
- One orchestrated result reveal (verdict → marker → bars, 60 ms apart).
- `prefers-reduced-motion`: no movement, instant states.

## Atmosphere
- Cream paper with two soft radial glows (indigo top-right, amber bottom-left) and a very light grain. The mood glow is a third layer.

## States (all in Azerbaijani, sentence case, verb-led)
- Empty: invite to type or pick an example.
- Loading: "Model cümləni oxuyur…"; after 4 s: "Model oyanır — ilk sorğu 30 saniyəyə qədər çəkə bilər."
- Errors say how to fix: empty / too short / too long / no letters / server unreachable.
- Demo mode (no API configured): a visible badge — results are illustrative, not from the model.

## Avoid
- Inter / Roboto / Arial; purple gradient on white; card grids; serif + terracotta; emoji icons; eyebrow labels; scattered hover effects;
  fake numbers presented as model output.

## Quality floor
Responsive at 375 / 768 / 1024 / 1440 px · visible focus · 4.5:1 contrast · keyboard only works (Tab, Ctrl+Enter) ·
`aria-live` result · reduced motion. After building: screenshot, critique, remove one accessory.
