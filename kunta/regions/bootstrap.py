"""One-off import of Terveyshamsteri's published data into the region files (PLAN.md §23.3).

Terveyshamsteri's `data` branch already holds a week-old copy of every source of §23.4. This
converts it into Kotihiiri's files, so regions have context data before the first run of
regions-context.yml; the fetchers then refresh them as usual and their output wins.

    th-data/funding/aluevaalit-2025.json   + th-data/elections/2025/{region}.json (who is elected)
                                            → data/{region}/funding.json
    th-data/indicators/sotkanet.json        → data/alueet/indicators.json
    th-data/procurement/{region}.json       → data/{region}/procurement.json (matched to the items
                                              in data/{region}/meetings/ if there are any yet)
    th-data/procurement/_hilma-index.json   → data/alueet/hilma-index.json
    th-data/invoices/{region}.json          → data/{region}/invoices.json (if present)
    th-data/finances/{region}.json          → data/talous/{region}.json (HTAS),
                                              data/{region}/finances.json (HTPE, HHKNR)
    th-data/finances/population.json        → data/alueet/population.json
    (always)                                → data/talous/items-alueet.json

Terveyshamsteri's line keys (income, staff, state_funding, …) become the budget line keys of
kunta/regions/finances.py; its budget columns -1/0/1/2 become prev/budget/plan1/plan2.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from .. import jsonio
from ..text import strip_pii
from . import Region, fold
from . import finances as fin
from . import funding as fun
from . import indicators as ind
from . import procurement as proc

log = logging.getLogger(__name__)

TH_LINES = {
    "income": "toimintatulot",
    "sales": "myyntitulot",
    "fees": "maksutulot",
    "grants_in": "tuet-ja-avustukset",
    "other_income": "muut-toimintatulot",
    "expenses": "toimintamenot",
    "staff": "henkilostomenot",
    "purchases": "palvelujen-ostot",
    "materials": "aineet-tarvikkeet-ja-tavarat",
    "grants_out": "avustukset",
    "other_expenses": "muut-toimintamenot",
    "operating_margin": "toimintakate",
    "state_funding": "valtion-rahoitus",
    "financial": "rahoitustulot-ja-menot",
    "annual_margin": "vuosikate",
    "depreciation": "poistot-ja-arvonalentumiset",
    "result": "tilikauden-tulos",
    "surplus": "tilikauden-ylijaama-alijaama",
    "investments": "investointimenot-yhteensa-brutto",
    "loans": "lainakanta-31-12",
    "person_years": "henkilotyovuodet",
    "balance_total": "vastaavaa",
    "equity": "oma-paaoma",
    "liabilities": "vieras-paaoma",
    "past_surplus": "edellisten-tilikausien-ylijaama-alijaama",
    "cumulative_surplus": "kertynyt-ylijaama-alijaama",
    "cash": "rahat-ja-pankkisaamiset",
}
TH_COLUMNS = {"-1": "prev", "0": "budget", "1": "plan1", "2": "plan2"}


def _read(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def lines(th: dict[str, float]) -> dict[str, float]:
    return {TH_LINES[k]: v for k, v in th.items() if k in TH_LINES}


def import_funding(th: Path, out: Path, regions: dict[str, Region]) -> dict[str, int]:
    src = _read(th / "funding" / "aluevaalit-2025.json")
    elected: dict[str, dict[str, str]] = {}
    for rid in regions:
        path = th / "elections" / "2025" / f"{rid}.json"
        if path.exists():
            elected[rid] = {
                p["name"]: p["status"] for p in _read(path)["people"] if p.get("status") in fun.RESULTS
            }
    people: dict[tuple[str, str], dict[str, Any]] = {}
    by_num: dict[str, list[dict[str, Any]]] = {}
    for p in src["people"]:
        if p.get("region") not in regions:
            continue
        key = p["number"] or p["name"]
        by_num[key] = [
            {"donor": d["donor"], "amount": d["amount"], "kind": d.get("kind")} for d in p["donors"]
        ]
        people[(p["region"], fold(p["name"]))] = {
            "number": p.get("number"),
            "first_names": p["first_names"],
            "surname": p["surname"],
            "name": p["name"],
            "party": p.get("party") or None,
            "support_group": p.get("support_group"),
            "filed": p.get("filed"),
            "costs_total": p.get("costs_total"),
            "funding_total": p.get("funding_total"),
            "costs": p.get("costs") or [],
            "funding": p.get("funding") or [],
            "late": bool(p.get("late")),
        }
    docs = fun.documents(people, by_num, regions, elected, src.get("files") or {})
    for rid, doc in docs.items():
        jsonio.write(out / rid / "funding.json", doc)
    return {rid: len(d["people"]) for rid, d in docs.items()}


def import_indicators(th: Path, out: Path) -> int:
    src = _read(th / "indicators" / "sotkanet.json")
    items = [
        {
            "key": i["key"],
            "id": i["id"],
            "topic": i["topic"],
            "title": i.get("title") or {},
            "organization": i.get("organization"),
            "decimals": i.get("decimals"),
            "url": i["url"],
            "data": i["data"],
        }
        for i in src["indicators"]
    ]
    jsonio.write(out / "alueet" / "indicators.json", ind.document(items))
    return len(items)


def _notice(n: dict[str, Any]) -> dict[str, Any]:
    n = {k: v for k, v in n.items() if v is not None and k not in ("modified", "winner")}
    if "ytunnus" in n:
        n.pop("ytunnus")
    for k in ("title", "title_sv", "description"):
        if isinstance(n.get(k), str):
            n[k] = strip_pii(n[k])
    if n["source"] == "hilma":
        n.setdefault("winners", [])
    return n


def import_procurement(th: Path, out: Path, regions: dict[str, Region]) -> dict[str, int]:
    counts = {}
    index = th / "procurement" / "_hilma-index.json"
    if index.exists():
        jsonio.write(out / "alueet" / "hilma-index.json", {"fields": _read(index)})
    for rid, region in regions.items():
        path = th / "procurement" / f"{rid}.json"
        if not path.exists():
            continue
        src = _read(path)
        doc = proc.procurement_document(
            region, dict(src.get("status") or {}), [_notice(n) for n in src.get("notices", [])]
        )
        proc.link_items(doc, region, out)
        jsonio.write(out / rid / "procurement.json", doc)
        counts[rid] = len(doc["notices"])
    return counts


def import_invoices(th: Path, out: Path, regions: dict[str, Region]) -> dict[str, int]:
    counts = {}
    for rid in regions:
        path = th / "invoices" / f"{rid}.json"
        if not path.exists():
            continue
        src = _read(path)
        files = []
        for f in src.get("files", []):
            f = {("licence" if k == "license" else k): v for k, v in f.items()}
            for y in (f.get("years") or {}).values():
                for s in y.get("suppliers", []):
                    s["business_id"] = s.pop("ytunnus", None)
                    s["name"], s["business_id"] = invoice_supplier(s["name"], s["business_id"])
            files.append(f)
        jsonio.write(
            out / rid / "invoices.json",
            {"region": rid, "source": src.get("source"), "files": sorted(files, key=lambda f: f["url"])},
        )
        counts[rid] = len(files)
    return counts


def invoice_supplier(name: str, business_id: str | None) -> tuple[str, str | None]:
    from .invoices import _supplier

    n, b = _supplier(name, business_id or "")
    return n, b or None


def import_finances(th: Path, out: Path, regions: dict[str, Region]) -> dict[str, int]:
    talous = out / "talous"
    jsonio.write(talous / "items-alueet.json", fin.items_document())
    counts = {}
    for rid, region in regions.items():
        path = th / "finances" / f"{rid}.json"
        if not path.exists():
            continue
        years, reports = [], []
        for d in _read(path).get("documents", []):
            approved = (d.get("approved") or "")[:19]
            if d["report"] == fin.BUDGET:
                columns = {TH_COLUMNS[c]: lines(v) for c, v in d["columns"].items() if c in TH_COLUMNS}
                years.append(fin.budget_year(int(d["period"]), d.get("stage"), approved, d["url"], columns))
            elif d["report"] in fin.OUTCOMES:
                values = lines(d["columns"].get("", {}))
                reports.append(
                    fin.outcome_report(d["report"], d["period"], d.get("stage"), approved, d["url"], values)
                )
        jsonio.write(talous / f"{rid}.json", fin.budget_document(region, years))
        jsonio.write(out / rid / "finances.json", fin.outcomes_document(region, reports))
        counts[rid] = len(years) + len(reports)
    pop = th / "finances" / "population.json"
    if pop.exists():
        src = _read(pop)
        data = {rid: v for rid, v in src["regions"].items() if rid in regions}
        jsonio.write(out / "alueet" / "population.json", {"source": src["source"], "regions": data})
    return counts


def run(th: Path, out: Path, regions: dict[str, Region]) -> dict[str, Any]:
    """Import everything; returns counts per source."""
    summary: dict[str, Any] = {}
    for name, fn in (
        ("funding", lambda: import_funding(th, out, regions)),
        ("indicators", lambda: import_indicators(th, out)),
        ("procurement", lambda: import_procurement(th, out, regions)),
        ("invoices", lambda: import_invoices(th, out, regions)),
        ("finances", lambda: import_finances(th, out, regions)),
    ):
        try:
            summary[name] = fn()
        except FileNotFoundError as exc:
            log.warning("%s: %s", name, exc)
            summary[name] = "missing"
    return summary
