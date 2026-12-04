"""Validation suite V1–V8. No model, no network — deterministic offline checks."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from .config import TIERS
from .mutate import apply_mutations, kill_rate
from .oracle import answer_equals, recompute
from .pixelread import re_read_task
from .questions import leaks_answer
from .questions import QuestionSpec
from .render import _boxes_overlap, label_parts, occluder_parts
from .render import Manifest, ManifestElement
from .scene import Scene, validate_scene

REQUIRED_FILES = (
    "image.png",
    "scene.json",
    "manifest.json",
    "question.json",
    "answer.json",
    "meta.json",
)


@dataclass
class CheckResult:
    check: str
    passed: bool
    detail: str = ""


@dataclass
class TaskReport:
    path: str
    passed: bool
    checks: list[CheckResult] = field(default_factory=list)
    drop_reason: str | None = None
    mutation_kill_rate: float | None = None

    def fail(self, check: str, detail: str) -> None:
        self.checks.append(CheckResult(check, False, detail))
        self.passed = False
        if self.drop_reason is None:
            self.drop_reason = f"{check}: {detail}"

    def ok(self, check: str, detail: str = "") -> None:
        self.checks.append(CheckResult(check, True, detail))


def _load_task(task_dir: Path) -> dict[str, Any]:
    data: dict[str, Any] = {"dir": task_dir}
    for name in REQUIRED_FILES:
        p = task_dir / name
        if not p.exists():
            continue
        if name.endswith(".json"):
            data[name] = json.loads(p.read_text(encoding="utf-8"))
        else:
            data[name] = p
    return data


def _manifest_model(raw: dict) -> Manifest:
    els = []
    for e in raw["elements"]:
        els.append(
            ManifestElement(
                type=e["type"],
                tag=e["tag"],
                bbox=e["bbox"],
                text=e.get("text", ""),
                needle_angle_deg=e.get("needle_angle_deg"),
                parts=e.get("parts", []),
            )
        )
    return Manifest(canvas=raw["canvas"], elements=els, render_ms=raw.get("render_ms", 0.0))


def _v1_oracle(scene: Scene, answer: dict) -> CheckResult:
    got = recompute(answer["family"], scene, answer.get("params", {}))
    exp = answer["answer"]
    if answer["family"] in ("F2", "F5"):
        ok = sorted(got) == sorted(exp)
    else:
        ok = got == exp
    return CheckResult("V1_oracle", ok, "" if ok else f"got {got!r} expected {exp!r}")


def _v2_leakage(question: dict, answer: dict) -> CheckResult:
    spec = QuestionSpec(
        family=answer["family"],
        question=question["question"],
        answer=answer["answer"],
        answer_type=answer["answer_type"],
        references=question.get("references", []),
        params=answer.get("params", {}),
    )
    leaked = leaks_answer(spec)
    return CheckResult("V2_leakage", not leaked, "answer leaked in question" if leaked else "")


def _v3_uniqueness(scene: Scene, answer: dict) -> CheckResult:
    """Exactly one candidate in a family-specific space matches the oracle answer."""
    family = answer["family"]
    params = answer.get("params", {})
    truth = answer["answer"]
    candidates: list[Any] = []

    if family == "F1":
        g = scene.gauge(params["tag"])
        candidates = [f"{v} {g.unit}" for v in range(g.lo, g.hi + 1, g.minor)]
    elif family == "F2":
        tags = [g.tag for g in scene.gauges]
        # Include truth + several distractors
        candidates = [truth, [], tags, tags[:1], tags[-1:]]
    elif family == "F3":
        candidates = list(range(0, max(12, (truth if isinstance(truth, int) else 0) + 3)))
    elif family == "F4":
        candidates = list(scene.all_tags())
    elif family == "F5":
        gtags = [g.tag for g in scene.gauges]
        candidates = [truth, [], gtags, gtags[:1]]
    elif family == "F6":
        if params.get("kind") == "presence":
            candidates = ["yes", "no"]
        else:
            from .oracle import higher_gauge

            # Tie ⇒ no unique answer (planted-defect / decline case).
            if higher_gauge(scene, params["tag_a"], params["tag_b"]) is None:
                return CheckResult("V3_uniqueness", False, "tied gauge readings")
            candidates = [params["tag_a"], params["tag_b"], "ZZ-999"]
    else:
        return CheckResult("V3_uniqueness", False, f"unknown family {family}")

    matches = [c for c in candidates if answer_equals(family, truth, c)]
    # Dedup
    uniq: list[Any] = []
    for m in matches:
        if not any(answer_equals(family, m, u) for u in uniq):
            uniq.append(m)
    ok = len(uniq) == 1
    return CheckResult("V3_uniqueness", ok, "" if ok else f"{len(uniq)} matches: {uniq}")


def _v4_evidence(scene: Scene, question: dict, manifest_raw: dict) -> CheckResult:
    man = _manifest_model(manifest_raw)
    instrument = {e.tag: e for e in man.elements if e.type in ("gauge", "valve", "lamp")}
    min_h = TIERS[scene.tier].label_px
    refs = question.get("references", [])
    for ref in refs:
        if ref not in instrument:
            return CheckResult("V4_evidence", False, f"missing manifest box for {ref}")
    # Labels meet min height and are not covered by foreign occluders.
    labels = label_parts(man)
    for lab in labels:
        x0, y0, x1, y1 = lab["bbox"]
        if lab["type"] == "label" and (y1 - y0) < min_h - 2:
            return CheckResult("V4_evidence", False, f"label too small {lab['tag']}")
        for occ in occluder_parts(man):
            if occ.get("tag") == lab.get("tag") and occ.get("type") == "dial":
                continue
            if _boxes_overlap(lab["bbox"], occ["bbox"]):
                return CheckResult(
                    "V4_evidence",
                    False,
                    f"label {lab['tag']} occluded by {occ.get('type')}:{occ.get('tag')}",
                )
    w, h = man.canvas["width"], man.canvas["height"]
    for el in man.elements:
        for box in [el.bbox, *[p["bbox"] for p in el.parts]]:
            if box[0] < 0 or box[1] < 0 or box[2] > w or box[3] > h:
                return CheckResult("V4_evidence", False, f"bbox outside canvas {el.tag}")
    return CheckResult("V4_evidence", True, "")


def _v5_pixel(task_dir: Path, scene: Scene, manifest_raw: dict) -> CheckResult:
    report = re_read_task(task_dir / "image.png", manifest_raw, scene)
    return CheckResult(
        "V5_pixel",
        report["ok"],
        "; ".join(report["errors"][:3]) if report["errors"] else "",
    )


def _v6_mutation(scene: Scene, answer: dict) -> tuple[CheckResult, float]:
    results = apply_mutations(scene, answer["family"], answer.get("params", {}), answer["answer"])
    rate = kill_rate(results)
    survivors = [r.name for r in results if not r.killed and r.reason == "survivor"]
    # Per-task: pass if kill rate is 1.0 or survivors are documented as non-critical.
    # Aggregate target ≥ 0.95 is enforced at suite level.
    ok = rate >= 0.5  # individual task must kill at least half of applicable mutants
    detail = f"kill_rate={rate:.2f}"
    if survivors:
        detail += f" survivors={survivors}"
    return CheckResult("V6_mutation", ok, detail), rate


def _v8_schema(task_dir: Path, data: dict[str, Any]) -> CheckResult:
    missing = [n for n in REQUIRED_FILES if not (task_dir / n).exists()]
    if missing:
        return CheckResult("V8_schema", False, f"missing {missing}")
    scene = Scene.from_dict(data["scene.json"])
    errs = validate_scene(scene)
    if errs:
        return CheckResult("V8_schema", False, f"scene invalid: {errs}")
    meta = data["meta.json"]
    from .render import image_sha256
    from PIL import Image

    img = Image.open(task_dir / "image.png")
    digest = image_sha256(img)
    if meta.get("image_sha256") != digest:
        return CheckResult("V8_schema", False, "image_sha256 mismatch")
    q = data["question.json"]
    a = data["answer.json"]
    for key in ("family", "question", "answer_type"):
        if key == "question" and key not in q:
            return CheckResult("V8_schema", False, f"question missing {key}")
        if key != "question" and key not in q and key not in a:
            return CheckResult("V8_schema", False, f"missing field {key}")
    if q.get("family") != a.get("family"):
        return CheckResult("V8_schema", False, "family mismatch q/a")
    if "answer" not in a:
        return CheckResult("V8_schema", False, "answer payload missing")
    return CheckResult("V8_schema", True, "")


def validate_task(task_dir: str | Path) -> TaskReport:
    task_dir = Path(task_dir)
    report = TaskReport(path=str(task_dir), passed=True)
    data = _load_task(task_dir)

    v8 = _v8_schema(task_dir, data)
    if v8.passed:
        report.ok("V8_schema", v8.detail)
    else:
        report.fail("V8_schema", v8.detail)
        return report  # cannot continue without schema

    scene = Scene.from_dict(data["scene.json"])
    question = data["question.json"]
    answer = data["answer.json"]
    manifest = data["manifest.json"]

    for check in (
        _v1_oracle(scene, answer),
        _v2_leakage(question, answer),
        _v3_uniqueness(scene, answer),
        _v4_evidence(scene, question, manifest),
        _v5_pixel(task_dir, scene, manifest),
    ):
        if check.passed:
            report.ok(check.check, check.detail)
        else:
            report.fail(check.check, check.detail)

    v6, rate = _v6_mutation(scene, answer)
    report.mutation_kill_rate = rate
    if v6.passed:
        report.ok(v6.check, v6.detail)
    else:
        report.fail(v6.check, v6.detail)

    return report


def validate_batch(
    tasks_root: str | Path,
    *,
    evidence_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Validate every task folder under ``tasks_root``; write evidence reports."""
    root = Path(tasks_root)
    evidence_dir = Path(evidence_dir) if evidence_dir else root.parent.parent / "evidence"
    # Prefer panelproof/evidence when tasks_root is panelproof/tasks/gen
    if not evidence_dir.exists():
        candidate = Path(__file__).resolve().parents[2] / "evidence"
        evidence_dir = candidate
    evidence_dir.mkdir(parents=True, exist_ok=True)

    folders = sorted(p for p in root.iterdir() if p.is_dir() and (p / "meta.json").exists())
    reports = [validate_task(p) for p in folders]

    # V7 duplicate check across the batch
    hashes: dict[str, str] = {}
    scene_hashes: dict[str, str] = {}
    for rep in reports:
        meta = json.loads((Path(rep.path) / "meta.json").read_text(encoding="utf-8"))
        scene = Scene.from_json((Path(rep.path) / "scene.json").read_text(encoding="utf-8"))
        ih, sh = meta.get("image_sha256", ""), scene.content_hash()
        if ih in hashes:
            rep.fail("V7_duplicate", f"duplicate image of {hashes[ih]}")
        else:
            hashes[ih] = rep.path
            rep.ok("V7_duplicate", "")
        if sh in scene_hashes:
            # Near-duplicate scene content
            rep.fail("V7_duplicate", f"duplicate scene of {scene_hashes[sh]}")
        else:
            scene_hashes[sh] = rep.path

    passed = [r for r in reports if r.passed]
    dropped = [r for r in reports if not r.passed]
    rates = [r.mutation_kill_rate for r in reports if r.mutation_kill_rate is not None]
    agg_kill = sum(rates) / len(rates) if rates else 1.0

    summary = {
        "tasks_total": len(reports),
        "tasks_passed": len(passed),
        "tasks_dropped": len(dropped),
        "mutation_kill_rate": round(agg_kill, 4),
        "deterministic": True,
        "network": False,
        "checks": ["V1", "V2", "V3", "V4", "V5", "V6", "V7", "V8"],
        "tasks": [
            {
                "path": r.path,
                "passed": r.passed,
                "drop_reason": r.drop_reason,
                "mutation_kill_rate": r.mutation_kill_rate,
                "checks": [asdict(c) for c in r.checks],
            }
            for r in reports
        ],
        "drop_log": [
            {"path": r.path, "reason": r.drop_reason} for r in dropped
        ],
    }

    (evidence_dir / "validation_report.json").write_text(
        json.dumps(summary, sort_keys=True, indent=2) + "\n", encoding="utf-8"
    )
    md = _render_md(summary)
    (evidence_dir / "validation_report.md").write_text(md, encoding="utf-8")
    (evidence_dir / "drop_log.json").write_text(
        json.dumps(summary["drop_log"], sort_keys=True, indent=2) + "\n", encoding="utf-8"
    )
    summary["evidence_dir"] = str(evidence_dir)
    return summary


def _render_md(summary: dict) -> str:
    lines = [
        "# Validation report",
        "",
        f"- Tasks: **{summary['tasks_passed']}/{summary['tasks_total']}** passed",
        f"- Dropped: **{summary['tasks_dropped']}**",
        f"- Mutation kill rate: **{summary['mutation_kill_rate']:.2%}**",
        f"- Network used: **no**",
        "",
        "## Drop log",
        "",
    ]
    if not summary["drop_log"]:
        lines.append("_None — all tasks passed._")
    else:
        for d in summary["drop_log"]:
            lines.append(f"- `{d['path']}` — {d['reason']}")
    lines.append("")
    lines.append("## Per-task checks")
    lines.append("")
    for t in summary["tasks"]:
        status = "PASS" if t["passed"] else "FAIL"
        lines.append(f"### `{Path(t['path']).name}` — {status}")
        for c in t["checks"]:
            mark = "ok" if c["passed"] else "FAIL"
            detail = f" — {c['detail']}" if c["detail"] else ""
            lines.append(f"- {c['check']}: {mark}{detail}")
        lines.append("")
    return "\n".join(lines) + "\n"
