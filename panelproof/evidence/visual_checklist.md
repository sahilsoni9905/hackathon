# Phase 2 — manual visual review checklist

**Pack:** `tasks/preview20/` — **6 easy / 7 medium / 7 hard** (master-seed indices 100–119)  
**Reviewed:** Sat 5 Dec 2026  
**Result:** **PASS** — no rejects

Generate / regenerate with:

```
python scripts/_gen_review20.py
python scripts/_review_panels.py
```

## Aggregate checks (all 20)

| # | Check | Pass? |
|---|---|---|
| 1 | All tags legible at a glance | **PASS** |
| 2 | No clipping at canvas or cell edges | **PASS** |
| 3 | Needle position matches digital readout (when shown) | **PASS** (see notes) |
| 4 | Tolerance band visible on the dial | **PASS** |
| 5 | Open vs shut valves are visually distinct | **PASS** |
| 6 | Lamp colour is unambiguous (green / amber / red) | **PASS** |
| 7 | Pipes from valve → gauges are clear (left bus + stubs) | **PASS** |
| 8 | Hard-tier panels without readout are still readable from the dial | **PASS** (013, 015, 018) |

## Per-image spot review

| # | Folder | Tier | Readout | Notes |
|---|---|---|---|---|
| 000 | `000_easy-291b2e27b4235138` | easy | yes | needles match; OPEN valve clear |
| 001 | `001_easy-cdf9423d2c3aa266` | easy | yes | OPEN valves; green/amber lamps |
| 002 | `002_easy-fe0f7b54cce744a6` | easy | yes | OPEN + SHUT contrast clear |
| 003 | `003_easy-5890229131772326` | easy | yes | SHUT valve + amber lamp |
| 004 | `004_easy-9071e77b7ad845ab` | easy | yes | programmatic OK |
| 005 | `005_easy-89258d4d64313588` | easy | yes | OPEN/SHUT pair; green lamps |
| 006 | `006_medium-1e67bf72380e749a` | medium | yes | mimic; 3 valves distinct |
| 007 | `007_medium-5b1d6fabb13d22a0` | medium | yes | programmatic OK |
| 008 | `008_medium-d63c0afd18bcc912` | medium | yes | grid; red/amber lamps clear |
| 009 | `009_medium-3410e5cf5321016a` | medium | yes | programmatic OK |
| 010 | `010_medium-0ff0ad8f4907127d` | medium | yes | needles match readouts |
| 011 | `011_medium-e07450a437c55e10` | medium | yes | programmatic OK |
| 012 | `012_medium-2ae8fc6fe2f16341` | medium | yes | mimic; SHUT valves clear |
| 013 | `013_hard-5bc5eaaaca80bc89` | hard | **no** | dials + scale numbers enough |
| 014 | `014_hard-5e70ffdb1f981b88` | hard | yes | dense; hash/needle checks OK |
| 015 | `015_hard-fa7d0a10d938b063` | hard | **no** | readable without readout |
| 016 | `016_hard-6eed2521e641ec0a` | hard | yes | OPEN/SHUT glyphs clear |
| 017 | `017_hard-1f2a4505ae511957` | hard | yes | needles match readouts |
| 018 | `018_hard-811229e158d33dce` | hard | **no** | densest pack; still legible |
| 019 | `019_hard-86cec6fe76a7b45e` | hard | yes | needles match readouts |

## Notes / rejects

- **No rejects.**
- Zero-value needles sit at lower-left (Pillow 135°). Eye / VLM review sometimes reads them as ~5–10 on the scale; scene + manifest round-trip confirms they are exact zeros.
- Hard tier omits OPEN/SHUT text by design; open = green through-bar, shut = red X — visually distinct.
- Programmatic suite (`scripts/_review_panels.py`): needle↔value, label occlusion, pipe coverage, hash stability — **0 issues** on all 20.
