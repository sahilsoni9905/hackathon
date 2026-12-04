# Demo video script (about 2 minutes)

Record in one take per step if you can. Show terminal output in full. Do not cut away from a failure you explain.

| Time | Step | On screen | Command |
|---|---|---|---|
| 0:00–0:15 | Problem | Slide 1–2 (why a misread gauge matters) | — |
| 0:15–0:35 | (1) Generate a panel from a seed | Terminal, then the new `image.png` (delete `tasks/demo` after recording) | `python -m panelproof.cli gen --n 6 --out tasks/demo` |
| 0:35–0:55 | (2) Show the hidden scene graph | `scene.json` next to the image; point at a gauge's `value_ticks` and `band_*` | `python -m panelproof.cli scene --tier hard --index 0` |
| 0:55–1:15 | (3) Validator rejects a broken task | `evidence/validation_report.md`, then the planted-defect test output | `python -m pytest -q tests/test_validate.py -k planted` |
| 1:15–1:30 | (4) One model miss | `evidence/scorecard.md` failure gallery (once a live run exists) | `python -m panelproof.cli report` |
| 1:30–1:50 | (5) Reproduce | `repro` output: 240/240 hashes identical | `python -m panelproof.cli repro` |
| 1:50–2:00 | Close | Slide with the repo link and the Docker command | `docker run --rm panelproof` |

## Notes

- Step (4) needs a live model run. If none exists yet, show the oracle and blind rows of the scorecard and say so on screen.
- Keep the terminal font large enough to read at 720p.
- Before recording, run `python -m pytest -q` once so the output is fresh.
- Record a backup of the whole video in case of a live failure.
