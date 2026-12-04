# panelproof — build progress

Plan: [../plan.md](../plan.md). Updated: Sat 5 Dec 2026.

| Phase | Status | Gate |
|---|---|---|
| 1 Foundation and scene graph | **DONE** (3 Dec) | `pytest tests/test_scene.py` green; CLI prints a scene |
| 2 Renderer and manifest | **DONE** (5 Dec) | tests green; `make gen N=6`; 20-image visual review PASS |
| 3 Oracle and questions | **DONE** (5 Dec) | tests green; `make gen N=30` spans F1–F6, zero oracle mismatches |
| 4 Validation suite | not started | |
| 5 Generation at scale | not started | |
| 6 Model evaluation | not started | |
| 7 Packaging and submission | not started | |

## Phase 1 — done
- [x] Repo scaffold, `config.py`, `scene.py`, CLI `scene`
- [x] 22 scene tests green (determinism, schema, tiers, slots, round-trip)

### Notes
- Values stored as minor-tick indices; pipes in every layout; hard `readout_prob=0.5`.
- **Phase 3 tweak:** sampler guarantees ≥1 shut valve so F5 stays feasible (still deterministic).

## Phase 2 — done
- [x] Pillow renderer + manifest + `meta.json` image hash
- [x] Bundled Roboto TTF; CLI gen; 20-image visual review PASS

## Phase 3 — done
- [x] `oracle.py`: F1–F6 answers from the scene graph only
- [x] `questions.py`: six families, preconditions (decline on empty/ambiguous), templates
- [x] `package.py`: full task folder (`image`, `manifest`, `scene`, `question`, `answer`, `meta`)
- [x] CLI `gen` writes full tasks; `--images-only` keeps Phase 2 preview mode
- [x] Exit gate: `make gen N=30` → all six families, zero oracle disagreements

### Phase 3 tests
- [x] Golden oracle checks on hand-built scenes
- [x] Decline on empty out-of-band / empty F5 set
- [x] Answer-type schema; leakage lint; evidence references on panel
- [x] Uniqueness brute-force; family coverage ≥ 90% over 300 mixed-tier scenes
- [x] Batch of 30 spans F1–F6 with oracle recompute match

## Next: Phase 4 — Validation suite (V1–V8)
