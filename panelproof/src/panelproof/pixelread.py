"""Independent pixel re-reader.

Reads only the PNG and manifest *locations* (never stored values) to recover
needle angle, lamp colour, and valve glyph state. Agreement with the scene
graph proves the answer is truly in the pixels (validation check V5).
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

from PIL import Image

from .config import ANSWER_TOLERANCE_TICKS, DIAL_START_DEG, DIAL_SWEEP_DEG, LAMP_COLORS
from .render import PALETTE, angle_to_value
from .scene import Scene

_NEEDLE = PALETTE["needle"]
_OPEN = PALETTE["valve_open"]
_SHUT = PALETTE["valve_shut"]
_LAMP = {c: PALETTE[c] for c in LAMP_COLORS}


def _dist(a: tuple[int, ...], b: tuple[int, ...]) -> float:
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a[:3], b[:3])))


def _load_manifest(path: Path | dict) -> dict:
    if isinstance(path, dict):
        return path
    import json

    return json.loads(Path(path).read_text(encoding="utf-8"))


def _element(manifest: dict, tag: str, typ: str) -> dict | None:
    for el in manifest["elements"]:
        if el.get("tag") == tag and el.get("type") == typ:
            return el
    return None


def _part(el: dict, ptype: str) -> dict | None:
    for p in el.get("parts", []):
        if p.get("type") == ptype:
            return p
    return None


def _polar(cx: float, cy: float, angle_deg: float, r: float) -> tuple[float, float]:
    rad = math.radians(-angle_deg)
    return cx + r * math.cos(rad), cy + r * math.sin(rad)


def read_needle_angle(img: Image.Image, dial_bbox: list[int]) -> float | None:
    """Recover needle angle by scoring rays across the dial sweep.

    Uses only pixels inside ``dial_bbox`` — never a stored angle/value.
    """
    x0, y0, x1, y1 = dial_bbox
    cx = (x0 + x1) / 2
    cy = (y0 + y1) / 2
    r_outer = min(x1 - x0, y1 - y0) / 2 - 6
    if r_outer < 12:
        return None
    pixels = img.load()
    best_angle = None
    best_score = -1.0
    # Half-degree steps across the painted sweep.
    steps = int(DIAL_SWEEP_DEG * 2) + 1
    for i in range(steps):
        angle = (DIAL_START_DEG + i * 0.5) % 360.0
        score = 0.0
        for frac in (0.35, 0.5, 0.65, 0.8, 0.92):
            x, y = _polar(cx, cy, angle, r_outer * frac)
            xi, yi = int(round(x)), int(round(y))
            if not (0 <= xi < img.width and 0 <= yi < img.height):
                continue
            d = _dist(pixels[xi, yi], _NEEDLE)
            if d < 55:
                score += 1.0 + (55 - d) / 55.0
        if score > best_score:
            best_score = score
            best_angle = angle
    if best_score < 1.5:
        return None
    return best_angle


def read_lamp_color(img: Image.Image, glyph_bbox: list[int]) -> str | None:
    x0, y0, x1, y1 = glyph_bbox
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
    pixels = img.load()
    samples: list[tuple[int, int, int]] = []
    for dy in range(-4, 5):
        for dx in range(-4, 5):
            x, y = cx + dx, cy + dy
            if 0 <= x < img.width and 0 <= y < img.height:
                samples.append(pixels[x, y][:3])
    if not samples:
        return None
    avg = tuple(sum(c[i] for c in samples) // len(samples) for i in range(3))
    best, best_d = None, 1e9
    for name, col in _LAMP.items():
        d = _dist(avg, col)
        if d < best_d:
            best, best_d = name, d
    return best if best_d < 80 else None


def read_valve_state(img: Image.Image, glyph_bbox: list[int]) -> str | None:
    x0, y0, x1, y1 = glyph_bbox
    pixels = img.load()
    open_n = shut_n = 0
    for y in range(max(0, y0), min(img.height, y1 + 1)):
        for x in range(max(0, x0), min(img.width, x1 + 1)):
            pix = pixels[x, y]
            if _dist(pix, _OPEN) < 45:
                open_n += 1
            elif _dist(pix, _SHUT) < 45:
                shut_n += 1
    if open_n == 0 and shut_n == 0:
        return None
    return "open" if open_n >= shut_n else "shut"


def re_read_task(
    image_path: str | Path,
    manifest: dict | str | Path,
    scene: Scene,
) -> dict[str, Any]:
    """Re-read all instruments; return recovered facts + agreement flags."""
    img = Image.open(image_path).convert("RGB")
    man = _load_manifest(manifest)
    report: dict[str, Any] = {
        "gauges": {},
        "valves": {},
        "lamps": {},
        "ok": True,
        "errors": [],
    }

    for g in scene.gauges:
        el = _element(man, g.tag, "gauge")
        if el is None:
            report["errors"].append(f"missing gauge manifest {g.tag}")
            report["ok"] = False
            continue
        dial = _part(el, "dial")
        if dial is None:
            report["errors"].append(f"missing dial part {g.tag}")
            report["ok"] = False
            continue
        angle = read_needle_angle(img, dial["bbox"])
        if angle is None:
            report["errors"].append(f"needle not found {g.tag}")
            report["ok"] = False
            continue
        value = angle_to_value(angle, g.lo, g.hi)
        ticks = round((value - g.lo) / g.minor)
        ticks = max(0, min(g.n_ticks, ticks))
        recovered = g.lo + ticks * g.minor
        tol = g.minor * max(ANSWER_TOLERANCE_TICKS, 0)
        agree = abs(recovered - g.value) <= tol + 1e-6
        report["gauges"][g.tag] = {
            "angle_deg": round(angle, 3),
            "value": recovered,
            "expected": g.value,
            "agree": agree,
        }
        if not agree:
            report["ok"] = False
            report["errors"].append(
                f"needle mismatch {g.tag}: got {recovered} expected {g.value}"
            )

    for v in scene.valves:
        el = _element(man, v.tag, "valve")
        if el is None:
            report["errors"].append(f"missing valve manifest {v.tag}")
            report["ok"] = False
            continue
        glyph = _part(el, "glyph")
        if glyph is None:
            report["errors"].append(f"missing valve glyph {v.tag}")
            report["ok"] = False
            continue
        state = read_valve_state(img, glyph["bbox"])
        agree = state == v.state
        report["valves"][v.tag] = {"state": state, "expected": v.state, "agree": agree}
        if not agree:
            report["ok"] = False
            report["errors"].append(f"valve mismatch {v.tag}: got {state} expected {v.state}")

    for lamp in scene.lamps:
        el = _element(man, lamp.tag, "lamp")
        if el is None:
            report["errors"].append(f"missing lamp manifest {lamp.tag}")
            report["ok"] = False
            continue
        glyph = _part(el, "glyph")
        if glyph is None:
            report["errors"].append(f"missing lamp glyph {lamp.tag}")
            report["ok"] = False
            continue
        color = read_lamp_color(img, glyph["bbox"])
        agree = color == lamp.color
        report["lamps"][lamp.tag] = {"color": color, "expected": lamp.color, "agree": agree}
        if not agree:
            report["ok"] = False
            report["errors"].append(
                f"lamp mismatch {lamp.tag}: got {color} expected {lamp.color}"
            )

    return report
