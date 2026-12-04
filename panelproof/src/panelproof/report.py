"""Phase 6 — scorecard, error taxonomy and failure gallery.

Reads saved run folders (``responses.jsonl`` + ``run.json``) and recomputes every
number from the records. No API key or network is needed.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

from .config import MASTER_SEED, TIER_NAMES
from .evaluate import HUMAN_KIND, REMOTE_KINDS
from .score import SCORED, STATUSES, TAXONOMY, summarize

GALLERY_SIZE = 8


def _rank(kind: str) -> int:
    if kind in REMOTE_KINDS:
        return 0
    if kind == HUMAN_KIND:
        return 1
    return 2


def load_runs(runs_dir: str | Path) -> list[dict[str, Any]]:
    runs = []
    for run_json in sorted(Path(runs_dir).glob("*/run.json")):
        meta = json.loads(run_json.read_text(encoding="utf-8"))
        text = (run_json.parent / "responses.jsonl").read_text(encoding="utf-8")
        records = [json.loads(line) for line in text.splitlines() if line.strip()]
        runs.append({"meta": meta, "records": records, "summary": summarize(records), "dir": run_json.parent})
    runs.sort(key=lambda r: (_rank(r["meta"]["kind"]), r["meta"]["spec"]))
    return runs


def _pct(x: float | None) -> str:
    return "–" if x is None else f"{x * 100:.1f}%"


def _ci(block: dict[str, Any]) -> str:
    lo, hi = block["ci95"]
    if lo is None:
        return "–"
    return f"{lo * 100:.1f}–{hi * 100:.1f}%"


def _cell(block: dict[str, Any]) -> str:
    if not block["scored"]:
        return "–"
    return f"{_pct(block['accuracy'])} ({block['correct']}/{block['scored']})"


def pick_failures(runs: list[dict[str, Any]], limit: int = GALLERY_SIZE) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    """Wrong scored answers from the first live run that has any. Round-robin across families."""
    ordered = sorted(runs, key=lambda r: _rank(r["meta"]["kind"]))
    pool: list[dict[str, Any]] = []
    for run in ordered:
        wrong = [r for r in run["records"] if r["status"] == SCORED and r["correct"] is False]
        if wrong:
            pool = wrong
            source = run
            break
    else:
        return []
    by_family: dict[str, list[dict[str, Any]]] = {}
    for r in sorted(pool, key=lambda r: (r["family"], r["tier"], r["folder"])):
        by_family.setdefault(r["family"], []).append(r)
    picked: list[dict[str, Any]] = []
    i = 0
    while len(picked) < limit and any(i < len(v) for v in by_family.values()):
        for fam in sorted(by_family):
            if i < len(by_family[fam]) and len(picked) < limit:
                picked.append(by_family[fam][i])
        i += 1
    return [(source, r) for r in picked]


def write_gallery(runs: list[dict[str, Any]], tasks_root: Path, evidence_dir: Path) -> list[dict[str, Any]]:
    gallery_dir = evidence_dir / "failure_gallery"
    if gallery_dir.exists():
        shutil.rmtree(gallery_dir)
    gallery_dir.mkdir(parents=True)
    entries = []
    for n, (source, rec) in enumerate(pick_failures(runs), 1):
        task_dir = tasks_root / rec["folder"]
        name = f"{n:02d}_{rec['family']}_{rec['tier']}.png"
        shutil.copyfile(task_dir / "image.png", gallery_dir / name)
        question = json.loads((task_dir / "question.json").read_text(encoding="utf-8"))["question"]
        entries.append(
            {
                "n": n,
                "image": f"failure_gallery/{name}",
                "run": source["meta"]["spec"],
                "folder": rec["folder"],
                "family": rec["family"],
                "tier": rec["tier"],
                "question": question,
                "truth": rec["truth"],
                "predicted": rec["predicted"],
                "category": rec["category"],
            }
        )
    return entries


def _runs_table(runs: list[dict[str, Any]]) -> list[str]:
    lines = [
        "| Run | Kind | Tasks | Scored | Coverage | Accuracy (95% CI) | Refusals | Parse failures | API errors | Cannot read (null) | Live calls | Cache hits |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in runs:
        o = r["summary"]["overall"]
        st = r["meta"]["stats"]
        cov = o["scored"] / o["tasks"] if o["tasks"] else 0.0
        lines.append(
            f"| `{r['meta']['spec']}` | {r['meta']['kind']} | {o['tasks']} | {o['scored']} | {_pct(cov)} | "
            f"{_pct(o['accuracy'])} ({_ci(o)}) | {o['statuses']['refusal']} | {o['statuses']['parse_failure']} | "
            f"{o['statuses']['api_error']} | {o['statuses']['unanswerable']} | {st['api_calls']} | {st['cache_hits']} |"
        )
    return lines


def _family_tier_table(summary: dict[str, Any], families: list[str], tiers: list[str]) -> list[str]:
    lines = ["| Family | " + " | ".join(tiers) + " | All |", "|---|" + "|".join("---" for _ in tiers) + "|---|"]
    for f in families:
        row = [_cell(summary["by_cell"].get(f"{f}|{t}", {"scored": 0})) for t in tiers]
        lines.append(f"| {f} | " + " | ".join(row) + f" | {_cell(summary['by_family'][f])} |")
    return lines


def build_report(
    runs_dir: str | Path = "evidence/runs",
    evidence_dir: str | Path = "evidence",
    tasks_root: str | Path = "tasks/full",
) -> dict[str, Any]:
    evidence_dir = Path(evidence_dir)
    tasks_root = Path(tasks_root)
    evidence_dir.mkdir(parents=True, exist_ok=True)
    runs = load_runs(runs_dir)
    if not runs:
        raise RuntimeError(f"no runs found under {runs_dir}; run `panelproof eval` first")

    task_count = max(r["summary"]["overall"]["tasks"] for r in runs)
    gallery = write_gallery(runs, tasks_root, evidence_dir) if tasks_root.is_dir() else []

    lines: list[str] = [
        "# Model evaluation scorecard",
        "",
        f"- Task set: `{tasks_root.as_posix()}` — {task_count} tasks, master seed `{MASTER_SEED}`",
        f"- Runs: {len(runs)} ({', '.join(f'`{r['meta']['spec']}`' for r in runs)})",
        "- Built from saved run folders in `evidence/runs/`. No API key or network needed to rebuild this page.",
        "",
        "## Runs",
        "",
        *_runs_table(runs),
        "",
        "Accuracy is computed over scored replies only. Refusals, parse failures, API errors and null answers "
        "are counted in their own columns and are never counted as wrong answers.",
        "",
    ]

    for r in runs:
        meta, summ = r["meta"], r["summary"]
        families = sorted(summ["by_family"])
        tiers = [t for t in TIER_NAMES if t in summ["by_tier"]]
        lines += [
            f"## `{meta['spec']}`",
            "",
            "### Accuracy by family and tier",
            "",
            *_family_tier_table(summ, families, tiers),
            "",
            "### Accuracy by answer type",
            "",
            "| Answer type | Accuracy (scored) |",
            "|---|---|",
        ]
        for at in sorted(summ["by_answer_type"]):
            lines.append(f"| `{at}` | {_cell(summ['by_answer_type'][at])} |")
        wrong = sum(summ["taxonomy"].values())
        lines += ["", f"### Error taxonomy ({wrong} wrong scored replies)", "", "| Category | Count | Share of wrong |", "|---|---|---|"]
        for cat in TAXONOMY:
            n = summ["taxonomy"][cat]
            share = _pct(n / wrong) if wrong else "–"
            lines.append(f"| {cat} | {n} | {share} |")
        lines.append("")

    lines += ["## Failure gallery", ""]
    if gallery:
        lines.append(f"Wrong scored answers from `{gallery[0]['run']}` (up to {GALLERY_SIZE}, spread across families).")
        lines.append("")
        for g in gallery:
            lines += [
                f"### {g['n']:02d}. {g['family']} | {g['tier']} | `{g['folder']}`",
                "",
                f"![{g['folder']}]({g['image']})",
                "",
                f"- Question: {g['question']}",
                f"- Answer key: `{json.dumps(g['truth'])}` — predicted: `{json.dumps(g['predicted'])}`",
                f"- Error category: `{g['category']}`",
                "",
            ]
    else:
        lines.append("_No wrong scored answers in the saved runs._")
        lines.append("")

    lines += [
        "## Baselines and method",
        "",
        "- **oracle** reads the answer key. It must score 100%; this proves the task, the answer and the scorer agree.",
        "- **blind** sees the question text and the answer distribution of its family and answer type, but not the image. Its score should be near chance.",
        "- **majority** always gives the most common answer for its family and answer type.",
        "- **random** picks uniformly among the distinct answers for its family and answer type.",
        "- **human** is scored on the tasks listed in `evidence/human/answers.json` only.",
        "- 95% intervals are Wilson score intervals on scored replies.",
        "- Numbers are rebuilt from `responses.jsonl`; nothing is typed by hand.",
        "",
    ]

    (evidence_dir / "scorecard.md").write_text("\n".join(lines), encoding="utf-8")
    out_json = {
        "task_set": tasks_root.as_posix(),
        "tasks": task_count,
        "master_seed": MASTER_SEED,
        "runs": [
            {
                "spec": r["meta"]["spec"],
                "kind": r["meta"]["kind"],
                "stats": r["meta"]["stats"],
                "overall": r["summary"]["overall"],
                "by_family": r["summary"]["by_family"],
                "by_tier": r["summary"]["by_tier"],
                "by_answer_type": r["summary"]["by_answer_type"],
                "taxonomy": r["summary"]["taxonomy"],
            }
            for r in runs
        ],
        "gallery": gallery,
        "statuses": list(STATUSES),
    }
    (evidence_dir / "scorecard.json").write_text(json.dumps(out_json, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    return out_json
