"""Region finances from the State Treasury's open API (PLAN.md §19, §23.4).

Every wellbeing services county reports to the State Treasury (Valtiokonttori) through the same
open service as the municipalities (kunta/budget.py: same dataset list, figures URLs and taxonomy
files, CC BY 4.0, no key, no robots.txt on the hosts). Regions file other report codes:

- HTAS: budget for the year and the plan for the two after it, plus last year's amended budget.
  This is the region counterpart of the municipal KTAS, so it is written in exactly the shape of
  kunta/budget.py's files: `data/talous/{region}.json` with `years[].values[line][column]`, columns
  prev / budget / plan1 / plan2, and line keys that are the KTAS keys wherever the line means the
  same thing (toimintatulot, henkilostomenot, toimintakate, vuosikate, lainakanta-31-12, …). The
  existing /{city}/talous pages can read it; their line list for regions is
  `data/talous/items-alueet.json` (same format as items.json). Differences a page must know: regions
  have no tax revenue or central government transfers (verotulot, valtionosuudet) but one line,
  `valtion-rahoitus` (central government funding); there is no tax rate line.
- HTPE: the year-end forecast each region makes with its half-year report.
- HHKNR: quarterly cumulative accounts; period YYYYC12 is the year's preliminary outcome, the
  latest quarter shows the year so far. Includes the balance sheet: the accumulated deficit
  (`kertynyt-ylijaama-alijaama`) matters because a region must cover it within a set time.

HTPE and HHKNR do not fit the budget shape (one column, other periods), so they go to
`data/{region}/finances.json`:

    {"region", "business_id", "source", "reports": [{"key": "HHKNR/2025C12", "report", "period",
      "stage", "approved", "source_url", "values": {line key: €}}]}       # sorted by key

Residents per region (for per-resident figures) from Statistics Finland's table 11ra, by region
name: `data/alueet/population.json` = {"source", "regions": {region: {year: {"population",
"over64_share"}}}}.

Lines are matched by their Finnish names rather than cell codes, because codes change between
taxonomy versions while the names stay put (Terveyshamsteri's finances.py, which this ports).
"""

from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Any

import orjson

from .. import jsonio
from ..budget import DATASETS_URL, STAGES, TAXONOMY_URL
from ..config import DATA_DIR
from . import NATIONAL_DIR, Region, region_of

log = logging.getLogger(__name__)

HOSTS = {
    "prodkuntarest.westeurope.cloudapp.azure.com",
    "api.tutkihallintoa.fi",
    "tkdpprodjrpstacc02.blob.core.windows.net",
}
POPULATION_HOST = "pxdata.stat.fi"
SOURCE = {
    "name": "Valtiokonttori, Kuntien ja hyvinvointialueiden taloustietopalvelu",
    "url": "https://www.tutkihallintoa.fi/hyvinvointialueiden-talous/",
    "licence": "CC BY 4.0",
}
FIRST_YEAR = 2023  # the regions started on 1.1.2023
BUDGET = "HTAS"
OUTCOMES = ("HTPE", "HHKNR")
TALOUS_DIR = DATA_DIR / "talous"

