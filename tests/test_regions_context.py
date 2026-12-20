"""Region-only data (kunta/regions, PLAN.md §23.4): funding, indicators, procurement, invoices,
finances and the Terveyshamsteri bootstrap. All offline, through httpx.MockTransport."""

import json
from pathlib import Path

import httpx
import pytest

from kunta import jsonio
from kunta.budget import DATASETS_URL, TAXONOMY_URL
from kunta.config import load_project
from kunta.http import PoliteClient, RobotsDisallowed
from kunta.regions import (
    amount,
    bootstrap,
    finances,
    funding,
    indicators,
    invoices,
    load_regions,
    procurement,
    region_of,
    select,
)

FIX = Path(__file__).parent / "fixtures" / "regions-context"
REGIONS = load_regions()


def client(routes: dict, robots: dict | None = None, **kw) -> PoliteClient:
    """Mock client: `routes` maps a URL (or URL prefix ending in '*') to a response body or callable."""
    robots = robots or {}

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if request.url.path == "/robots.txt":
            body = robots.get(request.url.host)
            return httpx.Response(200, text=body) if body else httpx.Response(404)
        for k, v in routes.items():
            if url == k or (k.endswith("*") and url.startswith(k[:-1])):
                v = v(request) if callable(v) else v
                if isinstance(v, httpx.Response):
                    return v
                if isinstance(v, bytes):
                    return httpx.Response(200, content=v)
                return httpx.Response(200, json=v)
        return httpx.Response(404)

    return PoliteClient("test-agent", transport=httpx.MockTransport(handler), sleep=lambda s: None, **kw)


def test_regions_config_and_names():
    assert len(REGIONS) == 21
    assert REGIONS["pirkanmaa"].business_id == "3221308-6"
    assert region_of("Pohjois-Pohjanmaan hyvinvointialue", REGIONS) == "pohjois-pohjanmaa"
    assert region_of("Pohjanmaan hyvinvointialue", REGIONS) == "pohjanmaa"
    assert region_of("Pirkanmaan HVA", REGIONS) == "pirkanmaa"
    assert region_of("Uusimaa", REGIONS) is None
    assert list(select(REGIONS, "lappi,kainuu")) == ["lappi", "kainuu"]
    with pytest.raises(KeyError):
        select(REGIONS, "helsinki")
    assert amount("3 094,00") == 3094.0 and amount("-") is None


def test_robots_exceptions_for_sotkanet_and_avoindata():
    ex = load_project().robots_exceptions
    assert ex["sotkanet.fi"] == ("/rest/1.1/",)
    assert "/data/api/3/action/package_search" in ex["avoindata.suomi.fi"]
    disallow = {"sotkanet.fi": "User-agent: *\nDisallow: /\n"}
    routes = {f"{indicators.API}/regions": []}
    with pytest.raises(RobotsDisallowed):
        client(routes, disallow).get(f"{indicators.API}/regions")
    assert client(routes, disallow, robots_exceptions=ex).get(f"{indicators.API}/regions").status == 200
    # Only the API is excepted, not the rest of the site.
    with pytest.raises(RobotsDisallowed):
        client(routes, disallow, robots_exceptions=ex).get("https://sotkanet.fi/sotkanet/fi/index")


# ------------------------------------------------------------------ funding


def _funding_routes():
    files = {k: funding.DIR + f for k, f in funding.FILES.items()}
    page = f'<a href="{funding.FILES["final"]}?dl=1">x</a>'.replace(funding.FILES["final"], files["final"])
    routes = {funding.PAGE: page.encode()}
    for k in ("final", "late", "donors"):
        name = funding.FILES[k]
        body = (FIX / name).read_bytes()
        routes[files[k] + ("?dl=1" if k == "final" else "")] = body
    return routes


