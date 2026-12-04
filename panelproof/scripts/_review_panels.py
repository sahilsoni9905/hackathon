"""Programmatic checks that back the Phase 2 visual review."""

from __future__ import annotations

import json
from pathlib import Path

from panelproof.render import angle_to_value, label_parts, occluder_parts, render_scene, _boxes_overlap
from panelproof.scene import Scene

ROOT = Path("tasks/preview20")


def main() -> int:
    folders = sorted(p for p in ROOT.iterdir() if p.is_dir())
    assert len(folders) == 20, len(folders)
    tiers = {"easy": 0, "medium": 0, "hard": 0}
    issues: list[str] = []

    for folder in folders:
        scene = Scene.from_json((folder / "scene.json").read_text(encoding="utf-8"))
        meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
        man = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
        tiers[scene.tier] += 1

        # Needle ↔ readout / value
        for g in scene.gauges:
            el = next(e for e in man["elements"] if e["tag"] == g.tag and e["type"] == "gauge")
            recovered = angle_to_value(el["needle_angle_deg"], g.lo, g.hi)
            if abs(recovered - g.value) > 1e-6:
                issues.append(f"{folder.name}: needle mismatch {g.tag} value={g.value} recovered={recovered}")
            if scene.show_readout:
                expected = f"{g.value} {g.unit}"
                if expected not in el["text"]:
                    issues.append(f"{folder.name}: readout text missing for {g.tag}: {el['text']}")

        # Re-render consistency with stored hash
        img, live = render_scene(scene)
        from panelproof.render import image_sha256

        if image_sha256(img) != meta["image_sha256"]:
            issues.append(f"{folder.name}: image hash drift vs meta")

        # Label occlusion / overlap (same rules as unit tests)
        labels = label_parts(live)
        for i, a in enumerate(labels):
            for b in labels[i + 1 :]:
                if a.get("tag") == b.get("tag"):
                    continue
                if _boxes_overlap(a["bbox"], b["bbox"]):
                    issues.append(f"{folder.name}: label overlap {a} vs {b}")
        for lab in labels:
            for occ in occluder_parts(live):
                if occ.get("tag") == lab.get("tag") and occ.get("type") == "dial":
                    continue
                if _boxes_overlap(lab["bbox"], occ["bbox"]):
                    issues.append(f"{folder.name}: label covered {lab['tag']} by {occ}")

        # Hard without readout still has scale numbers + needle
        if scene.tier == "hard" and not scene.show_readout:
            for g in scene.gauges:
                el = next(e for e in man["elements"] if e["tag"] == g.tag)
                kinds = {p["type"] for p in el["parts"]}
                if "scale_number" not in kinds or "needle" not in kinds:
                    issues.append(f"{folder.name}: hard/no-readout missing dial cues for {g.tag}")

        # Valve open/shut glyphs differ in text or parts
        for v in scene.valves:
            el = next(e for e in man["elements"] if e["tag"] == v.tag and e["type"] == "valve")
            if v.state not in ("open", "shut"):
                issues.append(f"{folder.name}: bad valve state {v.tag}")
            if scene.tier in ("easy", "medium") and v.state.upper() not in el["text"]:
                issues.append(f"{folder.name}: missing state text on {v.tag}")

        # Lamps have colour recorded
        for lamp in scene.lamps:
            el = next(e for e in man["elements"] if e["tag"] == lamp.tag and e["type"] == "lamp")
            if lamp.color not in el["text"]:
                issues.append(f"{folder.name}: lamp colour missing in text {lamp.tag}")

        # Pipes present
        pipe_els = [e for e in man["elements"] if e["type"] == "pipe"]
        if len(pipe_els) != len(scene.pipes):
            issues.append(f"{folder.name}: pipe count mismatch")

    print("tier counts:", tiers)
    if tiers != {"easy": 6, "medium": 7, "hard": 7}:
        issues.append(f"bad tier mix: {tiers}")
    if issues:
        print("ISSUES:")
        for line in issues:
            print(" -", line)
        return 1
    print("programmatic review: PASS (0 issues)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