# Line key → (order, level, fi, sv, en). Keys and labels follow data/talous/items.json where the
# line exists for municipalities; totals in capitals, as the Treasury prints them.
LINES: dict[str, tuple[int, int, str, str, str]] = {
    "toimintatulot": (2, 1, "Toimintatulot", "Verksamhetsintäkter", "Operating income"),
    "myyntitulot": (3, 2, "Myyntitulot", "Försäljningsintäkter", "Sales income"),
    "maksutulot": (4, 2, "Maksutulot", "Avgiftsintäkter", "Fee income"),
    "tuet-ja-avustukset": (5, 2, "Tuet ja avustukset", "Understöd och bidrag", "Subsidies and grants"),
    "muut-toimintatulot": (
        6,
        2,
        "Muut toimintatulot",
        "Övriga verksamhetsintäkter",
        "Other operating income",
    ),
    "toimintamenot": (9, 1, "Toimintamenot", "Omkostnader", "Operating expenses"),
    "henkilostomenot": (10, 2, "Henkilöstömenot", "Personalkostnader", "Staff expenditure"),
    "palvelujen-ostot": (11, 2, "Palvelujen ostot", "Köp av tjänster", "Services purchased"),
    "aineet-tarvikkeet-ja-tavarat": (
        12,
        2,
        "Aineet, tarvikkeet ja tavarat",
        "Material, förnödenheter och varor",
        "Raw materials and consumables",
    ),
    "avustukset": (13, 2, "Avustukset", "Bidrag", "Subsidies"),
    "muut-toimintamenot": (14, 2, "Muut toimintamenot", "Övriga omkostnader", "Other operating expenditure"),
    "toimintakate": (15, 1, "TOIMINTAKATE", "Verksamhetsbidrag", "Operating margin"),
    "valtion-rahoitus": (16, 1, "Valtion rahoitus", "Statlig finansiering", "Central government funding"),
    "rahoitustulot-ja-menot": (
        18,
        1,
        "Rahoitustulot ja -menot",
        "Finansiella intäkter och kostnader",
        "Financial revenue (+) and expenditure (-)",
    ),
    "vuosikate": (19, 1, "VUOSIKATE", "Årsbidrag", "Annual margin"),
    "poistot-ja-arvonalentumiset": (
        20,
        1,
        "Poistot ja arvonalentumiset",
        "Avskrivningar och nedskrivningar",
        "Depreciations and write-downs",
    ),
    "tilikauden-tulos": (
        22,
        1,
        "TILIKAUDEN TULOS",
        "Räkenskapsperiodens resultat",
        "Results for the financial year",
    ),
    "tilikauden-ylijaama-alijaama": (
        24,
        1,
        "TILIKAUDEN YLIJÄÄMÄ (ALIJÄÄMÄ)",
        "Räkenskapsperiodens överskott (underskott)",
        "Surplus for the financial year (deficit)",
    ),
    "investointimenot-yhteensa-brutto": (
        25,
        1,
        "Investointimenot yhteensä (brutto)",
        "Investeringsutgifter totalt (brutto)",
        "Investment expenditure, total (gross)",
    ),
    "lainakanta-31-12": (39, 1, "Lainakanta 31.12.", "Lånestock 31.12", "Loan stock, 31 December"),
    "henkilotyovuodet": (40, 1, "Henkilötyövuodet", "Årsverken", "Person-years"),
    # Balance sheet (HHKNR only).
    "vastaavaa": (50, 1, "VASTAAVAA", "Aktiva", "Assets, total"),
    "oma-paaoma": (51, 1, "Oma pääoma", "Eget kapital", "Equity"),
    "edellisten-tilikausien-ylijaama-alijaama": (
        52,
        2,
        "Edellisten tilikausien ylijäämä (alijäämä)",
        "Överskott (underskott) från tidigare räkenskapsperioder",
        "Surplus (deficit) from previous financial years",
    ),
    "kertynyt-ylijaama-alijaama": (
        53,
        2,
        "Kertynyt ylijäämä (alijäämä)",
        "Ackumulerat överskott (underskott)",
        "Accumulated surplus (deficit)",
    ),
    "vieras-paaoma": (54, 1, "Vieras pääoma", "Främmande kapital", "Liabilities"),
    "rahat-ja-pankkisaamiset": (55, 1, "Rahat ja pankkisaamiset", "Kassa och bank", "Cash and bank"),
}

