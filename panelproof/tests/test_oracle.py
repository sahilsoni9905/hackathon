"""Phase 3 — oracle answers from the scene graph."""

from __future__ import annotations

from panelproof.oracle import (
    count_lamps_color,
    count_shut_valves,
    format_reading,
    higher_gauge,
    neighbour_tag,
    out_of_band_tags,
    pipe_gauges_above_zero,
    read_gauge,
    recompute,
    tag_present,
)
from panelproof.scene import Gauge, Lamp, Pipe, Scene, Valve


def _hand_scene() -> Scene:
    """Minimal hand-built scene for golden oracle checks."""
    return Scene(
        scene_id="hand-0001",
        seed=1,
        tier="easy",
        layout="grid",
        show_readout=True,
        rows=2,
        cols=3,
        gauges=[
            Gauge("PT-101", "bar", 0, 10, 1, 5, 2, 6, [0, 0]),   # value 5, in band
            Gauge("PT-110", "bar", 0, 10, 1, 8, 1, 3, [0, 1]),   # value 8, out of band
            Gauge("LT-204", "%", 0, 100, 5, 0, 2, 8, [1, 0]),    # value 0, out of band
        ],
        valves=[
            Valve("FV-301", "shut", [0, 2]),
            Valve("FV-302", "open", [1, 2]),
        ],
        lamps=[
            Lamp("XL-401", "red", [1, 1]),
        ],
        pipes=[
            Pipe("FV-301", ["PT-101", "PT-110"]),
            Pipe("FV-302", ["LT-204"]),
        ],
    )


def test_golden_f1_read_gauge():
    sc = _hand_scene()
    r = read_gauge(sc, "PT-101")
    assert r == {"value": 5, "unit": "bar", "tag": "PT-101"}
    assert format_reading(5, "bar") == "5 bar"
    assert recompute("F1", sc, {"tag": "PT-101"}) == "5 bar"


def test_golden_f2_out_of_band():
    sc = _hand_scene()
    assert out_of_band_tags(sc) == ["LT-204", "PT-110"]
    assert recompute("F2", sc, {}) == ["LT-204", "PT-110"]


def test_golden_f3_counts():
    sc = _hand_scene()
    assert count_shut_valves(sc) == 1
    assert count_lamps_color(sc, "red") == 1
    assert count_lamps_color(sc, "green") == 0
    assert recompute("F3", sc, {"kind": "valves_shut"}) == 1
    assert recompute("F3", sc, {"kind": "lamps_color", "color": "red"}) == 1


def test_golden_f4_neighbour():
    sc = _hand_scene()
    # PT-101 at (0,0); right is PT-110 at (0,1)
    assert neighbour_tag(sc, "PT-101", "right") == "PT-110"
    assert neighbour_tag(sc, "PT-101", "left") is None
    assert recompute("F4", sc, {"tag": "PT-101", "direction": "right"}) == "PT-110"


def test_golden_f5_pipe_conditional():
    sc = _hand_scene()
    # FV-301 shut; PT-101=5 and PT-110=8 both > 0
    assert pipe_gauges_above_zero(sc, "FV-301") == ["PT-101", "PT-110"]
    assert recompute("F5", sc, {"valve": "FV-301"}) == ["PT-101", "PT-110"]


def test_golden_f6_near_miss():
    sc = _hand_scene()
    assert tag_present(sc, "PT-110") is True
    assert tag_present(sc, "PT-199") is False
    assert higher_gauge(sc, "PT-101", "PT-110") == "PT-110"
    assert higher_gauge(sc, "PT-110", "PT-101") == "PT-110"
    # Tie
    sc.gauges[1].value_ticks = 5  # PT-110 also 5
    assert higher_gauge(sc, "PT-101", "PT-110") is None
