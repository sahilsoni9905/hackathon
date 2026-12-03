# panelproof — Final Build Plan (Innodata AI Hackathon, Track 2: Visual Task Factory)

**Prepared:** Thu 3 Dec 2026 · **Submission closes:** Sun 6 Dec 2026, 11:59 PM IST · **Demo day:** 20 Dec 2026
**Team:** solo (team size 1–4 is allowed) · **Language:** Python 3.12 · **Image library:** Pillow only

---

## 0. What Innodata actually asked for (from the guide + the session transcript)

1. **We build a factory, not a set of tasks.** A reusable, repeatable pipeline matters more than any single image. No hard-coding.
2. **A Track 2 task package = problem + generated image + question + answer + validation proof.**
3. **Validity rule (stated explicitly by the speaker):**
   - A question that is **not answerable from the image is invalid.**
   - A question whose **answer is not present in the image is also invalid.**
   - So: every entity the question mentions and every fact the answer needs must be visibly painted in the image.
4. **Variation must be meaningful.** Their example: a "Black Friday" marquee vs. a "Christmas" marquee is only a text/colour change, so it does **not** count as real variation. Tasks must differ in behaviour, reasoning, or structure.
5. **Manual fixes are allowed only if transparent** (documented with the reason) and without hurting validity. Repeatability beats manual correction.
6. **Reference families they named:** CLEVR (synthetic rendered scenes), VQA v2, ChartQA. We cite these in the technical document.
7. **Live demo:** we must show the validation evidence, not only the images.
8. **Findings on model strengths and weaknesses** are part of the Track 2 deliverable (from the guide).
9. **Declare every tool and model used** (including AI coding assistants) in the technical documentation.
10. **Submission portal fields:** prototype brief, technology used, **public GitHub repo link**, **demo video link**, **PPT deck on the mandatory template** (in the submission tab and Resources section; random templates are not allowed).
11. **Timeline:** submissions close 6 Dec → finalists (top 10–15) announced 7–14 Dec → mentor connect from 15 Dec → demo day 20 Dec.

### Judging map (weights confirmed in the session)

| Criterion | Weight | How panelproof earns it | Proof we will show |
|---|---|---|---|
| Working implementation, repeatable | 25% | One seed drives everything; one command per stage; Dockerfile; no hand edits | Same master seed → identical hashes (repro test) |
| Validity and validation evidence | 25% | Oracle recompute, leakage, uniqueness, mutation, evidence-in-image, pixel re-read | `evidence/` logs, mutation kill rate, drop log |
| Meaningful variation | 20% | Six question families with different reasoning, three tiers that change structure, several layout types | Variation matrix + diversity metrics |
| Originality and engineering judgment | 15% | Scene graph as sole truth; renderer manifest; independent pixel re-reader; "oracle model" and "blind model" harness tests | TECHNICAL.md design section |
| Practical impact and communication | 15% | Operations copilot that must read a board correctly before recommending a procedure | Deck + 2-minute video |

---

## 1. Locked design decisions (settle these before writing code)

| # | Decision | Reason |
|---|---|---|
| D1 | **Image family:** synthetic process-control instrument panel (circular gauges, two-state valves, alarm lamps, tagged `PT-101`, `LT-204`, `FV-301`) | Real stakes: a misread means a bad shutdown or a missed alarm. Rich, checkable visual structure. |
| D2 | **Scene graph is the only source of truth.** The model never sees it. Image, question and answer are all derived from it. | Answer exists before any model call; agreement with a model is never ground truth. |
| D3 | **Evidence-in-image rule.** Anything a question or answer depends on must be painted: tags, scale numbers, tolerance bands, valve state, lamp state, **and the pipe links between valves and gauges**. | Directly matches the organizers' validity rule. |
| D4 | **Gauge readings are quantized to the minor-tick resolution** and answers are accepted within ±0 or ±1 minor tick (decide once, document it). Easy/medium tiers print a digital readout; hard tier may omit it so the dial must be read. | Prevents "answer is not truly in the image" ambiguity. |
| D5 | **Conditional family uses drawn piping.** Example: "FV-301 is shut. Which gauges on its line still show a reading above zero?" Lines connecting valve → gauges are painted, so the dependency is visible. | Keeps the multi-instrument question honest. |
| D6 | **Pillow only, bundled TTF font, fixed random-number usage.** No generative image model. | Deterministic, reproducible, no GPU, exact labels. |
| D7 | **Invalid tasks are dropped, never hand-patched.** Every drop is logged with a reason. | Repeatability rule from the session. |
| D8 | **Variation is defined structurally** (see Phase 5 axes), never by colour or wording alone. | Their marquee example. |

