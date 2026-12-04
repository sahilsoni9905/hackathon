"""Scene graph: the single source of truth, plus the seeded sampler.

All randomness flows from one ``random.Random(seed)`` created in
``generate_scene``; there is no global RNG use anywhere. All stored numbers are
integers (values are kept as minor-tick indices) so JSON is byte-stable.
"""

from __future__ import annotations

import hashlib
import json
import random
from dataclasses import asdict, dataclass, field

from .config import (
    GAUGE_KINDS,
    LAMP_COLORS,
    LAMP_PREFIX,
    SCHEMA_VERSION,
    TIERS,
    VALVE_PREFIX,
    TierConfig,
)

# Hundreds digit per tag prefix, so tags read like real plant tags.
_HUNDRED = {"PT": 1, "LT": 2, "FV": 3, "XL": 4, "TT": 5, "FT": 6}


# ----------------------------------------------------------------- data model
@dataclass
class Gauge:
    tag: str
    unit: str
    lo: int
    hi: int
    minor: int
    value_ticks: int       # reading, as an index of minor ticks above lo
    band_lo_ticks: int     # tolerance band, in minor-tick indices
    band_hi_ticks: int
    slot: list[int]        # [row, col]

    @property
    def n_ticks(self) -> int:
        return (self.hi - self.lo) // self.minor

    @property
    def value(self) -> int:
        return self.lo + self.value_ticks * self.minor

    @property
    def band(self) -> tuple[int, int]:
        return (self.lo + self.band_lo_ticks * self.minor,
                self.lo + self.band_hi_ticks * self.minor)

    @property
    def in_band(self) -> bool:
        return self.band_lo_ticks <= self.value_ticks <= self.band_hi_ticks


@dataclass
class Valve:
    tag: str
    state: str             # "open" | "shut"
    slot: list[int]


@dataclass
class Lamp:
    tag: str
    color: str             # one of LAMP_COLORS
    slot: list[int]


@dataclass
class Pipe:
    valve: str
    gauges: list[str]      # gauges downstream of the valve


@dataclass
class Scene:
    scene_id: str
    seed: int
    tier: str
    layout: str            # "grid" | "mimic"
    show_readout: bool
    rows: int
    cols: int
    gauges: list[Gauge] = field(default_factory=list)
    valves: list[Valve] = field(default_factory=list)
    lamps: list[Lamp] = field(default_factory=list)
    pipes: list[Pipe] = field(default_factory=list)
    schema_version: int = SCHEMA_VERSION

    # -- lookups
    def all_tags(self) -> list[str]:
        return ([g.tag for g in self.gauges] + [v.tag for v in self.valves]
                + [l.tag for l in self.lamps])

    def gauge(self, tag: str) -> Gauge:
        return next(g for g in self.gauges if g.tag == tag)

    def valve(self, tag: str) -> Valve:
        return next(v for v in self.valves if v.tag == tag)

    # -- serialization
    def to_dict(self) -> dict:
        return asdict(self)

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), sort_keys=True, indent=2) + "\n"

    def content_hash(self) -> str:
        """Hash of everything except identity fields (seed / scene_id)."""
        d = self.to_dict()
        d.pop("seed"), d.pop("scene_id")
        return hashlib.sha256(json.dumps(d, sort_keys=True).encode()).hexdigest()

    @staticmethod
    def from_dict(d: dict) -> "Scene":
        return Scene(
            scene_id=d["scene_id"], seed=d["seed"], tier=d["tier"], layout=d["layout"],
            show_readout=d["show_readout"], rows=d["rows"], cols=d["cols"],
            gauges=[Gauge(**g) for g in d["gauges"]],
            valves=[Valve(**v) for v in d["valves"]],
            lamps=[Lamp(**l) for l in d["lamps"]],
            pipes=[Pipe(**p) for p in d["pipes"]],
            schema_version=d["schema_version"],
        )

    @staticmethod
    def from_json(s: str) -> "Scene":
        return Scene.from_dict(json.loads(s))


# ------------------------------------------------------------------ tag logic
def _split(tag: str) -> tuple[str, str]:
    prefix, num = tag.split("-")
    return prefix, num


def is_near_miss(a: str, b: str) -> bool:
    """Same prefix and digits that differ by one digit or a permutation."""
    if a == b:
        return False
    pa, na = _split(a)
    pb, nb = _split(b)
    if pa != pb:
        return False
    if sorted(na) == sorted(nb):
        return True
    return sum(x != y for x, y in zip(na, nb)) == 1


def near_miss_pairs(tags: list[str]) -> list[tuple[str, str]]:
    return [(a, b) for i, a in enumerate(tags) for b in tags[i + 1:] if is_near_miss(a, b)]


def _fresh_tag(rng: random.Random, prefix: str, used: set[str], avoid_near: bool = True) -> str:
    h = _HUNDRED[prefix]
    for _ in range(500):
        tag = f"{prefix}-{h}{rng.randint(0, 9)}{rng.randint(0, 9)}"
        if tag in used:
            continue
        if avoid_near and any(is_near_miss(tag, u) for u in used):
            continue
        return tag
    raise RuntimeError(f"could not allocate a tag with prefix {prefix}")


def _twin_tag(tag: str) -> str:
    """PT-101 -> PT-110: swap the last two digits."""
    prefix, num = _split(tag)
    return f"{prefix}-{num[0]}{num[2]}{num[1]}"


