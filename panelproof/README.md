# panelproof

Seeded Visual Task Factory for process-control instrument panels (Innodata AI Hackathon, Track 2).
Scene graph = single source of truth; image, question and answer are all derived from it.

```
pip install -e ".[dev]"
python -m panelproof.cli scene --tier hard --index 0   # print a scene from the master seed
python -m panelproof.cli gen --n 6 --out tasks/preview # render panels + manifests
make gen N=6
python -m pytest -q
```

Status: see [PROGRESS.md](PROGRESS.md).
