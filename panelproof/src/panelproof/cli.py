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
        print(f"gen: {args.n} image folder(s) -> {out_root}")
        return 0

    start = args.index
    if args.seed is not None:
        print("note: --seed ignored for full task gen; use --index with the master-seed stream")
    written = generate_batch(args.n, out_root, master_seed=MASTER_SEED, start_index=start)
    families = sorted({m["family"] for m in written})
    for m in written:
        print(
            f"wrote {m['path']}  family={m['family']}  tier={m['tier']}  "
            f"sha256={m['image_sha256'][:16]}…"
        )
    print(f"gen: {len(written)} task(s) -> {out_root}  families={families}")
    if args.n >= 6 and len(families) < 6:
        print("WARNING: not all six families present in this batch")
        return 1
    return 0


def _cmd_scale(args: argparse.Namespace) -> int:
    """Generate the quota-balanced task set, reports, and sample pack."""
    from .scale import generate_scale

    summary = generate_scale(
        args.out,
        master_seed=MASTER_SEED,
        sample_root=args.sample,
        evidence_dir=args.evidence,
        write=True,
        do_validate=not args.skip_validate,
    )
    print(
        f"scale: {summary['tasks_total']} tasks, "
        f"drop_rate={summary['drop_rate']:.1%}, "
        f"elapsed={summary['elapsed_s']:.1f}s, "
        f"phash_min={summary['phash_min_distance']}"
    )
    tiers = summary["tier_counts"]
    families = summary["family_counts"]
    print(f"scale: tiers={tiers}")
    print(f"scale: families={families}")
    val = summary.get("validation")
    if val:
        print(
            f"validate: {val['tasks_passed']}/{summary['tasks_total']} passed, "
            f"{val['tasks_dropped']} dropped, "
            f"mutation_kill_rate={val['mutation_kill_rate']:.2%}"
        )
    if summary["sample_pack"]:
        print(f"scale: sample pack {len(summary['sample_pack'])} -> {args.sample}")
    print(f"evidence -> {args.evidence}")
    if summary["problems"]:
        print("scale: PROBLEMS")
        for p in summary["problems"]:
            print(f"  - {p}")
        return 1
    print("scale: GREEN")
    if val and val["tasks_dropped"] == 0 and val["mutation_kill_rate"] >= 0.95:
        print("validate: GREEN")
    return 0


def _cmd_validate(args: argparse.Namespace) -> int:
    from .validate import validate_batch

    summary = validate_batch(args.tasks, evidence_dir=args.evidence)
    total = summary["tasks_total"]
    passed = summary["tasks_passed"]
    dropped = summary["tasks_dropped"]
    kill = summary["mutation_kill_rate"]
    print(
        f"validate: {passed}/{total} passed, {dropped} dropped, "
        f"mutation_kill_rate={kill:.2%}"
    )
    print(f"evidence -> {summary['evidence_dir']}")
    if dropped:
        print("DROP LOG:")
        for d in summary["drop_log"]:
            print(f"  - {d['path']}: {d['reason']}")
    if total == 0:
        print("validate: FAIL (no tasks)")
        return 1
    if passed == total and kill >= 0.95:
        print("validate: GREEN")
        return 0
    if passed == total:
        print(f"validate: PASS with kill_rate below 95% ({kill:.2%})")
        return 0
    print("validate: RED")
    return 1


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
    gn.add_argument("--images-only", action="store_true")
    gn.set_defaults(func=_cmd_gen)

    sca = sub.add_parser("scale", help="generate the 240-task set, variation report, and sample pack")
    sca.add_argument("--out", type=str, default="tasks/full")
    sca.add_argument("--sample", type=str, default="tasks/sample_pack")
    sca.add_argument("--evidence", type=str, default="evidence")
    sca.add_argument("--skip-validate", action="store_true")
    sca.set_defaults(func=_cmd_scale)

    va = sub.add_parser("validate", help="run validation suite V1–V8 on a task directory")
    va.add_argument("--tasks", type=str, default="tasks/gen", help="directory of task folders")
    va.add_argument(
        "--evidence",
        type=str,
        default="evidence",
        help="directory for validation_report.json/.md and drop_log.json",
    )
    va.set_defaults(func=_cmd_validate)

    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
