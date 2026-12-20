"""Purchase invoices (ostolaskudata) that regions publish on avoindata.fi (PLAN.md §23.4).

Publishing purchase invoices is voluntary for now, so only some regions do it, usually as one CSV
per year. We find the datasets through avoindata.fi's CKAN API by title or publisher, download the
CSV files and keep only a summary per year: total, top suppliers and top account groups. The rows
stay at the source and every summary links to its file. A file whose columns we cannot recognise is
listed with an error instead of being guessed at. Ported from Terveyshamsteri's invoices.py.

Where it runs: avoindata.fi answers 403 to GitHub's servers, so `kunta region-data invoices` runs
from Savvas's computer (scripts/crawl_local.py). Robots: the CKAN package search and the dataset
resource downloads on avoindata.suomi.fi are in `robots_exceptions` (approved by Savvas 2026-12-20);
files a region hosts elsewhere follow that host's robots.txt.

Suppliers are businesses and public bodies; a row whose supplier looks like a private person
(no business id and a name without a company form) is summed under "Yksityishenkilöt" instead of
being named.

Output `data/{region}/invoices.json` (only for regions that publish):

    {"region", "source", "files": [{"dataset", "dataset_url", "url", "name", "modified", "licence",
       "years": {year: {"total", "rows", "supplier_count",
                        "suppliers": [{"name", "business_id", "amount", "invoices"}] (top 50),
                        "accounts": [{"name", "amount"}] (top 25)}}
       | "error": str}]}
"""

from __future__ import annotations

import csv
import io
import logging
import re
from collections import defaultdict
from pathlib import Path
from typing import Any
from urllib.parse import quote

import orjson

from .. import jsonio
from ..config import DATA_DIR
from . import Region, amount, decode, fold

log = logging.getLogger(__name__)

HOST = "avoindata.suomi.fi"
CKAN = "https://avoindata.suomi.fi/data/api/3/action"
DATASET = "https://avoindata.suomi.fi/data/fi/dataset/{name}"
SOURCE = "https://avoindata.suomi.fi/data/fi/dataset/?q=ostolasku"
QUERIES = ("ostolaskudata", "ostolaskut hyvinvointialue", "ostolasku")
TOP_SUPPLIERS = 50
TOP_ACCOUNTS = 25
PRIVATE = "Yksityishenkilöt"
COMPANY = re.compile(
    r"\b(oy|oyj|ab|ky|ay|tmi|ry|rf|sr|osk|oy ab|ltd|limited|gmbh|inc|as|a/s|kunta|kaupunki|säätiö|"
    r"yhtymä|hyvinvointialue|seurakunta|yliopisto|valtio|virasto|laitos|keskus|liitto|stiftelse|"
    r"stad|kommun|oü|sa|bv|nv|ag|plc|corp|aps)\b",
    re.I,
)


def find_datasets(packages: list[dict[str, Any]], region: Region) -> list[dict[str, Any]]:
    """Datasets whose title or publisher names the region and that are about purchase invoices."""
    stem = fold(region.name_fi)  # "pohjois-savon hyvinvointialue"
    out = []
    for p in packages:
        title = fold(p.get("title") or (p.get("title_translated") or {}).get("fi") or p.get("name") or "")
        org = fold((p.get("organization") or {}).get("title") or "")
        name = fold(p.get("name") or "").replace("-", "")
        if "ostolasku" not in title.replace(" ", "") and "ostolasku" not in name:
            continue
        if stem in title or stem in org:
            out.append(p)
    return sorted(out, key=lambda p: p.get("name") or "")


def _col(head: list[str], *patterns: str) -> str | None:
    for p in patterns:
        for h in head:
            if re.search(p, fold(h)):
                return h
    return None


def _supplier(name: str, business_id: str) -> tuple[str, str]:
    if business_id or COMPANY.search(name) or not name or name == "?":
        return name or "?", business_id
    return PRIVATE, ""