# Normalised Treasury line name → line key. Budgets say tulot/menot, accounts tuotot/kulut.
NAMES = {
    "toimintatuotot": "toimintatulot",
    "toimintatulot": "toimintatulot",
    "myyntituotot": "myyntitulot",
    "myyntitulot": "myyntitulot",
    "maksutuotot": "maksutulot",
    "maksutulot": "maksutulot",
    "tuet ja avustukset": "tuet-ja-avustukset",
    "muut toimintatuotot": "muut-toimintatulot",
    "muut toimintatulot": "muut-toimintatulot",
    "toimintakulut": "toimintamenot",
    "toimintamenot": "toimintamenot",
    "henkilöstökulut": "henkilostomenot",
    "henkilöstömenot": "henkilostomenot",
    "palvelujen ostot": "palvelujen-ostot",
    "aineet, tarvikkeet ja tavarat": "aineet-tarvikkeet-ja-tavarat",
    "avustukset": "avustukset",
    "muut toimintakulut": "muut-toimintamenot",
    "muut toimintamenot": "muut-toimintamenot",
    "toimintakate": "toimintakate",
    "valtion rahoitus": "valtion-rahoitus",
    "rahoitustuotot ja -kulut": "rahoitustulot-ja-menot",
    "rahoitustuotot (+) ja -kulut (-)": "rahoitustulot-ja-menot",
    "rahoitustulot (+) ja -menot (-)": "rahoitustulot-ja-menot",
    "rahoitustuotot ja -kulut + (-)": "rahoitustulot-ja-menot",
    "rahoitustulot ja -menot": "rahoitustulot-ja-menot",
    "vuosikate": "vuosikate",
    "poistot ja arvonalentumiset": "poistot-ja-arvonalentumiset",
    "tilikauden tulos": "tilikauden-tulos",
    "tilikauden ylijäämä (alijäämä)": "tilikauden-ylijaama-alijaama",
    "investointimenot yhteensä (brutto)": "investointimenot-yhteensa-brutto",
    "investointimenot": "investointimenot-yhteensa-brutto",
    "lainakanta 31.12.": "lainakanta-31-12",
    "henkilötyövuodet": "henkilotyovuodet",
    "vastaavaa": "vastaavaa",
    "oma pääoma": "oma-paaoma",
    "vieras pääoma": "vieras-paaoma",
    "edellisten tilikausien ylijäämä (alijäämä)": "edellisten-tilikausien-ylijaama-alijaama",
    "pitkäaikainen (korollinen vieras pääoma)": "_loans_long",
    "lyhytaikainen (korollinen vieras pääoma)": "_loans_short",
    "rahat ja pankkisaamiset": "rahat-ja-pankkisaamiset",
}
# Top-level lines whose sub-lines can share a name with another top-level line ("Avustukset").
TOP_ONLY = {
    "toimintatulot",
    "toimintamenot",
    "toimintakate",
    "valtion-rahoitus",
    "rahoitustulot-ja-menot",
    "vuosikate",
    "poistot-ja-arvonalentumiset",
    "tilikauden-tulos",
    "tilikauden-ylijaama-alijaama",
    "investointimenot-yhteensa-brutto",
    "lainakanta-31-12",
    "henkilotyovuodet",
    "vastaavaa",
}
BUDGET_COLUMNS = {
    "laadintakauden talousarvio 202x-1 (mukaan lukien talousarviomuutokset)": "prev",
    "laadintakauden talousarvio 202x-1": "prev",
    "talousarvio 202x": "budget",
    "taloussuunnitelma 202x+1": "plan1",
    "taloussuunnitelma 202x+2": "plan2",
}
COLUMN_ORDER = {1: "prev", 2: "budget", 3: "plan1", 4: "plan2"}


def norm(name: str | None) -> str:
    """'   4000-4299 Henkilöstökulut' → 'henkilöstökulut'; 'TILIKAUDEN TULOS' → 'tilikauden tulos'."""
    s = re.sub(r"\s+", " ", (name or "")).strip().lower()
    s = re.sub(r"^\d{4}(-\d{4})?\s+", "", s)
    return s.removesuffix(", tili").strip()


def line_key(entry: dict[str, Any]) -> str | None:
    key = NAMES.get(norm(entry.get("tunnusluku")))
    if key is None:
        return None
    if key in TOP_ONLY and int(entry.get("taso") or 1) > 2:
        return None
    return key


def budget_column(entry: dict[str, Any]) -> str | None:
    return BUDGET_COLUMNS.get(norm(entry.get("tehtava"))) or COLUMN_ORDER.get(
        int(entry.get("tehtava_jarjestys") or 0)
    )


