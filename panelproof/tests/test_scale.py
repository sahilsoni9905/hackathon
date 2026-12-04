"""Phase 5 — quota fill, determinism, variation axes, shipped 240-task set."""

from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageDraw

from panelproof.config import TIER_NAMES
from panelproof.questions import FAMILIES
from panelproof.scale import (
    ANSWER_MAX_SHARE,
    DROP_RATE_MAX,
    PHASH_MIN_DISTANCE,
    dhash,
    default_quotas,
    generate_scale,
    hamming,
)

ROOT = Path(__file__).resolve().parents[1]


def test_default_quotas_hit_targets():
    quotas = default_quotas()
    assert sum(quotas.values()) == 240
    for tier in TIER_NAMES:
        assert sum(quotas[(tier, fam)] for fam in FAMILIES) == 80
    for fam in FAMILIES:
        assert sum(quotas[(tier, fam)] for tier in TIER_NAMES) == 40
    # Every structural cell is used.
    assert all(n >= 13 for n in quotas.values())


def test_simulated_run_is_deterministic_and_within_bounds():
    first = generate_scale(write=False, do_validate=False)
    second = generate_scale(write=False, do_validate=False)
    assert first["logical_hashes"] == second["logical_hashes"]
    assert first["tasks_total"] == 240
    assert first["ok"], first["problems"]
    assert first["drop_rate"] <= DROP_RATE_MAX
    for n in first["tier_counts"].values():
        assert abs(n - 80) <= 5
    for n in first["family_counts"].values():
        assert abs(n - 40) <= 5
    assert first["answer_distribution"]["max_share"] <= ANSWER_MAX_SHARE
    yn = first["answer_distribution"]["yes_no"]
    assert yn["yes"] > 0 and yn["no"] > 0
    assert abs(yn["yes"] - yn["no"]) <= 2
    for vals in first["axes"].values():
        assert len(vals) >= 2


def test_rendered_subset_is_deterministic(tmp_path: Path):
    quotas = {("easy", "F1"): 1, ("medium", "F5"): 1, ("hard", "F6"): 1}
    a = generate_scale(tmp_path / "a", quotas=quotas, write=True, do_validate=False)
    b = generate_scale(tmp_path / "b", quotas=quotas, write=True, do_validate=False)
    assert a["task_hashes"] == b["task_hashes"]
    assert all(len(h) == 64 for h in a["task_hashes"])
    assert a["phash_min_distance"] is None or a["phash_min_distance"] >= PHASH_MIN_DISTANCE


def test_dhash_stable_and_sensitive():
    img = Image.new("RGB", (32, 32), (10, 20, 30))
    ImageDraw.Draw(img).rectangle((0, 0, 8, 31), fill=(255, 255, 255))
    assert dhash(img) == dhash(img)
    other = Image.new("RGB", (32, 32), (10, 20, 30))
    ImageDraw.Draw(other).rectangle((22, 0, 31, 31), fill=(255, 255, 255))
    assert hamming(dhash(img), dhash(other)) > 0


def test_shipped_full_set_meets_phase5_gate():
    """The set produced by ``make all`` / ``panelproof scale``."""
    summary_path = ROOT / "evidence" / "scale_summary.json"
    assert summary_path.is_file(), "run: python -m panelproof.cli scale"
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    assert summary["tasks_total"] == 240
    assert summary["problems"] == []
    assert summary["drop_rate"] <= DROP_RATE_MAX
    for n in summary["tier_counts"].values():
        assert abs(n - 80) <= 5
    for n in summary["family_counts"].values():
        assert abs(n - 40) <= 5
    assert summary["phash_min_distance"] >= PHASH_MIN_DISTANCE
    assert summary["answer_distribution"]["max_share"] <= ANSWER_MAX_SHARE
    val = summary["validation"]
    assert val["tasks_passed"] == 240
    assert val["tasks_dropped"] == 0
    assert val["mutation_kill_rate"] >= 0.95

    full = ROOT / "tasks" / "full"
    folders = [p for p in full.iterdir() if p.is_dir()]
    assert len(folders) == 240
    hashes = []
    for folder in folders:
        for name in ("image.png", "question.json", "answer.json", "scene.json", "manifest.json", "meta.json"):
            assert (folder / name).is_file(), folder / name
        meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
        hashes.append(meta["image_sha256"])
    assert len(set(hashes)) == 240
    assert sorted(summary["task_hashes"]) == sorted(hashes)

    sample = ROOT / "tasks" / "sample_pack"
    sample_dirs = [p for p in sample.iterdir() if p.is_dir()]
    assert len(sample_dirs) == 24
    fams = [p.name.split("_")[1] for p in sample_dirs]
    assert sorted(fams) == sorted(list(FAMILIES) * 4)
    # Each family's four examples are not all the same tier.
    for fam in FAMILIES:
        tiers = {p.name.split("_")[2] for p in sample_dirs if f"_{fam}_" in p.name}
        assert len(tiers) >= 2, (fam, tiers)

    assert (ROOT / "evidence" / "variation_report.md").is_file()
    assert (ROOT / "evidence" / "answer_distribution.md").is_file()
    report = (ROOT / "evidence" / "variation_report.md").read_text(encoding="utf-8")
    assert "Tier × family" in report or "Tier x family" in report
    assert "Wall clock" in report
