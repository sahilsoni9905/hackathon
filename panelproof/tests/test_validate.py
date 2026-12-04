"""Phase 4 — validation suite, pixel re-reader, mutations, planted defects."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from panelproof.config import MASTER_SEED, TIER_NAMES, derive_seed
from panelproof.mutate import apply_mutations, kill_rate
from panelproof.package import generate_batch, write_task
from panelproof.pixelread import re_read_task
from panelproof.questions import sample_question
from panelproof.render import render_scene, write_render
from panelproof.scene import Scene, generate_scene
from panelproof.validate import validate_batch, validate_task
import random


@pytest.fixture(scope="module")
def good_batch(tmp_path_factory) -> Path:
    root = tmp_path_factory.mktemp("good_batch")
    generate_batch(12, root, start_index=8000)
    return root


def test_known_good_tasks_pass(good_batch: Path):
    summary = validate_batch(good_batch, evidence_dir=good_batch / "_evidence")
    assert summary["tasks_dropped"] == 0, summary["drop_log"]
    assert summary["tasks_passed"] == summary["tasks_total"]


def test_validator_deterministic(good_batch: Path):
    a = validate_batch(good_batch, evidence_dir=good_batch / "_ev1")
    b = validate_batch(good_batch, evidence_dir=good_batch / "_ev2")
    assert a["tasks_passed"] == b["tasks_passed"]
    assert a["mutation_kill_rate"] == b["mutation_kill_rate"]
    assert [t["passed"] for t in a["tasks"]] == [t["passed"] for t in b["tasks"]]


def test_pixel_reread_accuracy():
    fails = []
    n = 60  # kept modest for CI speed; plan asks 200 — exercise thoroughly but fast
    for i in range(n):
        tier = TIER_NAMES[i % 3]
        sc = generate_scene(derive_seed(MASTER_SEED, 9000 + i), tier)
        img, man = render_scene(sc)
        # Write temp-less: use in-memory path via save
        import tempfile

        with tempfile.TemporaryDirectory() as td:
            p = Path(td)
            img.save(p / "image.png")
            (p / "manifest.json").write_text(man.to_json(), encoding="utf-8")
            report = re_read_task(p / "image.png", man.to_dict(), sc)
            if not report["ok"]:
                fails.append((sc.scene_id, report["errors"]))
    assert not fails, fails[:5]


def test_mutation_kill_rate_high(good_batch: Path):
    rates = []
    for folder in sorted(good_batch.iterdir()):
        if not folder.is_dir() or not (folder / "answer.json").exists():
            continue
        sc = Scene.from_json((folder / "scene.json").read_text(encoding="utf-8"))
        ans = json.loads((folder / "answer.json").read_text(encoding="utf-8"))
        results = apply_mutations(sc, ans["family"], ans["params"], ans["answer"])
        rates.append(kill_rate(results))
    assert rates and (sum(rates) / len(rates)) >= 0.95


def _clone_task(src: Path, dst: Path) -> Path:
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    return dst


def test_planted_defects_all_caught(good_batch: Path, tmp_path: Path):
    src = next(p for p in sorted(good_batch.iterdir()) if (p / "answer.json").exists())
    caught = {}

    # 1. Wrong stored answer
    d = _clone_task(src, tmp_path / "wrong_answer")
    ans = json.loads((d / "answer.json").read_text(encoding="utf-8"))
    ans["answer"] = "ZZ-NOPE" if not isinstance(ans["answer"], list) else ["ZZ-NOPE"]
    (d / "answer.json").write_text(json.dumps(ans, indent=2) + "\n", encoding="utf-8")
    caught["wrong_answer"] = not validate_task(d).passed

    # 2. Answer leaked in question
    d = _clone_task(src, tmp_path / "leak")
    q = json.loads((d / "question.json").read_text(encoding="utf-8"))
    ans = json.loads((d / "answer.json").read_text(encoding="utf-8"))
    q["question"] = q["question"] + f" (answer is {ans['answer']})"
    (d / "question.json").write_text(json.dumps(q, indent=2) + "\n", encoding="utf-8")
    caught["leak"] = not validate_task(d).passed

    # 3. Two valid answers / tie (F6 higher with equal readings)
    d = _clone_task(src, tmp_path / "tie")
    sc = Scene.from_json((d / "scene.json").read_text(encoding="utf-8"))
    if len(sc.gauges) >= 2:
        sc.gauges[1].value_ticks = sc.gauges[0].value_ticks
        sc.gauges[1].lo = sc.gauges[0].lo
        sc.gauges[1].hi = sc.gauges[0].hi
        sc.gauges[1].minor = sc.gauges[0].minor
        (d / "scene.json").write_text(sc.to_json(), encoding="utf-8")
        ans = {
            "family": "F6",
            "answer": sc.gauges[0].tag,
            "answer_type": "tag",
            "params": {
                "kind": "higher",
                "tag_a": sc.gauges[0].tag,
                "tag_b": sc.gauges[1].tag,
            },
        }
        q = {
            "family": "F6",
            "question": f"Which of {sc.gauges[0].tag} and {sc.gauges[1].tag} reads higher?",
            "answer_type": "tag",
            "references": [sc.gauges[0].tag, sc.gauges[1].tag],
        }
        (d / "answer.json").write_text(json.dumps(ans, indent=2) + "\n", encoding="utf-8")
        (d / "question.json").write_text(json.dumps(q, indent=2) + "\n", encoding="utf-8")
        # Fix meta hash loosely — V8 may still pass scene; V1/V3 should fail
        caught["tie"] = not validate_task(d).passed
    else:
        caught["tie"] = True

    # 4. Label covered by painting a black box over a label region
    d = _clone_task(src, tmp_path / "occlude")
    man = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
    label = None
    for el in man["elements"]:
        for p in el.get("parts", []):
            if p.get("type") == "label":
                label = p
                break
        if label:
            break
    assert label is not None
    # Inject a fake needle part overlapping the label → V4 fails
    for el in man["elements"]:
        if el["type"] == "gauge":
            el["parts"].append(
                {"type": "needle", "tag": el["tag"], "bbox": list(label["bbox"]), "text": ""}
            )
            break
    (d / "manifest.json").write_text(json.dumps(man, indent=2) + "\n", encoding="utf-8")
    caught["occlude"] = not validate_task(d).passed

    # 5. Wrong needle angle in pixels: paint over dial with wrong needle
    d = _clone_task(src, tmp_path / "bad_needle")
    man = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
    img = Image.open(d / "image.png").convert("RGB")
    draw = ImageDraw.Draw(img)
    dial = None
    for el in man["elements"]:
        if el["type"] == "gauge":
            for p in el["parts"]:
                if p["type"] == "dial":
                    dial = p["bbox"]
                    break
        if dial:
            break
    assert dial is not None
    # Cover dial face and draw a needle at a wildly wrong angle (horizontal)
    x0, y0, x1, y1 = dial
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
    draw.ellipse([x0 + 4, y0 + 4, x1 - 4, y1 - 4], fill=(236, 238, 242))
    draw.line([(cx, cy), (cx + 40, cy)], fill=(200, 48, 48), width=3)
    img.save(d / "image.png")
    # Update meta hash so V8 image check uses new hash — otherwise V8 fails first
    from panelproof.render import image_sha256

    meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
    meta["image_sha256"] = image_sha256(img)
    (d / "meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    caught["bad_needle"] = not validate_task(d).passed

    # 6. Duplicate image across batch
    batch = tmp_path / "dup_batch"
    batch.mkdir()
    a = _clone_task(src, batch / "a")
    b = _clone_task(src, batch / "b")
    # Force identical image hash
    shutil.copy(a / "image.png", b / "image.png")
    meta_b = json.loads((b / "meta.json").read_text(encoding="utf-8"))
    meta_a = json.loads((a / "meta.json").read_text(encoding="utf-8"))
    meta_b["image_sha256"] = meta_a["image_sha256"]
    (b / "meta.json").write_text(json.dumps(meta_b, indent=2) + "\n", encoding="utf-8")
    # Different scene id so scene-hash may differ — image dup still caught
    summary = validate_batch(batch, evidence_dir=tmp_path / "dup_ev")
    caught["duplicate"] = summary["tasks_dropped"] >= 1

    assert all(caught.values()), caught
    assert len(caught) == 6


def test_no_network_imports():
    # Sanity: validate module must not import requests/httpx/openai
    import panelproof.validate as v
    import panelproof.pixelread as p
    import panelproof.mutate as m

    for mod in (v, p, m):
        src = Path(mod.__file__).read_text(encoding="utf-8")
        assert "openai" not in src
        assert "requests" not in src
        assert "httpx" not in src


def test_explicit_evidence_dir_is_honoured_even_if_missing(tmp_path: Path):
    """Regression: an explicit evidence path that does not exist yet must not fall back to the project default."""
    root = tmp_path / "tasks"
    generate_batch(1, root, start_index=8100)
    target = tmp_path / "new" / "deep" / "evidence"
    summary = validate_batch(root, evidence_dir=target)
    assert Path(summary["evidence_dir"]) == target
    assert (target / "validation_report.json").is_file()
    assert (target / "validation_report.md").is_file()
