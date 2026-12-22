"""Wellbeing services counties crawled like municipalities (PLAN.md §23): config, bodies, the Tweb,
M-Files, Dynasty and CloudNC adapters on region pages, several sources per region, and scheduling."""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import pytest

from kunta import bodies as kb
from kunta.adapters import adapter_for
from kunta.adapters.sources import MultiSourceAdapter, Source
from kunta.config import (
    REGION,
    load_cities,
    load_place,
    load_places,
    load_project,
    load_regions,
    require_enabled,
)
from kunta.http import FetchFailed, PoliteClient
from kunta.models import Body, MeetingRef
from kunta.parsers import casem, dynasty
from kunta.registry import crawl_groups
from tests.regions_site import FIXTURES, FakeHost, client

SINCE = dt.date(2025, 6, 1)
OVERRIDE = {"etela-karjala", "etela-pohjanmaa", "kymenlaakso", "lappi", "paijat-hame", "varsinais-suomi"}


# -- config ---------------------------------------------------------------------------------------


def test_regions_load_and_stay_out_of_municipalities():
    regions = load_regions()
    assert len(regions) == 21
    assert all(c.kind == REGION and c.is_region for c in regions.values())
    assert all(c.extra["since"] == "2025-06-01" for c in regions.values())
    assert not set(regions) & set(load_cities())
    assert set(load_places()) == set(load_cities())  # the default is municipalities only
    assert set(load_places(kind="all")) == set(load_cities()) | set(regions)
    assert load_place("lappi").is_region and not load_place("espoo").is_region
    assert require_enabled("pirkanmaa").adapter == "casem"


def test_region_sources_and_windows():
    lappi = load_place("lappi")
    assert lappi.adapter == "tweb"
    assert [(s["base_url"], s.get("valid_from"), s.get("valid_to")) for s in lappi.extra["sources"]] == [
        ("https://lapinhva-julkaisu.triplancloud.fi", "2026-01-01", None),
        ("https://lapha-julkaisu.tweb.fi", None, "2025-12-31"),
    ]
    assert lappi.base_urls == ["https://lapinhva-julkaisu.triplancloud.fi", "https://lapha-julkaisu.tweb.fi"]
    # Pohjois-Pohjanmaa's Tweb epoch ended before `since`; the Swedish copy of Pohjanmaa is off.
    assert [s["adapter"] for s in load_place("pohjois-pohjanmaa").extra["sources"]] == ["casem"]
    assert not any("swe" in u for u in load_place("pohjanmaa").base_urls)
    assert load_place("kymenlaakso").extra["provider"] == "julkaisut.kymenhva.fi"


def test_robots_override_names_exactly_the_six_approved_regions():
    ro = load_project().robots_override
    regions = load_regions()
    flagged = {r for r, c in regions.items() if any(s.get("robots_override") for s in c.extra["sources"])}
    assert flagged == OVERRIDE
    assert set(ro.municipalities) & set(regions) == OVERRIDE
    assert all(ro.applies_to(r) for r in OVERRIDE)
    assert not ro.applies_to("pirkanmaa")


# -- bodies ---------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "name,kind",
    [
        ("Aluevaltuusto", "council"),
        ("Aluehallitus", "board"),
        ("Päijät-Hämeen aluehallitus", "board"),
        ("Tarkastuslautakunta", "committee"),
        ("Sosiaali- ja terveyspalveluiden lautakunta", "committee"),
        ("Konserni- ja tilajaosto", "section"),
    ],
)
def test_region_body_kinds(name, kind):
    assert kb.guess_kind(name) == kind


@pytest.mark.parametrize(
    "name",
    [
        "Päijät-Hämeen aluehallitus SALAINEN",
        "Aluehallituksen henkilöstöjaosto",
        "Yksilöasioiden jaosto",
        "Yhteistoimintaelin",
        "Välfärdsområdesfullmäktige",
        "Asiakasraati",
    ],
)
def test_region_exclusions(name):
    assert not kb.default_included(name, "paijat-hame")


