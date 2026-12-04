# Validation report

- Tasks: **1/2** passed
- Dropped: **1**
- Mutation kill rate: **100.00%**
- Network used: **no**

## Drop log

- `C:\Users\divya\AppData\Local\Temp\pytest-of-divya\pytest-0\test_planted_defects_all_caugh0\dup_batch\b` — V7_duplicate: duplicate image of C:\Users\divya\AppData\Local\Temp\pytest-of-divya\pytest-0\test_planted_defects_all_caugh0\dup_batch\a

## Per-task checks

### `a` — PASS
- V8_schema: ok
- V1_oracle: ok
- V2_leakage: ok
- V3_uniqueness: ok
- V4_evidence: ok
- V5_pixel: ok
- V6_mutation: ok — kill_rate=1.00
- V7_duplicate: ok

### `b` — FAIL
- V8_schema: ok
- V1_oracle: ok
- V2_leakage: ok
- V3_uniqueness: ok
- V4_evidence: ok
- V5_pixel: ok
- V6_mutation: ok — kill_rate=1.00
- V7_duplicate: FAIL — duplicate image of C:\Users\divya\AppData\Local\Temp\pytest-of-divya\pytest-0\test_planted_defects_all_caugh0\dup_batch\a
- V7_duplicate: FAIL — duplicate scene of C:\Users\divya\AppData\Local\Temp\pytest-of-divya\pytest-0\test_planted_defects_all_caugh0\dup_batch\a

