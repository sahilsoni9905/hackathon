from pathlib import Path
import json
from panelproof.scene import Scene
from panelproof.render import angle_to_value

names = [
    "014_hard-5e70ffdb1f981b88",
    "013_hard-5bc5eaaaca80bc89",
    "000_easy-291b2e27b4235138",
    "015_hard-fa7d0a10d938b063",
]
for name in names:
    p = Path("tasks/preview20") / name
    sc = Scene.from_json((p / "scene.json").read_text(encoding="utf-8"))
    man = json.loads((p / "manifest.json").read_text(encoding="utf-8"))
    print("===", name, "readout", sc.show_readout, "===")
    for g in sc.gauges:
        el = next(e for e in man["elements"] if e["tag"] == g.tag and e["type"] == "gauge")
        a = el["needle_angle_deg"]
        rec = angle_to_value(a, g.lo, g.hi)
        ok = abs(rec - g.value) < 1e-6
        print(
            f"  {g.tag:8s} value={g.value:4d} {g.unit:5s} "
            f"angle={a:7.2f} rec={rec:6.2f} ok={ok} text={el['text']}"
        )
