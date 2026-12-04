"""Command line entry point: ``python -m panelproof.cli <cmd>``."""

from __future__ import annotations

import argparse
from pathlib import Path

from .config import MASTER_SEED, TIER_NAMES, derive_seed
from .package import generate_batch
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
    """Generate N full tasks (image + question + answer) or image-only preview."""
    out_root = Path(args.out)
    if args.images_only:
        out_root.mkdir(parents=True, exist_ok=True)
        tiers = list(TIER_NAMES)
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
            print(f"wrote {dest}  sha256={meta['image_sha256'][:16]}…  tier={tier}")
        print(f"gen: {args.n} image folder(s) → {out_root}")
        return 0

    start = args.index
    if args.seed is not None:
        # Fall back to image-only style seeding is not used for batch; index stream is canonical.
        print("note: --seed ignored for full task gen; use --index with the master-seed stream")
    written = generate_batch(args.n, out_root, master_seed=MASTER_SEED, start_index=start)
    families = sorted({m["family"] for m in written})
    for m in written:
        print(
            f"wrote {m['path']}  family={m['family']}  tier={m['tier']}  "
            f"sha256={m['image_sha256'][:16]}…"
        )
    print(f"gen: {len(written)} task(s) → {out_root}  families={families}")
    if args.n >= 6 and len(families) < 6:
        print("WARNING: not all six families present in this batch")
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="panelproof")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sc = sub.add_parser("scene", help="print a scene graph as JSON")
    sc.add_argument("--seed", type=int, default=None)
    sc.add_argument("--index", type=int, default=0)
    sc.add_argument("--tier", choices=TIER_NAMES, default="easy")
    sc.set_defaults(func=_cmd_scene)

    gn = sub.add_parser("gen", help="generate N task packages (image + question + answer)")
    gn.add_argument("--n", type=int, default=6)
    gn.add_argument("--index", type=int, default=0)
    gn.add_argument("--seed", type=int, default=None)
    gn.add_argument("--out", type=str, default="tasks/gen")
    gn.add_argument(
        "--images-only",
        action="store_true",
        help="Phase 2 mode: write images/manifests without questions",
    )
    gn.set_defaults(func=_cmd_gen)

    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
