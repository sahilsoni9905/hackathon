# Model evaluation scorecard

- Task set: `tasks/full` — 240 tasks, master seed `20261203`
- Runs: 4 (`blind`, `majority`, `oracle`, `random`)
- Built from saved run folders in `evidence/runs/`. No API key or network needed to rebuild this page.

## Runs

| Run | Kind | Tasks | Scored | Coverage | Accuracy (95% CI) | Refusals | Parse failures | API errors | Cannot read (null) | Live calls | Cache hits |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `blind` | blind | 240 | 240 | 100.0% | 15.4% (11.4–20.5%) | 0 | 0 | 0 | 0 | 0 | 0 |
| `majority` | majority | 240 | 240 | 100.0% | 17.1% (12.8–22.4%) | 0 | 0 | 0 | 0 | 0 | 0 |
| `oracle` | oracle | 240 | 240 | 100.0% | 100.0% (98.4–100.0%) | 0 | 0 | 0 | 0 | 0 | 0 |
| `random` | random | 240 | 240 | 100.0% | 12.5% (8.9–17.3%) | 0 | 0 | 0 | 0 | 0 | 0 |

Accuracy is computed over scored replies only. Refusals, parse failures, API errors and null answers are counted in their own columns and are never counted as wrong answers.

## `blind`

### Accuracy by family and tier

| Family | easy | medium | hard | All |
|---|---|---|---|---|
| F1 | 14.3% (2/14) | 7.7% (1/13) | 0.0% (0/13) | 7.5% (3/40) |
| F2 | 14.3% (2/14) | 0.0% (0/13) | 7.7% (1/13) | 7.5% (3/40) |
| F3 | 53.8% (7/13) | 35.7% (5/14) | 23.1% (3/13) | 37.5% (15/40) |
| F4 | 0.0% (0/13) | 0.0% (0/14) | 0.0% (0/13) | 0.0% (0/40) |
| F5 | 7.7% (1/13) | 0.0% (0/13) | 7.1% (1/14) | 5.0% (2/40) |
| F6 | 53.8% (7/13) | 38.5% (5/13) | 14.3% (2/14) | 35.0% (14/40) |

### Accuracy by answer type

| Answer type | Accuracy (scored) |
|---|---|
| `integer` | 37.5% (15/40) |
| `number_unit` | 7.5% (3/40) |
| `tag` | 1.8% (1/54) |
| `tag_set` | 6.2% (5/80) |
| `yes_no` | 50.0% (13/26) |

### Error taxonomy (203 wrong scored replies)

| Category | Count | Share of wrong |
|---|---|---|
| misread_angle | 21 | 10.3% |
| tag_confusion | 49 | 24.1% |
| wrong_unit | 30 | 14.8% |
| missed_link | 38 | 18.7% |
| state_misread | 25 | 12.3% |
| spatial_misread | 40 | 19.7% |
| other | 0 | 0.0% |

## `majority`

### Accuracy by family and tier

| Family | easy | medium | hard | All |
|---|---|---|---|---|
| F1 | 14.3% (2/14) | 7.7% (1/13) | 7.7% (1/13) | 10.0% (4/40) |
| F2 | 0.0% (0/14) | 7.7% (1/13) | 0.0% (0/13) | 2.5% (1/40) |
| F3 | 53.8% (7/13) | 42.9% (6/14) | 38.5% (5/13) | 45.0% (18/40) |
| F4 | 0.0% (0/13) | 14.3% (2/14) | 0.0% (0/13) | 5.0% (2/40) |
| F5 | 0.0% (0/13) | 0.0% (0/13) | 14.3% (2/14) | 5.0% (2/40) |
| F6 | 0.0% (0/13) | 92.3% (12/13) | 14.3% (2/14) | 35.0% (14/40) |

### Accuracy by answer type

| Answer type | Accuracy (scored) |
|---|---|
| `integer` | 45.0% (18/40) |
| `number_unit` | 10.0% (4/40) |
| `tag` | 5.6% (3/54) |
| `tag_set` | 3.8% (3/80) |
| `yes_no` | 50.0% (13/26) |

### Error taxonomy (199 wrong scored replies)

| Category | Count | Share of wrong |
|---|---|---|
| misread_angle | 23 | 11.6% |
| tag_confusion | 53 | 26.6% |
| wrong_unit | 26 | 13.1% |
| missed_link | 38 | 19.1% |
| state_misread | 22 | 11.1% |
| spatial_misread | 37 | 18.6% |
| other | 0 | 0.0% |

## `oracle`

### Accuracy by family and tier

| Family | easy | medium | hard | All |
|---|---|---|---|---|
| F1 | 100.0% (14/14) | 100.0% (13/13) | 100.0% (13/13) | 100.0% (40/40) |
| F2 | 100.0% (14/14) | 100.0% (13/13) | 100.0% (13/13) | 100.0% (40/40) |
| F3 | 100.0% (13/13) | 100.0% (14/14) | 100.0% (13/13) | 100.0% (40/40) |
| F4 | 100.0% (13/13) | 100.0% (14/14) | 100.0% (13/13) | 100.0% (40/40) |
| F5 | 100.0% (13/13) | 100.0% (13/13) | 100.0% (14/14) | 100.0% (40/40) |
| F6 | 100.0% (13/13) | 100.0% (13/13) | 100.0% (14/14) | 100.0% (40/40) |

### Accuracy by answer type

| Answer type | Accuracy (scored) |
|---|---|
| `integer` | 100.0% (40/40) |
| `number_unit` | 100.0% (40/40) |
| `tag` | 100.0% (54/54) |
| `tag_set` | 100.0% (80/80) |
| `yes_no` | 100.0% (26/26) |

