"""Mutation engine for validation check V6.

Family-targeted one-field mutations. A mutation is a *kill* if the oracle
answer for the same question params changes, or if the mutated scene fails
schema validation (rejected).
"""

from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import Any

from .oracle import higher_gauge, recompute
from .scene import Scene, validate_scene


@dataclass
class MutationResult:
    name: str
    killed: bool
    reason: str
    before: Any
    after: Any


def _answers_differ(family: str, a: Any, b: Any) -> bool:
    if family in ("F2", "F5"):
        return sorted(a or []) != sorted(b or [])
    return a != b


def _cross_band(g) -> bool:
    if g.in_band:
        if g.band_hi_ticks < g.n_ticks:
            g.value_ticks = g.band_hi_ticks + 1
            return True
        if g.band_lo_ticks > 0:
            g.value_ticks = g.band_lo_ticks - 1
            return True
        # Band spans full range — nudge value instead.
        g.value_ticks = 0 if g.value_ticks != 0 else g.n_ticks
        return True
    mid = (g.band_lo_ticks + g.band_hi_ticks) // 2
    if mid != g.value_ticks:
        g.value_ticks = mid
        return True
    g.value_ticks = 0 if g.value_ticks != 0 else g.n_ticks
    return True


def _mutants_for(scene: Scene, family: str, params: dict[str, Any]) -> list[tuple[str, Scene]]:
    """Build mutants that should affect this family's oracle answer."""
    out: list[tuple[str, Scene]] = []

    if family == "F1":
        sc = copy.deepcopy(scene)
        g = sc.gauge(params["tag"])
        # Change reading by at least one minor tick.
        g.value_ticks = 0 if g.value_ticks != 0 else min(1, g.n_ticks)
        out.append(("f1_value_shift", sc))
        sc2 = copy.deepcopy(scene)
        g2 = sc2.gauge(params["tag"])
        _cross_band(g2)
        out.append(("f1_cross_band", sc2))

    elif family == "F2":
        sc = copy.deepcopy(scene)
        # Flip the first out-of-band gauge into band, or first in-band out.
        moved = False
        for g in sc.gauges:
            if not g.in_band:
                mid = (g.band_lo_ticks + g.band_hi_ticks) // 2
                g.value_ticks = mid
                moved = True
                break
        if not moved:
            for g in sc.gauges:
                if _cross_band(g):
                    moved = True
                    break
        if moved:
            out.append(("f2_band_membership", sc))

    elif family == "F3":
        if params.get("kind") == "valves_shut" and scene.valves:
            sc = copy.deepcopy(scene)
            sc.valves[0].state = "open" if sc.valves[0].state == "shut" else "shut"
            out.append(("f3_flip_valve", sc))
            if len(sc.valves) > 1:
                sc2 = copy.deepcopy(scene)
                sc2.valves[1].state = "open" if sc2.valves[1].state == "shut" else "shut"
                out.append(("f3_flip_valve_2", sc2))
        elif params.get("kind") == "lamps_color" and scene.lamps:
            sc = copy.deepcopy(scene)
            color = params["color"]
            # Change a lamp toward/away from the counted colour.
            lamp = sc.lamps[0]
            if lamp.color == color:
                lamp.color = next(c for c in ("green", "amber", "red") if c != color)
            else:
                lamp.color = color
            out.append(("f3_lamp_color", sc))
            if len(sc.lamps) > 1:
                sc2 = copy.deepcopy(scene)
                sc2.lamps[1].color = color if sc2.lamps[1].color != color else next(
                    c for c in ("green", "amber", "red") if c != color
                )
                out.append(("f3_lamp_color_2", sc2))

    elif family == "F4":
        from .oracle import neighbour_tag

        nb = neighbour_tag(scene, params["tag"], params["direction"])
        if nb:
            sc = copy.deepcopy(scene)
            for item in [*sc.gauges, *sc.valves, *sc.lamps]:
                if item.tag == nb:
                    item.tag = "ZZ-999"
                    break
            out.append(("f4_rename_neighbour", sc))
            others = [
                item
                for item in [*scene.gauges, *scene.valves, *scene.lamps]
                if item.tag not in (nb, params["tag"])
            ]
            if others:
                sc2 = copy.deepcopy(scene)
                donor_tag = others[0].tag
                for item in [*sc2.gauges, *sc2.valves, *sc2.lamps]:
                    if item.tag == nb:
                        item.tag = "__TMP__"
                    elif item.tag == donor_tag:
                        item.tag = nb
                for item in [*sc2.gauges, *sc2.valves, *sc2.lamps]:
                    if item.tag == "__TMP__":
                        item.tag = donor_tag
                out.append(("f4_swap_with_neighbour", sc2))

    elif family == "F5":
        valve = params["valve"]
        sc = copy.deepcopy(scene)
        # Zero-out all above-zero gauges on the pipe → empty set / different set.
        pipe = next(p for p in sc.pipes if p.valve == valve)
        for t in pipe.gauges:
            g = sc.gauge(t)
            if g.value_ticks != 0:
                g.value_ticks = 0
        out.append(("f5_zero_pipe_gauges", sc))
        sc2 = copy.deepcopy(scene)
        pipe2 = next(p for p in sc2.pipes if p.valve == valve)
        # Drop exactly one currently-above-zero gauge to zero → shrinks the set.
        for t in pipe2.gauges:
            g = sc2.gauge(t)
            if g.value_ticks > 0:
                g.value_ticks = 0
                out.append(("f5_drop_one_above_zero", sc2))
                break

    elif family == "F6":
        if params.get("kind") == "presence":
            query = params["query_tag"]
            sc = copy.deepcopy(scene)
            tags = set(sc.all_tags())
            if query in tags:
                # Remove by renaming the matching gauge/valve/lamp
                for items in (sc.gauges, sc.valves, sc.lamps):
                    for item in items:
                        if item.tag == query:
                            item.tag = query[:-1] + ("0" if query[-1] != "0" else "1")
                            out.append(("f6_remove_query_tag", sc))
                            break
            else:
                # Plant the query tag onto a gauge
                if sc.gauges:
                    sc.gauges[0].tag = query
                    out.append(("f6_plant_query_tag", sc))
        else:
            # Compare engineering values, not tick indices. A near-miss pair can
            # use two different minor steps (for example 5 degC and 10 degC), so
            # swapping tick indices can leave the same gauge ahead.
            a, b = params["tag_a"], params["tag_b"]
            winner = higher_gauge(scene, a, b)
            if winner in (a, b):
                loser = b if winner == a else a
                sc = copy.deepcopy(scene)
                sc.gauge(winner).value_ticks = 0
                sc.gauge(loser).value_ticks = sc.gauge(loser).n_ticks
                out.append(("f6_flip_higher", sc))
            sc2 = copy.deepcopy(scene)
            sc2.gauge(a).value_ticks = 0
            sc2.gauge(b).value_ticks = 0
            out.append(("f6_force_tie", sc2))

    return out


