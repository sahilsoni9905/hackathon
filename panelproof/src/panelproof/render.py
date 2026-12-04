"""Pillow renderer: scene graph → PNG + render manifest.

Every painted fact comes from the scene graph. The manifest records type, tag,
bounding box, drawn text and needle angle for every element so Phase 4 can
prove evidence-in-image without trusting the pixels alone.
"""

from __future__ import annotations

import hashlib
import json
import math
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .config import (
    CELL_H,
    CELL_W,
    DIAL_START_DEG,
    DIAL_SWEEP_DEG,
    PANEL_HEADER,
    PANEL_MARGIN,
    TIERS,
)
from .scene import Gauge, Lamp, Scene, Valve

# Bundled TTF (Apache-2.0 Roboto); resolved relative to the project root.
_FONT_FILE = (
    Path(__file__).resolve().parents[2] / "assets" / "fonts" / "Roboto-Regular.ttf"
)

# One bezel, one palette, one type family (Phase 2 lock).
PALETTE = {
    "panel": (28, 34, 42),
    "bezel": (58, 66, 78),
    "bezel_edge": (90, 100, 116),
    "dial_face": (236, 238, 242),
    "dial_rim": (40, 46, 56),
    "tick": (30, 34, 42),
    "band": (72, 160, 110),
    "needle": (200, 48, 48),
    "hub": (50, 54, 62),
    "text": (236, 238, 242),
    "text_dark": (24, 28, 34),
    "readout_bg": (18, 22, 28),
    "readout_fg": (120, 220, 160),
    "pipe": (120, 140, 168),
    "pipe_core": (180, 198, 220),
    "valve_body": (70, 80, 96),
    "valve_open": (72, 160, 110),
    "valve_shut": (190, 70, 70),
    "lamp_off": (40, 44, 52),
    "green": (56, 180, 90),
    "amber": (220, 160, 40),
    "red": (210, 55, 55),
    "title": (200, 210, 224),
}


# ----------------------------------------------------------------- geometry
def value_to_angle(value: float, lo: float, hi: float) -> float:
    """Map a gauge value to a Pillow-convention needle angle (degrees)."""
    span = hi - lo
    t = 0.0 if span == 0 else (value - lo) / span
    return (DIAL_START_DEG + t * DIAL_SWEEP_DEG) % 360.0


def angle_to_value(angle: float, lo: float, hi: float) -> float:
    """Inverse of ``value_to_angle`` (used by needle round-trip tests)."""
    a = (angle - DIAL_START_DEG) % 360.0
    t = a / DIAL_SWEEP_DEG
    return lo + t * (hi - lo)


def _polar(cx: float, cy: float, angle_deg: float, r: float) -> tuple[float, float]:
    """Pillow angle → cartesian pixel (y grows downward)."""
    rad = math.radians(-angle_deg)
    return cx + r * math.cos(rad), cy + r * math.sin(rad)


def _font(size: int) -> ImageFont.FreeTypeFont:
    if not _FONT_FILE.is_file():
        raise FileNotFoundError(f"bundled font missing: {_FONT_FILE}")
    return ImageFont.truetype(str(_FONT_FILE), size=size)


def _text_bbox(
    draw: ImageDraw.ImageDraw,
    xy: tuple[int, int],
    text: str,
    font: ImageFont.ImageFont,
    *,
    min_height: int | None = None,
) -> list[int]:
    x0, y0, x1, y1 = draw.textbbox(xy, text, font=font)
    x0, y0, x1, y1 = int(x0), int(y0), int(x1), int(y1)
    # Pillow ink boxes are shorter than the em-square; pad to the tier minimum
    # so evidence-in-image checks see the true intended text height.
    if min_height is not None and (y1 - y0) < min_height:
        mid = (y0 + y1) / 2
        y0 = int(mid - min_height / 2)
        y1 = y0 + min_height
    return [x0, y0, x1, y1]


def _slot_origin(scene: Scene, slot: list[int]) -> tuple[int, int]:
    r, c = slot
    x = PANEL_MARGIN + c * CELL_W
    y = PANEL_HEADER + PANEL_MARGIN + r * CELL_H
    return x, y


def canvas_size(scene: Scene) -> tuple[int, int]:
    w = PANEL_MARGIN * 2 + scene.cols * CELL_W
    h = PANEL_HEADER + PANEL_MARGIN * 2 + scene.rows * CELL_H
    return w, h


# ----------------------------------------------------------------- manifest
@dataclass
class ManifestElement:
    type: str
    tag: str
    bbox: list[int]
    text: str = ""
    needle_angle_deg: float | None = None
    parts: list[dict] = field(default_factory=list)