---

## 2. Repository layout

```
panelproof/
├── pyproject.toml
├── README.md
├── Dockerfile
├── Makefile                      # make gen | validate | eval | report | all
├── assets/fonts/                 # bundled TTF
├── src/panelproof/
│   ├── config.py                 # tier configs, master seed, thresholds
│   ├── scene.py                  # scene graph + seeded sampler
│   ├── render.py                 # Pillow renderer + render manifest
│   ├── oracle.py                 # answers from the graph only
│   ├── questions.py              # six question families
│   ├── package.py                # writes task folders
│   ├── validate.py               # validation suite
│   ├── pixelread.py              # independent image-based re-reader
│   ├── mutate.py                 # mutation engine
│   ├── evaluate.py               # model harness (+ mock models)
│   ├── score.py                  # normalization + scoring
│   ├── report.py                 # scorecard + failure gallery
│   └── cli.py
├── tests/                        # unit and golden tests per phase
├── tasks/                        # full set (240) + sample_pack/ (24)
├── evidence/                     # validation logs, mutation, scorecard
├── docs/TECHNICAL.md
└── demo/                         # video script, slide outline
```

Each task folder: `image.png`, `question.json` (public), `answer.json` (public reference answer), `scene.json` (hidden graph), `manifest.json` (painted-element boxes), `meta.json` (seed, tier, family, hashes).

---

## 3. The seven phases

### Phase 1 — Foundation and scene graph
**When:** Thu 3 Dec, morning · **Goal:** a seeded, valid, serializable panel description. No images yet.

**Build**
- Scaffold repo, `pyproject.toml`, Makefile, empty module files, test runner.
- `config.py`: master seed, three tier configs (instrument count, label size, tag similarity, layout type, readout on/off).
- `scene.py` data classes: `Gauge` (tag, unit, range, minor tick, displayed value, tolerance band, grid slot), `Valve` (tag, open/shut), `Lamp` (tag, state, colour), `Pipe` (valve → downstream gauges).
- Tag generator with a **similarity knob** (controls how many near-miss tags such as `PT-101`/`PT-110` appear).
- Seeding scheme: every random draw comes from one `random.Random(seed)` passed down; no global randomness.
- Scene JSON serializer with a schema version.

**What needs to be tested**
- [ ] Same seed → byte-identical scene JSON, run twice, and across two Python processes.
- [ ] Different seeds → different scenes (run 1,000 seeds; duplicate rate = 0).
- [ ] Schema validity on 1,000 seeds: tags unique, tolerance band inside range, value inside range, value on a minor-tick step, every pipe endpoint exists.
- [ ] Tier behaviour: hard tier has more instruments and a higher near-miss tag count than easy (assert on averages across seeds).
- [ ] Grid slots never collide.
- [ ] Round trip: `load(dump(scene)) == scene`.

**Exit gate:** `pytest tests/test_scene.py` green; one command prints a scene from a seed.

---

### Phase 2 — Renderer and render manifest
**When:** Thu 3 Dec, afternoon–evening · **Goal:** a PNG whose every fact comes from the graph, plus a manifest of what was painted where.

**Build**
- Gauge: dial arc, tick marks, scale numbers, tolerance band as a coloured arc, needle angle computed from value and range, unit text, tag label, optional digital readout (display rounding applied here, so label and latent float cannot disagree).
- Valve glyphs with visibly different open and shut forms (plus small state text on easy/medium).
- Lamp glyph with colour and a tag label.
- Painted pipes connecting valves to downstream gauges.
- One bezel, one palette, one type family. Tier changes label size, density, and whether readout text is shown.
- **`manifest.json`**: for every painted element, its type, tag, bounding box, text drawn, and the needle angle in degrees.
- Image hash stored in `meta.json`.

**What needs to be tested**
- [ ] Re-render the same scene twice → identical PNG hash.
- [ ] Needle angle ↔ value round trip: value recomputed from the manifest angle equals the scene value (within quantization).
- [ ] Every manifest box lies inside the canvas.
- [ ] No two label boxes overlap; no label is covered by a needle, pipe or another symbol.
- [ ] Minimum text height per tier is respected (assert in pixels).
- [ ] Every scene element appears exactly once in the manifest.
- [ ] Render time budget (e.g. < 1 s per image) so 240 images stay quick.
- [ ] **Manual visual review of 20 images** (6 easy, 7 medium, 7 hard) against a written checklist: legible, no clipping, needle matches the number, pipes clear.

