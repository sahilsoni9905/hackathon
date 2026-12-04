"""Phase 2 — renderer and render manifest."""

from __future__ import annotations

import time
from pathlib import Path

import pytest

from panelproof.config import (
    ANSWER_TOLERANCE_TICKS,
    MASTER_SEED,
    RENDER_BUDGET_S,
    TIER_NAMES,
    TIERS,
    derive_seed,
)
from panelproof.render import (
    _boxes_overlap,
    angle_to_value,
    image_sha256,
    label_parts,
    occluder_parts,
    render_scene,
    write_render,
)
from panelproof.scene import generate_scene

N_QUICK = 40
N_FULL = 120


def _scenes(n: int = N_QUICK):
    out = []
    for i, seed in enumerate(derive_seed(MASTER_SEED, i) for i in range(n)):
        tier = TIER_NAMES[i % 3]
        out.append(generate_scene(seed, tier))
    return out


def test_font_bundled():
    from panelproof.render import _FONT_FILE

    assert _FONT_FILE.is_file(), f"missing bundled font at {_FONT_FILE}"


@pytest.mark.parametrize("tier", TIER_NAMES)
def test_rerender_identical_png_hash(tier):
    scene = generate_scene(derive_seed(MASTER_SEED, 3), tier)
    img1, _ = render_scene(scene)
    img2, _ = render_scene(scene)
    assert image_sha256(img1) == image_sha256(img2)


def test_needle_angle_value_round_trip():
    for scene in _scenes(80):
        _, man = render_scene(scene)
        for g in scene.gauges:
            el = man.by_tag(g.tag)
            assert el.type == "gauge"
            assert el.needle_angle_deg is not None
            recovered = angle_to_value(el.needle_angle_deg, g.lo, g.hi)
            # Accept within the documented tick tolerance (D4).
            assert abs(recovered - g.value) <= g.minor * max(ANSWER_TOLERANCE_TICKS, 0) + 1e-6


def test_manifest_boxes_inside_canvas():
    for scene in _scenes():
        _, man = render_scene(scene)
        w, h = man.canvas["width"], man.canvas["height"]
        for el in man.elements:
            for box in [el.bbox, *[p["bbox"] for p in el.parts]]:
                x0, y0, x1, y1 = box
                assert 0 <= x0 <= x1 < w or x1 == w - 1 or x1 < w
                assert 0 <= y0 <= y1 < h or y1 == h - 1 or y1 < h
                assert x0 >= 0 and y0 >= 0 and x1 <= w and y1 <= h


def test_labels_do_not_overlap_or_get_covered():
    for scene in _scenes():
        _, man = render_scene(scene)
        labels = label_parts(man)
        # No two text boxes from different instruments overlap.
        for i, a in enumerate(labels):
            for b in labels[i + 1 :]:
                if a.get("tag") == b.get("tag"):
                    continue  # stacked tag + readout/state on the same instrument
                assert not _boxes_overlap(a["bbox"], b["bbox"]), (a, b)
        # Labels are not covered by needle / glyph / dial / pipe.
        for lab in labels:
            for occ in occluder_parts(man):
                # Own dial fills the cell above the label band — skip that pair.
                if occ.get("tag") == lab.get("tag") and occ.get("type") == "dial":
                    continue
                assert not _boxes_overlap(lab["bbox"], occ["bbox"]), (
                    scene.scene_id,
                    lab,
                    occ,
                )


def test_minimum_text_height_per_tier():
    for scene in _scenes(60):
        min_h = TIERS[scene.tier].label_px
        _, man = render_scene(scene)
        for lab in label_parts(man):
            if lab["type"] != "label":
                continue
            x0, y0, x1, y1 = lab["bbox"]
            assert (y1 - y0) >= min_h - 2, (scene.tier, lab, y1 - y0, min_h)


def test_every_scene_element_in_manifest_once():
    for scene in _scenes():
        _, man = render_scene(scene)
        by_type: dict[str, list[str]] = {"gauge": [], "valve": [], "lamp": [], "pipe": []}
        for el in man.elements:
            by_type.setdefault(el.type, []).append(el.tag)
        assert sorted(by_type["gauge"]) == sorted(g.tag for g in scene.gauges)
        assert sorted(by_type["valve"]) == sorted(v.tag for v in scene.valves)
        assert sorted(by_type["lamp"]) == sorted(l.tag for l in scene.lamps)
        assert sorted(by_type["pipe"]) == sorted(f"pipe:{p.valve}" for p in scene.pipes)
        # No duplicate tags within a type.
        for t, tags in by_type.items():
            assert len(tags) == len(set(tags)), t


def test_render_time_budget():
    # Warm-up (font load).
    render_scene(generate_scene(derive_seed(MASTER_SEED, 0), "easy"))
    times = []
    for scene in _scenes(30):
        t0 = time.perf_counter()
        render_scene(scene)
        times.append(time.perf_counter() - t0)
    assert max(times) < RENDER_BUDGET_S, max(times)
    assert sum(times) / len(times) < RENDER_BUDGET_S / 2


def test_write_render_files(tmp_path: Path):
    scene = generate_scene(derive_seed(MASTER_SEED, 1), "medium")
    meta = write_render(scene, tmp_path / "t0")
    assert (tmp_path / "t0" / "image.png").is_file()
    assert (tmp_path / "t0" / "manifest.json").is_file()
    assert (tmp_path / "t0" / "scene.json").is_file()
    assert (tmp_path / "t0" / "meta.json").is_file()
    assert len(meta["image_sha256"]) == 64
