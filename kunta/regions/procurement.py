"""Procurement notices of each region, matched to agenda items (PLAN.md §23.4).

Hilma (hankintailmoitukset.fi, Finland's notice service) lists every procurement a region
announces, national and EU-sized. Its read API (AVP-Read, CC BY 4.0, Hansel) needs a free
subscription key, read from HILMA_API_KEY; without it Hilma is skipped. Hilma's eForms search index
is filtered on the buyer's business id, so a region gets exactly its own notices. TED (the EU's
notice service, no key) is searched by name and so also finds other buyers; it stands in only for a
region Hilma gave nothing for. A source that fails keeps last run's notices. Ported from
Terveyshamsteri's procurement.py; requests go through the polite client (robots.txt, 1 request/s).

Notices are then matched to the region's own procurement items (titles with "hankinta",
"kilpailutus", "puitejärjestely", "upphandling" …): the first six letters of each word of five
letters or more, leaving out words every procurement title shares and the region's own name; two
shared stems covering half of the shorter title, within 270 days either way; at most three items per
notice. A match is a suggestion and pages should say so.

Output `data/{region}/procurement.json`:

    {"region", "business_id", "sources": {"hilma": url, "ted": url}, "status": {"hilma": str, "ted": str},
     "notices": [{"source": "hilma"|"ted", "id", "date", "title", "title_sv"?, "description"?,
                  "type", "status" (open|closed|awarded|planned|cancelled|other; hilma only),
                  "procedure", "buyer", "value", "awarded", "currency", "cpv", "cpvs",
                  "deadline", "winners", "lots", "bids", "framework", "corrigendum", "ted",
                  "procedure_id", "related", "url", "items": [item id, …]}]}   # newest first
    data/alueet/hilma-index.json: the Hilma index definition (field names and flags), so a renamed
    field shows up when the file changes.
"""

from __future__ import annotations

import datetime as dt
import json
import logging
import re
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import orjson

from .. import jsonio
from ..config import DATA_DIR
from ..text import strip_pii
from . import NATIONAL_DIR, Region

log = logging.getLogger(__name__)

HILMA_HOST = "api.hankintailmoitukset.fi"
HILMA = "https://api.hankintailmoitukset.fi/avp"
HILMA_SOURCE = "https://www.hankintailmoitukset.fi"
HILMA_INDEX = f"{HILMA}/eformnotices"
HILMA_SEARCH = f"{HILMA_INDEX}/docs/search"
HILMA_PAGE = 500
HILMA_BUYER_FIELD = "organisationNationalRegistrationNumber"
TED_HOST = "api.ted.europa.eu"
TED = "https://api.ted.europa.eu/v3/notices/search"
TED_SOURCE = "https://ted.europa.eu"
SINCE = "2023-01-01"  # the regions started on 1.1.2023
HOSTS = {HILMA_HOST, TED_HOST}

TED_FIELDS = ["publication-number", "publication-date", "notice-title", "buyer-name", "notice-type"]
TED_QUERIES = [
    'buyer-name ~ "{name}" AND publication-date >= {since}',
    'organisation-name-buyer ~ "{name}" AND publication-date >= {since}',
    'buyer-name ~ "{name}"',
]


class QueryRejected(Exception):
    pass


def _first_text(v: Any, langs: tuple[str, ...] = ("fin", "fi", "swe", "sv", "eng", "en")) -> str | None:
    """TED gives text as {lang: str | [str]}; Hilma as plain strings or lists."""
    if v is None:
        return None
    if isinstance(v, str):
        return v
    if isinstance(v, list):
        return next((t for x in v if (t := _first_text(x, langs))), None)
    if isinstance(v, dict):
        for lang in langs:
            if lang in v and (t := _first_text(v[lang], langs)):
                return t
        return next((t for x in v.values() if (t := _first_text(x, langs))), None)
    return str(v)


