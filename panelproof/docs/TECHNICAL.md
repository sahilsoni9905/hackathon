# panelproof — technical document

Track 2 (Visual Task Factory), Innodata AI Hackathon. Every number below is copied from a file in `evidence/`. Regenerate the files with the commands in the README.

## 1. Problem and application

Process plants read instrument panels: gauges, valves and alarm lamps, each with a tag such as `PT-101`. A misread gauge can mean a missed alarm or a bad shutdown. panelproof is a factory that produces validated question tasks about such panels. Each task is an image, a question, an answer key and proof that the answer is visible in the image. The same pipeline can be pointed at new seeds, tiers and families without editing any task by hand.

The organisers' validity rule drives the design. A question must be answerable from the image, and the answer must be present in the image. Every entity a question names and every fact its answer needs is painted in the image (decision D3).

## 2. Pipeline

```
master seed (20261203)
   │
   ▼
scene.py  ──►  scene graph (JSON, the only source of truth)          [Phase 1]
   │
   ├──► oracle.py + questions.py  ──►  question + answer (F1–F6)      [Phase 3]
   │        precondition: decline unless exactly one answer exists
   │
   ├──► render.py  ──►  image.png + manifest.json (painted boxes)     [Phase 2]
   │
   ▼
package.py / scale.py  ──►  tasks/full/<240 folders>                 [Phase 5]
   │       quota fill (80 per tier, 40 per family), drops logged
   ▼
validate.py  V1–V8  ──►  evidence/validation_report.*, drop_log.json  [Phase 4]
   │       pixelread.py (V5), mutate.py (V6)
   ▼
evaluate.py + score.py  ──►  evidence/runs/<model>/                  [Phase 6]
   ▼
report.py  ──►  evidence/scorecard.md, scorecard.json, failure_gallery/
```

The model never sees the scene graph. The image, question and answer all come from it, so an answer exists before any model is called.

## 3. Locked design decisions

| # | Decision | Where it is implemented |
|---|---|---|
| D1 | Synthetic process-control panel: circular gauges, two-state valves, alarm lamps, tags `PT-`, `LT-`, `TT-`, `FT-`, `FV-`, `XL-` | `config.py`, `render.py` |
| D2 | Scene graph is the only source of truth | `scene.py`, `oracle.py` (`recompute` in `validate.py` re-derives every answer from `scene.json`) |
| D3 | Evidence in image: tags, scale numbers, tolerance bands, valve and lamp states, and pipes from valves to gauges are painted | `render.py`; checked by V4 and V5 |
| D4 | Gauge readings are quantised to the minor tick; answers are accepted within ±0 minor ticks (`ANSWER_TOLERANCE_TICKS = 0`); the digital readout is printed on easy and medium tiers and on about half of hard panels | `config.py`, `score.py` (`tolerance_for`) |
| D5 | Conditional family F5 uses drawn piping | `questions.py` (`_try_f5`), `render.py` |
| D6 | Pillow only, one bundled font (Roboto, Apache-2.0), seeded randomness, no generative model | `render.py`, `assets/fonts/` |
| D7 | Invalid tasks are dropped and logged, never patched by hand | `scale.py` (generation log), `validate.py` (`drop_log.json`) |
| D8 | Variation is structural (family, hops, answer type, layout, scale, near-miss density, readout), not colour or wording | `scale.py` (`task_axes`), `evidence/variation_report.md` |

## 4. Question families

| Family | Example | Answer type | Hops |
|---|---|---|---|
| F1 Read a gauge | "What does TT-543 read, with unit?" | number + unit | single |
| F2 Out-of-band instruments | "Name every instrument outside its tolerance band." | tag set | multi |
| F3 State count | "How many valves are shut?" | integer | multi |
| F4 Neighbour lookup | "Which instrument sits directly right of …?" | tag | multi |
| F5 Conditional on piping | "FV-301 is shut. Which gauges on its line still read above zero?" | tag set | conditional |
| F6 Near-miss rejection | "Is there an instrument tagged PT-110?" / "Which of PT-101 and PT-110 reads higher?" | yes/no or tag | single / pair |

Each family has a precondition. If the scene gives zero or several valid answers (ties, empty sets, ambiguous neighbours), the family declines and the sampler moves on. Templates have three phrasings per family. Phrasing is not counted as variation.

## 5. Validation suite (V1–V8)

`make validate` (or `python -m panelproof.cli validate`) runs offline. It needs no key and no network. A test asserts that the validator module imports no network library.

