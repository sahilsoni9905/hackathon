# Variation report

- Master seed: `20261203`
- Tasks: **240**
- Wall clock: **121.5s**
- Generation attempts: **244**
- Generation drops: **4** (1.6%)
- Perceptual-hash minimum distance: **12** (threshold 12, 256 bits)
- Duplicate (image, question) pairs: **0**

## Tier × family

| tier | F1 | F2 | F3 | F4 | F5 | F6 | total |
|---|---|---|---|---|---|---|---|
| easy | 14 | 14 | 13 | 13 | 13 | 13 | 80 |
| medium | 13 | 13 | 14 | 14 | 13 | 13 | 80 |
| hard | 13 | 13 | 13 | 13 | 14 | 14 | 80 |
| **total** | 40 | 40 | 40 | 40 | 40 | 40 | 240 |

## Structural axes

Each axis below is a structural difference (behaviour, layout, or scale), not a colour or wording change.

- **answer_type** — 5 distinct: integer, number_unit, tag, tag_set, yes_no
- **family** — 6 distinct: F1, F2, F3, F4, F5, F6
- **hops** — 4 distinct: conditional, multi, pair, single
- **instrument_count** — 12 distinct: 10, 11, 12, 13, 14, 15, 16, 17 … (+4)
- **layout** — 2 distinct: grid, mimic
- **near_miss_count** — 4 distinct: 0, 1, 2, 3
- **readout** — 2 distinct: hidden, visible
- **scale_signature** — 135 distinct: %:0-100/5, %:0-100/5|bar:0-10/1, %:0-100/5|bar:0-10/1|bar:0-16/1, %:0-100/5|bar:0-10/1|bar:0-16/1|bar:0-25/1, %:0-100/5|bar:0-10/1|bar:0-16/1|bar:0-25/1|degC:0-150/5, %:0-100/5|bar:0-10/1|bar:0-16/1|bar:0-25/1|degC:0-150/5|m3/h:0-60/2, %:0-100/5|bar:0-10/1|bar:0-16/1|bar:0-25/1|degC:0-200/10, %:0-100/5|bar:0-10/1|bar:0-16/1|bar:0-25/1|m3/h:0-100/5 … (+127)

## Diversity metrics

- Distinct layouts: **2**
- Distinct answer types: **5**
- Distinct reasoning hops: **4**
- Tasks with a near-miss tag pair: **66.7%**
- Readout hidden: **29** / visible: **211**
- Most common answer share: **7.5%** (`1`)