# -------------------------------------------------------------------- sampler
def _make_gauge(rng: random.Random, tag: str, prefix: str, slot: list[int]) -> Gauge:
    unit, lo, hi, minor = rng.choice(GAUGE_KINDS[prefix])
    n = (hi - lo) // minor
    value_ticks = 0 if rng.random() < 0.15 else rng.randint(0, n)
    width = rng.randint(max(2, n // 5), max(3, n // 2))
    start = rng.randint(0, n - width)
    return Gauge(tag, unit, lo, hi, minor, value_ticks, start, start + width, slot)


def generate_scene(seed: int, tier: str) -> Scene:
    cfg: TierConfig = TIERS[tier]
    rng = random.Random(seed)

    n_g = rng.randint(*cfg.n_gauges)
    n_v = rng.randint(*cfg.n_valves)
    n_l = rng.randint(*cfg.n_lamps)
    n_pairs = rng.randint(*cfg.near_miss_pairs)
    layout = rng.choice(cfg.layouts)
    show_readout = rng.random() < cfg.readout_prob

    # grid slots: random distinct positions for every element
    slots = [[r, c] for r in range(cfg.grid_rows) for c in range(cfg.grid_cols)]
    rng.shuffle(slots)
    assert n_g + n_v + n_l <= len(slots), "tier grid too small"
    slot_iter = iter(slots)

    # gauge tags: planted near-miss twins first, then fresh non-confusable tags
    used: set[str] = set()
    gauges: list[Gauge] = []
    prefixes = sorted(GAUGE_KINDS)
    for _ in range(n_pairs):
        for _attempt in range(200):
            prefix = rng.choice(prefixes)
            base = _fresh_tag(rng, prefix, used)
            twin = _twin_tag(base)
            if (twin != base and twin not in used
                    and not any(is_near_miss(twin, u) for u in used)):
                break
        else:
            raise RuntimeError("could not plant a near-miss pair")
        for t in (base, twin):
            used.add(t)
            gauges.append(_make_gauge(rng, t, prefix, next(slot_iter)))
    while len(gauges) < n_g:
        prefix = rng.choice(prefixes)
        t = _fresh_tag(rng, prefix, used)
        used.add(t)
        gauges.append(_make_gauge(rng, t, prefix, next(slot_iter)))
    rng.shuffle(gauges)

    valves = []
    for _ in range(n_v):
        t = _fresh_tag(rng, VALVE_PREFIX, used)
        used.add(t)
        valves.append(Valve(t, rng.choice(("open", "shut")), next(slot_iter)))
    # Guarantee at least one shut valve so F5 (conditional piping) stays feasible.
    if valves and not any(v.state == "shut" for v in valves):
        valves[0] = Valve(valves[0].tag, "shut", valves[0].slot)

    lamps = []
    for _ in range(n_l):
        t = _fresh_tag(rng, LAMP_PREFIX, used)
        used.add(t)
        lamps.append(Lamp(t, rng.choice(LAMP_COLORS), next(slot_iter)))

    # pipes: each valve feeds 1-2 distinct gauges; a gauge hangs off at most one valve
    pool = [g.tag for g in gauges]
    rng.shuffle(pool)
    pipes = []
    for v in sorted(valves, key=lambda v: v.tag):
        k = min(rng.randint(1, 2), len(pool))
        pipes.append(Pipe(v.tag, sorted(pool[:k])))
        pool = pool[k:]

    return Scene(
        scene_id=f"{tier}-{seed:016x}", seed=seed, tier=tier, layout=layout,
        show_readout=show_readout, rows=cfg.grid_rows, cols=cfg.grid_cols,
        gauges=sorted(gauges, key=lambda g: g.tag), valves=sorted(valves, key=lambda v: v.tag),
        lamps=sorted(lamps, key=lambda l: l.tag), pipes=pipes,
    )


# ----------------------------------------------------------------- validation
def validate_scene(s: Scene) -> list[str]:
    """Return a list of schema/consistency errors (empty list = valid)."""
    errs: list[str] = []
    tags = s.all_tags()
    if len(tags) != len(set(tags)):
        errs.append("duplicate tags")
    for g in s.gauges:
        if g.minor <= 0 or (g.hi - g.lo) % g.minor:
            errs.append(f"{g.tag}: range not a multiple of minor tick")
            continue
        if not 0 <= g.value_ticks <= g.n_ticks:
            errs.append(f"{g.tag}: value outside range")
        if not (0 <= g.band_lo_ticks < g.band_hi_ticks <= g.n_ticks):
            errs.append(f"{g.tag}: tolerance band outside range")
        if (g.value - g.lo) % g.minor:
            errs.append(f"{g.tag}: value not on a minor-tick step")
    for v in s.valves:
        if v.state not in ("open", "shut"):
            errs.append(f"{v.tag}: bad state {v.state}")
    for l in s.lamps:
        if l.color not in LAMP_COLORS:
            errs.append(f"{l.tag}: bad colour {l.color}")
    gtags = {g.tag for g in s.gauges}
    vtags = {v.tag for v in s.valves}
    seen: set[str] = set()
    for p in s.pipes:
        if p.valve not in vtags:
            errs.append(f"pipe from unknown valve {p.valve}")
        for t in p.gauges:
            if t not in gtags:
                errs.append(f"pipe to unknown gauge {t}")
            if t in seen:
                errs.append(f"gauge {t} on more than one pipe")
            seen.add(t)
    slots = [tuple(x.slot) for x in [*s.gauges, *s.valves, *s.lamps]]
    if len(slots) != len(set(slots)):
        errs.append("grid slot collision")
    for r, c in slots:
        if not (0 <= r < s.rows and 0 <= c < s.cols):
            errs.append(f"slot ({r},{c}) outside grid")
    return errs