**Exit gate:** `make gen N=6` produces six clean images and manifests.

---

### Phase 3 — Oracle and question engine
**When:** Thu 3 Dec night – Fri 4 Dec, morning · **Goal:** six question families, each emitting a question only when exactly one answer exists.

**Build**
- `oracle.py` computes every answer from the scene graph alone.
- `questions.py`, six families with fixed answer types:

| Family | Example | Answer type |
|---|---|---|
| F1 Read a gauge | "What does PT-101 read, with unit?" | number + unit |
| F2 Out-of-band instruments | "Name every instrument outside its tolerance band." | set of tags |
| F3 State count | "How many valves are shut?" / "How many lamps are red?" | integer |
| F4 Neighbour lookup | "Which instrument sits directly right of LT-204?" | tag |
| F5 Conditional on piping | "FV-301 is shut. Which gauges on its line still read above zero?" | set of tags |
| F6 Near-miss rejection | "Is there an instrument tagged PT-110 on this panel?" / "Which of PT-101 and PT-110 reads higher?" | yes/no or tag |

- Each family has a **precondition function**: if the scene gives zero or multiple valid answers (ties, empty sets where a set is expected, ambiguous neighbours), the family declines and the sampler tries another target.
- Question text lives in templates with several phrasings per family (wording variation is allowed but is **not counted as meaningful variation**).
- `package.py` writes the task folder.

**What needs to be tested**
- [ ] Golden tests: for each family, 3 hand-built scenes with hand-computed answers; oracle must match.
- [ ] Uniqueness: brute-force the candidate answer space for each generated question and confirm exactly one candidate satisfies it.
- [ ] Decline behaviour: scenes with ties or ambiguity make the family refuse (assert refusal, not a bad question).
- [ ] Answer-type schema: every answer parses into its declared type.
- [ ] Leakage lint: the question text never contains the answer string, tag set, or number.
- [ ] Every tag, state and value referenced by a question or answer is present in the manifest (evidence-in-image).
- [ ] Family coverage: 1,000 scenes → each family can be generated from at least 90% of seeds (otherwise the precondition is too strict).

**Exit gate:** `make gen N=30` yields 30 tasks spanning all six families with zero oracle disagreements.

---

### Phase 4 — Validation suite (the 25% criterion)
**When:** Fri 4 Dec, late morning – afternoon · **Goal:** a checker that works with no model at all and can prove it catches bad tasks.

**Build — checks V1–V8**
- **V1 Oracle recompute:** rerun the oracle on `scene.json`; must equal the stored answer.
- **V2 Leakage:** the answer is not recoverable from question text.
- **V3 Uniqueness:** exactly one answer satisfies the question.
- **V4 Evidence-in-image:** all referenced entities have manifest boxes, are unoccluded, and meet the minimum text size.
- **V5 Independent pixel re-read (`pixelread.py`):** reads only the PNG and the manifest *locations* (never the values) and recovers needle angle, lamp colour, and valve glyph state; the recovered values must agree with the scene graph. This proves the answer is truly in the pixels.
- **V6 Mutation (`mutate.py`):** apply one-field mutations (value crossing a band edge, valve flipped, lamp colour changed, two tags swapped); the oracle answer must change, or the mutated task must be rejected. Record the **mutation kill rate**.
- **V7 Duplicate check:** no duplicate image hash or near-duplicate scene.
- **V8 Schema:** all files present, correctly typed, hashes match.
- Output: `evidence/validation_report.json` + human-readable `validation_report.md`; drop log with a reason per dropped task.

**What needs to be tested (test the tests)**
- [ ] **Planted-defect suite:** feed the validator deliberately broken tasks — wrong stored answer, answer leaked in the question, two valid answers, label hidden behind a needle, needle painted at the wrong angle, duplicate image. The validator must reject **100%**.
- [ ] Known-good tasks pass: a batch of correct tasks has 0 false rejections.
- [ ] Pixel re-reader accuracy on 200 images: needle value within quantization, lamp and valve state 100%. If it fails, the *renderer or reader* has a bug and must be fixed before moving on.
- [ ] Mutation kill rate target ≥ 95% (document any survivors and why).
- [ ] Validator runs with **no API key and no network**.
- [ ] Validator is deterministic (same input → same report).

**Exit gate:** `make validate` prints a green summary and writes the evidence files.

---

