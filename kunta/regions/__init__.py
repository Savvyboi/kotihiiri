"""Region-only data of the wellbeing services counties (hyvinvointialueet, PLAN.md §23.4).

Ported from Terveyshamsteri's `context` and `finances` jobs. Each module fetches one open source
through the polite client and writes deterministic JSON (kunta/jsonio):

- `funding`      VTV campaign-funding disclosures, aluevaalit 2025 → data/{region}/funding.json
- `indicators`   THL Sotkanet indicators per region             → data/alueet/indicators.json
- `procurement`  Hilma notices (TED fallback), matched to items → data/{region}/procurement.json
- `invoices`     purchase invoices on avoindata.fi (home only)  → data/{region}/invoices.json
- `finances`     State Treasury: budget (HTAS) in the shape of kunta/budget.py's municipal files
                 → data/talous/{region}.json + data/talous/items-alueet.json; forecasts (HTPE) and
                 quarterly actuals (HHKNR) → data/{region}/finances.json; residents per region
                 (Statistics Finland 11ra) → data/alueet/population.json
- `bootstrap`    converts Terveyshamsteri's published data branch into the files above, once

Region data lives in the R2 bucket kotihiiri-data like the registry municipalities (§18.4), never
in git. Region ids, names and business ids come from config/regions.yaml.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from ..config import CONFIG_DIR, DATA_DIR

NATIONAL_DIR = DATA_DIR / "alueet"


@dataclass(frozen=True)
class Region:
    id: str
    name_fi: str
    name_sv: str
    short_fi: str
    short_sv: str
    business_id: str


def load_regions(config_dir: Path = CONFIG_DIR) -> dict[str, Region]:
    """config/regions.yaml → {region id: Region}, in file order. Only the fields this package needs;
    the crawl reads the rest through kunta.config."""
    raw = yaml.safe_load((config_dir / "regions.yaml").read_text(encoding="utf-8")) or {}
    out: dict[str, Region] = {}
    for rid, r in (raw.get("regions") or {}).items():
        out[str(rid)] = Region(
            id=str(rid),
            name_fi=r["name_fi"],
            name_sv=r.get("name_sv") or r["name_fi"],
            short_fi=r.get("short_fi") or r["name_fi"],
            short_sv=r.get("short_sv") or r.get("short_fi") or r["name_fi"],
            business_id=str(r["business_id"]),
        )
    return out


def select(regions: dict[str, Region], spec: str) -> dict[str, Region]:
    """`all` or a comma-separated list of region ids. Raises KeyError on an unknown id."""
    if spec.strip() in ("", "all"):
        return regions
    wanted = [s.strip() for s in spec.split(",") if s.strip()]
    unknown = [w for w in wanted if w not in regions]
    if unknown:
        raise KeyError(", ".join(unknown))
    return {w: regions[w] for w in wanted}


def fold(s: str | None) -> str:
    """Lower case, accents folded (ä → a) and whitespace collapsed, for matching names and headers."""
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", s).strip().lower()


def region_of(area: str, regions: dict[str, Region]) -> str | None:
    """Region id for a name such as 'Pohjois-Pohjanmaan hyvinvointialue'. An exact match wins;
    otherwise the longest region name contained in the text, so that 'Pohjois-Pohjanmaan' is not
    taken for 'Pohjanmaan'; otherwise the first word ('Pirkanmaan HVA')."""
    a = fold(area)
    if not a:
        return None
    names = [(fold(n), r.id) for r in regions.values() for n in (r.name_fi, r.name_sv)]
    for n, rid in names:
        if n == a:
            return rid
    inside = [(len(n), rid) for n, rid in names if n in a]
    if inside:
        return max(inside)[1]
    stem = a.split(" ")[0]
    hits = [rid for n, rid in names if n.split(" ")[0] == stem]
    return hits[0] if hits else None


def amount(v: Any) -> float | None:
    """'3 094,00' → 3094.0; '', '-' and other non-numbers → None."""
    if v is None:
        return None
    if isinstance(v, int | float):
        return round(float(v), 2)
    s = re.sub(r"[\s '€\u00a0]", "", str(v)).replace(",", ".")
    if not s or s == "-":
        return None
    try:
        return round(float(s), 2)
    except ValueError:
        return None


def decode(b: bytes) -> str:
    """CSV bytes from a Finnish authority: UTF-8 (with or without BOM), else Windows-1252."""
    try:
        return b.decode("utf-8-sig")
    except UnicodeDecodeError:
        return b.decode("cp1252", errors="replace")
