# panelproof

Seeded, validated Visual Task Factory for process-control instrument panels (Innodata AI Hackathon, Track 2).

The scene graph is the only source of truth. The image, the question and the answer are all derived from it, so every task has an answer before any model is called. Each task is checked by an offline validator, and nothing is edited by hand.

Documents:
- [docs/TECHNICAL.md](docs/TECHNICAL.md): design, validation, variation, evaluation, declared tools, limits
- [PROGRESS.md](PROGRESS.md): phase status
- [demo/](demo/): video script and slide outline
- [evidence/](evidence/): every number quoted in the docs

## Quick start

Requires Python 3.12. Everything except live model calls runs offline with no API key.

**Windows (PowerShell)**

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
python -m pytest -q
```

**Linux / macOS**

```bash
python3.12 -m venv .venv && . .venv/bin/activate
python -m pip install -e ".[dev]"
python -m pytest -q
```

**Docker**

```bash
docker build -t panelproof .
docker run --rm panelproof
```

The default command runs the test suite, regenerates the 240 tasks and checks every hash against the committed set, then runs the validator. Its output goes to `/tmp`, so the committed evidence is not changed.

`make` is optional. On Windows it is not installed by default, so use the `python -m panelproof.cli ...` commands below. The Makefile wraps the same commands on Linux and macOS.

## Commands

| What | Command | Time measured on the dev machine |
|---|---|---|
| One scene as JSON | `python -m panelproof.cli scene --tier hard --index 0` | seconds |
| Small batch of tasks | `python -m panelproof.cli gen --n 30 --out tasks/gen` | about 0.4 s per task (6 tasks: 2.2 s) |
| Full set: 240 tasks, sample pack, reports | `python -m panelproof.cli scale` | about 2 min (incl. validation; 128 s in a fresh copy) |
| Regenerate and compare every hash | `python -m panelproof.cli repro` | about 43 s |
| Validator V1–V8 on a task folder | `python -m panelproof.cli validate --tasks tasks/full --evidence evidence` | about 70 s for 240 tasks |
| Baselines (oracle, blind, majority, random) | `python -m panelproof.cli eval --provider oracle` (and the others) | seconds each |
| Scorecard from saved runs (no key) | `python -m panelproof.cli report` | seconds |
| Human baseline sheet (20 tasks) | `python -m panelproof.cli human-template` | seconds |
| Live model, smoke test (36 stratified tasks) | `python -m panelproof.cli eval --provider openai:<model> --limit 36` | needs key |
| Live model, full set | `python -m panelproof.cli eval --provider openai:<model> --limit 0 --yes` | needs key |
| Replay saved live replies (no key) | `python -m panelproof.cli eval --provider openai:<model> --cache-only` | seconds |
| Test suite | `python -m pytest -q` | about 60–80 s (110 tests) |

Makefile equivalents: `make all`, `make validate`, `make baselines`, `make eval PROVIDER=openai:<model> LIMIT=36`, `make report`.

## Keys (live model runs only)

Keys are read only from environment variables. Copy `.env.example` for the variable names. Never commit `.env`. It is in `.gitignore`.

```powershell
$env:OPENAI_API_KEY = "..."        # or ANTHROPIC_API_KEY
```

Live runs are cached in `evidence/cache/`. A second run of the same model makes zero API calls. Runs with more than 40 live calls need `--yes`. Pass `--price-in` and `--price-out` (USD per million tokens) to see a cost estimate first.

## Expected outputs

- `tasks/full/`: 240 task folders, each with `image.png`, `question.json`, `answer.json`, `scene.json`, `manifest.json`, `meta.json`
- `tasks/sample_pack/`: 24 example tasks, 4 per family
- `evidence/validation_report.md` and `.json`: V1–V8 results (240/240 pass, mutation kill rate 100%)
- `evidence/variation_report.md`, `answer_distribution.md`, `scale_summary.json`
- `evidence/runs/<model>/`: per-task responses and run summary
- `evidence/scorecard.md` and `scorecard.json`, `evidence/failure_gallery/`
- `evidence/human/`: blank 20-task answer sheet (fill in before the human baseline)

## Status

Phases 1–5 are complete. Phase 6 has the harness and baselines; live model numbers and the human baseline are pending. See [PROGRESS.md](PROGRESS.md).