def ted_notice(n: dict[str, Any]) -> dict[str, Any] | None:
    num = n.get("publication-number")
    if not num:
        return None
    return {
        "source": "ted",
        "id": num,
        "date": (_first_text(n.get("publication-date")) or "")[:10],
        "title": strip_pii(_first_text(n.get("notice-title")) or ""),
        "buyer": _first_text(n.get("buyer-name")),
        "type": _first_text(n.get("notice-type")),
        "url": f"https://ted.europa.eu/fi/notice/-/detail/{num}",
    }


def _lang(n: dict[str, Any], prefix: str, order: tuple[str, ...] = ("Fi", "Sv", "En", "Other")) -> str:
    return next((str(n[k]).strip() for k in (prefix + o for o in order) if n.get(k)), "")


def _num(v: Any) -> float | None:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if x >= 0 and x == x else None


def _names(v: Any) -> list[str]:
    if isinstance(v, list):
        return [str(x).strip() for x in v if x and str(x).strip()]
    return [x.strip() for x in re.split(r"[;\n]", str(v or "")) if x.strip()]


def _cpvs(*vs: Any) -> list[str]:
    out: list[str] = []
    for v in vs:
        for c in re.findall(r"\b\d{8}\b", v if isinstance(v, str) else json.dumps(v)):
            if c not in out:
                out.append(c)
    return out


def _digits(s: Any) -> str:
    return re.sub(r"\D", "", str(s or ""))


def hilma_url(n: dict[str, Any]) -> str:
    if n.get("isPlan") and n.get("planId"):
        return f"{HILMA_SOURCE}/fi/public/plan/{n['planId']}"
    if n.get("procedureId") and n.get("noticeId") and n.get("isEForms", True):
        return f"{HILMA_SOURCE}/fi/public/procedure/{n['procedureId']}/enotice/{n['noticeId']}/"
    if n.get("oldProcurementProjectId") and n.get("noticeId"):
        old = n["oldProcurementProjectId"]
        return f"{HILMA_SOURCE}/fi/public/procurement/{old}/notice/{n['noticeId']}/overview"
    return f"{HILMA_SOURCE}/fi/"


def hilma_status(n: dict[str, Any], today: str) -> str:
    """open, closed, awarded, planned, cancelled or other: what a reader wants to know first."""
    t = str(n.get("mainType") or "")
    if n.get("isCancelled"):
        return "cancelled"
    if n.get("isPlan") or t in ("PlanNotices", "PriorInformationNotices"):
        return "planned"
    if t == "ContractAwardNotices":
        return "awarded"
    if t == "ContractNotices":
        dl = str(n.get("deadline") or "")[:10]
        return "closed" if dl and dl < today else "open"
    return "other"


def _sum(xs: list[float | None]) -> float | None:
    return sum(x for x in xs if x is not None) if any(x is not None for x in xs) else None


