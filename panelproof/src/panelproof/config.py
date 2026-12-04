"""Master seed, tier configurations and thresholds. No randomness lives here."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

MASTER_SEED = 20261203
SCHEMA_VERSION = 1


@dataclass(frozen=True)
class TierConfig:
    name: str
    n_gauges: tuple[int, int]      # inclusive (min, max)
    n_valves: tuple[int, int]
    n_lamps: tuple[int, int]
    near_miss_pairs: tuple[int, int]  # planted confusable gauge-tag pairs
    grid_rows: int
    grid_cols: int
    label_px: int                  # minimum label text height in pixels
    layouts: tuple[str, ...]       # structural layout choices
    readout_prob: float            # probability digital readout is painted


TIERS: dict[str, TierConfig] = {
    "easy": TierConfig("easy", (3, 4), (1, 2), (2, 2), (0, 0), 2, 4, 22, ("grid",), 1.0),
    "medium": TierConfig("medium", (5, 6), (2, 3), (2, 3), (1, 1), 3, 4, 18, ("grid", "mimic"), 1.0),
    "hard": TierConfig("hard", (7, 9), (3, 4), (3, 4), (2, 3), 4, 5, 14, ("mimic",), 0.5),
}
TIER_NAMES = tuple(TIERS)

# Gauge kinds: tag prefix -> variants (unit, lo, hi, minor_tick)
GAUGE_KINDS: dict[str, list[tuple[str, int, int, int]]] = {
    "PT": [("bar", 0, 10, 1), ("bar", 0, 16, 1), ("bar", 0, 25, 1)],
    "LT": [("%", 0, 100, 5)],
    "TT": [("degC", 0, 150, 5), ("degC", 0, 200, 10)],
    "FT": [("m3/h", 0, 60, 2), ("m3/h", 0, 100, 5)],
}
VALVE_PREFIX = "FV"
LAMP_PREFIX = "XL"
LAMP_COLORS = ("green", "amber", "red")

# Gauge readings are accepted within this many minor ticks (decision D4).
ANSWER_TOLERANCE_TICKS = 0

# Canvas / dial geometry (Pillow angles: 0 = 3 o'clock, clockwise positive).
# Needle travels 270° clockwise from lower-left (min) through the top to lower-right (max).
DIAL_START_DEG = 135.0
DIAL_SWEEP_DEG = 270.0
CELL_W = 220
CELL_H = 260
PANEL_MARGIN = 28
PANEL_HEADER = 40
RENDER_BUDGET_S = 1.0


def derive_seed(master: int, index: int) -> int:
    """Deterministic per-scene seed from a master seed and an index."""
    h = hashlib.sha256(f"{master}:{index}".encode()).digest()
    return int.from_bytes(h[:8], "big")
