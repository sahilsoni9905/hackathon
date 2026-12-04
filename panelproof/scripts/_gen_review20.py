"""Generate the Phase 2 visual-review pack: 6 easy / 7 medium / 7 hard."""

from __future__ import annotations

import shutil
from pathlib import Path

from panelproof.config import MASTER_SEED, derive_seed
from panelproof.render import write_render
from panelproof.scene import generate_scene, validate_scene

OUT = Path("tasks/preview20")


def main() -> None:
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)

    plan = (["easy"] * 6) + (["medium"] * 7) + (["hard"] * 7)
    for i, tier in enumerate(plan):
        seed = derive_seed(MASTER_SEED, 100 + i)
        scene = generate_scene(seed, tier)
        errs = validate_scene(scene)
        if errs:
            raise SystemExit(f"invalid scene {tier}/{seed}: {errs}")
        dest = OUT / f"{i:03d}_{scene.scene_id}"
        meta = write_render(scene, dest)
        print(
            f"{i:03d} {tier:6s} readout={scene.show_readout} "
            f"valves={len(scene.valves)} sha={meta['image_sha256'][:12]}"
        )
    print(f"done {len(plan)} → {OUT}")


if __name__ == "__main__":
    main()