def test_funding_keeps_only_elected_and_deputies(tmp_path):
    people = {
        "persons": [
            {"name": "Matti Virtanen", "election": {"year": 2025, "result": "elected"}},
            {"name": "Liisa Korhonen", "election": {"year": 2025, "result": "deputy"}},
        ]
    }
    jsonio.write(tmp_path / "pirkanmaa" / "people.json", people)
    regions = select(REGIONS, "pirkanmaa,pohjois-pohjanmaa")
    status = funding.fetch_funding(client(_funding_routes()), regions, tmp_path)
    assert status["pohjois-pohjanmaa"].startswith("no roster")
    assert not (tmp_path / "pohjois-pohjanmaa" / "funding.json").exists()
    doc = jsonio.read(tmp_path / "pirkanmaa" / "funding.json")
    assert doc["files"]["final"].endswith("?dl=1")
    by = {p["surname"]: p for p in doc["people"]}
    assert list(by) == ["Korhonen", "Virtanen"]
    v = by["Virtanen"]
    assert v["result"] == "elected" and v["person_id"] == "pirkanmaa/virtanen-matti-juhani"
    assert v["costs_total"] == 3094.0 and v["costs"] == [["Sanoma- ilmaisjakelu- ja aikakauslehdet", 1000.0]]
    assert [f[0] for f in v["funding"]] == [
        "2.1 Rahoitus sisältää omia varoja yhteensä",
        "2.3 Yksityishenkilöiltä saatu tuki",
    ]
    # Supporters below the 1 500 € publication threshold are not named.
    assert v["donors"] == [{"amount": 1500.0, "donor": "Tukija Oy", "kind": "2.5 Yrityksiltä saatu tuki"}]
    assert "title" not in v  # occupation is left out
    # The late disclosure replaces the first one.
    assert by["Korhonen"]["late"] is True and by["Korhonen"]["costs_total"] == 700.0


# ------------------------------------------------------------------ indicators


def test_indicators(tmp_path):
    regions_api = [
        {"id": 1, "category": "HYVINVOINTIALUE", "title": {"fi": "Pirkanmaan hyvinvointialue"}},
        {"id": 2, "category": "KUNTA", "title": {"fi": "Tampere"}},
    ] + [
        {"id": 100 + i, "category": "HYVINVOINTIALUE", "title": {"fi": r.name_fi}}
        for i, r in enumerate(REGIONS.values())
        if r.id != "pirkanmaa"
    ]
    inds = [{"id": 6411, "title": {"fi": "Odotusaika", "en": "Wait", "de": "x"}, "decimals": 1}]
    rows = [
        {"region": rid, "year": 2025, "gender": "total", "value": 10.5}
        for rid in [r["id"] for r in regions_api if r["id"] != 2]
    ]
    rows.append({"region": 2, "year": 2025, "gender": "total", "value": 1})
    routes = {
        f"{indicators.API}/regions": regions_api,
        f"{indicators.API}/indicators": inds,
        f"{indicators.API}/json?indicator=6411*": rows,
    }
    c = client(routes)
    status = indicators.fetch_indicators(c, REGIONS, 2026, tmp_path)
    assert c.rate.interval_for(indicators.HOST) == indicators.INTERVAL_S
    assert status["gp_wait_7"] == "ok (21 regions)" and status["morbidity"] == "not listed (5641)"
    doc = jsonio.read(tmp_path / "indicators.json")
    (item,) = doc["indicators"]
    assert item["title"] == {"fi": "Odotusaika", "en": "Wait"}
    assert item["data"]["pirkanmaa"] == {"2025": 10.5} and len(item["data"]) == 21


# ------------------------------------------------------------------ procurement


def _hilma_row(nid, date, title, bid="3221308-6", **kw):
    return {
        "id": nid,
        "datePublished": f"{date}T10:00:00Z",
        "titleFi": title,
        "mainType": "ContractNotices",
        "deadline": "2099-01-01",
        "organisationNationalRegistrationNumber": bid,
        "organisationNameFi": "Pirkanmaan hyvinvointialue",
        "procedureId": 7,
        "noticeId": nid,
        **kw,
    }


def _meeting(tmp_path, date, items):
    mid = f"pirkanmaa/aluehallitus/{date}"
    doc = {
        "meeting": {"id": mid, "date": date},
        "items": [{"id": f"{mid}/{i}", "title": t} for i, t in enumerate(items, 1)],
    }
    jsonio.write(tmp_path / "pirkanmaa" / "meetings" / date[:4] / f"aluehallitus--{date}.json", doc)


