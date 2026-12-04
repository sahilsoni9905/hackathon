# Slide outline

Put this content on the mandatory deck template from the submission tab. Do not use any other template.

1. **Title**: panelproof, Visual Task Factory for instrument-panel VQA (Track 2)
2. **Problem**: operators read gauges and valves; a misread means a missed alarm or a bad shutdown
3. **Why a factory**: one seed, one command per stage, no hand-written tasks
4. **Task package**: image, question, answer key, validation proof (task folder layout)
5. **Worked example**: one F5 task (valve shut, which gauges on its line read above zero), with the image and the answer
6. **Scene graph is the truth**: the model never sees it; answers exist before any model call
7. **Validity rule**: evidence in image (D3), plus the piping link painted on screen
8. **Question families F1–F6**: table of families, answer types and hops
9. **Validation V1–V8**: table with the 240/240 results and the 100% mutation kill rate
10. **Planted defects**: the validator catches every broken task we plant
11. **Variation matrix**: tier × family counts, plus structural axes (not colour or wording)
12. **Diversity metrics**: 6 families, 5 answer types, 4 hop kinds, 2 layouts, 66.7% near-miss tasks
13. **Scorecard**: baselines (oracle 100%, blind 15.4%, majority 17.1%, random 12.5%); add the live model row once it exists
14. **Where models fail**: failure gallery and error taxonomy (live run needed)
15. **Limits**: synthetic panels, small phrasing set, zero-needle ambiguity
16. **How to reproduce**: `docker run --rm panelproof`, `python -m panelproof.cli repro`
17. **Thanks and links**: repo, video, contact

Every number on these slides must match a file in `evidence/`. Copy it from the file; do not type it from memory.
