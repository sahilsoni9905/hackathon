"""Phase 5 — fill structural quotas from the master-seed stream.

One master seed drives every draw. Tasks are accepted only when the requested
family yields exactly one oracle answer. Failures are logged and the stream
moves on until each tier × family cell is full. The same seed reproduces the
same task-hash list.
"""

from __future__ import annotations

import json
import shutil
import time
from pathlib import Path
from typing import Any

from PIL import Image

from .config import MASTER_SEED, TIER_NAMES, derive_seed
from .oracle import higher_gauge, recompute, tag_present, twin_tag
from .package import write_task
from .questions import FAMILIES, QuestionSpec, leaks_answer, try_family
from .scene import Scene, generate_scene, near_miss_pairs, validate_scene

# 18 cells × 13 = 234, plus one extra in six cells = 240.
# Each tier sums to 80 and each family sums to 40.
_QUOTA_BASE = 13
_QUOTA_EXTRAS = frozenset(
    {
        ("easy", "F1"),
        ("easy", "F2"),
        ("medium", "F3"),
        ("medium", "F4"),
        ("hard", "F5"),
        ("hard", "F6"),
    }
)

# 16×16 difference hash. Distinct panels of this factory sit well above this.
PHASH_BITS = 256
PHASH_MIN_DISTANCE = 12
# No single answer string may cover more than this share of the set.
ANSWER_MAX_SHARE = 0.35
# Sampling misses / (misses + accepts). Above this, loosen the sampler.
DROP_RATE_MAX = 0.20
SAMPLE_PER_FAMILY = 4
_SALT_SPAN = 24


def default_quotas() -> dict[tuple[str, str], int]:
    """Target count for every (tier, family) cell."""
    return {
        (tier, fam): _QUOTA_BASE + (1 if (tier, fam) in _QUOTA_EXTRAS else 0)
        for tier in TIER_NAMES
        for fam in FAMILIES
    }


def _cell_order(quotas: dict[tuple[str, str], int]) -> list[tuple[str, str]]:
    return [(t, f) for t in TIER_NAMES for f in FAMILIES if quotas.get((t, f), 0) > 0]


def _rng_for(seed: int, salt: int):
    import random

    mixed = (seed ^ ((salt + 1) * 0x9E3779B97F4A7C15)) & 0xFFFFFFFFFFFFFFFF
    return random.Random(mixed)


def _spec_at(scene: Scene, family: str, seed: int, salt: int) -> QuestionSpec | None:
    spec = try_family(scene, family, _rng_for(seed, salt))
    if spec is None or spec.family != family:
        return None
    got = recompute(spec.family, scene, spec.params)
    if spec.family in ("F2", "F5"):
        if sorted(got) != sorted(spec.answer):
            return None
    elif got != spec.answer:
        return None
    if leaks_answer(spec):
        return None
    return spec


def _can_presence_yes(scene: Scene) -> bool:
    for g in scene.gauges:
        twin = twin_tag(g.tag)
        if twin != g.tag and tag_present(scene, twin):
            return True
    return False


def _first(found: list[QuestionSpec], *, kind: str, answer: str | None = None) -> QuestionSpec | None:
    for spec in found:
        if spec.params.get("kind") != kind:
            continue
        if answer is not None and spec.answer != answer:
            continue
        return spec
    return None


def choose_question(
    scene: Scene,
    family: str,
    seed: int,
    f6_counts: dict[str, int],
) -> QuestionSpec | None:
    """Pick a deterministic question for this cell.

    F6 keeps yes/no from collapsing to a single class: while ``no`` leads,
    a scene that can host a ``yes`` must supply one or the seed is skipped.
    Once the two classes are level, a compare-the-pair question is preferred.
    """
    if family != "F6":
        for salt in range(_SALT_SPAN):
            spec = _spec_at(scene, family, seed, salt)
            if spec is not None:
                return spec
        return None

    found: list[QuestionSpec] = []
    seen: set[str] = set()
    for salt in range(_SALT_SPAN):
        spec = _spec_at(scene, "F6", seed, salt)
        if spec is None:
            continue
        key = json.dumps(
            {"k": spec.params.get("kind"), "a": spec.answer, "q": spec.question},
            sort_keys=True,
            default=str,
        )
        if key in seen:
            continue
        seen.add(key)
        found.append(spec)
    if not found:
        return None

    yes_n = f6_counts.get("yes", 0)
    no_n = f6_counts.get("no", 0)
    if yes_n < no_n:
        spec = _first(found, kind="presence", answer="yes")
        if spec is not None:
            return spec
        if not _can_presence_yes(scene):
            return _first(found, kind="presence", answer="no")
        return None

    return (
        _first(found, kind="higher")
        or _first(found, kind="presence", answer="yes")
        or _first(found, kind="presence", answer="no")
    )