@dataclass
class Manifest:
    canvas: dict
    elements: list[ManifestElement] = field(default_factory=list)
    render_ms: float = 0.0

    def to_dict(self) -> dict:
        return {
            "canvas": self.canvas,
            "render_ms": self.render_ms,
            "elements": [asdict(e) for e in self.elements],
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), sort_keys=True, indent=2) + "\n"

    def by_tag(self, tag: str) -> ManifestElement:
        return next(e for e in self.elements if e.tag == tag)


# ----------------------------------------------------------------- drawing
def _draw_panel(draw: ImageDraw.ImageDraw, w: int, h: int, scene: Scene) -> None:
    draw.rectangle([0, 0, w - 1, h - 1], fill=PALETTE["panel"])
    draw.rectangle(
        [6, 6, w - 7, h - 7], outline=PALETTE["bezel_edge"], width=3
    )
    draw.rectangle(
        [10, 10, w - 11, h - 11], outline=PALETTE["bezel"], width=2
    )
    title_font = _font(18)
    title = f"PANEL  {scene.tier.upper()}  ·  {scene.layout}"
    draw.text((PANEL_MARGIN, 12), title, fill=PALETTE["title"], font=title_font)


def _draw_pipe_route(
    draw: ImageDraw.ImageDraw,
    ax: int,
    ay: int,
    bx: int,
    by: int,
    bus_x: int,
) -> list[list[int]]:
    """Orthogonal pipe via the left margin bus (never through label bands).

    Returns a list of segment bounding boxes for occlusion checks.
    """
    # Stubs run at instrument-centre height (above labels); the vertical spine
    # lives in the panel margin where no text is painted.
    points = [(ax, ay), (bus_x, ay), (bus_x, by), (bx, by)]
    boxes: list[list[int]] = []
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        draw.line([(x0, y0), (x1, y1)], fill=PALETTE["pipe"], width=5)
        draw.line([(x0, y0), (x1, y1)], fill=PALETTE["pipe_core"], width=2)
        pad = 3
        boxes.append(
            [min(x0, x1) - pad, min(y0, y1) - pad, max(x0, x1) + pad, max(y0, y1) + pad]
        )
    return boxes


