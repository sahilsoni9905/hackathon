# panelproof

Seeded Visual Task Factory for process-control instrument panels (Innodata AI Hackathon, Track 2).
Scene graph = single source of truth; image, question and answer are all derived from it.

```
pip install -e ".[dev]"
python -m panelproof.cli scene --tier hard --index 0
python -m panelproof.cli gen --n 30 --out tasks/gen   # small batch
python -m panelproof.cli scale                      # 240 tasks + sample pack + reports
python -m panelproof.cli validate --tasks tasks/full
make all                                            # same as scale (generate + validate)
python -m pytest -q
```


Status: see [PROGRESS.md](PROGRESS.md).