def _number(v: Any) -> float | None:
    try:
        return float(str(v).replace(",", "."))
    except (TypeError, ValueError):
        return None


def extract(report: str, taxonomy: dict[str, dict], values: list[dict]) -> dict[str | None, dict[str, float]]:
    """Our lines out of one report: {column: {line: value}}; column is prev/budget/plan1/plan2
    for HTAS and None for the single-column reports."""
    out: dict[str | None, dict[str, float]] = {}
    levels: dict[tuple[str | None, str], int] = {}
    for v in values:
        t = taxonomy.get(str(v.get("tunnusluku")))
        n = _number(v.get("arvo"))
        if not t or n is None:
            continue
        key = line_key(t)
        if not key:
            continue
        col: str | None = None
        if report == BUDGET:
            col = budget_column(t)
            if col is None or t.get("palvelu") or t.get("sektori"):
                continue
        elif report == "HTPE":
            # Totals over all service classes, external items only.
            if (
                norm(t.get("sektori") or t.get("tehtava")) != "ulkoiset"
                or norm(t.get("palvelu")) != "kaikki palvelu- ja tehtäväluokat"
            ):
                continue
        elif norm(t.get("sektori")) != "ulkoiset" or t.get("palvelu"):
            continue  # HHKNR: balances by counterparty sector; "Ulkoiset" is the external total
        # Several taxonomy entries can map to one key (sub-accounts); keep the top-most.
        level = int(t.get("taso") or 1)
        if (col, key) not in levels or level < levels[(col, key)]:
            out.setdefault(col, {})[key] = n
            levels[(col, key)] = level
    return out


def derive(lines: dict[str, float]) -> dict[str, float]:
    """Fill in totals that account-based reports leave implicit; whole euros."""
    d = dict(lines)
    if "vuosikate" not in d and "toimintakate" in d:
        d["vuosikate"] = d["toimintakate"] + d.get("valtion-rahoitus", 0) + d.get("rahoitustulot-ja-menot", 0)
    if "tilikauden-tulos" not in d and "vuosikate" in d and "poistot-ja-arvonalentumiset" in d:
        d["tilikauden-tulos"] = d["vuosikate"] - d["poistot-ja-arvonalentumiset"]
    long_, short = d.pop("_loans_long", None), d.pop("_loans_short", None)
    if "lainakanta-31-12" not in d and (long_ is not None or short is not None):
        d["lainakanta-31-12"] = (long_ or 0) + (short or 0)
    if "edellisten-tilikausien-ylijaama-alijaama" in d and "tilikauden-ylijaama-alijaama" in d:
        d["kertynyt-ylijaama-alijaama"] = (
            d["edellisten-tilikausien-ylijaama-alijaama"] + d["tilikauden-ylijaama-alijaama"]
        )
    return {k: round(v) for k, v in d.items()}


def items_document() -> dict[str, Any]:
    """data/talous/items-alueet.json: the region budget lines, in items.json's format."""
    lines = [
        {"key": k, "order": o, "level": lv, "fi": fi, "sv": sv, "en": en}
        for k, (o, lv, fi, sv, en) in LINES.items()
    ]
    return {"report": BUDGET, "source": SOURCE, "lines": sorted(lines, key=lambda x: x["order"])}


def budget_year(year: int, stage: str | None, approved: str, url: str, columns: dict) -> dict[str, Any]:
    """One `years[]` entry of the budget file from {column: {line: value}}."""
    values: dict[str, dict[str, float]] = {}
    for col, lines in columns.items():
        for key, v in derive(lines).items():
            if key in LINES:
                values.setdefault(key, {})[col] = v
    return {"year": year, "stage": stage, "approved": approved[:19], "source_url": url, "values": values}


def budget_document(region: Region, years: list[dict]) -> dict[str, Any]:
    return {
        "city": region.id,
        "business_id": region.business_id,
        "report": BUDGET,
        "source": SOURCE,
        "years": sorted(years, key=lambda y: -y["year"]),
    }


