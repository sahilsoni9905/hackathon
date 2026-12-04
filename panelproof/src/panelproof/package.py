"""Write a complete Track 2 task folder from a scene + question."""

from __future__ import annotations

import hashlib
import json
import random
from pathlib import Path
from typing import Any

from .config import MASTER_SEED, TIER_NAMES, derive_seed
from .oracle import recompute
from .questions import FAMILIES, QuestionSpec, sample_question
from .render import write_render
from .scene import Scene, generate_scene, validate_scene


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def write_task(
    scene: Scene,
    spec: QuestionSpec,
    out_dir: str | Path,
) -> dict[str, Any]:
    """Render panel and write question/answer/meta alongside."""
    out = Path(out_dir)
    meta = write_render(scene, out)
    q_public = spec.to_public()
    a_payload = spec.to_answer()
    q_text = json.dumps(q_public, sort_keys=True, indent=2) + "\n"
    a_text = json.dumps(a_payload, sort_keys=True, indent=2) + "\n"
    (out / "question.json").write_text(q_text, encoding="utf-8")
    (out / "answer.json").write_text(a_text, encoding="utf-8")

    # Oracle agreement check before sealing meta.
    recomputed = recompute(spec.family, scene, spec.params)
    if spec.family in ("F2", "F5"):
        assert sorted(recomputed) == sorted(spec.answer), (recomputed, spec.answer)
    else:
        assert recomputed == spec.answer, (recomputed, spec.answer)

    meta.update(
        {
            "family": spec.family,
            "answer_type": spec.answer_type,
            "question_sha256": _sha(q_text),
            "answer_sha256": _sha(a_text),
            "references": list(spec.references),
        }
    )
    (out / "meta.json").write_text(json.dumps(meta, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    return meta


def generate_task(
    seed: int,
    tier: str,
    out_dir: str | Path,
    *,
    prefer_family: str | None = None,
    question_salt: int = 0,
) -> dict[str, Any]:
    """Generate scene + question and write a task folder."""
    scene = generate_scene(seed, tier)
    errs = validate_scene(scene)
    if errs:
        raise ValueError(f"invalid scene: {errs}")
    rng = random.Random((seed ^ (question_salt * 0x9E3779B97F4A7C15)) & 0xFFFFFFFFFFFFFFFF)
    spec = sample_question(scene, rng, prefer_family=prefer_family)
    return write_task(scene, spec, out_dir)


def generate_batch(
    n: int,
    out_root: str | Path,
    *,
    master_seed: int = MASTER_SEED,
    start_index: int = 0,
) -> list[dict[str, Any]]:
    """Generate N tasks spanning all six families (round-robin prefer)."""
    out_root = Path(out_root)
    out_root.mkdir(parents=True, exist_ok=True)
    written: list[dict[str, Any]] = []
    for i in range(n):
        tier = TIER_NAMES[i % len(TIER_NAMES)]
        prefer = FAMILIES[i % len(FAMILIES)]
        seed = derive_seed(master_seed, start_index + i)
        dest = out_root / f"{i:03d}_{tier}_{prefer}"
        # Retry with salt if preferred family cannot be sampled from this scene.
        meta = None
        last_err: Exception | None = None
        for salt in range(8):
            try:
                # Unique folder per attempt only for the successful write
                scene = generate_scene(seed, tier)
                rng = random.Random((seed ^ ((salt + 1) * 0x9E3779B97F4A7C15)) & 0xFFFFFFFFFFFFFFFF)
                spec = sample_question(scene, rng, prefer_family=prefer)
                dest = out_root / f"{i:03d}_{scene.scene_id}_{spec.family}"
                if dest.exists():
                    # overwrite cleanly
                    import shutil

                    shutil.rmtree(dest)
                meta = write_task(scene, spec, dest)
                meta["path"] = str(dest)
                break
            except Exception as exc:  # noqa: BLE001 — batch must keep trying
                last_err = exc
                continue
        if meta is None:
            raise RuntimeError(f"failed to generate task {i}: {last_err}")
        written.append(meta)
    return written