# -- Tweb on region hosts ---------------------------------------------------------------------------


def _crawl_one(region: str, body_suffix: str, bid: str):
    site = FakeHost(f"tweb/{region}")
    with client(site) as c:
        a = adapter_for(region, c)
        bodies = {b.id: b for b in a.discover_bodies()}
        body = bodies[f"{region}/{body_suffix}"]
        refs = a.list_meetings(body, SINCE, None)
        ref = next(r for r in refs if r.source_url.endswith(f"bid={bid}"))
        meeting = a.fetch_meeting(ref)
        items = {}
        for ir in a.item_refs(meeting):
            try:
                items[ir.source_ids.get("docid")] = a.fetch_item(ir)
            except FetchFailed:
                continue  # not saved in the fixtures
        return a, bodies, refs, meeting, items


def test_tweb_etela_pohjanmaa_item_with_history():
    _, bodies, refs, meeting, items = _crawl_one("etela-pohjanmaa", "aluehallitus", "11495")
    assert bodies["etela-pohjanmaa/aluehallitus"].kind == "board"
    assert not bodies["etela-pohjanmaa/nuorisovaltuusto"].included
    assert all(r.date >= SINCE for r in refs) and len(refs) == 26
    assert refs[0].date == dt.date(2025, 6, 17)
    assert meeting.start_time == "09:00" and len(meeting.attendance) == 27
    assert meeting.minutes_pdf_url and meeting.minutes_pdf_url.endswith("docid=860008")
    item = next(i for i in items.values() if i.pykala == 289)
    assert item.case_number == "HYVAEP/5652/2026"
    assert [s.type for s in item.sections] == ["history", "proposal", "decision"]


def test_tweb_kymenlaakso_port_8443_and_date_only_header():
    a, _, _, meeting, items = _crawl_one("kymenlaakso", "aluehallitus", "6209")
    assert meeting.source_url.startswith("https://julkaisut.kymenhva.fi:8443/")
    assert meeting.location == "Etäkokous Teams-yhteydellä" and len(meeting.attendance) == 21
    item = items["619964"]
    assert item.pykala == 293
    assert [s.type for s in item.sections] == ["background", "proposal", "decision"]


def test_tweb_lappi_utf16_with_odd_padding_and_cover_attendance():
    a, _, _, meeting, items = _crawl_one("lappi", "aluehallitus", "1918")
    assert isinstance(a, MultiSourceAdapter)
    assert len(meeting.attendance) == 40
    assert all("§" not in p.person_ref.raw and "Teams" not in p.person_ref.raw for p in meeting.attendance)
    item = items["687973"]
    assert item.case_number == "LAPHA/14035/02.02.00/2026"
    assert "(PDF)" not in item.title and "†" not in " ".join(s.text for s in item.sections)
    assert [s.type for s in item.sections] == ["background", "proposal", "decision"]


def test_tweb_paijat_hame_headless_item_and_votes():
    _, _, _, meeting, items = _crawl_one("paijat-hame", "paijat-hameen-aluevaltuusto", "7310")
    assert len(meeting.attendance) == 75
    item = items["1158449"]
    assert item.case_number == "HA/2036/02.05.00.02/2026"
    assert [v.counts.model_dump() for v in item.votes] == [
        {"jaa": 53, "ei": 16, "tyhja": 0, "poissa": 0},
        {"jaa": 60, "ei": 7, "tyhja": 2, "poissa": 0},
    ]
    assert all(v.needs_review for v in item.votes)  # no vote report attached


def test_tweb_paijat_hame_board_item_without_header():
    _, _, _, _, items = _crawl_one("paijat-hame", "paijat-hameen-aluehallitus", "7553")
    item = items["1174968"]  # "Kokouspäivä: …" and "Asianumero: …" in a <p>, the § in the <h1>
    assert (item.pykala, item.case_number) == (227, "HA/5247/02.02.00.02/2026")
    assert [s.type for s in item.sections] == ["background", "proposal", "decision"]