def hilma_notice(n: dict[str, Any], today: str) -> dict[str, Any] | None:
    """One row of the search index, cut down to what a page shows."""
    nid = n.get("id") or n.get("noticeId")
    date = str(n.get("datePublished") or "")[:10]
    if not nid or not date:
        return None
    lots = n.get("lots") or []
    winners = list(
        dict.fromkeys(
            _names(n.get("winnerOrganisations"))
            + [w for lot in lots for w in _names(lot.get("winnerOrganisations"))]
        )
    )
    cpvs = _cpvs(n.get("cpvCodes"), [lot.get("cpvCodes") for lot in lots])
    awarded = _num(n.get("noticeResultTotalAmount"))
    if awarded is None and lots:
        awarded = _sum([_num(lot.get("lotResultTotalAmount")) for lot in lots])
    value = _num(n.get("estimatedValue"))
    if value is None and lots:
        value = _sum([_num(lot.get("estimatedValue")) for lot in lots])
    bids = [b for lot in lots if (b := _num(lot.get("receivedTenderCount"))) is not None]
    title = _lang(n, "title") or (str(n["title"]) if n.get("title") else "")
    title_sv = _lang(n, "title", ("Sv",))
    out = {
        "source": "hilma",
        "id": str(nid),
        "number": n.get("noticeNumber"),
        "date": date,
        "title": strip_pii(title),
        "description": strip_pii(_lang(n, "description")[:400]) or None,
        "type": n.get("mainType"),
        "status": hilma_status(n, today),
        "procedure": n.get("procedureType"),
        "buyer": _lang(n, "organisationName") or None,
        "value": value,
        "awarded": awarded,
        "currency": n.get("currency") or n.get("noticeResultTotalAmountCurrency") or None,
        "cpv": cpvs[0] if cpvs else None,
        "cpvs": cpvs,
        "deadline": str(n.get("deadline") or "")[:10] or None,
        "winners": winners,
        "lots": len(lots),
        "bids": int(min(bids)) if bids else None,
        "framework": bool(n.get("includesFrameworkAgreement")) or None,
        "corrigendum": bool(n.get("isCorrigendum")) or None,
        "ted": n.get("tedPublicationId") or None,
        "procedure_id": n.get("procedureId"),
        "related": [str(x) for x in (n.get("previousSearchIds") or [])],
        "url": hilma_url(n),
    }
    if title_sv and title_sv != title:
        out["title_sv"] = strip_pii(title_sv)
    return {k: v for k, v in out.items() if v is not None}