### Error taxonomy (0 wrong scored replies)

| Category | Count | Share of wrong |
|---|---|---|
| misread_angle | 0 | – |
| tag_confusion | 0 | – |
| wrong_unit | 0 | – |
| missed_link | 0 | – |
| state_misread | 0 | – |
| spatial_misread | 0 | – |
| other | 0 | – |

## `random`

### Accuracy by family and tier

| Family | easy | medium | hard | All |
|---|---|---|---|---|
| F1 | 0.0% (0/14) | 7.7% (1/13) | 0.0% (0/13) | 2.5% (1/40) |
| F2 | 0.0% (0/14) | 0.0% (0/13) | 0.0% (0/13) | 0.0% (0/40) |
| F3 | 7.7% (1/13) | 42.9% (6/14) | 38.5% (5/13) | 30.0% (12/40) |
| F4 | 0.0% (0/13) | 0.0% (0/14) | 0.0% (0/13) | 0.0% (0/40) |
| F5 | 0.0% (0/13) | 7.7% (1/13) | 0.0% (0/14) | 2.5% (1/40) |
| F6 | 38.5% (5/13) | 69.2% (9/13) | 14.3% (2/14) | 40.0% (16/40) |

### Accuracy by answer type

| Answer type | Accuracy (scored) |
|---|---|
| `integer` | 30.0% (12/40) |
| `number_unit` | 2.5% (1/40) |
| `tag` | 3.7% (2/54) |
| `tag_set` | 1.2% (1/80) |
| `yes_no` | 53.8% (14/26) |

### Error taxonomy (210 wrong scored replies)

| Category | Count | Share of wrong |
|---|---|---|
| misread_angle | 23 | 11.0% |
| tag_confusion | 48 | 22.9% |
| wrong_unit | 33 | 15.7% |
| missed_link | 39 | 18.6% |
| state_misread | 28 | 13.3% |
| spatial_misread | 39 | 18.6% |
| other | 0 | 0.0% |

## Failure gallery

Wrong scored answers from `blind` (up to 8, spread across families).

### 01. F1 | easy | `000_easy-c5aa926a125a36a9_F1`

![000_easy-c5aa926a125a36a9_F1](failure_gallery/01_F1_easy.png)

- Question: Report the current reading of TT-543, including the unit.
- Answer key: `[40.0, "degc"]` — predicted: `[7.0, "bar"]`
- Error category: `wrong_unit`

### 02. F2 | easy | `001_easy-a6fcb3c7c30c6aae_F2`

![001_easy-a6fcb3c7c30c6aae_F2](failure_gallery/02_F2_easy.png)

- Question: Which gauges are reading outside their painted tolerance band?
- Answer key: `["FT-606", "LT-288", "PT-154", "TT-522"]` — predicted: `["PT-134", "PT-143", "PT-171", "PT-195", "TT-596"]`
- Error category: `tag_confusion`

### 03. F3 | easy | `020_easy-953a20f6c991cdf8_F3`

![020_easy-953a20f6c991cdf8_F3](failure_gallery/03_F3_easy.png)

- Question: How many valves are shut?
- Answer key: `1` — predicted: `0`
- Error category: `state_misread`

### 04. F4 | easy | `003_easy-26bb895a180dd763_F4`

![003_easy-26bb895a180dd763_F4](failure_gallery/04_F4_easy.png)

- Question: Name the instrument immediately below of XL-457.
- Answer key: `"PT-139"` — predicted: `"FV-311"`
- Error category: `spatial_misread`

### 05. F5 | easy | `004_easy-39b71451429dc26a_F5`

![004_easy-39b71451429dc26a_F5](failure_gallery/05_F5_easy.png)

- Question: FV-347 is closed. List the gauges on its pipe that still read above zero.
- Answer key: `["LT-277", "PT-103"]` — predicted: `["PT-113"]`
- Error category: `missed_link`

### 06. F6 | easy | `041_easy-8f77ef822417c539_F6`

![041_easy-8f77ef822417c539_F6](failure_gallery/06_F6_easy.png)

- Question: Is tag TT-595 present among the instruments?
- Answer key: `"no"` — predicted: `"yes"`
- Error category: `tag_confusion`

### 07. F1 | easy | `018_easy-989a241c3b4932f8_F1`

![018_easy-989a241c3b4932f8_F1](failure_gallery/07_F1_easy.png)

- Question: What does LT-212 read, with unit?
- Answer key: `[0.0, "%"]` — predicted: `[65.0, "m3/h"]`
- Error category: `wrong_unit`

### 08. F2 | easy | `019_easy-4186c512d679e7e5_F2`

![019_easy-4186c512d679e7e5_F2](failure_gallery/08_F2_easy.png)

- Question: Name every instrument outside its tolerance band.
- Answer key: `["FT-617", "TT-519"]` — predicted: `["LT-219", "LT-222", "LT-264", "TT-505", "TT-521", "TT-550", "TT-567", "TT-582"]`
- Error category: `tag_confusion`

## Baselines and method

- **oracle** reads the answer key. It must score 100%; this proves the task, the answer and the scorer agree.
- **blind** sees the question text and the answer distribution of its family and answer type, but not the image. Its score should be near chance.
- **majority** always gives the most common answer for its family and answer type.
- **random** picks uniformly among the distinct answers for its family and answer type.
- **human** is scored on the tasks listed in `evidence/human/answers.json` only.
- 95% intervals are Wilson score intervals on scored replies.
- Numbers are rebuilt from `responses.jsonl`; nothing is typed by hand.