def test_procurement_hilma_and_item_links(tmp_path):
    _meeting(tmp_path, "2025-09-01", ["Vartiointi- ja hälytyskeskuspalveluiden hankinta", "Talousarvio"])
    rows = [
        _hilma_row("A1", "2025-10-01", "Vartiointi- ja hälytyskeskuspalvelut, kuvaus@pirha.fi"),
        _hilma_row("A0", "2025-05-01", "Vanha versio", isCancelled=True),
        _hilma_row("A2", "2025-11-01", "Uusi versio", previousSearchIds=["A0"]),
        _hilma_row("X9", "2025-11-01", "Toisen ostajan", bid="1111111-1"),
    ]
    seen = []

    def search(request):
        seen.append(request.headers.get("Ocp-Apim-Subscription-Key"))
        return {"value": rows, "@odata.count": len(rows)}

    routes = {procurement.HILMA_SEARCH: search, procurement.HILMA_INDEX: {"fields": [{"name": "id"}]}}
    regions = select(REGIONS, "pirkanmaa")
    status = procurement.fetch_procurement(
        client(routes), regions, "k", "2026-01-01", tmp_path, tmp_path / "alueet"
    )
    assert seen == ["k"]
    assert "hilma: ok (2, filter)" in status["pirkanmaa"] and "ted: not needed" in status["pirkanmaa"]
    doc = jsonio.read(tmp_path / "pirkanmaa" / "procurement.json")
    assert [n["id"] for n in doc["notices"]] == ["A2", "A1"]  # newest first, A0 superseded, X9 not ours
    a1 = doc["notices"][1]
    assert "@" not in a1["title"] and a1["status"] == "open"
    assert a1["items"] == ["pirkanmaa/aluehallitus/2025-09-01/1"]
    assert doc["notices"][0]["items"] == []
    assert jsonio.read(tmp_path / "alueet" / "hilma-index.json") == {"fields": [{"name": "id"}]}


def test_procurement_without_key_uses_ted_and_keeps_old_on_error(tmp_path):
    ted = {
        "notices": [
            {
                "publication-number": "1-2025",
                "publication-date": "2025-03-01+01:00",
                "notice-title": {"fin": "Suomi – Palvelut – Siivous"},
                "notice-type": "cn-standard",
            }
        ]
    }
    regions = select(REGIONS, "kainuu")
    procurement.fetch_procurement(client({procurement.TED: ted}), regions, "", "2026-01-01", tmp_path)
    doc = jsonio.read(tmp_path / "kainuu" / "procurement.json")
    assert doc["status"]["hilma"].startswith("skipped") and doc["status"]["ted"] == "ok (1)"
    assert doc["notices"][0]["id"] == "1-2025" and procurement.notice_title(doc["notices"][0]) == "Siivous"
    # TED down: last run's notices stay.
    failing = {procurement.TED: httpx.Response(400)}
    procurement.fetch_procurement(client(failing), regions, "", "2026-01-01", tmp_path)
    doc2 = jsonio.read(tmp_path / "kainuu" / "procurement.json")
    assert [n["id"] for n in doc2["notices"]] == ["1-2025"] and doc2["status"]["ted"].startswith("error")


def test_stems_match_needs_two_shared_words():
    extra = procurement.region_stems(REGIONS["pirkanmaa"])
    items = [("i1", __import__("datetime").date(2025, 1, 1), "Ruokapalveluiden hankinta")]
    notice = {"source": "hilma", "id": "n", "date": "2025-02-01", "title": "Ruokapalvelut Pirkanmaa"}
    assert procurement.match_items([notice], items, extra) == {}


# ------------------------------------------------------------------ invoices


