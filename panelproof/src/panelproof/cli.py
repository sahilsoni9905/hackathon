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


def _cmd_eval(args: argparse.Namespace) -> int:
    """Run one model (or a baseline) over the task set. Shows the cost estimate first."""
    from .evaluate import (
        LIVE_CALL_CONFIRM_THRESHOLD,
        CacheMiss,
        ProviderConfigError,
        ReplyCache,
        estimate,
        load_human_answers,
        load_tasks,
        make_provider,
        run_eval,
        stratified_order,
    )

    all_tasks = load_tasks(args.tasks)
    human = None
    tasks = all_tasks
    if args.provider == "human":
        if not Path(args.human).is_file():
            print(f"eval: no human answer sheet at {args.human}; run `panelproof human-template` first")
            return 2
        human = load_human_answers(args.human)
        tasks = [t for t in all_tasks if t.folder in human]
        if not tasks:
            print(f"eval: no human answers filled in {args.human} yet; answer the sheet first")
            return 2
    try:
        provider = make_provider(args.provider, all_tasks=all_tasks, human_answers=human, use_image=not args.no_image)
    except ProviderConfigError as exc:
        print(f"eval: {exc}")
        return 2

    ordered = stratified_order(tasks)
    if args.limit:
        ordered = ordered[: args.limit]
    est = estimate(ordered, provider, ReplyCache(args.cache), price_in=args.price_in, price_out=args.price_out)
    print(f"eval: {provider.spec} on {est['tasks']} tasks - live calls {est['live_calls']}, cache hits {est['cache_hits']}")
    if provider.remote:
        print(f"eval: estimated input tokens {est['input_tokens_est']:,}, output tokens {est['output_tokens_est']:,}")
        cost = est["cost_usd_est"]
        if cost is None:
            print("eval: estimated cost unknown (pass --price-in and --price-out per 1M tokens)")
        else:
            print(f"eval: estimated cost ${cost:.2f}")
        if est["live_calls"] > LIVE_CALL_CONFIRM_THRESHOLD and not args.yes:
            print(f"eval: {est['live_calls']} live calls exceed {LIVE_CALL_CONFIRM_THRESHOLD}; re-run with --yes to confirm")
            return 3

    try:
        result = run_eval(provider, ordered, cache_dir=args.cache, out_dir=args.out, cache_only=args.cache_only)
    except CacheMiss as exc:
        print(f"eval: {exc}")
        return 4
    o = result["meta"]["summary"]
    st = result["meta"]["stats"]
    acc = "n/a" if o["accuracy"] is None else f"{o['accuracy'] * 100:.1f}%"
    print(
        f"eval: {provider.spec}: scored {o['scored']}/{o['tasks']}, accuracy {acc}, "
        f"95% CI {o['ci95'][0]}-{o['ci95'][1]}"
    )
    print(f"eval: statuses {o['statuses']}")
    print(f"eval: api_calls {st['api_calls']}, cache_hits {st['cache_hits']}, failed_calls {st['failed_calls']}")
    print(f"eval: run -> {result['run_dir']}")
    return 0


def _cmd_human_template(args: argparse.Namespace) -> int:
    from .evaluate import load_tasks, write_human_sheet

    tasks = load_tasks(args.tasks)
    folders = write_human_sheet(tasks, answers_path=args.answers, sheet_path=args.sheet, n=args.n)
    print(f"human-template: {len(folders)} tasks -> {args.answers} and {args.sheet}")
    return 0


def _cmd_report(args: argparse.Namespace) -> int:
    from .report import build_report

    out = build_report(args.runs, args.evidence, args.tasks)
    print(f"report: {len(out['runs'])} run(s), gallery {len(out['gallery'])} example(s)")
    for r in out["runs"]:
        o = r["overall"]
        acc = "n/a" if o["accuracy"] is None else f"{o['accuracy'] * 100:.1f}%"
        print(f"report: {r['spec']}: scored {o['scored']}/{o['tasks']}, accuracy {acc}")
    print(f"report: scorecard -> {args.evidence}/scorecard.md")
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