def note_f6(spec: QuestionSpec, f6_counts: dict[str, int]) -> None:
    if spec.family != "F6":
        return
    if spec.params.get("kind") == "higher":
        f6_counts["higher"] = f6_counts.get("higher", 0) + 1
    elif spec.answer == "yes":
        f6_counts["yes"] = f6_counts.get("yes", 0) + 1
    elif spec.answer == "no":
        f6_counts["no"] = f6_counts.get("no", 0) + 1


def reasoning_hops(family: str, params: dict[str, Any]) -> str:
    if family == "F5":
        return "conditional"
    if family in ("F2", "F3", "F4"):
        return "multi"
    if family == "F6" and params.get("kind") == "higher":
        return "pair"
    return "single"


def scale_signature(scene: Scene) -> str:
    parts = sorted({f"{g.unit}:{g.lo}-{g.hi}/{g.minor}" for g in scene.gauges})
    return "|".join(parts)


def task_axes(scene: Scene, spec: QuestionSpec) -> dict[str, Any]:
    n_inst = len(scene.gauges) + len(scene.valves) + len(scene.lamps)
    return {
        "family": spec.family,
        "hops": reasoning_hops(spec.family, spec.params),
        "answer_type": spec.answer_type,
        "layout": scene.layout,
        "instrument_count": n_inst,
        "near_miss_count": len(near_miss_pairs([g.tag for g in scene.gauges])),
        "scale_signature": scale_signature(scene),
        "readout": "visible" if scene.show_readout else "hidden",
    }


def answer_key(answer: Any) -> str:
    if isinstance(answer, list):
        return json.dumps(sorted(answer), sort_keys=True)
    return str(answer)


def dhash(img: Image.Image, size: int = 16) -> int:
    """Horizontal difference hash. ``size`` rows × ``size`` bits."""
    gray = img.convert("L").resize((size + 1, size), Image.Resampling.LANCZOS)
    px = list(gray.get_flattened_data())
    width = size + 1
    bits = 0
    for y in range(size):
        row = y * width
        for x in range(size):
            bits = (bits << 1) | (1 if px[row + x] > px[row + x + 1] else 0)
    return bits


def hamming(a: int, b: int) -> int:
    return (a ^ b).bit_count()


def phash_min_distance(hashes: list[int]) -> int | None:
    if len(hashes) < 2:
        return None
    best = PHASH_BITS
    for i, a in enumerate(hashes):
        for b in hashes[i + 1 :]:
            d = hamming(a, b)
            if d < best:
                best = d
                if best == 0:
                    return 0
    return best


def _answer_share(records: list[dict[str, Any]]) -> dict[str, Any]:
    counts: dict[str, int] = {}
    yes_no = {"yes": 0, "no": 0}
    integers: dict[str, int] = {}
    by_type: dict[str, int] = {}
    for rec in records:
        key = answer_key(rec["answer"])
        counts[key] = counts.get(key, 0) + 1
        by_type[rec["answer_type"]] = by_type.get(rec["answer_type"], 0) + 1
        if rec["answer_type"] == "yes_no":
            yes_no[str(rec["answer"])] = yes_no.get(str(rec["answer"]), 0) + 1
        if rec["answer_type"] == "integer":
            integers[key] = integers.get(key, 0) + 1
    total = len(records) or 1
    top = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:12]
    max_share = (top[0][1] / total) if top else 0.0
    yn_total = yes_no["yes"] + yes_no["no"]
    return {
        "by_type": by_type,
        "yes_no": yes_no,
        "yes_no_total": yn_total,
        "integers": integers,
        "top": [{"answer": a, "count": c, "share": round(c / total, 4)} for a, c in top],
        "max_share": round(max_share, 4),
        "max_answer": top[0][0] if top else "",
    }