def outcomes_document(region: Region, reports: list[dict]) -> dict[str, Any]:
    return {
        "region": region.id,
        "business_id": region.business_id,
        "source": SOURCE,
        "reports": sorted(reports, key=lambda r: r["key"]),
    }


def wanted_reports(listing: list[dict], business_id: str) -> list[dict]:
    """The newest dataset row of each report and period we keep: every HTAS and HTPE year, each
    HHKNR year-end (C12) and the latest quarter when it is not a year-end."""
    best: dict[tuple[str, str], dict] = {}
    for r in listing:
        rep = r.get("raportointikokonaisuus")
        period = str(r.get("raportointikausi") or "")
        if r.get("ytunnus") != business_id or rep not in (BUDGET, *OUTCOMES):
            continue
        if not period[:4].isdigit() or int(period[:4]) < FIRST_YEAR:
            continue
        rank = (STAGES.get(r.get("hyvaksymisvaihe"), -1), r.get("hyvaksymispvm") or "")
        k = (rep, period)
        if k not in best or rank > best[k]["_rank"]:
            best[k] = {**r, "_rank": rank}
    quarters = sorted(p for rep, p in best if rep == "HHKNR")
    keep_q = {q for q in quarters if q.endswith("C12")}
    if quarters and not quarters[-1].endswith("C12"):
        keep_q.add(quarters[-1])
    return [
        {k: v for k, v in r.items() if k != "_rank"}
        for (rep, p), r in sorted(best.items())
        if rep != "HHKNR" or p in keep_q
    ]


def _json(resp) -> Any:
    return orjson.loads(resp.content.decode("utf-8-sig"))


def _items(doc: Any) -> list[dict]:
    if isinstance(doc, list):
        return doc
    return next((v for v in doc.values() if isinstance(v, list)), [])


def fetch_finances(
    client, regions: dict[str, Region], data_dir: Path = DATA_DIR, talous_dir: Path | None = None
) -> dict[str, str]:
    """Write data/talous/{region}.json (HTAS), data/{region}/finances.json (HTPE, HHKNR) and
    data/talous/items-alueet.json. A report whose approval time and URL are unchanged is kept
    without a fetch."""
    talous_dir = talous_dir or data_dir / "talous"
    listing = _items(_json(client.get(DATASETS_URL)))
    links = _json(client.get(TAXONOMY_URL))
    taxonomies: dict[str, dict[str, dict]] = {}

    def taxonomy(report: str) -> dict[str, dict]:
        if report not in taxonomies:
            url = next(u for u in links if u.rsplit("/", 1)[-1].upper() == f"{report}.JSON")
            taxonomies[report] = {str(e["solutunniste"]): e for e in _json(client.get(url))}
        return taxonomies[report]

    jsonio.write(talous_dir / "items-alueet.json", items_document())
    status: dict[str, str] = {}
    for rid, region in regions.items():
        bpath = talous_dir / f"{rid}.json"
        opath = data_dir / rid / "finances.json"
        old_years = {y["year"]: y for y in (jsonio.read(bpath)["years"] if bpath.exists() else [])}
        old_reports = {r["key"]: r for r in (jsonio.read(opath)["reports"] if opath.exists() else [])}
        years, reports = [], []
        for row in wanted_reports(listing, region.business_id):
            rep, period = row["raportointikokonaisuus"], str(row["raportointikausi"])
            approved = (row.get("hyvaksymispvm") or "")[:19]
            url = row["tunnusluvut"]
            prev = old_years.get(int(period)) if rep == BUDGET else old_reports.get(f"{rep}/{period}")
            if prev and prev.get("approved") == approved and prev.get("source_url") == url:
                (years if rep == BUDGET else reports).append(prev)
                continue
            try:
                columns = extract(rep, taxonomy(rep), _items(_json(client.get(url))))
            except Exception as exc:  # noqa: BLE001 - one bad report must not stop the rest
                log.warning("%s %s/%s: %s", rid, rep, period, exc)
                if prev:
                    (years if rep == BUDGET else reports).append(prev)
                continue
            if rep == BUDGET:
                years.append(budget_year(int(period), row.get("hyvaksymisvaihe"), approved, url, columns))
            else:
                stage = row.get("hyvaksymisvaihe")
                reports.append(outcome_report(rep, period, stage, approved, url, columns.get(None, {})))
        jsonio.write(bpath, budget_document(region, years))
        jsonio.write(opath, outcomes_document(region, reports))
        status[rid] = f"{len(years)} budgets, {len(reports)} forecasts and accounts"
    return status