def test_invoices(tmp_path):
    pkg = {
        "id": "p1",
        "name": "pirha-ostolaskut",
        "title": "Pirkanmaan hyvinvointialueen ostolaskut",
        "license_title": "CC BY 4.0",
        "resources": [
            {
                "url": "https://avoindata.suomi.fi/data/dataset/p1/resource/r1/download/a.csv",
                "format": "CSV",
                "last_modified": "2026-01-01",
                "name": "2025",
            },
            {"url": "https://avoindata.suomi.fi/data/dataset/p1/resource/r2/download/a.pdf", "format": "PDF"},
        ],
    }
    other = {"id": "p2", "name": "x", "title": "Lapin hyvinvointialueen talousarvio", "resources": []}
    routes = {
        f"{invoices.CKAN}/package_search*": {"result": {"results": [pkg, other]}},
        pkg["resources"][0]["url"]: (FIX / "invoices.csv").read_bytes(),
    }
    disallow = {"avoindata.suomi.fi": "User-agent: *\nDisallow: /\n"}
    c = client(routes, disallow, robots_exceptions=load_project().robots_exceptions)
    status = invoices.fetch_invoices(c, select(REGIONS, "pirkanmaa,lappi"), tmp_path)
    assert status == {"pirkanmaa": "1/1 files from 1 datasets"}
    doc = jsonio.read(tmp_path / "pirkanmaa" / "invoices.json")
    y = doc["files"][0]["years"]
    assert set(y) == {"2025", "2026"}
    assert y["2025"]["total"] == 2050.0 and y["2025"]["supplier_count"] == 2
    assert y["2025"]["suppliers"][0] == {
        "name": "Hoiva Oy",
        "business_id": "1234567-8",
        "amount": 2000.0,
        "invoices": 2,
    }
    # A private person is not named.
    assert y["2025"]["suppliers"][1]["name"] == invoices.PRIVATE
    # Unchanged file: no second download.
    n = c.stats.requests
    invoices.fetch_invoices(c, select(REGIONS, "pirkanmaa"), tmp_path)
    assert c.stats.requests == n + len(invoices.QUERIES)


# ------------------------------------------------------------------ finances


def _tax(cell, name, level=1, tehtava=None, order=None, sektori=None, palvelu=None):
    return {
        "solutunniste": cell,
        "tunnusluku": name,
        "taso": level,
        "tehtava": tehtava,
        "tehtava_jarjestys": order,
        "sektori": sektori,
        "palvelu": palvelu,
    }


HTAS_TAX = [
    _tax("1", "Toimintatulot", tehtava="Talousarvio 202x", order=2),
    _tax(
        "2", "Toimintatulot", tehtava="Laadintakauden talousarvio 202x-1 (mukaan lukien talousarviomuutokset)"
    ),
    _tax("3", "   4000-4299 Henkilöstömenot", level=2, tehtava="Taloussuunnitelma 202x+1", order=3),
    _tax("4", "Valtion rahoitus", tehtava="Talousarvio 202x", order=2),
    _tax("5", "Toimintatulot", tehtava="Talousarvio 202x", order=2, palvelu="Perusterveydenhuolto"),
    _tax("6", "TOIMINTAKATE", tehtava="Talousarvio 202x", order=2),
]
HHKNR_TAX = [
    _tax("10", "Toimintatuotot", sektori="Ulkoiset"),
    _tax("11", "Toimintatuotot", sektori="Kotitaloudet"),
    _tax("12", "Edellisten tilikausien ylijäämä (alijäämä)", sektori="Ulkoiset"),
    _tax("13", "Tilikauden ylijäämä (alijäämä)", sektori="Ulkoiset"),
    _tax("14", "Pitkäaikainen (korollinen vieras pääoma)", sektori="Ulkoiset"),
    _tax("15", "Lyhytaikainen (korollinen vieras pääoma)", sektori="Ulkoiset"),
]
REST = "https://prodkuntarest.westeurope.cloudapp.azure.com/rest/v1/json/dokumentti"
BLOB = "https://tkdpprodjrpstacc02.blob.core.windows.net/kuntataloudentaksonomia"


def _ds(report, period, stage, approved):
    return {
        "ytunnus": "3221308-6",
        "raportointikokonaisuus": report,
        "raportointikausi": period,
        "hyvaksymisvaihe": stage,
        "hyvaksymispvm": approved,
        "tunnusluvut": f"{REST}/{report}/{period}/{stage.lower()}",
    }