| Check | What it proves | Result on the 240-task set |
|---|---|---|
| V1 Oracle recompute | The stored answer equals the oracle re-run on `scene.json` | 240/240 pass |
| V2 Leakage | The question text does not contain the answer | 240/240 pass |
| V3 Uniqueness | Exactly one candidate in the family's answer space matches | 240/240 pass |
| V4 Evidence in image | Every referenced entity has a manifest box, is not covered, and meets the minimum text height | 240/240 pass |
| V5 Pixel re-read | `pixelread.py` recovers needle angle, lamp colour and valve state from the PNG and manifest locations only, and agrees with the scene | 240/240 pass |
| V6 Mutation | One-field mutations change the oracle answer or are rejected | kill rate 100% |
| V7 Duplicates | No duplicate image hash or scene | 0 duplicates |
| V8 Schema | Required files exist, types are correct, hashes match | 240/240 pass |

Source: `evidence/validation_report.md` and `evidence/validation_report.json`. Drops (none): `evidence/drop_log.json`.

**Planted-defect suite.** Tests feed the validator deliberately broken tasks: wrong stored answer, leaked answer, two valid answers, label hidden behind a needle, needle at the wrong angle, duplicate image. All are caught (`tests/test_validate.py`). A batch of 12 known-good generated tasks has zero false rejections (same file).

**Pixel re-reader.** Tested on 60 rendered panels (`tests/test_validate.py`). Needle values agree within quantisation, and lamp and valve states agree 100%.

## 6. Generation at scale (Phase 5)

- 240 tasks from master seed `20261203`: 80 per tier, 40 per family.
- Quota fill walks the seed stream and skips any draw that cannot make its cell's family. 244 attempts, 4 skips, drop rate 1.6% (`evidence/generation_drop_log.json`).
- No duplicate (image, question) pairs. Minimum perceptual-hash distance is 12 bits (256-bit difference hash, threshold 12) (`evidence/variation_report.md`).
- The most common answer covers 7.5% of the set (`evidence/answer_distribution.md`). Yes/no is 13 yes and 13 no.
- Every variation axis has at least two values in the final set: 5 answer types, 6 families, 4 reasoning-hop kinds, 2 layouts, 2 readout modes, 12 instrument counts, 4 near-miss counts, 135 scale signatures.
- 66.7% of tasks contain a near-miss tag pair.
- Image hash: SHA-256 of the decoded pixels (mode, size, raw RGB bytes), not of the PNG file. The PNG encoding can differ between zlib builds, so a file hash failed across Windows and Linux even though the pixels matched.
- Reproducibility: `python -m panelproof.cli repro` regenerates all 240 tasks in a temp folder and compares every image and question hash with the committed set. Result: 240/240 identical, in order, on Windows and inside the Docker image (Linux).
- Sample pack: 24 tasks, 4 per family, spread across tiers (`tasks/sample_pack/`).
- Wall clock for generate + validate: 72.3 s on the development machine (`evidence/scale_summary.json`, `elapsed_s`).

## 7. Model evaluation (Phase 6)

**Harness.** `evaluate.py` sends one prompt to every provider: the image, the question, and a request for JSON `{"answer": ...}` in a stated format. Adapters exist for OpenAI-compatible chat completions and for Anthropic messages. Keys come only from environment variables. Retries cover rate limits, server errors and network errors, with backoff. Calls are rate-limited. Replies are cached per provider, task, image hash and prompt, so a repeat run makes zero API calls. `--cache-only` replays saved replies with no network and no key.

**Scoring.** `score.py` normalises answers (`"5 bar"` equals `"5.0 bar"`; tag sets are order-free; `yes`/`no` is case-insensitive). Refusals, parse failures, API errors and explicit "cannot read" (`null`) answers are counted in their own columns and are never counted as wrong answers. Accuracy is computed over scored replies, and coverage is reported separately. Intervals are 95% Wilson intervals.

**Error taxonomy.** Each wrong scored answer goes into one bucket: misread angle, tag confusion (for example PT-101 and PT-110), wrong unit, missed multi-instrument link, state misread, spatial misread.

**Baselines (all 240 tasks, offline, no model).** From `evidence/scorecard.md`:

| Baseline | Accuracy | 95% CI | What it tests |
|---|---|---|---|
| oracle (reads the answer key) | 100.0% | 98.4–100.0% | Task, answer and scorer agree |
| blind (question and answer distribution, no image) | 15.4% | 11.4–20.5% | The image is needed |
| majority (most common answer per family and type) | 17.1% | 12.8–22.4% | Guessing the common answer does not work |
| random (uniform over observed answers per family and type) | 12.5% | 8.9–17.3% | Chance level |