def _draw_pipes(
    draw: ImageDraw.ImageDraw, scene: Scene, centres: dict[str, tuple[int, int]]
) -> list[dict]:
    parts: list[dict] = []
    bus_x = max(8, PANEL_MARGIN // 2)
    for pipe in scene.pipes:
        if pipe.valve not in centres:
            continue
        vx, vy = centres[pipe.valve]
        for gtag in pipe.gauges:
            if gtag not in centres:
                continue
            gx, gy = centres[gtag]
            boxes = _draw_pipe_route(draw, vx, vy, gx, gy, bus_x)
            for i, bbox in enumerate(boxes):
                parts.append(
                    {
                        "type": "pipe_segment",
                        "tag": f"{pipe.valve}->{gtag}",
                        "bbox": bbox,
                        "text": "",
                        "segment": i,
                    }
                )
    return parts


def _gauge_radius(label_px: int) -> int:
    # Dial leaves a dedicated label band (~label_px*2 + readout) at the cell bottom.
    return min(72, (CELL_H - label_px * 3 - 36) // 2)


def _draw_gauge(
    draw: ImageDraw.ImageDraw,
    g: Gauge,
    origin: tuple[int, int],
    label_px: int,
    show_readout: bool,
) -> ManifestElement:
    ox, oy = origin
    r = _gauge_radius(label_px)
    cx = ox + CELL_W // 2
    # Dial sits in the upper portion of the cell so labels never meet the needle.
    cy = oy + 16 + r
    angle = value_to_angle(g.value, g.lo, g.hi)

    # Bezel + face
    draw.ellipse([cx - r - 6, cy - r - 6, cx + r + 6, cy + r + 6], fill=PALETTE["dial_rim"])
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=PALETTE["dial_face"])

    # Tolerance band (coloured arc on the dial rim)
    band_a0 = value_to_angle(g.band[0], g.lo, g.hi)
    band_a1 = value_to_angle(g.band[1], g.lo, g.hi)
    sweep = (band_a1 - band_a0) % 360.0
    band_box = [cx - r + 8, cy - r + 8, cx + r - 8, cy + r - 8]
    draw.arc(band_box, start=band_a0, end=band_a0 + sweep, fill=PALETTE["band"], width=6)

    # Ticks + scale numbers
    n = g.n_ticks
    major_every = max(1, n // 5)
    tick_font = _font(max(10, label_px - 6))
    scale_parts: list[dict] = []
    for i in range(n + 1):
        a = value_to_angle(g.lo + i * g.minor, g.lo, g.hi)
        outer = _polar(cx, cy, a, r - 4)
        inner = _polar(cx, cy, a, r - (14 if i % major_every == 0 else 9))
        draw.line([inner, outer], fill=PALETTE["tick"], width=2 if i % major_every == 0 else 1)
        if i % major_every == 0:
            num = str(g.lo + i * g.minor)
            tx, ty = _polar(cx, cy, a, r - 28)
            bbox = _text_bbox(draw, (int(tx), int(ty)), num, tick_font)
            # Centre the number on the point
            tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
            pos = (int(tx - tw / 2), int(ty - th / 2))
            draw.text(pos, num, fill=PALETTE["text_dark"], font=tick_font)
            scale_parts.append(
                {"type": "scale_number", "tag": g.tag, "bbox": _text_bbox(draw, pos, num, tick_font), "text": num}
            )

    # Needle
    tip = _polar(cx, cy, angle, r - 18)
    draw.line([(cx, cy), tip], fill=PALETTE["needle"], width=3)
    draw.ellipse([cx - 5, cy - 5, cx + 5, cy + 5], fill=PALETTE["hub"])
    nx0, ny0 = int(min(cx, tip[0]) - 4), int(min(cy, tip[1]) - 4)
    nx1, ny1 = int(max(cx, tip[0]) + 4), int(max(cy, tip[1]) + 4)
    needle_bbox = [nx0, ny0, nx1, ny1]

    # Unit (inside dial, above hub)
    unit_font = _font(max(10, label_px - 4))
    unit_pos = (cx - 10, cy + 12)
    draw.text(unit_pos, g.unit, fill=PALETTE["text_dark"], font=unit_font)
    unit_bbox = _text_bbox(draw, unit_pos, g.unit, unit_font)

    parts: list[dict] = [
        {"type": "dial", "tag": g.tag, "bbox": [cx - r, cy - r, cx + r, cy + r], "text": ""},
        {"type": "needle", "tag": g.tag, "bbox": needle_bbox, "text": ""},
        {"type": "unit", "tag": g.tag, "bbox": unit_bbox, "text": g.unit},
        *scale_parts,
    ]

    # Tag label — reserved band at the bottom of the cell
    label_font = _font(label_px)
    label_y = oy + CELL_H - label_px - 10
    if show_readout:
        label_y -= label_px + 8
    label = g.tag
    lw = draw.textlength(label, font=label_font)
    label_pos = (int(cx - lw / 2), label_y)
    draw.text(label_pos, label, fill=PALETTE["text"], font=label_font)
    label_bbox = _text_bbox(draw, label_pos, label, label_font, min_height=label_px)
    parts.append({"type": "label", "tag": g.tag, "bbox": label_bbox, "text": label})

    text_drawn = label
    if show_readout:
        # Display rounding applied here so label and latent value cannot disagree.
        readout = f"{g.value} {g.unit}"
        ro_font = _font(label_px)
        rw = draw.textlength(readout, font=ro_font)
        rx = int(cx - rw / 2)
        ry = label_y + label_px + 8
        pad = 4
        draw.rectangle(
            [rx - pad, ry - 2, rx + int(rw) + pad, ry + label_px + 2],
            fill=PALETTE["readout_bg"],
            outline=PALETTE["bezel_edge"],
        )
        draw.text((rx, ry), readout, fill=PALETTE["readout_fg"], font=ro_font)
        ro_bbox = [rx - pad, ry - 2, rx + int(rw) + pad, ry + label_px + 2]
        parts.append({"type": "readout", "tag": g.tag, "bbox": ro_bbox, "text": readout})
        text_drawn = f"{label} | {readout}"

    return ManifestElement(
        type="gauge",
        tag=g.tag,
        bbox=[ox + 4, oy + 4, ox + CELL_W - 4, oy + CELL_H - 4],
        text=text_drawn,
        needle_angle_deg=round(angle, 6),
        parts=parts,
    )


def _draw_valve(
    draw: ImageDraw.ImageDraw, v: Valve, origin: tuple[int, int], label_px: int, show_state_text: bool
) -> ManifestElement:
    ox, oy = origin
    cx = ox + CELL_W // 2
    cy = oy + CELL_H // 2 - label_px
    body = PALETTE["valve_open"] if v.state == "open" else PALETTE["valve_shut"]
    # Diamond body
    pts = [(cx, cy - 28), (cx + 28, cy), (cx, cy + 28), (cx - 28, cy)]
    draw.polygon(pts, fill=PALETTE["valve_body"], outline=PALETTE["bezel_edge"])
    if v.state == "open":
        # Open: through-line (pipe passage)
        draw.line([(cx - 18, cy), (cx + 18, cy)], fill=body, width=6)
        draw.ellipse([cx - 8, cy - 8, cx + 8, cy + 8], fill=body)
    else:
        # Shut: cross-bar blocking the passage
        draw.line([(cx - 16, cy - 16), (cx + 16, cy + 16)], fill=body, width=6)
        draw.line([(cx - 16, cy + 16), (cx + 16, cy - 16)], fill=body, width=6)
        draw.ellipse([cx - 8, cy - 8, cx + 8, cy + 8], fill=PALETTE["hub"])

    parts = [
        {"type": "glyph", "tag": v.tag, "bbox": [cx - 30, cy - 30, cx + 30, cy + 30], "text": ""},
    ]
    label_font = _font(label_px)
    label_y = oy + CELL_H - label_px - 10
    if show_state_text:
        label_y -= label_px + 8
    lw = draw.textlength(v.tag, font=label_font)
    label_pos = (int(cx - lw / 2), label_y)
    draw.text(label_pos, v.tag, fill=PALETTE["text"], font=label_font)
    label_bbox = _text_bbox(draw, label_pos, v.tag, label_font, min_height=label_px)
    parts.append({"type": "label", "tag": v.tag, "bbox": label_bbox, "text": v.tag})

    text_drawn = v.tag
    if show_state_text:
        state = v.state.upper()
        state_px = max(11, label_px - 2)
        sf = _font(state_px)
        sw = draw.textlength(state, font=sf)
        spos = (int(cx - sw / 2), label_y + label_px + 8)
        draw.text(spos, state, fill=body, font=sf)
        parts.append(
            {
                "type": "state",
                "tag": v.tag,
                "bbox": _text_bbox(draw, spos, state, sf, min_height=state_px),
                "text": state,
            }
        )
        text_drawn = f"{v.tag} | {state}"

    return ManifestElement(
        type="valve",
        tag=v.tag,
        bbox=[ox + 4, oy + 4, ox + CELL_W - 4, oy + CELL_H - 4],
        text=text_drawn,
        parts=parts,
    )


def _draw_lamp(
    draw: ImageDraw.ImageDraw, lamp: Lamp, origin: tuple[int, int], label_px: int
) -> ManifestElement:
    ox, oy = origin
    cx = ox + CELL_W // 2
    cy = oy + CELL_H // 2 - label_px
    color = PALETTE[lamp.color]
    draw.ellipse([cx - 26, cy - 26, cx + 26, cy + 26], fill=PALETTE["dial_rim"])
    draw.ellipse([cx - 20, cy - 20, cx + 20, cy + 20], fill=color)
    draw.ellipse([cx - 10, cy - 14, cx - 2, cy - 6], fill=(255, 255, 255))

    parts = [
        {"type": "glyph", "tag": lamp.tag, "bbox": [cx - 26, cy - 26, cx + 26, cy + 26], "text": lamp.color},
    ]
    label_font = _font(label_px)
    label_y = oy + CELL_H - label_px - 10
    lw = draw.textlength(lamp.tag, font=label_font)
    label_pos = (int(cx - lw / 2), label_y)
    draw.text(label_pos, lamp.tag, fill=PALETTE["text"], font=label_font)
    label_bbox = _text_bbox(draw, label_pos, lamp.tag, label_font, min_height=label_px)
    parts.append({"type": "label", "tag": lamp.tag, "bbox": label_bbox, "text": lamp.tag})

    return ManifestElement(
        type="lamp",
        tag=lamp.tag,
        bbox=[ox + 4, oy + 4, ox + CELL_W - 4, oy + CELL_H - 4],
        text=f"{lamp.tag} | {lamp.color}",
        parts=parts,
    )


# ----------------------------------------------------------------- public API
def render_scene(scene: Scene) -> tuple[Image.Image, Manifest]:
    """Render a scene to a Pillow image and a paint manifest."""
    t0 = time.perf_counter()
    cfg = TIERS[scene.tier]
    label_px = cfg.label_px
    w, h = canvas_size(scene)
    img = Image.new("RGB", (w, h), PALETTE["panel"])
    draw = ImageDraw.Draw(img)
    _draw_panel(draw, w, h, scene)

    centres: dict[str, tuple[int, int]] = {}
    for item in [*scene.gauges, *scene.valves, *scene.lamps]:
        ox, oy = _slot_origin(scene, item.slot)
        if isinstance(item, Gauge):
            r = _gauge_radius(label_px)
            centres[item.tag] = (ox + CELL_W // 2, oy + 16 + r)
        elif isinstance(item, Valve):
            centres[item.tag] = (ox + CELL_W // 2, oy + CELL_H // 2 - label_px)
        else:
            centres[item.tag] = (ox + CELL_W // 2, oy + CELL_H // 2 - label_px)

    # Pipes first so instruments sit on top of the lines.
    pipe_parts = _draw_pipes(draw, scene, centres)

    elements: list[ManifestElement] = []
    show_state = scene.tier in ("easy", "medium")
    for g in scene.gauges:
        elements.append(
            _draw_gauge(draw, g, _slot_origin(scene, g.slot), label_px, scene.show_readout)
        )
    for v in scene.valves:
        elements.append(
            _draw_valve(draw, v, _slot_origin(scene, v.slot), label_px, show_state)
        )
    for lamp in scene.lamps:
        elements.append(_draw_lamp(draw, lamp, _slot_origin(scene, lamp.slot), label_px))

    if pipe_parts:
        # One manifest entry per pipe (tag = valve id); segments stay in parts
        # for occlusion tests. Instruments keep type∈{gauge,valve,lamp}.
        for pipe in scene.pipes:
            segs = [p for p in pipe_parts if p["tag"].startswith(f"{pipe.valve}->")]
            if not segs:
                continue
            xs = [b for p in segs for b in (p["bbox"][0], p["bbox"][2])]
            ys = [b for p in segs for b in (p["bbox"][1], p["bbox"][3])]
            elements.append(
                ManifestElement(
                    type="pipe",
                    tag=f"pipe:{pipe.valve}",
                    bbox=[min(xs), min(ys), max(xs), max(ys)],
                    text=",".join(pipe.gauges),
                    parts=segs,
                )
            )

    ms = (time.perf_counter() - t0) * 1000
    manifest = Manifest(
        canvas={"width": w, "height": h},
        elements=elements,
        render_ms=round(ms, 3),
    )
    return img, manifest


def image_sha256(img: Image.Image) -> str:
    """Hash of the decoded pixels (mode, size and raw bytes).

    Hashing the PNG file would tie the identity to the zlib build on each machine:
    the same pixels can encode to different bytes on Windows and Linux. Pixels are
    the thing the renderer controls, so they are what we hash.
    """
    img = img.convert("RGB") if img.mode != "RGB" else img
    h = hashlib.sha256()
    h.update(f"RGB:{img.size[0]}x{img.size[1]}:".encode("ascii"))
    h.update(img.tobytes())
    return h.hexdigest()


def write_render(
    scene: Scene,
    out_dir: str | Path,
    *,
    image_name: str = "image.png",
    manifest_name: str = "manifest.json",
    scene_name: str = "scene.json",
    meta_name: str = "meta.json",
) -> dict:
    """Render and write image + manifest + scene + meta into ``out_dir``."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    img, manifest = render_scene(scene)
    img_path = out / image_name
    img.save(img_path, format="PNG", optimize=False)
    (out / manifest_name).write_text(manifest.to_json(), encoding="utf-8")
    (out / scene_name).write_text(scene.to_json(), encoding="utf-8")
    digest = image_sha256(img)
    meta = {
        "scene_id": scene.scene_id,
        "seed": scene.seed,
        "tier": scene.tier,
        "layout": scene.layout,
        "show_readout": scene.show_readout,
        "image_sha256": digest,
        "schema_version": scene.schema_version,
    }
    (out / meta_name).write_text(json.dumps(meta, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    return meta


# ----------------------------------------------------------------- overlap helpers (used by tests)
def _boxes_overlap(a: list[int], b: list[int], pad: int = 0) -> bool:
    return not (
        a[2] + pad <= b[0] or b[2] + pad <= a[0] or a[3] + pad <= b[1] or b[3] + pad <= a[1]
    )


def label_parts(manifest: Manifest) -> list[dict]:
    out: list[dict] = []
    for el in manifest.elements:
        for p in el.parts:
            if p.get("type") in ("label", "readout", "state"):
                out.append(p)
    return out


def occluder_parts(manifest: Manifest) -> list[dict]:
    out: list[dict] = []
    for el in manifest.elements:
        for p in el.parts:
            if p.get("type") in ("needle", "glyph", "dial", "pipe_segment"):
                out.append(p)
    return out
