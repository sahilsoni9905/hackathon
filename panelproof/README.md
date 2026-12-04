# panelproof

Seeded Visual Task Factory for process-control instrument panels (Innodata AI Hackathon, Track 2).
Scene graph = single source of truth; image, question and answer are all derived from it.

```
pip install -e ".[dev]"
python -m panelproof.cli scene --tier hard --index 0
python -m panelproof.cli gen --n 30 --out tasks/gen   # small batch
python -m panelproof.cli scale                        # 240 tasks + sample pack + reports
python -m panelproof.cli validate --tasks tasks/full  # V1-V8 suite
make all                                              # same as scale
python -m pytest -q
```

## Model evaluation (Phase 6)

Keys are read only from environment variables. Nothing is stored in the repo.

```
# offline baselines (no key)
make baselines

# a real model: smoke test first (36 tasks, stratified), then all 240
export OPENAI_API_KEY=...          # or ANTHROPIC_API_KEY=...
make eval PROVIDER=openai:<model> LIMIT=36
make eval PROVIDER=openai:<model> LIMIT=0 ARGS=--yes

# replay saved replies, no key and no network
python -m panelproof.cli eval --provider openai:<model> --cache-only

# human baseline (20 tasks): fill evidence/human/answers.json, then
python -m panelproof.cli eval --provider human

# scorecard from saved runs, no key needed
make report                                           # writes evidence/scorecard.md
```

Replies are cached under `evidence/cache/`. A second run of the same model makes zero API calls.
Refusals, parse failures and API errors are reported separately and are never counted as wrong answers.

Status: see [PROGRESS.md](PROGRESS.md).