def test_tweb_varsinais_suomi_own_block_last_and_table_cover():
    _, _, _, meeting, items = _crawl_one("varsinais-suomi", "aluehallitus", "7891")
    assert len(meeting.attendance) == 36
    assert not any(p.person_ref.raw in ("Jäsenet", "Muut osallistujat") for p in meeting.attendance)
    remote = [p for p in meeting.attendance if p.person_ref.raw == "Aki Linden"]
    assert remote and "etänä" in (remote[0].note or "")
    item = items["1581690"]
    assert item.case_number == "VARHA/10125/02.02.00/2026"
    assert [s.type for s in item.sections] == [
        "background",
        "history",
        "proposal",
        "deliberation",
        "decision",
    ]


def test_tweb_varsinais_suomi_council_head_counts_are_not_people():
    _, _, _, meeting, _ = _crawl_one("varsinais-suomi", "aluevaltuusto", "7904")
    assert meeting.attendance == []  # "78 aluevaltuutettua …": no names printed


# -- M-Files (Etelä-Karjala) -------------------------------------------------------------------------


def test_mfiles_etela_karjala():
    site = FakeHost("mfiles")
    with client(site) as c:
        a = adapter_for("etela-karjala", c)
        bodies = {b.id: b for b in a.discover_bodies()}
        assert bodies["etela-karjala/aluevaltuusto"].kind == "council"
        assert bodies["etela-karjala/aluehallitus"].kind == "board"
        assert not bodies["etela-karjala/yksiloasioiden-jaosto"].included
        refs = a.list_meetings(bodies["etela-karjala/aluevaltuusto"], SINCE, None)
        assert [(r.date, r.stage) for r in refs] == [
            (dt.date(2026, 4, 21), "minutes"),
            (dt.date(2026, 11, 10), "agenda"),
        ]
        meeting = a.fetch_meeting(refs[0])
        assert (meeting.start_time, meeting.end_time) == ("18:00", "19:08")
        assert meeting.location and meeting.location.startswith("Lappeenrannan kaupungintalo")
        assert len(meeting.attendance) == 13
        assert meeting.attendance[0].role_text == "puheenjohtaja"
        items = {it.pykala: it for it in map(a.fetch_item, a.item_refs(meeting))}
    assert [s.type for s in items[21].sections] == ["background", "proposal", "decision"]
    vote = items[28]
    assert vote.case_number == "EKHVA/6531/00.01.04.30/2025"
    assert len(vote.attachments) == 2
    assert [v.counts.model_dump() for v in vote.votes] == [{"jaa": 56, "ei": 2, "tyhja": 0, "poissa": 0}]


# -- Dynasty and CloudNC: Terveyshamsteri's sample pages --------------------------------------------


def _read(path: str) -> str:
    return (FIXTURES / path).read_text(encoding="utf-8")


def test_dynasty_region_pages():
    with dynasty.base_url("https://esimerkki.oncloudos.com"):
        assert dynasty.parse_bodies(_read("dynasty/handlers.html")) == {
            "7": "Aluevaltuusto",
            "13": "Yksilöasiainjaosto",
        }
        rows = dynasty.parse_meetings(_read("dynasty/meetings7.html"))
        page = dynasty.parse_meeting(_read("dynasty/meeting2026365.html"), "2026365")
    assert [(r.meeting_id, r.stage) for r in rows][:2] == [("2026365", "minutes"), ("2026390", "agenda")]
    assert (page.start_time, page.end_time) == ("16:00", "19:00")
    assert [r.pykala for r in page.rows] == [50, 51]
    assert page.minutes_pdf and page.minutes_pdf.endswith("2026365.PDF")
    assert not kb.default_included("Yksilöasiainjaosto", "pohjanmaa")