### Phase 5 — Generation at scale and variation analysis
**When:** Fri 4 Dec, evening · **Goal:** 240 validated tasks with measurable, structural variation.

**Build**
- Generate 240 tasks (about 80 per tier, about 40 per family) from one master seed; run the full validation suite; drop and log failures; top up from the seed stream until the targets are met.
- **Variation axes (all structural):**
  1. Question family (six distinct reasoning behaviours)
  2. Reasoning hops (single instrument vs. multi-instrument vs. conditional)
  3. Answer type and cardinality (number, tag, set, count, yes/no)
  4. Panel layout (grid vs. mimic-diagram with piping)
  5. Instrument mix and count (tier-driven)
  6. Tag confusability (near-miss density)
  7. Gauge scale types (linear ranges, different units, tolerance band placement)
  8. Readout visible vs. hidden
- `variation_report.md`: matrix of tier × family counts, diversity metrics (distinct layouts, distinct answer types, near-miss tag rate), and a perceptual-hash check showing no near-identical images.
- Answer-distribution report (e.g. yes/no balance, count distribution) so guessing cannot score well.
- Pick the **24-example sample pack** (4 per family, spread across tiers).

**What needs to be tested**
- [ ] Full run is deterministic: same master seed → same list of task hashes.
- [ ] Targets met: 240 tasks, tier counts within ±5, family counts within ±5.
- [ ] Drop rate is reported and acceptable (if > 20%, loosen the sampler, not the validator).
- [ ] No duplicate (image, question) pairs; perceptual-hash minimum distance above threshold.
- [ ] Answer distributions are not degenerate (no answer value above ~35% for yes/no; counts spread).
- [ ] Every axis in the variation matrix has at least two distinct values present in the final set.
- [ ] Whole-pipeline wall-clock time recorded.

**Exit gate:** `make all` (generate + validate) reproduces the 240-task set from scratch.

---

### Phase 6 — Model evaluation and scorecard
**When:** Sat 5 Dec, morning–afternoon · **Goal:** real findings on where frontier multimodal models succeed and fail.

**Build**
- `evaluate.py`: provider adapters, structured JSON reply (`{"answer": ...}`), keys only from environment variables, retries and rate limiting, **response cache**, token and cost counter.
- Log **refusals and parse failures separately** from wrong answers.
- `score.py`: normalization (units, `5` vs `5.0`, order-free tag sets) and exact-match scoring; numeric tolerance equals the quantization from D4.
- Baselines: random-answer, majority-answer, and a **human baseline** (you answer 20 tasks yourself, to show answers are readable from the image).
- Mock models for key-free testing: an **oracle model** (returns the true answer) and a **blind model** (answers without the image).
- Run a 30–40 task smoke test first, then the full 240 on one or two models.
- `report.py`: accuracy by family × tier with confidence intervals, **error taxonomy** (misread angle, tag confusion, wrong unit, missed multi-instrument link, state misread), and a failure gallery of 5–8 examples with images.

**What needs to be tested**
- [ ] Parser tests: malformed JSON, extra prose, missing fields, refusals → classified correctly, never counted as a wrong answer.
- [ ] Scorer tests: equivalent answers match (`"5 bar"`, `"5.0 bar"`); wrong units fail; set order does not matter.
- [ ] **Oracle model scores 100%** on all 240 tasks (proves task, answer and scorer are consistent).
- [ ] **Blind model scores near chance** (proves the image is actually required).
- [ ] Cache works: a second run makes zero API calls and gives identical scores.
- [ ] Scorecard regenerates from cached responses **without any key**.
- [ ] Cost estimate shown before the full run; the run stays inside event credit limits.
- [ ] Human baseline recorded (target: high accuracy; any task you cannot answer from the image is flagged and investigated).

**Exit gate:** `evidence/scorecard.md` with live numbers for at least one real model, plus baselines.

---

### Phase 7 — Packaging, documentation, deck, video and submission
**When:** Sat 5 Dec evening – Sun 6 Dec (buffer for anything late) · **Goal:** a submission anyone can run, understand and trust.