def axis_values(records: list[dict[str, Any]]) -> dict[str, list[Any]]:
    keys = (
        "family",
        "hops",
        "answer_type",
        "layout",
        "instrument_count",
        "near_miss_count",
        "scale_signature",
        "readout",
    )
    out: dict[str, list[Any]] = {}
    for key in keys:
        vals = sorted({rec["axes"][key] for rec in records}, key=lambda v: (str(type(v)), str(v)))
        out[key] = vals
    return out


def variation_problems(records: list[dict[str, Any]], *, phash_min: int | None) -> list[str]:
    """Return human-readable failures against the Phase 5 checks."""
    problems: list[str] = []
    axes = axis_values(records)
    for key, vals in axes.items():
        if len(vals) < 2:
            problems.append(f"axis {key} has only {vals}")
    dist = _answer_share(records)
    if dist["max_share"] > ANSWER_MAX_SHARE + 1e-9:
        problems.append(
            f"answer {dist['max_answer']!r} share {dist['max_share']:.1%} exceeds {ANSWER_MAX_SHARE:.0%}"
        )
    yn = dist["yes_no"]
    yn_total = yn.get("yes", 0) + yn.get("no", 0)
    if yn_total >= 4:
        if yn.get("yes", 0) == 0 or yn.get("no", 0) == 0:
            problems.append(f"yes/no degenerate: {yn}")
        else:
            majority = max(yn["yes"], yn["no"]) / yn_total
            if majority > 0.65:
                problems.append(f"yes/no unbalanced: {yn}")
    pairs = [(rec["image_sha256"], rec["question_sha256"]) for rec in records if rec.get("image_sha256")]
    if len(pairs) != len(set(pairs)):
        problems.append("duplicate (image, question) pair")
    if phash_min is not None and phash_min < PHASH_MIN_DISTANCE:
        problems.append(f"perceptual-hash min distance {phash_min} < {PHASH_MIN_DISTANCE}")
    return problems


def select_sample(records: list[dict[str, Any]], per_family: int = SAMPLE_PER_FAMILY) -> list[dict[str, Any]]:
    """Four tasks per family, covering every tier that family was drawn from."""
    chosen: list[dict[str, Any]] = []
    for fam in FAMILIES:
        group = [r for r in records if r["family"] == fam]
        if len(group) < per_family:
            raise RuntimeError(f"{fam} has {len(group)} tasks, need {per_family} for the sample pack")
        by_tier: dict[str, list[dict[str, Any]]] = {t: [] for t in TIER_NAMES}
        for rec in group:
            by_tier[rec["tier"]].append(rec)
        pick: list[dict[str, Any]] = []
        for tier in TIER_NAMES:
            if by_tier[tier]:
                pick.append(by_tier[tier][0])
        for tier in TIER_NAMES:
            if len(pick) >= per_family:
                break
            for rec in by_tier[tier]:
                if rec not in pick:
                    pick.append(rec)
                    break
        if len(pick) < per_family:
            for rec in group:
                if rec not in pick:
                    pick.append(rec)
                if len(pick) >= per_family:
                    break
        chosen.extend(pick[:per_family])
    return chosen


def _quota_table(records: list[dict[str, Any]]) -> tuple[dict[str, int], dict[str, int], dict[tuple[str, str], int]]:
    tiers = {t: 0 for t in TIER_NAMES}
    families = {f: 0 for f in FAMILIES}
    cells: dict[tuple[str, str], int] = {}
    for rec in records:
        tiers[rec["tier"]] = tiers.get(rec["tier"], 0) + 1
        families[rec["family"]] = families.get(rec["family"], 0) + 1
        key = (rec["tier"], rec["family"])
        cells[key] = cells.get(key, 0) + 1
    return tiers, families, cells