def drop_superseded(notices: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """A corrected notice lists the ones it replaces; keep only the latest version."""
    old = {r for n in notices for r in n.get("related") or []}
    return [n for n in notices if n["id"] not in old]


def _json(resp) -> Any:
    return orjson.loads(resp.content)


def hilma_fields(client, key: str) -> list[dict[str, Any]]:
    resp = client.get(HILMA_INDEX, headers={"Ocp-Apim-Subscription-Key": key})
    if resp.status != 200:
        raise RuntimeError(f"Hilma index: HTTP {resp.status}")
    keep = ("name", "type", "searchable", "filterable", "sortable")
    return [
        {k: f.get(k) for k in keep if k in f} if isinstance(f, dict) else {"name": str(f)}
        for f in (_json(resp).get("fields") or [])
    ]


def _search(client, key: str, body: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    total = None
    while True:
        page_body = {**body, "top": HILMA_PAGE, "skip": len(rows), "count": True}
        resp = client.post_json(HILMA_SEARCH, page_body, headers={"Ocp-Apim-Subscription-Key": key})
        if resp.status == 400:
            raise QueryRejected(f"Hilma rejected {body}: {resp.content[:300]!r}")
        if resp.status != 200:
            raise RuntimeError(f"Hilma: HTTP {resp.status}")
        j = _json(resp)
        page = j.get("value")
        if not isinstance(page, list):
            raise QueryRejected(f"unexpected Hilma response: {str(j)[:300]}")
        total = j.get("@odata.count", total)
        rows += page
        if len(page) < HILMA_PAGE or (total is not None and len(rows) >= total) or len(rows) >= 100_000:
            return rows


def fetch_hilma(client, key: str, business_id: str, today: str, since: str = SINCE) -> tuple[list, str]:
    """A region's own notices since `since`, and the query form that worked. Filtering on the
    buyer's business id is exact; if the index will not filter on it we fall back to a search
    limited to that field, then to a text search, and keep only rows whose business id matches."""
    date = f"datePublished ge {since}T00:00:00Z"
    tries = [
        (
            "filter",
            {
                "search": "*",
                "filter": f"{HILMA_BUYER_FIELD} eq '{business_id}' and {date}",
                "orderby": "datePublished asc, id asc",
            },
        ),
        ("searchFields", {"search": f'"{business_id}"', "searchFields": HILMA_BUYER_FIELD, "filter": date}),
        ("text", {"search": f'"{business_id}"'}),
    ]
    errors = []
    for label, body in tries:
        try:
            rows = _search(client, key, body)
        except QueryRejected as exc:
            errors.append(str(exc))
            continue
        rows = [x for x in rows if _digits(x.get(HILMA_BUYER_FIELD)) == _digits(business_id)]
        if rows or label == tries[-1][0]:
            got = [x for n in rows if (x := hilma_notice(n, today)) and x["date"] >= since]
            return drop_superseded(got), label
    raise RuntimeError("Hilma: no query form worked: " + " | ".join(errors))


def fetch_ted(client, name: str, since: str = SINCE, max_pages: int = 20) -> list[dict[str, Any]]:
    d = since.replace("-", "")
    last = ""
    for template in TED_QUERIES:
        query = template.format(name=name, since=d)
        out: list[dict[str, Any]] = []
        for page in range(1, max_pages + 1):
            body = {
                "query": query,
                "fields": TED_FIELDS,
                "page": page,
                "limit": 250,
                "scope": "ALL",
                "paginationMode": "PAGE_NUMBER",
            }
            resp = client.post_json(TED, body)
            if resp.status != 200:
                last = f"HTTP {resp.status} for {query!r}"
                break
            notices = _json(resp).get("notices") or []
            out += [x for n in notices if (x := ted_notice(n)) and (not x["date"] or x["date"] >= since)]
            if len(notices) < 250:
                return out
        else:
            return out
    raise RuntimeError(f"TED: no query form worked ({last})")


# ------------------------------------------------------------------ matching to agenda items

PROCUREMENT_ITEM = re.compile(r"hankin|kilpailut|puitejärjest|upphandl|ramavtal", re.I)
_STOP_WORDS = (
    "hankin hankit kilpai puitej sopimu palvel tuotte tarvik toimit päätös valint hyvinv alueen "
    "uuden vuosil vuodel vuotta optio ajalle lisäks ennakk jälki- tarjou ilmoit kansal upphan "
    "avtal tjänst välfär område för både suomi"
)
NOTICE_STOP = set(_STOP_WORDS.split())
WINDOW_DAYS = 270


def stems(s: str, extra: set[str] = frozenset()) -> set[str]:
    out = set()
    for w in re.findall(r"[a-zåäöé-]{5,}", s.lower()):
        for part in (x for x in w.split("-") if len(x) >= 5):
            k = part[:6]
            if k not in NOTICE_STOP and k not in extra:
                out.add(k)
    return out


def region_stems(region: Region) -> set[str]:
    """The region's own name is in half the titles."""
    return stems(f"{region.name_fi} {region.name_sv} {region.short_fi} {region.short_sv}")


def procurement_items(data_dir: Path, region: str) -> Iterable[tuple[str, dt.date, str]]:
    """(item id, meeting date, title) of every procurement item in data/{region}/meetings/."""
    for f in sorted((data_dir / region / "meetings").glob("*/*.json")):
        doc = jsonio.read(f)
        date = dt.date.fromisoformat(doc["meeting"]["date"])
        for it in doc.get("items", []):
            if PROCUREMENT_ITEM.search(it.get("title") or ""):
                yield it["id"], date, it["title"]


def notice_title(n: dict[str, Any]) -> str:
    """TED titles read 'Suomi – CPV name – the buyer's title'; the last part is the one people know."""
    if n["source"] == "ted":
        return " – ".join(n["title"].split(" – ")[2:]) or n["title"]
    return n["title"]


def match_items(
    notices: list[dict[str, Any]], items: Iterable[tuple[str, dt.date, str]], extra: set[str]
) -> dict[str, list[str]]:
    """{source:id of notice: [item id, …]} (best first, at most three)."""
    cands = [(iid, d, stems(t, extra)) for iid, d, t in items]
    out: dict[str, list[str]] = {}
    for n in notices:
        a = stems(f"{notice_title(n)} {n.get('title_sv', '')}", extra)
        if len(a) < 2 or not n.get("date"):
            continue
        t = dt.date.fromisoformat(n["date"])
        found = []
        for iid, d, s in cands:
            gap = abs((d - t).days)
            if gap > WINDOW_DAYS or not s:
                continue
            shared = len(a & s)
            if shared >= 2 and shared / min(len(a), len(s)) >= 0.5:
                found.append((-shared, gap, iid))
        if found:
            out[f"{n['source']}:{n['id']}"] = [iid for *_, iid in sorted(found)[:3]]
    return out


def link_items(doc: dict[str, Any], region: Region, data_dir: Path = DATA_DIR) -> int:
    """Set `items` on each notice of a procurement document from the stored meetings. Returns the
    number of notices with at least one item."""
    links = match_items(doc["notices"], procurement_items(data_dir, region.id), region_stems(region))
    for n in doc["notices"]:
        n["items"] = links.get(f"{n['source']}:{n['id']}", [])
    return len(links)


def sort_notices(notices: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(notices, key=lambda n: (n.get("date") or "", n["source"], n["id"]), reverse=True)


def fetch_procurement(
    client,
    regions: dict[str, Region],
    key: str,
    today: str,
    data_dir: Path = DATA_DIR,
    national_dir: Path = NATIONAL_DIR,
) -> dict[str, str]:
    """Write data/{region}/procurement.json for each region. Returns a status per region."""
    status: dict[str, str] = {}
    if key:
        try:
            jsonio.write(national_dir / "hilma-index.json", {"fields": hilma_fields(client, key)})
        except Exception as exc:  # noqa: BLE001 - only a change detector
            log.warning("Hilma index definition: %s", exc)
    for rid, region in regions.items():
        path = data_dir / rid / "procurement.json"
        old = jsonio.read(path).get("notices", []) if path.exists() else []
        notices: dict[str, dict[str, Any]] = {}
        sources: dict[str, str] = {}
        if not key:
            sources["hilma"] = "skipped (no HILMA_API_KEY)"
            notices.update((f"hilma:{n['id']}", n) for n in old if n["source"] == "hilma")
        else:
            try:
                got, query = fetch_hilma(client, key, region.business_id, today)
                notices.update((f"hilma:{n['id']}", n) for n in got)
                sources["hilma"] = f"ok ({len(got)}, {query})"
            except Exception as exc:  # noqa: BLE001 - keep last run's notices
                log.warning("Hilma for %s: %s", rid, exc)
                sources["hilma"] = "error; kept last run's notices"
                notices.update((f"hilma:{n['id']}", n) for n in old if n["source"] == "hilma")
        if notices:
            sources["ted"] = "not needed (Hilma)"
        else:
            try:
                got = fetch_ted(client, region.name_fi)
                notices.update((f"ted:{n['id']}", n) for n in got)
                sources["ted"] = f"ok ({len(got)})"
            except Exception as exc:  # noqa: BLE001 - keep last run's notices
                log.warning("TED for %s: %s", rid, exc)
                sources["ted"] = "error; kept last run's notices"
                notices.update((f"ted:{n['id']}", n) for n in old if n["source"] == "ted")
        doc = procurement_document(region, sources, notices.values())
        linked = link_items(doc, region, data_dir)
        jsonio.write(path, doc)
        status[rid] = f"{len(doc['notices'])} notices, {linked} linked to items; " + ", ".join(
            f"{k}: {v}" for k, v in sources.items()
        )
    return status


def procurement_document(region: Region, sources: dict[str, str], notices: Iterable[dict]) -> dict:
    return {
        "region": region.id,
        "business_id": region.business_id,
        "sources": {"hilma": HILMA_SOURCE, "ted": TED_SOURCE},
        "status": sources,
        "notices": sort_notices(notices),
    }


def relink(regions: dict[str, Region], data_dir: Path = DATA_DIR) -> dict[str, int]:
    """Re-match stored notices to items without fetching (after a crawl brought new meetings)."""
    out = {}
    for rid, region in regions.items():
        path = data_dir / rid / "procurement.json"
        if not path.exists():
            continue
        doc = jsonio.read(path)
        out[rid] = link_items(doc, region, data_dir)
        jsonio.write(path, doc)
    return out