**Live models: not yet run.** No API key was available when this document was written. The scorecard therefore contains baselines only. The model-performance section will be filled from `evidence/scorecard.md` after a live run. The human baseline (20 tasks) also still needs to be answered (`evidence/human/answers.json`).

## 8. Declared tools, models and assistants

| Item | Used for | Notes |
|---|---|---|
| Python 3.12 | Whole pipeline | Target version in `pyproject.toml`. Development machine also has Python 3.14; the 3.12 venv was used for all runs |
| Pillow 11.0.0 (development venv) and the latest release resolved inside the Docker image | Rendering, pixel hashing, perceptual hash | Only runtime dependency (`Pillow>=10`). The full suite passes in both |
| pytest | Test suite (110 tests) | Dev dependency |
| Roboto-Regular.ttf | Panel labels (single type family) | Apache-2.0, bundled in `assets/fonts/` |
| Python standard library | JSON, hashing, `urllib` for provider calls | |
| Docker | Reproducible image (`Dockerfile`, `python:3.12-slim`) | Built and run on the development machine. Default command exits 0: 110 tests pass, repro 240/240, validation 240/240 |
| Git / GitHub | Version control | Remote `origin` |
| Grok Build (AI coding assistant) | Code, tests and documentation were written with this assistant | Model routing is automatic in this tool; the exact model is not recorded in the repo |
| Vision-language models (OpenAI, Anthropic) | Phase 6 evaluation | **Not run yet.** Will be declared with exact model ids and dates when run |

No AI model is used anywhere in task generation. Task images, questions and answers are produced by seeded code only.

## 9. References

- CLEVR: Johnson et al., 2017, "CLEVR: A Diagnostic Dataset for Compositional Language and Elementary Visual Reasoning". Synthetic rendered scenes with programmatic answers.
- VQA v2: Goyal et al., 2017, "Making the V in VQA Matter". Balanced answer pairs to reduce language priors.
- ChartQA: Masry et al., 2022. Chart question answering with structured reasoning over visual data.

panelproof borrows the CLEVR idea (answers derived from a scene graph) and the VQA v2 idea (blind baselines to show that the image is needed). ChartQA is a reference for structured question families over a visual layout.

## 10. Known limits

- **Synthetic panels.** The renderer is not a vendor DCS skin. Real operator screens differ in fonts, colours and clutter.
- **Small phrasing set.** Three phrasings per family. Results may not generalise to other wording.
- **Zero-value needles are visually ambiguous.** At lower-left, a zero needle can read as about 5–10 on a 0–100 scale to a viewer. The scene and manifest confirm the exact zero. `evidence/visual_checklist.md` records this.
- **Blind baseline is a control, not an independent prior.** It samples from the answer distribution of this same set, so it knows the answer format and frequencies but not the image.
- **Quantisation tolerance is zero.** Exact tick match only (D4). A model that reads 40.4 where the key says 40 is wrong.
- **Mutation threshold.** A task passes V6 if at least half of its applicable mutants are killed. The aggregate target is at least 95%, and the measured aggregate is 100%.
- **Validator reads its own renders.** V5 checks that our renderer and our reader agree. It does not check against an external OCR or vision system.
- **Human baseline and live models are pending.** See section 7.
- **Scores depend on the provider model and date.** Any future numbers must be tied to the exact model id and run date.

## 11. Manual interventions (transparency)

- **No task file was edited by hand.** Every task folder comes from the seeded pipeline. Invalid draws are dropped and logged (D7).
- **Image hash definition changed in Phase 7.** The first Docker run failed `repro` (0/240 image hashes matched) because the hash was taken over PNG file bytes. The pixels were identical on both platforms. `render.image_sha256` now hashes the pixels. All 240 task metadata files, the review pack, the 24-task sample pack, the example batch and every baseline run were regenerated by the pipeline and the committed evidence was rebuilt. No file was edited by hand.
- **One code fix during scaling.** The F6 "which reads higher" mutator swapped tick indices, which fails when a near-miss pair uses different minor steps (5 °C and 10 °C). The mutator now sets engineering readings. The fix is in `mutate.py` and applies to every task. It changed the validation result from 239/240 to 240/240. Documented in `PROGRESS.md`.
- **Visual review.** Twenty preview panels were reviewed against the written checklist in `evidence/visual_checklist.md`. Result: PASS, with no rejects. The review was manual, not automated; the programmatic checks in `scripts/_review_panels.py` also found no issues.
- **Console encoding.** The CLI writes UTF-8 to the console. This is a tooling fix, not a change to any task.
