# panelproof — build progress

Plan: [../plan.md](../plan.md). Updated: Thu 3 Dec 2026.

| Phase | Status | Gate |
|---|---|---|
| 1 Foundation and scene graph | **DONE** (3 Dec) | `pytest tests/test_scene.py` green; CLI prints a scene |
| 2 Renderer and manifest | not started | |
| 3 Oracle and questions | not started | |
| 4 Validation suite | not started | |
| 5 Generation at scale | not started | |
| 6 Model evaluation | not started | |
| 7 Packaging and submission | not started | |

## Phase 1 — done
- [x] Repo scaffold: pyproject, Makefile, README, stub modules for later phases, tests dir
- [x] `config.py`: master seed, 3 tier configs, gauge kinds, `derive_seed`
- [x] `scene.py`: Gauge/Valve/Lamp/Pipe/Scene, similarity-knob tag generator (planted near-miss twins), single `random.Random(seed)`, integer-only JSON with schema version, `validate_scene`
- [x] `cli.py`: `python -m panelproof.cli scene --tier T --index I`

### Phase 1 tests (22 passing, `pytest -q -W error`)
- [x] Same seed → byte-identical JSON (in-process, and across two processes with different PYTHONHASHSEED)
- [x] 1,000 seeds × 3 tiers: 0 duplicate scenes
- [x] 1,000 seeds × 3 tiers: schema valid (unique tags, band and value in range, value on tick, pipe endpoints exist)
- [x] Tier behaviour: element count and near-miss count rise easy < medium < hard; easy has 0 near-misses
- [x] Tier config counts respected; planted near-miss pairs always present
- [x] Grid slots never collide
- [x] Round trip `load(dump(scene)) == scene`
- [x] Validator itself catches planted defects (value out of range, bad pipe, slot clash)

### Issues found and fixed
- Sampler silently skipped a planted near-miss pair on tag collision (caught by `test_planted_pairs_always_present`); now retries.

### Notes / decisions
- Values stored as minor-tick indices (ints) so JSON is byte-stable and quantization (D4) is exact.
- Pipes exist in every layout; `layout` ("grid" | "mimic") is a renderer hint (easy: grid, medium: both, hard: mimic).
- Hard tier shows the digital readout 50% of the time (`readout_prob`).

## Next: Phase 2 — Pillow renderer + manifest (needs a bundled TTF in `assets/fonts/`)