def _cmd_repro(args: argparse.Namespace) -> int:
    """Regenerate the full set from the master seed in a temp folder and compare hashes with the committed set."""
    import json
    import tempfile

    from .scale import generate_scale

    committed = Path(args.tasks)
    folders = sorted(p for p in committed.iterdir() if p.is_dir())
    if not folders:
        print(f"repro: no committed tasks under {committed}")
        return 1
    want_img = [json.loads((p / "meta.json").read_text(encoding="utf-8"))["image_sha256"] for p in folders]
    want_q = [json.loads((p / "meta.json").read_text(encoding="utf-8"))["question_sha256"] for p in folders]
    with tempfile.TemporaryDirectory() as tmp:
        summary = generate_scale(Path(tmp) / "full", master_seed=MASTER_SEED, write=True, do_validate=False)
    got_img, got_q = summary["task_hashes"], summary["question_hashes"]
    img_ok = got_img == want_img
    q_ok = got_q == want_q
    matched = sum(1 for a, b in zip(got_img, want_img) if a == b)
    print(f"repro: master seed {MASTER_SEED}, {len(got_img)} regenerated, {len(want_img)} committed")
    print(f"repro: image hashes {matched}/{len(want_img)} identical in order")
    print(f"repro: question hashes {'identical' if q_ok else 'DIFFER'}")
    if img_ok and q_ok:
        print("repro: GREEN")
        return 0
    print("repro: RED")
    return 1


def main(argv: list[str] | None = None) -> int:
    import sys

    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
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

    ev = sub.add_parser("eval", help="run a model or baseline over the task set")
    ev.add_argument("--provider", required=True, help="openai:<model> | anthropic:<model> | human | oracle | blind | majority | random")
    ev.add_argument("--tasks", type=str, default="tasks/full")
    ev.add_argument("--limit", type=int, default=0, help="stratified subset for a smoke test; 0 = all tasks")
    ev.add_argument("--cache", type=str, default="evidence/cache")
    ev.add_argument("--out", type=str, default="evidence/runs")
    ev.add_argument("--human", type=str, default="evidence/human/answers.json")
    ev.add_argument("--no-image", action="store_true", help="withhold the image (text-only control)")
    ev.add_argument("--cache-only", action="store_true", help="replay saved replies; no network, no key")
    ev.add_argument("--yes", action="store_true", help="confirm more than the live-call threshold")
    ev.add_argument("--price-in", type=float, default=None, help="USD per 1M input tokens (for the estimate)")
    ev.add_argument("--price-out", type=float, default=None, help="USD per 1M output tokens (for the estimate)")
    ev.set_defaults(func=_cmd_eval)

    ht = sub.add_parser("human-template", help="write the 20-task human baseline sheet")
    ht.add_argument("--tasks", type=str, default="tasks/full")
    ht.add_argument("--n", type=int, default=20)
    ht.add_argument("--answers", type=str, default="evidence/human/answers.json")
    ht.add_argument("--sheet", type=str, default="evidence/human/sheet.md")
    ht.set_defaults(func=_cmd_human_template)

    rp = sub.add_parser("report", help="rebuild scorecard.md/json and the failure gallery from saved runs")
    rp.add_argument("--runs", type=str, default="evidence/runs")
    rp.add_argument("--evidence", type=str, default="evidence")
    rp.add_argument("--tasks", type=str, default="tasks/full")
    rp.set_defaults(func=_cmd_report)

    rpo = sub.add_parser("repro", help="regenerate the 240-task set from the master seed and compare every hash")
    rpo.add_argument("--tasks", type=str, default="tasks/full", help="committed task set to compare against")
    rpo.set_defaults(func=_cmd_repro)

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