def outcome_report(rep: str, period: str, stage: str | None, approved: str, url: str, lines: dict) -> dict:
    return {
        "key": f"{rep}/{period}",
        "report": rep,
        "period": period,
        "stage": stage,
        "approved": approved[:19],
        "source_url": url,
        "values": {k: v for k, v in derive(lines).items() if k in LINES},
    }


# ------------------------------------------------------------------ population

POPULATION_API = "https://pxdata.stat.fi/PxWeb/api/v1/fi/StatFin/vaerak/11ra.px"
POPULATION_SOURCE = (
    "https://pxdata.stat.fi/PxWeb/pxweb/fi/StatFin/StatFin__vaerak/statfin_vaerak_pxt_11ra.px/"
)
POPULATION_FIGURES = {"vaerak-vaesto": "population", "vaesto_yli64_p": "over64_share"}


def parse_population(doc: dict, codes: dict[str, str], area: str, time: str) -> dict[str, dict]:
    """json-stat2 → {region: {year: {population, over64_share}}}."""
    ids, sizes, dims, values = doc["id"], doc["size"], doc["dimension"], doc["value"]
    idx = {d: dims[d]["category"]["index"] for d in ids}
    idx = {d: (i if isinstance(i, dict) else {c: n for n, c in enumerate(i)}) for d, i in idx.items()}
    strides = [1] * len(sizes)
    for i in range(len(sizes) - 2, -1, -1):
        strides[i] = strides[i + 1] * sizes[i + 1]
    content = next(d for d in ids if d not in (area, time))
    out: dict[str, dict] = {}
    for code, rid in codes.items():
        for year in idx[time]:
            row = {}
            for fig, name in POPULATION_FIGURES.items():
                pos = {area: code, content: fig, time: year}
                if fig in idx[content]:
                    row[name] = values[sum(idx[d][pos[d]] * strides[k] for k, d in enumerate(ids))]
            out.setdefault(rid, {})[year] = row
    return out


def fetch_population(
    client, regions: dict[str, Region], out_dir: Path = NATIONAL_DIR, since: int = 2022
) -> int:
    """Write data/alueet/population.json. Returns the number of regions found."""
    meta = _json(client.get(POPULATION_API))
    variables = meta["variables"]
    area = next(v for v in variables if any(str(c).startswith("HVA") for c in v["values"]))
    time = next(v for v in variables if v.get("time") or v["text"] in ("Vuosi", "Year"))
    codes = {
        c: rid
        for c, text in zip(area["values"], area["valueTexts"], strict=True)
        if (rid := region_of(text, regions))
    }
    content = next(v for v in variables if any(f in v["values"] for f in POPULATION_FIGURES))
    years = [y for y in time["values"] if int(y) >= since]
    query = {
        "query": [
            {"code": area["code"], "selection": {"filter": "item", "values": sorted(codes)}},
            {"code": content["code"], "selection": {"filter": "item", "values": list(POPULATION_FIGURES)}},
            {"code": time["code"], "selection": {"filter": "item", "values": years}},
        ],
        "response": {"format": "json-stat2"},
    }
    resp = client.post_json(POPULATION_API, query)
    if resp.status != 200:
        raise RuntimeError(f"population: HTTP {resp.status}")
    data = parse_population(_json(resp), codes, area["code"], time["code"])
    jsonio.write(out_dir / "population.json", {"source": POPULATION_SOURCE, "regions": data})
    return len(data)