def render_variation_md(summary: dict[str, Any]) -> str:
    tiers = summary["tier_counts"]
    families = summary["family_counts"]
    cells = summary["cell_counts"]
    lines = [
        "# Variation report",
        "",
        f"- Master seed: `{summary['master_seed']}`",
        f"- Tasks: **{summary['tasks_total']}**",
        f"- Wall clock: **{summary['elapsed_s']:.1f}s**",
        f"- Generation attempts: **{summary['attempts']}**",
        f"- Generation drops: **{summary['drops']}** ({summary['drop_rate']:.1%})",
        f"- Perceptual-hash minimum distance: **{summary['phash_min_distance']}** "
        f"(threshold {PHASH_MIN_DISTANCE}, {PHASH_BITS} bits)",
        f"- Duplicate (image, question) pairs: **{summary['duplicate_pairs']}**",
        "",
        "## Tier × family",
        "",
        "| tier | " + " | ".join(FAMILIES) + " | total |",
        "|---|" + "|".join("---" for _ in FAMILIES) + "|---|",
    ]
    for tier in TIER_NAMES:
        row = [str(cells.get(f"{tier}|{fam}", 0)) for fam in FAMILIES]
        lines.append(f"| {tier} | " + " | ".join(row) + f" | {tiers.get(tier, 0)} |")
    fam_row = " | ".join(str(families.get(f, 0)) for f in FAMILIES)
    lines.append(f"| **total** | {fam_row} | {summary['tasks_total']} |")
    lines += [
        "",
        "## Structural axes",
        "",
        "Each axis below is a structural difference (behaviour, layout, or scale), not a colour or wording change.",
        "",
    ]
    for key, vals in summary["axes"].items():
        preview = ", ".join(str(v) for v in vals[:8])
        extra = f" … (+{len(vals) - 8})" if len(vals) > 8 else ""
        lines.append(f"- **{key}** — {len(vals)} distinct: {preview}{extra}")
    dist = summary["answer_distribution"]
    lines += [
        "",
        "## Diversity metrics",
        "",
        f"- Distinct layouts: **{len(summary['axes']['layout'])}**",
        f"- Distinct answer types: **{len(summary['axes']['answer_type'])}**",
        f"- Distinct reasoning hops: **{len(summary['axes']['hops'])}**",
        f"- Tasks with a near-miss tag pair: **{summary['near_miss_rate']:.1%}**",
        f"- Readout hidden: **{summary['readout_hidden']}** / visible: **{summary['readout_visible']}**",
        f"- Most common answer share: **{dist['max_share']:.1%}** (`{dist['max_answer']}`)",
        "",
    ]
    return "\n".join(lines) + "\n"


def render_answer_md(summary: dict[str, Any]) -> str:
    dist = summary["answer_distribution"]
    lines = [
        "# Answer distribution",
        "",
        f"- Tasks: **{summary['tasks_total']}**",
        f"- Largest single answer: `{dist['max_answer']}` at **{dist['max_share']:.1%}** "
        f"(cap {ANSWER_MAX_SHARE:.0%})",
        "",
        "## By answer type",
        "",
    ]
    for typ, n in sorted(dist["by_type"].items()):
        lines.append(f"- `{typ}`: {n}")
    yn = dist["yes_no"]
    lines += [
        "",
        "## Yes / no",
        "",
        f"- yes: **{yn.get('yes', 0)}**",
        f"- no: **{yn.get('no', 0)}**",
        "",
        "## Integer counts (F3)",
        "",
    ]
    if dist["integers"]:
        for key, n in sorted(dist["integers"].items(), key=lambda kv: kv[0]):
            lines.append(f"- `{key}`: {n}")
    else:
        lines.append("_No integer answers._")
    lines += ["", "## Most common answers", ""]
    for row in dist["top"]:
        lines.append(f"- `{row['answer']}` — {row['count']} ({row['share']:.1%})")
    lines.append("")
    return "\n".join(lines) + "\n"


def _reset_dir(path: Path) -> None:
    if path.exists():
        shutil.rmtree(path)
    path.mkdir(parents=True, exist_ok=True)