def test_dynasty_item_with_the_whole_case_in_its_text():
    # Kanta-Häme prints every handling of the case in the item text, each earlier one opened by a
    # "Body date § n" line; only the last, unheaded one is this meeting's (aluehallitus 7.12.2026).
    paras = [
        "Aluehallitus 20.10.2025 § 345", "Selostus", "Vanha selostus.",
        "Hyvinvointialuejohtajan päätösesitys", "Aluehallitus päättää esittää aluevaltuustolle.",
        "Käsittely", "Äänestyksessä annettiin 49 JAA-ääntä ja 10 EI-ääntä.",
        "Päätös", "Aluehallitus päätti palauttaa asian.", "Täytäntöönpano", "päätösote / Etunimi Sukunimi",
        "Muutoksenhaku", "Ei muutoksenhakuoikeutta", "Elämänkaarilautakunta 21.10.2026 § 75",
        "päätösesitys", "Lautakunta päättää merkitä tiedoksi.", "Päätös", "Lautakunta päätti palauttaa.",
        "Muutoksenhaku", "Ei muutoksenhakuoikeutta",
        "Selostus", "Uusi selostus.", "Toimivallan peruste", "Hallintosääntö 9.3 § 2 kohta",
        "Hyvinvointialuejohtajan päätösesitys", "Aluehallitus päättää hyväksyä suunnitelman.",
        "Päätös", "Aluehallitus hyväksyi päätösesityksen.", "Täytäntöönpano", "Päätösesitys / aluevaltuusto",
        "Muutoksenhaku", "Ei muutoksenhakuoikeutta",
    ]  # fmt: skip
    html = '<div class="data-part meetingitem">' + "".join(f"<p>{p}</p>" for p in paras) + "</div>"
    with dynasty.base_url("https://esimerkki.oncloudos.com"):
        page = dynasty.parse_item(html)
    current = [(s.type, s.text) for s in page.sections if s.type != "history"]
    assert current == [
        ("background", "Uusi selostus."),
        ("background", "Hallintosääntö 9.3 § 2 kohta"),
        ("proposal", "Aluehallitus päättää hyväksyä suunnitelman."),
        ("decision", "Aluehallitus hyväksyi päätösesityksen."),
    ]
    history = [s for s in page.sections if s.type == "history"]
    assert [s.heading for s in history] == [
        "Aluehallitus 20.10.2025 § 345",
        "Elämänkaarilautakunta 21.10.2026 § 75",
    ]
    assert "49 JAA-ääntä" in history[0].text and not page.deliberation_lines


def test_cloudnc_region_pages():
    with casem.base_url("https://esimerkki.cloudnc.fi"):
        bodies = casem.parse_bodies(_read("cloudnc/bodies.html"))
        rows = casem.parse_meetings(_read("cloudnc/aluehallitus.html"))
        page = casem.parse_meeting(_read("cloudnc/kokous.html"))
    assert bodies["Aluehallitus"] == "Aluehallitus"
    assert bodies["Yksiloumlasioiden_jaosto"] == "Yksilöasioiden jaosto"
    assert [r.date for r in rows] == [dt.date(2026, 10, 5), dt.date(2024, 12, 9)]
    assert page.date == dt.date(2026, 10, 5)
    assert (page.rows[0].pykala, page.rows[0].title) == (278, "Kuukausiraportti")
    assert casem.BODY_HREF.search("/sv-FI/Organ/Regionstyrelsen")  # Swedish sites say "Organ"


# -- several sources ------------------------------------------------------------------------------


class _Stub:
    has_attendance = True

    def __init__(self, host: str, fail: bool = False) -> None:
        self.host, self.fail, self.windows = host, fail, []

    def discover_bodies(self):
        if self.fail:
            raise FetchFailed(f"https://{self.host}/")
        return [Body(id="lappi/aluehallitus", city="lappi", name_fi="Aluehallitus", kind="board")]

    def list_meetings(self, body, since, until):
        self.windows.append((since, until))
        return [
            MeetingRef(
                body_id=body.id,
                date=since,
                stage="minutes",
                source_url=f"https://{self.host}/m",
                source_ids={},
            )
        ]