**Build**
- **README.md:** install, `make gen`, `make validate`, `make eval`, `make report`, expected outputs and runtimes.
- **Dockerfile** (Python 3.12 slim + Pillow); judges may run in Docker.
- **docs/TECHNICAL.md:** domain and application, why this image family, D1–D8 decisions, pipeline diagram, validation checks V1–V8, variation axes, model choices, **declared tools and AI assistants used**, reused components (Pillow, bundled font), references (CLEVR, VQA v2, ChartQA), known limits (synthetic panels, not a vendor DCS skin; scores tied to provider models and dates), and any manual interventions with reasons.
- **Deck** on the **mandatory template** from the submission tab/Resources: problem, why a misread matters, factory overview, worked example, validation (V1–V8), variation matrix, scorecard, where models fail, how to reproduce.
- **Demo video (about 2 minutes):** (1) generate a panel from a seed, (2) show the hidden scene graph, (3) show the validator rejecting a mutated or broken task, (4) show one model miss from the failure gallery, (5) show the repro command.
- **Public GitHub repo:** clean history, no keys, `.env.example`, sample pack and evidence committed.
- **Portal submission:** prototype brief, technology (Python, Pillow), repo link, video link, deck.

**What needs to be tested**
- [ ] **Fresh-clone test:** clone the public repo into a new folder, create a new venv (and Docker if available), follow the README exactly; `make all` passes with no edits.
- [ ] Same master seed gives the same task hashes as in Phase 5.
- [ ] No secrets in the repo (scan history and files for key patterns).
- [ ] Repo is **public**; video link opens in an incognito window; deck opens and uses the mandated template.
- [ ] Every claim in TECHNICAL.md and the deck matches a file in `evidence/` (numbers copied from reports, not typed from memory).
- [ ] Video shows the full flow end to end and stays near two minutes.
- [ ] Portal form fields all filled; confirmation screen or email saved.
- [ ] Final checklist in section 6 is fully ticked **before** Sun 6 Dec evening.

**After submission:** finalists (top 10–15) are announced 7–14 Dec; mentor connect starts 15 Dec; demo day is 20 Dec. Prepare a one-command live demo, rehearse it, and keep a recorded backup.

---

## 4. Schedule at a glance

| Slot | Work | Gate |
|---|---|---|
| Thu 3 Dec AM | Phase 1 | scene tests green |
| Thu 3 Dec PM/eve | Phase 2 | 20 images reviewed |
| Thu night – Fri AM | Phase 3 | 30 tasks, zero oracle mismatches |
| Fri 4 Dec day | Phase 4 | planted-defect suite 100% caught |
| Fri 4 Dec eve | Phase 5 | 240 reproducible tasks |
| Sat 5 Dec day | Phase 6 | scorecard with live numbers |
| Sat 5 Dec eve – Sun 6 Dec | Phase 7 | fresh-clone test, then submit |
| Sun 6 Dec evening | **Buffer only**, submit well before 11:59 PM IST | portal confirmation |

---

## 5. Who does what

**Claude (code and writing):** all modules and tests for Phases 1–6, README, TECHNICAL.md, deck content, video script.

**You:**
- Provide model API keys (environment variables) and run the evaluation on your machine.
- Review the 20-image visual check and the human-baseline answers (Phases 2 and 6).
- Test the Dockerfile where Docker is available (a cloud shell or a friend's machine works).
- Fill the mandatory deck template, record the video, create the public repo, and submit on the portal.
- Optional: email supportplus-inodata@hacktoskill.com for any rule questions (for example, whether any model-use limits apply).

---

## 6. Risks and cut lines (if time runs short, cut in this order)

1. **Drop first:** extra layout types beyond the grid and one mimic-diagram layout.
2. **Then:** the second real model (keep one model plus the baselines).
3. **Then:** F6 variants (keep one phrasing).
4. **Never cut:** the scene-graph truth, the evidence-in-image check, the planted-defect suite, the oracle-model test, determinism, the video, the deck template.

| Risk | Mitigation |
|---|---|
| API access or cost | Cache everything; smoke test first; one or two models only |
| Hard-tier images unreadable | Phase 2 manual review plus minimum text-height test |
| Conditional family too complex | Start with single-valve, two-gauge version |
| No Docker to test | Pillow-only dependencies keep the Dockerfile trivial; test in a cloud shell |
| Scope creep | Phase gates: do not start a phase until the previous gate is green |

---

## 7. Final submission checklist

- [ ] Public GitHub repo with README, Dockerfile, source, tests
- [ ] 240-task set and 24-example sample pack
- [ ] `evidence/`: validation report, drop log, mutation results, variation report, scorecard, failure gallery
- [ ] `docs/TECHNICAL.md` with all tools and models declared
- [ ] Deck on the mandatory template
- [ ] Demo video link (opens publicly)
- [ ] Fresh-clone reproducibility test passed
- [ ] Portal fields completed and confirmation saved
