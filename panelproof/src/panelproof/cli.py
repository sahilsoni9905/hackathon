"""Command line entry point: ``python -m panelproof.cli scene --seed 42 --tier hard``."""

from __future__ import annotations

import argparse

from .config import MASTER_SEED, TIER_NAMES, derive_seed
from .scene import generate_scene, validate_scene


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="panelproof")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sc = sub.add_parser("scene", help="print a scene graph as JSON")
    sc.add_argument("--seed", type=int, default=None, help="scene seed (default: derived from master seed)")
    sc.add_argument("--index", type=int, default=0, help="index used with the master seed")
    sc.add_argument("--tier", choices=TIER_NAMES, default="easy")
    args = ap.parse_args(argv)

    if args.cmd == "scene":
        seed = args.seed if args.seed is not None else derive_seed(MASTER_SEED, args.index)
        scene = generate_scene(seed, args.tier)
        errs = validate_scene(scene)
        print(scene.to_json(), end="")
        if errs:
            print("INVALID:", errs)
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
