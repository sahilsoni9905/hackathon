"""Command line entry point: ``python -m panelproof.cli <cmd>``."""

from __future__ import annotations

import argparse
from pathlib import Path

from .config import MASTER_SEED, TIER_NAMES, derive_seed
from .render import write_render
from .scene import generate_scene, validate_scene


def _cmd_scene(args: argparse.Namespace) -> int:
    seed = args.seed if args.seed is not None else derive_seed(MASTER_SEED, args.index)
    scene = generate_scene(seed, args.tier)
    errs = validate_scene(scene)
    print(scene.to_json(), end="")
    if errs:
        print("INVALID:", errs)
        return 1
    return 0


def _cmd_gen(args: argparse.Namespace) -> int:
    """Render N panel images + manifests (Phase 2 exit gate)."""
    out_root = Path(args.out)
    out_root.mkdir(parents=True, exist_ok=True)
    tiers = list(TIER_NAMES)
    written: list[str] = []
    for i in range(args.n):
        tier = tiers[i % len(tiers)]
        seed = (args.seed + i) if args.seed is not None else derive_seed(MASTER_SEED, args.index + i)
        scene = generate_scene(seed, tier)
        errs = validate_scene(scene)
        if errs:
            print(f"INVALID scene {tier}/{seed}: {errs}")
            return 1
        dest = out_root / f"{i:03d}_{scene.scene_id}"
        meta = write_render(scene, dest)
        written.append(str(dest))
        print(f"wrote {dest}  sha256={meta['image_sha256'][:16]}…  tier={tier}")
    print(f"gen: {len(written)} task folder(s) → {out_root}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="panelproof")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sc = sub.add_parser("scene", help="print a scene graph as JSON")
    sc.add_argument("--seed", type=int, default=None, help="scene seed (default: derived from master seed)")
    sc.add_argument("--index", type=int, default=0, help="index used with the master seed")
    sc.add_argument("--tier", choices=TIER_NAMES, default="easy")
    sc.set_defaults(func=_cmd_scene)

    gn = sub.add_parser("gen", help="render N panel images with manifests")
    gn.add_argument("--n", type=int, default=6, help="number of panels to render")
    gn.add_argument("--index", type=int, default=0, help="starting index into the master-seed stream")
    gn.add_argument("--seed", type=int, default=None, help="fix seed (if set, used only for the first panel)")
    gn.add_argument("--out", type=str, default="tasks/preview", help="output directory")
    gn.set_defaults(func=_cmd_gen)

    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