def apply_mutations(
    scene: Scene,
    family: str,
    params: dict[str, Any],
    answer: Any,
) -> list[MutationResult]:
    results: list[MutationResult] = []
    mutants = _mutants_for(scene, family, params)
    if not mutants:
        results.append(MutationResult("none", True, "mutator_inapplicable", answer, None))
        return results
    for name, mutated in mutants:
        errs = validate_scene(mutated)
        if errs:
            results.append(MutationResult(name, True, f"rejected:{errs[0]}", answer, None))
            continue
        try:
            after = recompute(family, mutated, params)
        except Exception as exc:  # noqa: BLE001
            results.append(MutationResult(name, True, f"oracle_error:{exc}", answer, None))
            continue
        # F6 force_tie may yield None from higher_gauge — treat as kill
        if after is None:
            results.append(MutationResult(name, True, "oracle_none", answer, None))
            continue
        killed = _answers_differ(family, answer, after)
        results.append(
            MutationResult(
                name,
                killed,
                "answer_changed" if killed else "survivor",
                answer,
                after,
            )
        )
    return results


def kill_rate(results: list[MutationResult]) -> float:
    applicable = [r for r in results if r.reason != "mutator_inapplicable"]
    if not applicable:
        return 1.0
    return sum(1 for r in applicable if r.killed) / len(applicable)
