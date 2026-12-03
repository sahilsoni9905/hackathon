import json
import subprocess
import sys
from pathlib import Path

import pytest

from panelproof.config import MASTER_SEED, TIER_NAMES, TIERS, derive_seed
from panelproof.scene import Scene, generate_scene, near_miss_pairs, validate_scene

N = 1000
SRC = str(Path(__file__).resolve().parents[1] / "src")


def seeds(n=N):
    return [derive_seed(MASTER_SEED, i) for i in range(n)]


@pytest.mark.parametrize("tier", TIER_NAMES)
def test_same_seed_identical_json(tier):
    for s in seeds(50):
        assert generate_scene(s, tier).to_json() == generate_scene(s, tier).to_json()


def test_same_seed_identical_across_processes():
    code = ("from panelproof.scene import generate_scene;"
            "import sys;sys.stdout.write(''.join(generate_scene(%d,t).to_json() for t in ('easy','medium','hard')))")
    seed = derive_seed(MASTER_SEED, 7)
    outs = [subprocess.run([sys.executable, "-c", code % seed], capture_output=True, text=True,
                           env={"PYTHONPATH": SRC, "PYTHONHASHSEED": h, "SYSTEMROOT": r"C:\Windows"}).stdout
            for h in ("1", "2")]
    assert outs[0] and outs[0] == outs[1]
    local = "".join(generate_scene(seed, t).to_json() for t in ("easy", "medium", "hard"))
    assert outs[0] == local


@pytest.mark.parametrize("tier", TIER_NAMES)
def test_no_duplicate_scenes_over_1000_seeds(tier):
    hashes = {generate_scene(s, tier).content_hash() for s in seeds()}
    assert len(hashes) == N


@pytest.mark.parametrize("tier", TIER_NAMES)
def test_schema_valid_over_1000_seeds(tier):
    for s in seeds():
        scene = generate_scene(s, tier)
        assert validate_scene(scene) == [], (tier, s)


def _avg(tier, fn):
    sc = [generate_scene(s, tier) for s in seeds(300)]
    return sum(fn(x) for x in sc) / len(sc)


def test_tier_behaviour():
    count = lambda sc: len(sc.gauges) + len(sc.valves) + len(sc.lamps)
    nm = lambda sc: len(near_miss_pairs([g.tag for g in sc.gauges]))
    c = {t: _avg(t, count) for t in TIER_NAMES}
    n = {t: _avg(t, nm) for t in TIER_NAMES}
    assert c["easy"] < c["medium"] < c["hard"]
    assert n["easy"] < n["medium"] < n["hard"]
    assert n["easy"] == 0


@pytest.mark.parametrize("tier", TIER_NAMES)
def test_tier_config_respected(tier):
    cfg = TIERS[tier]
    for s in seeds(200):
        sc = generate_scene(s, tier)
        assert cfg.n_gauges[0] <= len(sc.gauges) <= cfg.n_gauges[1]
        assert cfg.n_valves[0] <= len(sc.valves) <= cfg.n_valves[1]
        assert cfg.n_lamps[0] <= len(sc.lamps) <= cfg.n_lamps[1]
        assert sc.layout in cfg.layouts


def test_planted_pairs_always_present():
    for tier in TIER_NAMES:
        lo = TIERS[tier].near_miss_pairs[0]
        for s in seeds(300):
            sc = generate_scene(s, tier)
            assert len(near_miss_pairs([g.tag for g in sc.gauges])) >= lo


@pytest.mark.parametrize("tier", TIER_NAMES)
def test_grid_slots_never_collide(tier):
    for s in seeds():
        sc = generate_scene(s, tier)
        slots = [tuple(x.slot) for x in [*sc.gauges, *sc.valves, *sc.lamps]]
        assert len(slots) == len(set(slots))


@pytest.mark.parametrize("tier", TIER_NAMES)
def test_round_trip(tier):
    for s in seeds(200):
        sc = generate_scene(s, tier)
        assert Scene.from_json(sc.to_json()) == sc
        assert Scene.from_dict(json.loads(sc.to_json())).to_json() == sc.to_json()


def test_validator_catches_defects():
    sc = generate_scene(seeds(1)[0], "medium")
    sc.gauges[0].value_ticks = sc.gauges[0].n_ticks + 1
    assert validate_scene(sc)
    sc = generate_scene(seeds(1)[0], "medium")
    sc.pipes[0].gauges.append("ZZ-999")
    assert validate_scene(sc)
    sc = generate_scene(seeds(1)[0], "medium")
    sc.gauges[1].slot = list(sc.gauges[0].slot)
    assert validate_scene(sc)
