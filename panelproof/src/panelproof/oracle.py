"""Oracle answers — computed from the scene graph only. Never from pixels or models."""

from __future__ import annotations

from typing import Any

from .config import LAMP_COLORS
from .scene import Scene, _twin_tag, near_miss_pairs

DIRECTIONS = ("right", "left", "above", "below")
_DELTA = {"right": (0, 1), "left": (0, -1), "above": (-1, 0), "below": (1, 0)}


def twin_tag(tag: str) -> str:
    """Public alias for the planted near-miss twin transform."""
    return _twin_tag(tag)


def instruments_by_slot(scene: Scene) -> dict[tuple[int, int], str]:
    out: dict[tuple[int, int], str] = {}
    for item in [*scene.gauges, *scene.valves, *scene.lamps]:
        out[tuple(item.slot)] = item.tag
    return out


def read_gauge(scene: Scene, tag: str) -> dict[str, Any]:
    g = scene.gauge(tag)
    return {"value": g.value, "unit": g.unit, "tag": tag}


def format_reading(value: int, unit: str) -> str:
    return f"{value} {unit}"


def out_of_band_tags(scene: Scene) -> list[str]:
    return sorted(g.tag for g in scene.gauges if not g.in_band)


def count_shut_valves(scene: Scene) -> int:
    return sum(1 for v in scene.valves if v.state == "shut")


def count_lamps_color(scene: Scene, color: str) -> int:
    if color not in LAMP_COLORS:
        raise ValueError(f"unknown lamp colour {color}")
    return sum(1 for lamp in scene.lamps if lamp.color == color)


def neighbour_tag(scene: Scene, tag: str, direction: str) -> str | None:
    """Return the unique instrument directly in ``direction``, else None."""
    if direction not in _DELTA:
        raise ValueError(direction)
    by_slot = instruments_by_slot(scene)
    # locate the anchor
    anchor = None
    for item in [*scene.gauges, *scene.valves, *scene.lamps]:
        if item.tag == tag:
            anchor = tuple(item.slot)
            break
    if anchor is None:
        return None
    dr, dc = _DELTA[direction]
    target = (anchor[0] + dr, anchor[1] + dc)
    return by_slot.get(target)


def pipe_gauges_above_zero(scene: Scene, valve_tag: str) -> list[str]:
    pipe = next((p for p in scene.pipes if p.valve == valve_tag), None)
    if pipe is None:
        return []
    return sorted(t for t in pipe.gauges if scene.gauge(t).value > 0)


def tag_present(scene: Scene, tag: str) -> bool:
    return tag in scene.all_tags()


def higher_gauge(scene: Scene, tag_a: str, tag_b: str) -> str | None:
    """Which of two gauges reads higher; None on missing tags or a tie."""
    try:
        a = scene.gauge(tag_a)
        b = scene.gauge(tag_b)
    except StopIteration:
        return None
    if a.value == b.value:
        return None
    return tag_a if a.value > b.value else tag_b


def answer_equals(family: str, expected: Any, candidate: Any) -> bool:
    """Type-aware equality for uniqueness checks."""
    if family in ("F2", "F5"):
        return sorted(expected) == sorted(candidate)
    if family == "F1":
        if isinstance(expected, dict) and isinstance(candidate, dict):
            return expected["value"] == candidate["value"] and expected["unit"] == candidate["unit"]
        return expected == candidate
    return expected == candidate


def recompute(family: str, scene: Scene, params: dict[str, Any]) -> Any:
    """Re-run the oracle for a family given the same params used at question time."""
    if family == "F1":
        r = read_gauge(scene, params["tag"])
        return format_reading(r["value"], r["unit"])
    if family == "F2":
        return out_of_band_tags(scene)
    if family == "F3":
        if params["kind"] == "valves_shut":
            return count_shut_valves(scene)
        return count_lamps_color(scene, params["color"])
    if family == "F4":
        return neighbour_tag(scene, params["tag"], params["direction"])
    if family == "F5":
        return pipe_gauges_above_zero(scene, params["valve"])
    if family == "F6":
        if params["kind"] == "presence":
            return "yes" if tag_present(scene, params["query_tag"]) else "no"
        return higher_gauge(scene, params["tag_a"], params["tag_b"])
    raise ValueError(f"unknown family {family}")


def near_miss_gauge_pairs(scene: Scene) -> list[tuple[str, str]]:
    return near_miss_pairs([g.tag for g in scene.gauges])