def test_finances_budget_shape_and_outcomes(tmp_path):
    listing = {
        "aineistot": [
            _ds("HTAS", "2026", "Alustava", "2025-12-01 10:00:00.1"),
            _ds("HTAS", "2026", "Lopullinen", "2026-01-23 11:14:56.093"),
            _ds("HTAS", "2022", "Lopullinen", "2022-01-01 00:00:00"),
            _ds("HHKNR", "2025C12", "Lopullinen", "2026-06-26 11:29:11.8"),
            _ds("HHKNR", "2026C06", "Hyvaksytty", "2026-08-01 00:00:00"),
            _ds("HHKNR", "2026C09", "Hyvaksytty", "2026-10-27 15:30:31.94"),
            {**_ds("HTAS", "2026", "Lopullinen", "2026-01-01"), "ytunnus": "0000000-0"},
        ]
    }
    routes = {
        DATASETS_URL: listing,
        TAXONOMY_URL: [f"{BLOB}/HTAS.json", f"{BLOB}/HHKNR.json", f"{BLOB}/KTAS.json"],
        f"{BLOB}/HTAS.json": HTAS_TAX,
        f"{BLOB}/HHKNR.json": HHKNR_TAX,
        f"{REST}/HTAS/2026/lopullinen": [
            {"tunnusluku": "1", "arvo": "100.4"},
            {"tunnusluku": "2", "arvo": "90"},
            {"tunnusluku": "3", "arvo": "50"},
            {"tunnusluku": "4", "arvo": "1000"},
            {"tunnusluku": "5", "arvo": "7"},
            {"tunnusluku": "6", "arvo": "-900"},
        ],
        f"{REST}/HHKNR/2025C12/lopullinen": [
            {"tunnusluku": "10", "arvo": "500"},
            {"tunnusluku": "11", "arvo": "5"},
            {"tunnusluku": "12", "arvo": "-100"},
            {"tunnusluku": "13", "arvo": "-20"},
            {"tunnusluku": "14", "arvo": "300"},
            {"tunnusluku": "15", "arvo": "30"},
        ],
        f"{REST}/HHKNR/2026C09/hyvaksytty": [{"tunnusluku": "10", "arvo": "400"}],
    }
    c = client(routes)
    status = finances.fetch_finances(c, select(REGIONS, "pirkanmaa"), tmp_path)
    assert status["pirkanmaa"] == "1 budgets, 2 forecasts and accounts"
    b = jsonio.read(tmp_path / "talous" / "pirkanmaa.json")
    assert b["city"] == "pirkanmaa" and b["report"] == "HTAS" and b["business_id"] == "3221308-6"
    (y,) = b["years"]
    assert y["year"] == 2026 and y["stage"] == "Lopullinen" and y["approved"] == "2026-01-23 11:14:56"
    assert y["values"]["toimintatulot"] == {"budget": 100, "prev": 90}  # the service-class cell is left out
    assert y["values"]["henkilostomenot"] == {"plan1": 50}
    assert y["values"]["valtion-rahoitus"] == {"budget": 1000}
    assert y["values"]["vuosikate"] == {"budget": 100}  # derived: margin + state funding
    o = jsonio.read(tmp_path / "pirkanmaa" / "finances.json")
    assert [r["key"] for r in o["reports"]] == ["HHKNR/2025C12", "HHKNR/2026C09"]
    v = o["reports"][0]["values"]
    assert (
        v["toimintatulot"] == 500 and v["lainakanta-31-12"] == 330 and v["kertynyt-ylijaama-alijaama"] == -120
    )
    items = jsonio.read(tmp_path / "talous" / "items-alueet.json")
    keys = [x["key"] for x in items["lines"]]
    assert "valtion-rahoitus" in keys and "verotulot" not in keys
    ktas = {x["key"] for x in jsonio.read(Path("data/talous/items.json"))["lines"]}
    shared = set(keys) & ktas
    assert {"toimintatulot", "toimintakate", "vuosikate", "lainakanta-31-12", "henkilotyovuodet"} <= shared
    # Second run: unchanged approval times → only the listing and the taxonomy list are fetched.
    n = c.stats.requests
    before = (tmp_path / "talous" / "pirkanmaa.json").read_bytes()
    finances.fetch_finances(c, select(REGIONS, "pirkanmaa"), tmp_path)
    assert c.stats.requests == n + 2
    assert (tmp_path / "talous" / "pirkanmaa.json").read_bytes() == before


