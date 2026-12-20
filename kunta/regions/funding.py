"""Campaign funding of elected regional councillors and deputies, aluevaalit 2025 (PLAN.md §23.4).

Source: the National Audit Office (VTV) publishes the disclosures as CSV files on
vaalirahoitusvalvonta.fi ("tutkitietoaineistoja"): E_VI (disclosures), E_JI (late disclosures,
which replace an earlier one) and RAHOITUSRIVIT_E_VI / _E_JI (one row per itemised supporter).
The files are semicolon separated, fields wrapped in single quotes, amounts with a decimal comma.
Columns are matched by name, not position. Ported from Terveyshamsteri's funding.py.

Personal data (§2.2, §22): elected councillors and deputies must file, but anyone else may file
voluntarily. We keep only disclosures of people who are elected councillors or deputies in the
region (from `elected`, normally data/{region}/people.json), and supporters only at or above the
legal publication threshold (1 500 €). Occupation is left out.

Output `data/{region}/funding.json`:

    {"election": "aluevaalit-2025", "region": id, "source": page URL, "files": {kind: URL},
     "threshold": 1500,
     "people": [{"name", "first_names", "surname", "person_id" (region/surname-firstnames, as
                 kunta.ids.person_id; check it against people.json), "party", "result"
                 (elected|deputy), "number", "support_group", "filed", "late",
                 "costs_total", "funding_total", "costs": [[label, €]], "funding": [[label, €]],
                 "donors": [{"donor", "amount", "kind"}]}]}   # sorted by surname, first names
"""

from __future__ import annotations

import csv
import io
import logging
import re
from pathlib import Path
from typing import Any
from urllib.parse import urljoin

from .. import jsonio
from ..config import DATA_DIR
from ..ids import person_id
from . import Region, amount, decode, fold, region_of

log = logging.getLogger(__name__)

HOST = "www.vaalirahoitusvalvonta.fi"
PAGE = (
    "https://www.vaalirahoitusvalvonta.fi/fi/index/vaalirahoitus/haetietoavaalirahoitusilmoituksista/"
    "tutkitietoaineistoja.html"
)
DIR = (
    "https://www.vaalirahoitusvalvonta.fi/fi/index/vaalirahoitus/haetietoavaalirahoitusilmoituksista/"
    "tutkitietoaineistoja/aluevaalit2025/"
)
FILES = {
    "final": "E_VI_aluevaalit2025.csv",
    "late": "E_JI_aluevaalit2025.csv",
    "donors": "RAHOITUSRIVIT_E_VI_aluevaalit2025.csv",
    "late_donors": "RAHOITUSRIVIT_E_JI_aluevaalit2025.csv",
}
ELECTION = "aluevaalit-2025"
# Vaalirahoituslaki 6 §: a supporter is named when the support is worth 1 500 € or more (regional
# elections).
THRESHOLD = 1500.0
RESULTS = ("elected", "deputy")


def read_csv(text: str) -> list[dict[str, str]]:
    text = text.lstrip("\ufeff")
    first = text.split("\n", 1)[0]
    delim = ";" if first.count(";") >= first.count(",") else ","
    quote = "'" if first.startswith("'") else '"'
    rows = list(csv.reader(io.StringIO(text), delimiter=delim, quotechar=quote))
    if not rows:
        return []
    head = [h.strip() for h in rows[0]]
    return [
        {h: (c.strip() if c else "") for h, c in zip(head, r, strict=False)}
        for r in rows[1:]
        if any(c.strip() for c in r)
    ]


def _col(head: list[str], *words: str, exclude: tuple[str, ...] = ()) -> str | None:
    for h in head:
        f = fold(h)
        if all(w in f for w in words) and not any(x in f for x in exclude):
            return h
    return None


