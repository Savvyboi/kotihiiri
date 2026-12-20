"""Health and welfare indicators per region from THL's Sotkanet REST API (PLAN.md §23.4).

Sotkanet has figures per wellbeing services county (region category HYVINVOINTIALUE) for many of
its indicators. We keep a short list that helps a reader judge how services work: waiting times,
morbidity, home care, child welfare and income support (ids below, checked against Sotkanet's list
in December 2026 by Terveyshamsteri). Licence CC BY 4.0, credit "Sotkanet / THL".

Robots: sotkanet.fi's robots.txt turns crawlers away; its REST API (/rest/1.1/) is in
`robots_exceptions` (approved by Savvas 2026-12-20, same terms as Terveyshamsteri: about 30
requests a week, one every 5 s). 14 indicators + 2 lists = 16 requests per run.

Why not kunta/facts.py: facts are Statistics Finland's latest key figures per municipality, written
into the site tree; these are yearly series per region from another source, compared across the 21
regions. One national file keeps them comparable.

Output `data/alueet/indicators.json`:

    {"source", "api", "licence",
     "indicators": [{"key", "id", "topic" (access|health|use|elderly|families|income),
                     "title": {fi, sv, en}, "organization", "decimals", "url",
                     "data": {region: {year: value}}}]}       # in WANTED order
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import orjson

from .. import jsonio
from . import NATIONAL_DIR, Region, region_of

log = logging.getLogger(__name__)

HOST = "sotkanet.fi"
API = "https://sotkanet.fi/rest/1.1"
SOURCE = "https://sotkanet.fi/sotkanet/fi/index"
LICENCE = "CC BY 4.0, Sotkanet / THL"
INTERVAL_S = 5.0
FIRST_YEAR = 2019
MIN_REGIONS = 10

# (key, Sotkanet indicator id, topic), in the order a page shows them.
WANTED: list[tuple[str, int, str]] = [
    ("gp_wait_7", 6411, "access"),  # doctor, non-urgent: waited over 7 days, % of visits
    ("nurse_wait_7", 6412, "access"),  # nurse, non-urgent: waited over 7 days, %
    ("gp_wait_3m", 6410, "access"),  # doctor, non-urgent: waited over 3 months, %
    ("dental_wait_3m", 6414, "access"),  # dentist, non-urgent: waited over 3 months, %
    ("referral_21", 5033, "access"),  # specialist referrals handled after 21 days, %
    ("psych_wait_young", 5510, "access"),  # under-23s waiting over 3 months for psychiatric care, %
    ("morbidity", 5641, "health"),  # morbidity index, age-standardised
    ("mental_sickness", 2345, "health"),  # sickness allowance on mental health grounds, 25-64
    ("gp_visits", 1552, "use"),  # primary care doctor visits / 1 000 residents
    ("home_care_80", 3315, "elderly"),  # regular home care, 80+, % of age group
    ("round_clock_75", 3261, "elderly"),  # 24-hour assisted living, 75+, % of age group
    ("child_welfare", 1245, "families"),  # child welfare open-care clients 0-17, %
    ("placed_children", 191, "families"),  # children placed outside the home 0-17, %
    ("income_support", 493, "income"),  # people in households on income support, % of residents
]


def county_regions(regions_api: list[dict[str, Any]], regions: dict[str, Region]) -> dict[int, str]:
    """Sotkanet region id → our region id."""
    out = {}
    for r in regions_api:
        if (r.get("category") or "").upper() != "HYVINVOINTIALUE":
            continue
        rid = region_of((r.get("title") or {}).get("fi", ""), regions)
        if rid:
            out[r["id"]] = rid
    return out


def series(rows: list[dict[str, Any]], by_region: dict[int, str]) -> dict[str, dict[str, float]]:
    """{region: {year: value}} for the gender total."""
    out: dict[str, dict[str, float]] = {}
    for row in rows:
        rid = by_region.get(row.get("region"))
        if not rid or (row.get("gender") or "total") != "total" or row.get("value") is None:
            continue
        out.setdefault(rid, {})[str(row["year"])] = row["value"]
    return out


def indicator_entry(key: str, topic: str, ind: dict[str, Any], data: dict) -> dict[str, Any]:
    return {
        "key": key,
        "id": ind["id"],
        "topic": topic,
        "title": {k: v for k, v in (ind.get("title") or {}).items() if k in ("fi", "sv", "en")},
        "organization": ((ind.get("organization") or {}).get("title") or {}).get("fi"),
        "decimals": ind.get("decimals"),
        "url": f"https://sotkanet.fi/sotkanet/fi/taulukko?indicator={ind['id']}",
        "data": data,
    }


def document(items: list[dict[str, Any]]) -> dict[str, Any]:
    return {"source": SOURCE, "api": API, "licence": LICENCE, "indicators": items}


def _json(resp) -> Any:
    return orjson.loads(resp.content)


def fetch_indicators(
    client, regions: dict[str, Region], last_year: int, out_dir: Path = NATIONAL_DIR
) -> dict[str, str]:
    """Write data/alueet/indicators.json. An indicator that fails keeps last run's series."""
    client.rate.set_interval(HOST, INTERVAL_S)
    by_region = county_regions(_json(client.get(f"{API}/regions")), regions)
    if not by_region:
        raise RuntimeError("no HYVINVOINTIALUE regions in Sotkanet's region list")
    by_id = {i.get("id"): i for i in _json(client.get(f"{API}/indicators"))}
    path = out_dir / "indicators.json"
    old = {i["key"]: i for i in (jsonio.read(path)["indicators"] if path.exists() else [])}
    years = "&".join(f"years={y}" for y in range(FIRST_YEAR, last_year + 1))
    status: dict[str, str] = {}
    items = []
    for key, iid, topic in WANTED:
        ind = by_id.get(iid)
        if not ind:
            status[key] = f"not listed ({iid})"
            continue
        try:
            rows = _json(client.get(f"{API}/json?indicator={iid}&{years}&genders=total"))
        except Exception as exc:  # noqa: BLE001 - one indicator's failure must not stop the rest
            log.warning("sotkanet indicator %s: %s", iid, exc)
            status[key] = f"error: {exc}"
            if key in old:
                items.append(old[key])
            continue
        data = series(rows, by_region)
        if len(data) < MIN_REGIONS:
            status[key] = f"only {len(data)} regions ({iid})"
            continue
        items.append(indicator_entry(key, topic, ind, data))
        status[key] = f"ok ({len(data)} regions)"
    if not items:
        raise RuntimeError(f"no indicators with region figures: {status}")
    jsonio.write(path, document(items))
    return status