def test_population(tmp_path):
    meta = {
        "variables": [
            {
                "code": "Alue",
                "text": "Alue",
                "values": ["SSS", "HVA08", "HVA21"],
                "valueTexts": ["KOKO MAA", "Pirkanmaan hyvinvointialue", "Lapin hyvinvointialue"],
            },
            {"code": "Tiedot", "text": "Tiedot", "values": ["vaerak-vaesto", "vaesto_yli64_p"]},
            {"code": "Vuosi", "text": "Vuosi", "values": ["2021", "2024"], "time": True},
        ]
    }
    stat = {
        "id": ["Alue", "Tiedot", "Vuosi"],
        "size": [2, 2, 1],
        "dimension": {
            "Alue": {"category": {"index": {"HVA08": 0, "HVA21": 1}}},
            "Tiedot": {"category": {"index": ["vaerak-vaesto", "vaesto_yli64_p"]}},
            "Vuosi": {"category": {"index": {"2024": 0}}},
        },
        "value": [500000, 22.5, 170000, 28.1],
    }
    bodies = []

    def post(request):
        if request.method == "GET":
            return meta
        bodies.append(json.loads(request.content))
        return stat

    n = finances.fetch_population(client({finances.POPULATION_API: post}), REGIONS, tmp_path)
    assert n == 2
    assert bodies[0]["query"][0]["selection"]["values"] == ["HVA08", "HVA21"]
    assert bodies[0]["query"][2]["selection"]["values"] == ["2024"]
    doc = jsonio.read(tmp_path / "population.json")
    assert doc["regions"]["lappi"] == {"2024": {"population": 170000, "over64_share": 28.1}}


# ------------------------------------------------------------------ bootstrap


def test_bootstrap_from_terveyshamsteri(tmp_path):
    th = FIX / "th-data"
    summary = bootstrap.run(th, tmp_path, REGIONS)
    assert summary["invoices"] == {} and summary["indicators"] == 2
    f = jsonio.read(tmp_path / "pirkanmaa" / "funding.json")
    elected = {p["name"] for p in json.loads((th / "elections/2025/pirkanmaa.json").read_text())["people"]}
    assert {p["name"] for p in f["people"]} <= elected and len(f["people"]) == 3
    assert not any(p["name"].startswith("Vapaa") for p in f["people"])  # voluntary filers left out
    assert all("title" not in p for p in f["people"])
    b = jsonio.read(tmp_path / "talous" / "pirkanmaa.json")
    assert b["years"][0]["year"] == 2026
    assert set(b["years"][0]["values"]["toimintatulot"]) == {"prev", "budget", "plan1", "plan2"}
    o = jsonio.read(tmp_path / "pirkanmaa" / "finances.json")
    assert [r["key"] for r in o["reports"]] == ["HHKNR/2025C12", "HTPE/2026"]
    assert "kertynyt-ylijaama-alijaama" in o["reports"][0]["values"]
    p = jsonio.read(tmp_path / "pirkanmaa" / "procurement.json")
    assert len(p["notices"]) == 3 and all("items" in n and "winner" not in n for n in p["notices"])
    assert set(jsonio.read(tmp_path / "alueet" / "population.json")["regions"]) == {"pirkanmaa"}
    assert (tmp_path / "talous" / "items-alueet.json").exists()
    # Deterministic: a second import changes no byte.
    files = {q: q.read_bytes() for q in tmp_path.rglob("*.json")}
    bootstrap.run(th, tmp_path, REGIONS)
    assert {q: q.read_bytes() for q in tmp_path.rglob("*.json")} == files