def parse_disclosures(rows: list[dict[str, str]]) -> list[dict[str, Any]]:
    """One dict per disclosure: who, which region, totals and the cost and funding lines."""
    if not rows:
        return []
    head = list(rows[0].keys())
    c_num = _col(head, "ehdokasnumero")
    c_first, c_last = _col(head, "etunim"), _col(head, "sukunimi")
    c_area = _col(head, "vaalipiiri") or _col(head, "hyvinvointialue") or _col(head, "kunta")
    c_party = _col(head, "puolue")
    c_filed = _col(head, "saapumis")
    c_costs = _col(head, "kulut yhteensa")
    c_funding = _col(head, "rahoitus yhteensa")
    c_group = _col(head, "tukiryhma")
    # Cost lines sit between the cost total and the funding total; funding lines are the columns
    # numbered 2.1 to 2.8, minus their "not included" flags and free-text fields.
    i_costs = head.index(c_costs) if c_costs else -1
    i_funding = head.index(c_funding) if c_funding else len(head)
    cost_cols = [h for h in head[i_costs + 1 : i_funding] if c_costs and not re.match(r"^\s*\d", h)]
    fund_cols = [
        h for h in head if re.match(r"^\s*2\.\d", h) and not re.search(r"ei sisall|lisatieto|teksti", fold(h))
    ]
    out = []
    for r in rows:
        first, last = r.get(c_first or "", ""), r.get(c_last or "", "")
        if not (first or last):
            continue
        out.append(
            {
                "number": r.get(c_num or "") or None,
                "first_names": first,
                "surname": last,
                "name": f"{first} {last}".strip(),
                "area": r.get(c_area or "", ""),
                "party": r.get(c_party or "", "") or None,
                "support_group": r.get(c_group or "", "") or None,
                "filed": r.get(c_filed or "", "") or None,
                "costs_total": amount(r.get(c_costs or "")),
                "funding_total": amount(r.get(c_funding or "")),
                "costs": [[h.strip(), v] for h in cost_cols if (v := amount(r.get(h))) not in (None, 0)],
                "funding": [
                    [re.sub(r"\s+", " ", h).strip(), v]
                    for h in fund_cols
                    if (v := amount(r.get(h))) not in (None, 0)
                ],
            }
        )
    return out


def parse_donors(rows: list[dict[str, str]]) -> list[dict[str, Any]]:
    """Itemised supporters: candidate number or name, supporter, amount and funding category."""
    if not rows:
        return []
    head = list(rows[0].keys())
    c_num = _col(head, "ehdokasnumero")
    c_first, c_last = _col(head, "etunim"), _col(head, "sukunimi")
    c_donor = (
        _col(head, "tukija", "nimi")
        or _col(head, "antaja")
        or _col(head, "rahoittaja")
        or _col(head, "nimi", exclude=("etunim", "sukunim", "tukiryhma"))
    )
    c_amount = _col(head, "summa") or _col(head, "maara") or _col(head, "euro")
    c_kind = _col(head, "rahoituslaji") or _col(head, "laji") or _col(head, "tyyppi") or _col(head, "kohta")
    out = []
    for r in rows:
        donor = r.get(c_donor or "", "")
        if not donor:
            continue
        out.append(
            {
                "number": r.get(c_num or "") or None,
                "candidate": f"{r.get(c_first or '', '')} {r.get(c_last or '', '')}".strip() or None,
                "donor": donor,
                "amount": amount(r.get(c_amount or "")),
                "kind": r.get(c_kind or "", "") or None,
            }
        )
    return out


def name_keys(name: str) -> set[str]:
    """Match keys of a person's name: all tokens, and first given name + surname tokens, sorted,
    so 'Matti Juhani Virtanen' matches 'Matti Virtanen' and 'Virtanen Matti'."""
    toks = re.findall(r"[a-z]+", fold(name).replace("-", " "))
    if not toks:
        return set()
    keys = {" ".join(sorted(toks))}
    if len(toks) > 2:
        keys.add(" ".join(sorted([toks[0], toks[-1]])))
    return keys


def elected_from_people(path: Path) -> dict[str, str]:
    """{name: elected|deputy} from a region's people.json (persons with a 2025 election result)."""
    if not path.exists():
        return {}
    out: dict[str, str] = {}
    for p in jsonio.read(path).get("persons", []):
        e = p.get("election") or {}
        if e.get("result") in RESULTS and int(e.get("year") or 0) == 2025:
            out[p["name"]] = e["result"]
    return out