def test_multisource_windows_and_retired_failures():
    new, old = _Stub("new.example"), _Stub("old.example")
    multi = MultiSourceAdapter(
        "lappi",
        [
            Source(new, "https://new.example", valid_from=dt.date(2026, 1, 1)),
            Source(old, "https://old.example", valid_to=dt.date(2025, 12, 31)),
        ],
    )
    (body,) = multi.discover_bodies()
    refs = multi.list_meetings(body, SINCE, None)
    assert new.windows == [(dt.date(2026, 1, 1), None)]
    assert old.windows == [(SINCE, dt.date(2025, 12, 31))]
    assert [r.source_url for r in refs] == ["https://old.example/m", "https://new.example/m"]
    # A window after the old host's end never reaches it.
    old.windows.clear()
    multi.list_meetings(body, dt.date(2026, 3, 1), None)
    assert old.windows == []
    # A retired host that is gone is skipped; the current one failing still raises.
    gone = MultiSourceAdapter(
        "lappi",
        [
            Source(_Stub("new.example"), "https://new.example", valid_from=dt.date(2026, 1, 1)),
            Source(_Stub("old.example", fail=True), "https://old.example", valid_to=dt.date(2025, 12, 31)),
        ],
    )
    assert [b.id for b in gone.discover_bodies()] == ["lappi/aluehallitus"]
    broken = MultiSourceAdapter("lappi", [Source(_Stub("new.example", fail=True), "https://new.example")])
    with pytest.raises(FetchFailed):
        broken.discover_bodies()


def test_cache_path_has_no_colon(tmp_path: Path):
    c = PoliteClient("KuntaDataBot/0.1 (+https://example.org; a@example.org)", cache_dir=tmp_path)
    path = c._cache_path("https://julkaisut.kymenhva.fi:8443/ktwebscr/pk_tek_tweb.htm")
    assert ":" not in str(path.relative_to(tmp_path))


# -- scheduling -------------------------------------------------------------------------------------


def test_regions_join_the_weekly_matrix_in_r2():
    groups = crawl_groups()
    by_city = {c: g for g in groups for c in g["cities"].split(",")}
    regions = load_regions()
    for slug, cfg in regions.items():
        if cfg.extra.get("crawl_from") == "local":
            assert slug not in by_city  # crawled from home with scripts/crawl_local.py
            continue
        assert by_city[slug]["storage"] == "r2", slug
    assert by_city["pirkanmaa"]["name"] == "cloudnc.fi"
    assert by_city["keski-suomi"]["name"] == "oncloudos.com"
    assert by_city["pohjois-karjala"]["name"] == "dynastyjulkaisu.pohjoiskarjala.net"
    assert by_city["etela-karjala"]["name"].startswith("self-hosted-")
    # Municipalities come first within a provider group.
    cloudnc = by_city["pirkanmaa"]["cities"].split(",")
    first_region = min(cloudnc.index(r) for r in regions if r in cloudnc)
    assert not any(load_place(c).is_region for c in cloudnc[:first_region])
    assert all(load_place(c).is_region for c in cloudnc[first_region:])
    assert crawl_groups(["lappi"]) == [{"name": "triplancloud.fi", "cities": "lappi", "storage": "r2"}]


def test_crawl_local_lists_local_regions_outside_git():
    import importlib.util

    spec = importlib.util.spec_from_file_location("crawl_local", Path("scripts/crawl_local.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    local = mod.local_municipalities()
    assert {"etela-pohjanmaa", "kymenlaakso", "lappi", "paijat-hame", "varsinais-suomi"} <= set(local)
    assert not any(local[r] for r in load_regions() if r in local)
    assert local["turku"] is True
