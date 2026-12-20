"""2025 regional election (aluevaalit) candidates from Statistics Finland's PxWeb API (PLAN.md §23.4).

One table per wellbeing services county ("Ehdokkaiden äänimäärä ja valintatieto aluevaaleissa,
<county>, 2025"), the same tables Terveyshamsteri reads (its scraper/terveyshamsteri/elections.py).
Candidate labels read "Sukunimi Etunimi / PUOLUE / …"; the result code is 1 elected, 2 deputy,
3 not elected.

The results are final, so each region's candidates are kept in `data/{region}/aluevaalit-2025.json`
once fetched (in R2 with the rest of the region's data, never in git, §23.2). The bootstrap import
(scripts/import_terveyshamsteri.py) writes that file from Terveyshamsteri's elections/2025/, which
lists elected councillors and deputies only, so `kunta people` works without the network.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import orjson

from .. import jsonio
from ..http import PoliteClient
from ..roster import PartyRow, split_name

log = logging.getLogger(__name__)

HOST = "pxdata.stat.fi"
API = f"https://{HOST}/PxWeb/api/v1/fi/StatFin/alvaa/"
PAGE = "https://pxdata.stat.fi/PxWeb/pxweb/fi/StatFin/StatFin__alvaa/statfin_alvaa_pxt_{table}/"
SOURCE = "statfin-alvaa-2025"
YEAR = 2025
RESULTS = {1: "elected", 2: "deputy", 3: "not_elected"}

# region id → table, as in Terveyshamsteri's elections.TABLES
TABLES = {
    "ita-uusimaa": "14z8.px",
    "keski-uusimaa": "14z9.px",
    "lansi-uusimaa": "14za.px",
    "vantaa-kerava": "14zb.px",
    "varsinais-suomi": "14zc.px",
    "satakunta": "14zd.px",
    "kanta-hame": "14ze.px",
    "pirkanmaa": "14zf.px",
    "paijat-hame": "14zg.px",
    "kymenlaakso": "14zh.px",
    "etela-karjala": "14zi.px",
    "etela-savo": "14zj.px",
    "pohjois-savo": "14zk.px",
    "pohjois-karjala": "14zl.px",
    "keski-suomi": "14zm.px",
    "etela-pohjanmaa": "14zn.px",
    "pohjanmaa": "14zp.px",
    "keski-pohjanmaa": "14zq.px",
    "pohjois-pohjanmaa": "14zr.px",
    "kainuu": "14zs.px",
    "lappi": "14zt.px",
}


def cache_path(data_dir: Path, region: str) -> Path:
    return data_dir / region / f"aluevaalit-{YEAR}.json"


def cache_doc(region: str, candidates: list[dict[str, Any]], complete: bool) -> dict[str, Any]:
    """The cached file: candidates sorted by name and party. `complete` is false when only elected
    councillors and deputies are listed (Terveyshamsteri's copy)."""
    table = TABLES[region]
    return {
        "region": region,
        "year": YEAR,
        "source": PAGE.format(table=table),
        "complete": complete,
        "candidates": sorted(
            (
                {k: c[k] for k in ("name", "party", "result", "votes") if c.get(k) is not None}
                for c in candidates
            ),
            key=lambda c: (c["name"], c["party"], c.get("votes") or 0),
        ),
    }


def _int(v: Any) -> int | None:
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def parse_jsonstat(doc: dict[str, Any]) -> list[dict[str, Any]]:
    """One dict (name, party, result, votes) per candidate of a json-stat2 table whose dimensions
    are year × candidate × content, values row-major in `id` order."""
    ids: list[str] = doc["id"]
    sizes: list[int] = doc["size"]
    dims = doc["dimension"]
    cand_dim = next(d for d in ids if d.startswith("vaaliehdokas"))
    cont_dim = next(d for d in ids if d.lower().startswith("contents") or d == "Tiedot")
    cand_index = dims[cand_dim]["category"]["index"]
    cand_label = dims[cand_dim]["category"]["label"]
    cont_index = dims[cont_dim]["category"]["index"]
    if isinstance(cand_index, list):
        cand_index = {c: i for i, c in enumerate(cand_index)}
    if isinstance(cont_index, list):
        cont_index = {c: i for i, c in enumerate(cont_index)}
    strides = [1] * len(sizes)
    for i in range(len(sizes) - 2, -1, -1):
        strides[i] = strides[i + 1] * sizes[i + 1]
    ci, ki = ids.index(cand_dim), ids.index(cont_dim)
    k_votes = next((c for c in cont_index if "aanet_yht" in c), None)
    k_result = next((c for c in cont_index if "valinta" in c), None)

    def value(pos: int, content: str | None) -> Any:
        if content is None:
            return None
        return doc["value"][pos * strides[ci] + cont_index[content] * strides[ki]]

    out = []
    for code, pos in cand_index.items():
        parts = [p.strip() for p in cand_label.get(code, "").split(" / ")]
        if len(parts) < 2 or not parts[0] or not parts[1]:
            continue  # totals
        out.append(
            {
                "name": parts[0],
                "party": parts[1],
                "result": RESULTS.get(_int(value(pos, k_result)) or 0, "not_elected"),
                "votes": _int(value(pos, k_votes)),
            }
        )
    return out


def fetch(client: PoliteClient, region: str) -> list[dict[str, Any]]:
    url = API + TABLES[region]
    query = {
        "query": [{"code": "timeperiod_y", "selection": {"filter": "item", "values": [str(YEAR)]}}],
        "response": {"format": "json-stat2"},
    }
    resp = client.post_json(url, query)
    candidates = parse_jsonstat(orjson.loads(resp.content))
    if not candidates:
        raise ValueError(f"{url}: no candidates")
    return candidates


def rows_from_cache(doc: dict[str, Any]) -> list[PartyRow]:
    rows = []
    for c in doc.get("candidates", []):
        surname, first = split_name(c["name"])
        rows.append(
            PartyRow(
                name=c["name"],
                party=c["party"],
                result=c["result"],
                source=SOURCE,
                votes=c.get("votes"),
                surname=surname,
                first=first,
            )
        )
    return rows


def load(region: str, data_dir: Path, client: PoliteClient | None = None) -> list[PartyRow]:
    """The region's candidates: from the cache, else from the API (written to the cache)."""
    path = cache_path(data_dir, region)
    if not path.exists():
        if client is None or region not in TABLES:
            return []
        jsonio.write(path, cache_doc(region, fetch(client, region), complete=True))
    return rows_from_cache(jsonio.read(path))


def from_terveyshamsteri(region: str, doc: dict[str, Any]) -> dict[str, Any]:
    """Terveyshamsteri's elections/2025/{region}.json (elected and deputies) → the cache format."""
    results = {"elected": "elected", "deputy": "deputy"}
    candidates = [
        {
            "name": p["official_name"],
            "party": p["party"],
            "result": results[p["status"]],
            "votes": p.get("votes"),
        }
        for p in doc.get("people", [])
        if p.get("status") in results and p.get("official_name") and p.get("party")
    ]
    return cache_doc(region, candidates, complete=False)
