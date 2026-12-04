# panelproof — build progress

Plan: [../plan.md](../plan.md). Updated: Sat 5 Dec 2026.

| Phase | Status | Gate |
|---|---|---|
| 1 Foundation and scene graph | **DONE** (3 Dec) | `pytest tests/test_scene.py` green; CLI prints a scene |
| 2 Renderer and manifest | **DONE** (5 Dec) | tests green; `make gen N=6`; 20-image visual review PASS |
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

## Phase 1 cross-check (5 Dec)
Re-ran against plan §Phase 1 exit gate before starting Phase 2:
- All Phase 1 build items present and match D1–D8 / locked decisions.
- `pytest tests/test_scene.py -W error` → **22 passed**.
- CLI `scene` prints valid JSON from master seed + index.
- No Phase 1 gaps blocking the renderer.

## Phase 2 — done
- [x] Bundled TTF: `assets/fonts/Roboto-Regular.ttf` (Apache-2.0)
- [x] `render.py`: gauges (dial, ticks, scale numbers, tolerance band, needle, unit, tag, optional readout), open/shut valves, coloured lamps, pipes via left-margin bus, one bezel/palette/type family
- [x] `manifest.json`: type, tag, bbox, text, needle angle (°), per-part boxes
- [x] `meta.json` with `image_sha256`; scene JSON written alongside
- [x] CLI `gen` + `make gen N=6` → `tasks/preview/`
- [x] Manual-review checklist: `evidence/visual_checklist.md`
- [x] 20-image visual review (6 easy / 7 medium / 7 hard) — **PASS**, 0 rejects (`tasks/preview20/`)

### Phase 2 tests (11 passing)
- [x] Same scene re-rendered → identical PNG SHA-256
- [x] Needle angle ↔ value round trip within quantization
- [x] Every manifest box inside the canvas
- [x] Cross-instrument label boxes do not overlap; labels not covered by needle/glyph/pipe
- [x] Minimum label text height per tier (manifest box padded to em-square)
- [x] Every gauge/valve/lamp/pipe appears exactly once in the manifest
- [x] Render time under 1 s/image
- [x] `write_render` emits image + manifest + scene + meta

### Notes / decisions
- Needle angles use Pillow convention (0° = 3 o’clock, clockwise); dial sweeps 135° → 405° (270° through the top).
- Digital readout text is formatted from the quantized scene value at paint time (D4).
- Easy/medium valves also paint OPEN/SHUT state text; hard relies on the glyph alone.
- Pipes route through a left-margin bus so segments never cross the per-cell label band.

## Next: Phase 3 — Oracle and question engine