def _write_sample(records: list[dict[str, Any]], sample_root: Path) -> list[str]:
    _reset_dir(sample_root)
    names: list[str] = []
    for i, rec in enumerate(select_sample(records)):
        name = f"{i:02d}_{rec['family']}_{rec['tier']}_{rec['scene_id']}"
        shutil.copytree(rec["path"], sample_root / name)
        names.append(name)
    return names


def _record_from_disk(ordinal: int, dest: Path, scene: Scene, spec: QuestionSpec, stream_index: int) -> dict[str, Any]:
    meta = json.loads((dest / "meta.json").read_text(encoding="utf-8"))
    meta["stream_index"] = stream_index
    meta["ordinal"] = ordinal
    (dest / "meta.json").write_text(json.dumps(meta, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    answer = json.loads((dest / "answer.json").read_text(encoding="utf-8"))
    with Image.open(dest / "image.png") as img:
        img.load()
        ph = dhash(img)
    return {
        "ordinal": ordinal,
        "folder": dest.name,
        "path": str(dest),
        "tier": scene.tier,
        "family": spec.family,
        "scene_id": scene.scene_id,
        "seed": scene.seed,
        "stream_index": stream_index,
        "image_sha256": meta["image_sha256"],
        "question_sha256": meta["question_sha256"],
        "answer_sha256": meta["answer_sha256"],
        "answer_type": spec.answer_type,
        "answer": answer["answer"],
        "params": spec.params,
        "axes": task_axes(scene, spec),
        "phash": f"{ph:064x}",
    }


def _record_simulated(
    ordinal: int, scene: Scene, spec: QuestionSpec, stream_index: int
) -> dict[str, Any]:
    q = json.dumps(spec.to_public(), sort_keys=True)
    a = json.dumps(spec.to_answer(), sort_keys=True)
    import hashlib

    return {
        "ordinal": ordinal,
        "folder": f"{ordinal:03d}_{scene.scene_id}_{spec.family}",
        "path": "",
        "tier": scene.tier,
        "family": spec.family,
        "scene_id": scene.scene_id,
        "seed": scene.seed,
        "stream_index": stream_index,
        "image_sha256": "",
        "question_sha256": hashlib.sha256(q.encode()).hexdigest(),
        "answer_sha256": hashlib.sha256(a.encode()).hexdigest(),
        "answer_type": spec.answer_type,
        "answer": spec.answer,
        "params": spec.params,
        "axes": task_axes(scene, spec),
        "phash": "",
    }


def generate_scale(
    out_root: str | Path | None = None,
    *,
    master_seed: int = MASTER_SEED,
    quotas: dict[tuple[str, str], int] | None = None,
    sample_root: str | Path | None = None,
    evidence_dir: str | Path | None = None,
    write: bool = True,
    do_validate: bool = True,
    max_stream: int = 20000,
) -> dict[str, Any]:
    """Fill ``quotas`` from the master-seed stream. Returns the run summary.

    ``write=False`` skips PNGs and validation so tests can check the sampler.
    """
    quotas = dict(quotas if quotas is not None else default_quotas())
    if any(v < 0 for v in quotas.values()):
        raise ValueError("quotas must be non-negative")
    target_total = sum(quotas.values())
    cells = _cell_order(quotas)
    remaining = dict(quotas)
    f6_counts = {"yes": 0, "no": 0, "higher": 0}
    drops: list[dict[str, Any]] = []
    accepted: list[dict[str, Any]] = []
    seen_images: dict[str, int] = {}
    seen_pairs: set[tuple[str, str]] = set()
    phashes: list[int] = []

    out_path = Path(out_root) if out_root is not None else Path("tasks/full")
    if write:
        if out_root is None:
            raise ValueError("out_root is required when write=True")
        _reset_dir(out_path)

    started = time.perf_counter()
    stream = 0
    guard = 0
    while sum(remaining.values()) > 0:
        guard += 1
        if guard > max_stream:
            raise RuntimeError(
                f"seed stream exhausted at {len(accepted)}/{target_total} "
                f"remaining={ {str(k): v for k, v in remaining.items() if v} }"
            )
        progress = False
        for tier, family in cells:
            if remaining[(tier, family)] <= 0:
                continue
            if stream >= max_stream:
                break
            seed = derive_seed(master_seed, stream)
            stream_index = stream
            stream += 1
            scene = generate_scene(seed, tier)
            errs = validate_scene(scene)
            if errs:
                drops.append(
                    {"stream_index": stream_index, "tier": tier, "family": family, "reason": f"invalid scene: {errs}"}
                )
                continue
            spec = choose_question(scene, family, seed, f6_counts)
            if spec is None:
                drops.append(
                    {
                        "stream_index": stream_index,
                        "tier": tier,
                        "family": family,
                        "reason": "family declined or F6 balance skip",
                    }
                )
                continue
            # Confirm the preferred higher-pair is actually unequal (defensive).
            if spec.family == "F6" and spec.params.get("kind") == "higher":
                if higher_gauge(scene, spec.params["tag_a"], spec.params["tag_b"]) != spec.answer:
                    drops.append(
                        {
                            "stream_index": stream_index,
                            "tier": tier,
                            "family": family,
                            "reason": "F6 higher oracle mismatch",
                        }
                    )
                    continue

            if write:
                dest = out_path / f"{len(accepted):03d}_{scene.scene_id}_{spec.family}"
                write_task(scene, spec, dest)
                rec = _record_from_disk(len(accepted), dest, scene, spec, stream_index)
                pair = (rec["image_sha256"], rec["question_sha256"])
                ph = int(rec["phash"], 16)
                if pair in seen_pairs or rec["image_sha256"] in seen_images:
                    shutil.rmtree(dest)
                    drops.append(
                        {
                            "stream_index": stream_index,
                            "tier": tier,
                            "family": family,
                            "reason": "duplicate image or question pair",
                        }
                    )
                    continue
                too_close = any(hamming(ph, prev) < PHASH_MIN_DISTANCE for prev in phashes)
                if too_close:
                    shutil.rmtree(dest)
                    drops.append(
                        {
                            "stream_index": stream_index,
                            "tier": tier,
                            "family": family,
                            "reason": f"perceptual hash within {PHASH_MIN_DISTANCE}",
                        }
                    )
                    continue
                seen_pairs.add(pair)
                seen_images[rec["image_sha256"]] = stream_index
                phashes.append(ph)
            else:
                rec = _record_simulated(len(accepted), scene, spec, stream_index)

            note_f6(spec, f6_counts)
            remaining[(tier, family)] -= 1
            accepted.append(rec)
            progress = True
            if write and len(accepted) % 40 == 0:
                print(f"scale: {len(accepted)}/{target_total}", flush=True)
        if stream >= max_stream and sum(remaining.values()) > 0:
            raise RuntimeError(
                f"seed stream exhausted at {len(accepted)}/{target_total} "
                f"remaining={ {str(k): v for k, v in remaining.items() if v} }"
            )
        if not progress and sum(remaining.values()) > 0:
            # Every remaining cell declined this round; keep walking the stream.
            continue

    if sum(remaining.values()) > 0:
        raise RuntimeError(f"unfilled quotas: { {str(k): v for k, v in remaining.items() if v} }")

    elapsed = time.perf_counter() - started
    attempts = len(accepted) + len(drops)
    drop_rate = (len(drops) / attempts) if attempts else 0.0
    tiers, families, cell_counts = _quota_table(accepted)
    axes = axis_values(accepted)
    dist = _answer_share(accepted)
    phash_min = phash_min_distance(phashes) if phashes else None
    near_miss_rate = (
        sum(1 for r in accepted if r["axes"]["near_miss_count"] > 0) / len(accepted) if accepted else 0.0
    )
    summary: dict[str, Any] = {
        "master_seed": master_seed,
        "tasks_total": len(accepted),
        "attempts": attempts,
        "drops": len(drops),
        "drop_rate": round(drop_rate, 4),
        "drop_rate_max": DROP_RATE_MAX,
        "elapsed_s": round(elapsed, 3),
        "tier_counts": tiers,
        "family_counts": families,
        "cell_counts": {f"{t}|{f}": cell_counts.get((t, f), 0) for t, f in _cell_order(quotas)},
        "quotas": {f"{t}|{f}": n for (t, f), n in quotas.items() if n},
        "axes": {k: [str(v) for v in vals] for k, vals in axes.items()},
        "answer_distribution": dist,
        "near_miss_rate": round(near_miss_rate, 4),
        "readout_hidden": sum(1 for r in accepted if r["axes"]["readout"] == "hidden"),
        "readout_visible": sum(1 for r in accepted if r["axes"]["readout"] == "visible"),
        "phash_min_distance": phash_min,
        "phash_threshold": PHASH_MIN_DISTANCE,
        "duplicate_pairs": 0,
        "task_hashes": [r["image_sha256"] for r in accepted],
        "question_hashes": [r["question_sha256"] for r in accepted],
        "logical_hashes": [
            f"{r['stream_index']}:{r['family']}:{r['question_sha256']}:{r['answer_sha256']}" for r in accepted
        ],
        "f6_counts": f6_counts,
        "tasks": [
            {
                "ordinal": r["ordinal"],
                "folder": r["folder"],
                "tier": r["tier"],
                "family": r["family"],
                "scene_id": r["scene_id"],
                "image_sha256": r["image_sha256"],
                "question_sha256": r["question_sha256"],
            }
            for r in accepted
        ],
        "problems": [],
    }
    # image hashes are empty in simulation; check question+answer identity instead
    if write:
        summary["problems"] = variation_problems(accepted, phash_min=phash_min)
    else:
        # Distribution and axis checks still apply. Skip phash / image pairs.
        summary["problems"] = [
            p
            for p in variation_problems(accepted, phash_min=None)
            if not p.startswith("duplicate") and not p.startswith("perceptual")
        ]
    if drop_rate > DROP_RATE_MAX:
        summary["problems"].append(f"drop rate {drop_rate:.1%} exceeds {DROP_RATE_MAX:.0%}")

    sample_names: list[str] = []
    if write and sample_root is not None:
        sample_names = _write_sample(accepted, Path(sample_root))
    summary["sample_pack"] = sample_names

    validation: dict[str, Any] | None = None
    if write and do_validate:
        from .validate import validate_batch

        ev = Path(evidence_dir) if evidence_dir else out_path.parent.parent / "evidence"
        validation = validate_batch(out_path, evidence_dir=ev)
        summary["validation"] = {
            "tasks_passed": validation["tasks_passed"],
            "tasks_dropped": validation["tasks_dropped"],
            "mutation_kill_rate": validation["mutation_kill_rate"],
        }
        if validation["tasks_dropped"]:
            summary["problems"].append(
                f"validation dropped {validation['tasks_dropped']}: "
                + "; ".join(d["reason"] for d in validation["drop_log"][:5])
            )
        if validation["mutation_kill_rate"] < 0.95:
            summary["problems"].append(
                f"mutation kill rate {validation['mutation_kill_rate']:.2%} < 95%"
            )

    summary["elapsed_s"] = round(time.perf_counter() - started, 3)

    if evidence_dir is not None and write:
        ev = Path(evidence_dir)
        ev.mkdir(parents=True, exist_ok=True)
        (ev / "variation_report.md").write_text(render_variation_md(summary), encoding="utf-8")
        (ev / "answer_distribution.md").write_text(render_answer_md(summary), encoding="utf-8")
        (ev / "generation_drop_log.json").write_text(
            json.dumps(drops, sort_keys=True, indent=2) + "\n", encoding="utf-8"
        )
        public = {k: v for k, v in summary.items() if k != "validation"}
        # validation is JSON-safe already; keep a short form
        if validation is not None:
            public["validation"] = summary["validation"]
        (ev / "scale_summary.json").write_text(
            json.dumps(public, sort_keys=True, indent=2) + "\n", encoding="utf-8"
        )
    summary["drop_log"] = drops
    summary["ok"] = not summary["problems"]
    return summary