def build(
    texts: dict[str, str],
    regions: dict[str, Region],
    elected: dict[str, dict[str, str]],
    urls: dict[str, str],
) -> dict[str, dict]:
    """{region: funding document}. `elected` is {region: {name: elected|deputy}}; a region with no
    list gets no file, because without it we cannot tell councillors from voluntary filers."""
    people: dict[tuple[str, str], dict[str, Any]] = {}
    for kind in ("final", "late"):
        for d in parse_disclosures(read_csv(texts.get(kind, ""))):
            rid = region_of(d.pop("area"), regions)
            if not rid:
                continue
            d["late"] = kind == "late"
            people[(rid, fold(d["name"]))] = d  # a late filing replaces the earlier one
    donors = parse_donors(read_csv(texts.get("donors", ""))) + parse_donors(
        read_csv(texts.get("late_donors", ""))
    )
    by_num: dict[str, list[dict[str, Any]]] = {}
    for d in donors:
        by_num.setdefault(d["number"] or d["candidate"] or "", []).append(d)
    return documents(people, by_num, regions, elected, urls)


def documents(
    people: dict[tuple[str, str], dict[str, Any]],
    by_num: dict[str, list[dict[str, Any]]],
    regions: dict[str, Region],
    elected: dict[str, dict[str, str]],
    urls: dict[str, str],
) -> dict[str, dict]:
    """{region: funding document} from disclosures keyed by (region, folded name) and supporter
    rows keyed by candidate number (or name)."""
    docs: dict[str, dict] = {}
    for rid in regions:
        if not elected.get(rid):
            continue
        result_by_key = {k: res for n, res in elected[rid].items() for k in name_keys(n)}
        kept = []
        for (r, _), p in people.items():
            if r != rid:
                continue
            result = next((result_by_key[k] for k in name_keys(p["name"]) if k in result_by_key), None)
            if result is None:
                continue  # not an elected councillor or deputy: not published here (§2.2)
            mine = by_num.get(p["number"] or "", []) or by_num.get(p["name"], [])
            kept.append(
                {
                    **p,
                    "result": result,
                    "person_id": person_id(rid, p["surname"], p["first_names"]),
                    "donors": sorted(
                        (
                            {"donor": d["donor"], "amount": d["amount"], "kind": d["kind"]}
                            for d in mine
                            if d["amount"] is not None and d["amount"] >= THRESHOLD
                        ),
                        key=lambda d: (-d["amount"], d["donor"]),
                    ),
                }
            )
        docs[rid] = {
            "election": ELECTION,
            "region": rid,
            "source": PAGE,
            "files": urls,
            "threshold": THRESHOLD,
            "people": sorted(kept, key=_sort_key),
        }
    return docs


def _sort_key(p: dict[str, Any]) -> tuple[str, str, str]:
    return fold(p["surname"]), fold(p["first_names"]), p["number"] or ""


def links(client) -> dict[str, str]:
    """Current download links. They carry a ?dl= stamp that changes with each update."""
    urls = {k: DIR + f for k, f in FILES.items()}
    try:
        html = client.get(PAGE).text
    except Exception as exc:  # noqa: BLE001 - the bare file names work too
        log.warning("could not read %s: %s", PAGE, exc)
        return urls
    for href in re.findall(r'href="([^"]*aluevaalit2025/[^"]+\.csv[^"]*)"', html):
        name = href.split("/")[-1].split("?")[0]
        for k, f in FILES.items():
            if name == f:
                urls[k] = urljoin(PAGE, href.replace("&amp;", "&"))
    return urls


def fetch_funding(client, regions: dict[str, Region], data_dir: Path = DATA_DIR) -> dict[str, str]:
    """Write data/{region}/funding.json for each region with a roster. Returns a status per region."""
    urls = links(client)
    texts: dict[str, str] = {}
    for k, u in urls.items():
        try:
            resp = client.get(u)
        except Exception as exc:  # noqa: BLE001 - late files may not exist yet
            log.warning("%s: %s", u, exc)
            continue
        if resp.status == 200:
            texts[k] = decode(resp.content)
        elif not k.startswith("late"):
            log.warning("%s: HTTP %s", u, resp.status)
    if "final" not in texts:
        raise RuntimeError("campaign funding disclosures (E_VI) not available")
    elected = {rid: elected_from_people(data_dir / rid / "people.json") for rid in regions}
    docs = build(texts, regions, elected, urls)
    status = {}
    for rid in regions:
        if rid not in docs:
            status[rid] = "no roster (data/{region}/people.json); skipped"
            continue
        jsonio.write(data_dir / rid / "funding.json", docs[rid])
        status[rid] = f"{len(docs[rid]['people'])} disclosures"
    return status
