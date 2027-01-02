"""Build site/src/data/overworld/{slug}.json from data/overworld/src/{slug}.json (kunta.overworld.model).

Runs anywhere (no network): ranks landmarks, clusters dining streets, frames the camera. The
`generatedAt` stamp is the source file's OSM extract month, not the clock, so a rebuild of
unchanged input writes nothing (PLAN.md §2.2 rule 10).

    python scripts/overworld/build.py [slug ...]
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from kunta import jsonio  # noqa: E402
from kunta.overworld import geo, model  # noqa: E402

SRC = ROOT / "data" / "overworld" / "src"
OUT = ROOT / "site" / "src" / "data" / "overworld"


def main(argv: list[str]) -> None:
    cfg = yaml.safe_load((ROOT / "config" / "overworld.yaml").read_text(encoding="utf-8"))
    slugs = argv or sorted(p.stem for p in SRC.glob("*.json"))
    # Landmarks that have their own drawing rank as heroes (the site picks the drawing itself).
    overrides = json.loads(
        (ROOT / "site" / "src" / "data" / "overworld-landmarks.json").read_text(encoding="utf-8")
    )
    for slug in slugs:
        path = SRC / f"{slug}.json"
        if not path.exists():
            print(f"{slug}: no source file", file=sys.stderr)
            continue
        src = jsonio.read(path)
        entry = cfg["municipalities"].get(slug, {})
        bespoke = [o["name"] for o in overrides if o["city"] == slug and o.get("name")]
        data = model.build(
            src, geo.lonlat_to_xy, geo.xy_to_lonlat, src.get("extract_date", ""), entry, bespoke
        )
        out = OUT / f"{slug}.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        changed = jsonio.write(out, data)
        t1 = sum(1 for p in data["pois"] if p["tier"] == 1) + sum(1 for z in data["zones"] if z["tier"] == 1)
        print(
            f"{slug}: {len(data['pois'])} landmarks ({t1} tier 1), {len(data['zones'])} dining zones, "
            f"{out.stat().st_size >> 10} KB{'' if changed else ' (unchanged)'}"
        )


if __name__ == "__main__":
    main(sys.argv[1:])
