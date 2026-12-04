# panelproof — build progress

Plan: [../plan.md](../plan.md). Updated: Sat 5 Dec 2026.

| Phase | Status | Gate |
|---|---|---|
| 1 Foundation and scene graph | **DONE** | scene tests green |
| 2 Renderer and manifest | **DONE** | render tests + visual review PASS |
| 3 Oracle and questions | **DONE** | `gen N=30` spans F1–F6 |
| 4 Validation suite | **DONE** (5 Dec) | `make validate` GREEN; planted defects 100% caught |
| 5 Generation at scale | not started | |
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
- [x] Mutation kill rate ≥ 95% (batch aggregate 100% on gen-30)
- [x] Deterministic reports; no network imports

### Exit gate
```
validate: 30/30 passed, 0 dropped, mutation_kill_rate=100.00%
validate: GREEN
```

## Next: Phase 5 — 240 tasks + variation analysis