def summarize_rows(text: str) -> dict[str, Any]:
    """{year: summary} from one invoice CSV."""
    text = text.lstrip("\ufeff")
    first = text.split("\n", 1)[0]
    delim = max((";", ",", "\t"), key=first.count)
    reader = csv.DictReader(io.StringIO(text), delimiter=delim)
    head = list(reader.fieldnames or [])
    c_sup = _col(
        head, r"toimittaja.*nimi", r"toimittajan nimi", r"^toimittaja$", r"supplier", r"leverantor", r"^nimi$"
    )
    c_bid = _col(head, r"y-?tunnus", r"business id", r"toimittaja.*tunnus")
    c_sum = _col(head, r"summa", r"euro", r"maara", r"amount", r"belopp", r"veroton", r"netto")
    c_date = _col(head, r"tositepaiv", r"paivamaara", r"pvm", r"date", r"datum", r"kirjaus", r"laskun pvm")
    c_year = _col(head, r"^vuosi$", r"year", r"^ar$")
    c_acc = _col(head, r"tili.*nimi", r"tiliryhm", r"kustannuslaji", r"^tili$", r"account", r"konto")
    if not (c_sup and c_sum and (c_date or c_year)):
        raise ValueError(f"unrecognised columns: {head[:20]}")
    years: dict[str, dict[str, Any]] = {}
    sup: dict[str, dict[tuple[str, str], list[float]]] = defaultdict(lambda: defaultdict(lambda: [0.0, 0]))
    acc: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for row in reader:
        v = amount(row.get(c_sum))
        if v is None:
            continue
        y = (row.get(c_year) or "").strip() if c_year else ""
        if not y and c_date:
            m = re.search(r"(20\d\d)", row.get(c_date) or "")
            y = m.group(1) if m else ""
        if not y:
            continue
        yr = years.setdefault(y, {"total": 0.0, "rows": 0})
        yr["total"] += v
        yr["rows"] += 1
        key = _supplier((row.get(c_sup) or "").strip(), (row.get(c_bid) or "").strip() if c_bid else "")
        s = sup[y][key]
        s[0] += v
        s[1] += 1
        if c_acc:
            acc[y][(row.get(c_acc) or "").strip() or "?"] += v
    for y, yr in years.items():
        yr["total"] = round(yr["total"], 2)
        yr["supplier_count"] = len(sup[y])
        ranked = sorted(sup[y].items(), key=lambda kv: (-kv[1][0], kv[0]))[:TOP_SUPPLIERS]
        yr["suppliers"] = [
            {"name": n, "business_id": b or None, "amount": round(a, 2), "invoices": c}
            for (n, b), (a, c) in ranked
        ]
        yr["accounts"] = [
            {"name": n, "amount": round(a, 2)}
            for n, a in sorted(acc[y].items(), key=lambda kv: (-kv[1], kv[0]))[:TOP_ACCOUNTS]
        ]
    return years


def fetch_invoices(client, regions: dict[str, Region], data_dir: Path = DATA_DIR) -> dict[str, str]:
    """Write data/{region}/invoices.json for each region that publishes invoice data. A file whose
    modification stamp has not changed keeps last run's summary without a download."""
    packages: dict[str, dict] = {}
    for q in QUERIES:
        resp = client.get(f"{CKAN}/package_search?q={quote(q)}&rows=1000")
        if resp.status != 200:
            raise RuntimeError(f"avoindata.fi package_search: HTTP {resp.status}")
        for p in orjson.loads(resp.content)["result"]["results"]:
            packages[p["id"]] = p
    status: dict[str, str] = {}
    for rid, region in regions.items():
        sets = find_datasets(list(packages.values()), region)
        if not sets:
            continue
        path = data_dir / rid / "invoices.json"
        old = {f["url"]: f for f in (jsonio.read(path).get("files", []) if path.exists() else [])}
        files = []
        for p in sets:
            for res in p.get("resources", []):
                url = res.get("url") or ""
                fmt = (res.get("format") or "").lower()
                if "csv" not in fmt and not url.lower().split("?")[0].endswith(".csv"):
                    continue
                stamp = res.get("last_modified") or res.get("metadata_modified") or ""
                f: dict[str, Any] = {
                    "dataset": p.get("title"),
                    "dataset_url": DATASET.format(name=p["name"]),
                    "url": url,
                    "name": res.get("name"),
                    "modified": stamp,
                    "licence": p.get("license_title"),
                }
                prev = old.get(url)
                if prev and prev.get("modified") == stamp and "years" in prev:
                    files.append(prev)
                    continue
                try:
                    resp = client.get(url)
                    if resp.status != 200:
                        raise RuntimeError(f"HTTP {resp.status}")
                    f["years"] = summarize_rows(decode(resp.content))
                except Exception as exc:  # noqa: BLE001 - one bad file must not stop the rest
                    log.warning("invoice file %s: %s", url, exc)
                    f["error"] = str(exc)[:300]
                files.append(f)
        jsonio.write(path, {"region": rid, "source": SOURCE, "files": sorted(files, key=lambda f: f["url"])})
        ok = sum(1 for f in files if "years" in f)
        status[rid] = f"{ok}/{len(files)} files from {len(sets)} datasets"
    return status
