"""Drop bootstrap-imported meetings that a crawl has since fetched under another id (PLAN.md §23.3).

`scripts/import_terveyshamsteri.py` marks its meetings with `source_ids.import`. A crawled meeting
with the same id already wins there. When the crawler names a body differently (another slug),
the same meeting would exist twice, so an imported meeting is removed when a crawled one on the
same date has the same source URL or a body of the same name (letters only, case folded).
"""

from __future__ import annotations

import re
from pathlib import Path

from . import jsonio
from .config import DATA_DIR

MARK = "terveyshamsteri"


def _norm(name: str) -> str:
    return re.sub(r"[^\w]|_|\d", "", name.casefold())


def prune_imported(place: str, data_dir: Path = DATA_DIR) -> list[Path]:
    root = data_dir / place
    mdir = root / "meetings"
    if not mdir.is_dir():
        return []
    names: dict[str, str] = {}
    bpath = root / "bodies.json"
    if bpath.exists():
        names = {b["id"]: _norm(b.get("name_fi") or "") for b in jsonio.read(bpath)}
    imported: list[tuple[Path, dict]] = []
    crawled_urls: set[tuple[str, str]] = set()
    crawled_bodies: set[tuple[str, str]] = set()
    for path in sorted(mdir.glob("*/*.json")):
        m = jsonio.read(path)["meeting"]
        date = str(m["date"])
        if m.get("source_ids", {}).get("import") == MARK:
            imported.append((path, m))
            continue
        if m.get("source_url"):
            crawled_urls.add((date, m["source_url"]))
        if names.get(m["body_id"]):
            crawled_bodies.add((date, names[m["body_id"]]))
    removed = []
    for path, m in imported:
        date = str(m["date"])
        if (date, m.get("source_url") or "") in crawled_urls or (
            names.get(m["body_id"]) and (date, names[m["body_id"]]) in crawled_bodies
        ):
            path.unlink()
            removed.append(path)
    return removed
