# panelproof — build progress

Plan: [../plan.md](../plan.md). Updated: Sat 5 Dec 2026.

| Phase | Status | Gate |
|---|---|---|
| 1 Foundation and scene graph | **DONE** | scene tests green |
| 2 Renderer and manifest | **DONE** | render tests + visual review PASS |
| 3 Oracle and questions | **DONE** | `gen N=30` spans F1–F6 |
| 4 Validation suite | **DONE** | `make validate` on the 240-task set is GREEN; planted defects 100% caught |
| 5 Generation at scale | **DONE** | 240 tasks, sample pack 24, variation report |
| 6 Model evaluation | **HARNESS DONE — live numbers pending** | baselines + scorecard built; a real model and the human baseline still need to run |
| 7 Packaging and submission | **PARTLY DONE — code and docs done; user items open** | Docker default command exits 0; repo, deck, video and portal remain |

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

## Phase 6 — harness done, live numbers pending

Built and tested (no API key needed):

- [x] `evaluate.py` — one prompt for every model, JSON reply `{"answer": ...}`
- [x] Provider adapters for OpenAI-compatible and Anthropic (image input, JSON mode, refusal handling)
- [x] Keys only from environment variables (`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`); missing key gives a clear error
- [x] Retries with backoff on 408/409/429/5xx and network errors; non-retryable errors reported once
- [x] Minimum interval between calls (rate limiting)
- [x] Response cache keyed by provider, task, image hash and prompt; second run makes zero API calls
- [x] `--cache-only` replays saved replies with no network and no key
- [x] Token counter and pre-run estimate; runs over 40 live calls need `--yes`
- [x] `score.py` — parser, normalization, exact-match scoring; `"5 bar"` = `"5.0 bar"`; tag sets are order-free; D4 tolerance hook
- [x] Refusals, parse failures, API errors and null "cannot read" answers are counted separately and never as wrong answers
- [x] Error taxonomy: misread angle, tag confusion, wrong unit, missed link, state misread, spatial misread
- [x] `report.py` — `evidence/scorecard.md` and `scorecard.json`, Wilson 95% intervals by family × tier, answer type and taxonomy; failure gallery (up to 8, spread across families)
- [x] Baselines (on all 240 tasks, offline):

| Baseline | Accuracy | 95% CI |
|---|---|---|
| oracle (reads the answer key) | 100.0% | 98.4–100.0% |
| blind (question text + answer distribution, no image) | 15.4% | 11.4–20.5% |
| majority (most common answer per family and type) | 17.1% | 12.8–22.4% |
| random (uniform over observed answers per family and type) | 12.5% | 8.9–17.3% |

- [x] Human baseline sheet generated: `evidence/human/sheet.md` and `evidence/human/answers.json` (20 tasks, blank)
- [x] Tests: `tests/test_eval.py` (44 tests); full suite 110 passing

Still open (needs your keys or your answers):

- [ ] **Live model run** — set `OPENAI_API_KEY` or `ANTHROPIC_API_KEY`, then smoke test (`make eval PROVIDER=openai:<model>` or `--limit 36`), then the full 240
- [ ] **Human baseline** — answer the 20 tasks in `evidence/human/answers.json` (use the sheet; `null` if unreadable), then `panelproof eval --provider human`
- [ ] Cost estimate with real prices (`--price-in` / `--price-out`) before the full run
- [ ] Final `make report` once live runs are saved, so the scorecard contains real model numbers

## Phase 7 — packaging and submission

Done and verified (Windows, fresh venv, and Docker):

- [x] `README.md` — quick start for PowerShell, bash and Docker; commands table; expected outputs
- [x] `Dockerfile` (`python:3.12-slim`) and `.dockerignore`; default command runs tests, `repro` and `validate`. Exit 0
- [x] `.env.example` (blank keys; keys are never committed); root `.gitignore` covers `.env`
- [x] `docs/TECHNICAL.md` — method, validation, reproducibility, evaluation, tools, references, known limits, manual interventions
- [x] `demo/VIDEO_SCRIPT.md` and `demo/SLIDE_OUTLINE.md`
- [x] Image hash changed from PNG file bytes to decoded pixels after the first Docker `repro` failed on Linux (0/240). Every task, the review pack, the sample pack, the example batch and the baselines were regenerated
- [x] Tests 110/110; `repro` 240/240 on Windows and in Docker; validation 240/240, kill rate 100%
- [x] Secrets scan clean (no keys in the tree)

Still open (needs you):

- [ ] **Live model run** (Phase 6) — needs `OPENAI_API_KEY` or `ANTHROPIC_API_KEY` and a model id; the scorecard currently has baselines only
- [ ] **Human baseline** — answer the 20 tasks in `evidence/human/answers.json`, then `eval --provider human` and `report`
- [ ] **Deck** on the mandatory template (`demo/SLIDE_OUTLINE.md` is the content plan)
- [ ] **2-minute demo video** (`demo/VIDEO_SCRIPT.md`)
- [ ] **Public GitHub repo** — push the committed state and make it public; check the fresh clone runs
- [ ] **Portal submission**
- [ ] Commit the Phase 7 changes (not committed by the assistant)

## Next: finish the Phase 6 live runs and the Phase 7 user items above

