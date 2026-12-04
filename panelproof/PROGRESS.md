# panelproof — build progress

Plan: [../plan.md](../plan.md). Updated: Sat 5 Dec 2026.

| Phase | Status | Gate |
|---|---|---|
| 1 Foundation and scene graph | **DONE** | scene tests green |
| 2 Renderer and manifest | **DONE** | render tests + visual review PASS |
| 3 Oracle and questions | **DONE** | `gen N=30` spans F1–F6 |
| 4 Validation suite | **DONE** | `make validate` on the 240-task set is GREEN; planted defects 100% caught |
| 5 Generation at scale | **DONE** | 240 tasks, sample pack 24, variation report |
| 6 Model evaluation | not started | |
| 7 Packaging and submission | not started | |

## Phase 4 — done

- [x] `validate.py` — V1–V8 offline checks (no network / no API keys)
- [x] `pixelread.py` — independent needle / lamp / valve recovery from PNG + locations
- [x] `mutate.py` — family-targeted one-field mutations + kill rate
- [x] Evidence: `evidence/validation_report.json`, `validation_report.md`, `drop_log.json`
- [x] CLI `validate` + `make validate`

### Phase 4 tests

- [x] Planted-defect suite: wrong answer, leakage, tie/two-answers, occluded label, bad needle, duplicate image — **100% caught**
- [x] Known-good batch: 0 false rejections
- [x] Pixel re-reader agrees with scene on sampled panels
- [x] Mutation kill rate ≥ 95% (240-task aggregate **100%**)
- [x] Deterministic reports; no network imports

### Mutation fix found while scaling

F6 “which reads higher” used to swap **tick indices**. A near-miss pair can sit on two different minor steps (5 °C vs 10 °C), so the swap left the same gauge ahead and the mutator reported a survivor. Mutations now set engineering readings (winner to zero, the other gauge to full scale, plus a true zero/zero tie).

## Phase 5 — done

- [x] 240 tasks from master seed `20261203`: 80 per tier, 40 per family
- [x] Generation drops topped up from the seed stream (4 skips, drop rate 1.6%)
- [x] Full V1–V8 validation: **240/240**, mutation kill rate **100%**
- [x] `evidence/variation_report.md`, `evidence/answer_distribution.md`, `evidence/scale_summary.json`
- [x] 24-example sample pack (`tasks/sample_pack/`, 4 per family, spread across tiers)
- [x] Same master seed reproduces the same task-hash list (tested on the sampler and on rendered subsets)
- [x] Perceptual-hash minimum distance 12 (256-bit dHash, threshold 12)
- [x] No answer value above 7.5% of the set; yes/no is 13/13
- [x] Pipeline wall clock about **122s**

```
scale: 240 tasks, drop_rate=1.6%, tiers=80/80/80, families=40 each
validate: 240/240 passed, 0 dropped, mutation_kill_rate=100.00%
validate: GREEN
```

## Next: Phase 6 — model evaluation and scorecard
