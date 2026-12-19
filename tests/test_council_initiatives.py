"""Council initiatives from stored minutes (kunta/council_initiatives.py) and their signers from the
initiative documents (kunta/council_signers.py). Titles and list texts are shaped after the six
cities' minutes; the people are fictional."""

import json

from kunta import jsonio
from kunta.council_initiatives import (
    Member,
    Roster,
    _surname_matches,
    build_city,
    groups_in,
    list_entries,
    others_in,
    run,
    split_title,
)
from kunta.council_signers import run_city, signers_in


def member(pid, first, surname):
    return Member(f"x/{pid}", f"{first} {surname}", first.casefold(), (first.casefold(),), surname.casefold())


ROSTER = Roster(
    [
        member("kivekas-otso", "Otso", "Kivekäs"),
        member("muttilainen-sami", "Sami", "Muttilainen"),
        member("vanhanen-tuomas", "Tuomas", "Vanhanen"),
        member("roininen-petri", "Petri", "Roininen"),
        member("saarentaus-elina", "Elina", "Saarentaus"),
        member("takatalo-janika", "Janika", "Takatalo"),
        member("maki-maire", "Maire", "Mäki"),
        member("kohonen-olli", "Olli", "Kohonen"),
        member("aalto-anna", "Anna", "Aalto"),
    ]
)


def names(ms):
    return [m.name for m in ms]


def test_surname_in_any_case():
    assert _surname_matches("Kivekkään", "kivekäs")
    assert _surname_matches("Muttilaisen", "muttilainen")
    assert _surname_matches("Vanhaselle", "vanhanen")
    assert _surname_matches("Aallon", "aalto")
    assert _surname_matches("Mäen", "mäki")
    assert not _surname_matches("Mäkinen", "mäki")
    assert not _surname_matches("Roinisto", "kivekäs")


def test_roster_finds_names_in_titles_and_lists():
    assert names(ROSTER.find("Valtuutettu Otso Kivekkään aloite lähiöistä")) == ["Otso Kivekäs"]
    assert names(
        ROSTER.find("Vastaus Tuomas Vanhasen, Petri Roinisen ja 29 muun valtuutetun aloitteeseen")
    ) == ["Tuomas Vanhanen", "Petri Roininen"]
    # Espoo prints surname first.
    assert names(ROSTER.find("Saarentaus Elina")) == ["Elina Saarentaus"]
    # A lone surname after "valtuutettu" counts when only one member has it (Turku).
    found = ROSTER.find("Valtuutettu Takatalon ym. aloitteessa", surname_only_after="valtuutettu")
    assert names(found) == ["Janika Takatalo"]
    assert names(ROSTER.find("Valtuutettu Maire Mäen valtuustoaloite")) == ["Maire Mäki"]


def test_split_title_per_city():
    assert split_title("Valtuutettu Otso Kivekkään aloite lähiöiden omistusasuntorakentamisesta") == (
        "Valtuutettu Otso Kivekkään",
        "Lähiöiden omistusasuntorakentamisesta",
    )
    assert split_title("Valtuustoaloite oppimateriaalien saatavuudesta (Kv-asia) (Pöydälle 28.9.2026)") == (
        "",
        "Oppimateriaalien saatavuudesta",
    )
    assert split_title("Valtuustoaloite päiväkotitoiminnan laajentamisesta (Susanna Sielo, Inka Hopsu)") == (
        "Susanna Sielo, Inka Hopsu",
        "Päiväkotitoiminnan laajentamisesta",
    )
    assert split_title("Valtuustoaloite ulkokuntosalien lisäämiseksi Tampereella – Antti Moisander ym.") == (
        "Antti Moisander ym.",
        "Ulkokuntosalien lisäämiseksi Tampereella",
    )
    author, topic = split_title(
        "Vastaus Minna Räsäsen ja 38 muun valtuutetun aloitteeseen Vantaalle tarvitaan kesätyötakuu"
    )
    assert (author, topic) == (
        "Vastaus Minna Räsäsen ja 38 muun valtuutetun",
        "Vantaalle tarvitaan kesätyötakuu",
    )
    assert (
        split_title("Valtuutettu Mimmi Ruusunen ym. aloite: Meritaimenen istutus")[1]
        == "Meritaimenen istutus"
    )
    assert split_title(
        "Ryhmäaloite: Vasemmistoliiton valtuustoryhmän ja 7 muun valtuutetun aloite tekoälyn käytöstä"
    ) == ("Vasemmistoliiton valtuustoryhmän ja 7 muun valtuutetun", "Tekoälyn käytöstä")
    assert (
        split_title("V 8.4.2026, Valtuutettu Sari Helinin aloite sähköpotkulaudoista")[1]
        == "Sähköpotkulaudoista"
    )
    assert (
        split_title("Valtuustoaloite koskien talousarvion valmistelua: Matonpesupaikka")[1]
        == "Matonpesupaikka"
    )


def test_groups_and_counts():
    assert groups_in("Vastaus vasemmistoliiton valtuustoryhmän ja 13 muun valtuutetun") == [
        "Vasemmistoliiton valtuustoryhmä"
    ]
    assert groups_in("Sosialidemokraattisen valtuustoryhmän ja 10 muun") == [
        "Sosialidemokraattinen valtuustoryhmä"
    ]
    assert groups_in("Kokoomuksen ja RKP:n Tampereen valtuustoryhmä ym.") == [
        "Kokoomuksen ja RKP:n Tampereen valtuustoryhmä"
    ]
    assert groups_in("Valtuutettu Olli Kohosen ja Vasemmiston valtuustoryhmän") == [
        "Vasemmiston valtuustoryhmä"
    ]
    assert others_in("Sami Muttilainen ja 24 muuta valtuutettua esittävät") == 24
    assert others_in("Sirpa Kauppisen ja Otso Kivimäen sekä 25 valtuutetun aloitteeseen") == 25
    assert others_in("Jouni Markkanen ja aloitteen allekirjoittaneet 28 muuta valtuutettua") == 28
    # Boilerplate about the rules is not a count.
    assert others_in("aloitteeseen, jonka on allekirjoittanut vähintään 25 valtuutettua") is None


def test_list_entries():
    helsinki = "Valtuutettujen aloitteet\n\nvaltuutettu Nita Austeron aloite lasten sosiaalityön resursseista"
    assert [e for e, _ in list_entries(helsinki)] == [
        "valtuutettu Nita Austeron aloite lasten sosiaalityön resursseista"
    ]
    espoo = (
        "Hallintosäännön mukaisina aloitteina on jätetty seuraavat aloitteet:\n\n"
        "- Valtuustoaloite ruoka-avusta (Saarentaus Elina)\n\n"
        "- Valtuustoaloite päiväkotimummoista (Susanna Sielo, Inka Hopsu)\n\n"
        "Lisäksi puheenjohtaja totesi, että kysymyksiä ei ole jätetty."
    )
    assert [e for e, _ in list_entries(espoo)] == [
        "Valtuustoaloite ruoka-avusta (Saarentaus Elina)",
        "Valtuustoaloite päiväkotimummoista (Susanna Sielo, Inka Hopsu)",
    ]
    tampere = (
        "Puheenjohtaja totesi, että aloitteina on jätetty seuraavat valtuustoaloitteet:\n\n"
        "Valtuustoaloite kännykkälinjausten tarkistamiseksi - Kokoomuksen valtuustoryhmä ym.\n\n"
        "TRE:6358/12.00.01/2026"
    )
    assert [e for e, _ in list_entries(tampere)] == [
        "Valtuustoaloite kännykkälinjausten tarkistamiseksi - Kokoomuksen valtuustoryhmä ym."
    ]
    oulu = (
        "Liitteet Kaupunginvaltuuston 23.11.2026 kokouksessa on jätetty\nseuraavat aloitteet:\n"
        "- Valtuutettu Olli Kohosen ja Vasemmiston valtuustoryhmän\nvaltuustoaloite:\n"
        "Tekoälyn käyttöä koskevista ohjeista\n"
        "- Valtuutettu Harri Minkkisen valtuustoaloite:\nElvytystaitojen opetus\n- Toimintamallin pilotointi\n"
        "Kaupunginvaltuuston 7.12.2026 kokouksessa on jätetty\nseuraavat aloitteet:\n"
        "- Valtuutettu Susa Vikeväkorvan valtuustoaloite:\nRiittävä ruokailuaika"
    )
    assert list(list_entries(oulu)) == [
        (
            "Valtuutettu Olli Kohosen ja Vasemmiston valtuustoryhmän valtuustoaloite: Tekoälyn käyttöä koskevista ohjeista",
            "2026-11-23",
        ),
        (
            "Valtuutettu Harri Minkkisen valtuustoaloite: Elvytystaitojen opetus Toimintamallin pilotointi",
            "2026-11-23",
        ),
        ("Valtuutettu Susa Vikeväkorvan valtuustoaloite: Riittävä ruokailuaika", "2026-12-07"),
    ]


# --- a small city ----------------------------------------------------------------------------------


def _city(tmp_path):
    city = tmp_path / "data" / "testila"
    (city / "meetings" / "2026").mkdir(parents=True)
    jsonio.write(
        city / "bodies.json",
        [
            {"id": "testila/kaupunginvaltuusto", "kind": "council", "included": True},
            {"id": "testila/kaupunginhallitus", "kind": "board", "included": True},
            {"id": "testila/lautakunta", "kind": "committee", "included": True},
            {"id": "testila/nuorisovaltuusto", "kind": "council", "included": True},
        ],
    )
    persons = [
        {
            "id": "testila/muttilainen-sami",
            "name": "Sami Muttilainen",
            "sort_name": "Muttilainen Sami",
            "election": {"result": "elected"},
        },
        {
            "id": "testila/aalto-anna",
            "name": "Anna Aalto",
            "sort_name": "Aalto Anna",
            "election": {"result": "elected"},
        },
        {"id": "testila/virkamies-ville", "name": "Ville Virkamies", "sort_name": "Virkamies Ville"},
    ]
    jsonio.write(city / "people.json", {"persons": persons, "memberships": []})

    def meeting(body, date, items, stage="minutes"):
        mid = f"testila/{body}/{date}"
        jsonio.write(
            city / "meetings" / "2026" / f"{body}--{date}.json",
            {
                "meeting": {"id": mid, "body_id": f"testila/{body}", "date": date, "stage": stage},
                "items": [{"id": f"{mid}/{i + 1}", **it} for i, it in enumerate(items)],
            },
        )

    def sec(kind, text):
        return {"type": kind, "text": text}

    meeting(
        "kaupunginvaltuusto",
        "2026-02-04",
        [
            {
                "title": "Kokouksessa jätetyt aloitteet",
                "sections": [
                    sec(
                        "decision",
                        "Valtuutettujen aloitteet\n\nvaltuutettu Sami Muttilaisen aloite Käpylinnan kunnostamisesta\n\n"
                        "valtuutettu Anna Aallon aloite uimarannasta",
                    )
                ],
            },
        ],
    )
    meeting(
        "lautakunta",
        "2026-05-05",
        [
            {
                "title": "Lausunto kaupunginhallitukselle valtuutettu Sami Muttilaisen ym. valtuustoaloitteesta "
                "Käpylinnan kunnostamisesta",
                "sections": [sec("decision", "Lautakunta antoi lausunnon.")],
                "attachments": [{"title": "Valtuustoaloite Käpylinna", "url": "https://example.org/a.pdf"}],
            },
        ],
    )
    meeting(
        "kaupunginhallitus",
        "2026-06-01",
        [
            {
                "title": "Valtuutettu Sami Muttilaisen aloite Käpylinnan kunnostamisesta",
                "sections": [
                    sec(
                        "background",
                        "Valtuutettu Sami Muttilainen ja 24 muuta valtuutettua esittävät aloitteessaan, että …",
                    ),
                    sec(
                        "decision",
                        "Kaupunginhallitus esitti kaupunginvaltuustolle: aloite katsotaan loppuun käsitellyksi.",
                    ),
                ],
            },
        ],
    )
    meeting(
        "kaupunginvaltuusto",
        "2026-06-17",
        [
            {
                "title": "Valtuutettu Sami Muttilaisen aloite Käpylinnan kunnostamisesta",
                "sections": [sec("decision", "Kaupunginvaltuusto katsoi aloitteen loppuun käsitellyksi.")],
            },
        ],
    )
    meeting(
        "nuorisovaltuusto",
        "2026-06-18",
        [
            {"title": "Valtuustoaloite nuorisotiloista", "sections": []},
        ],
    )
    return tmp_path / "data"


def test_build_city_joins_mentions(tmp_path):
    data_dir = _city(tmp_path)
    out = build_city("testila", data_dir)
    by_title = {r["title"]: r for r in out["initiatives"]}
    assert set(by_title) == {"Käpylinnan kunnostamisesta", "Uimarannasta"}
    k = by_title["Käpylinnan kunnostamisesta"]
    assert k["authors"] == [{"name": "Sami Muttilainen", "person_id": "testila/muttilainen-sami"}]
    assert k["others"] == 24
    assert k["filed"] == "2026-02-04"
    assert k["status"] == "answered" and k["answered"] == "2026-06-17"
    assert [e["kind"] for e in k["events"]] == ["filed", "statement", "board", "answer"]
    assert k["documents"] == [{"title": "Valtuustoaloite Käpylinna", "url": "https://example.org/a.pdf"}]
    assert by_title["Uimarannasta"]["status"] == "filed"
    assert by_title["Uimarannasta"]["authors"][0]["name"] == "Anna Aalto"


def test_run_is_deterministic_and_keeps_signers(tmp_path):
    data_dir = _city(tmp_path)
    run(["testila"], data_dir)
    path = data_dir / "testila" / "council_initiatives.json"
    first = path.read_bytes()
    assert run(["testila"], data_dir)["testila"][1] is False
    assert path.read_bytes() == first

    doc_text = (
        "VALTUUSTOALOITE\nKäpylinna kuntoon.\nAllekirjoitukset\n1. Sami Muttilainen\n2. Anna Aalto\n"
        "Ville Virkamies, kirjaaja"
    )
    fetched = []

    def fetch(url):
        fetched.append(url)
        return b"%PDF-1.7 fake"

    stats = run_city("testila", fetch, data_dir=data_dir, to_text=lambda _b: doc_text)
    assert (stats.checked, stats.found) == (1, 1)
    rec = next(r for r in jsonio.read(path)["initiatives"] if r["title"].startswith("Käpylinnan"))
    # Only council members; the official who registered it is not on the roster.
    assert [s["name"] for s in rec["signers"]] == ["Sami Muttilainen", "Anna Aalto"]
    assert rec["signers_source"] == "https://example.org/a.pdf"

    # Checked documents are not fetched again, and a rebuild keeps what they gave.
    run_city("testila", fetch, data_dir=data_dir, to_text=lambda _b: doc_text)
    assert fetched == ["https://example.org/a.pdf"]
    run(["testila"], data_dir)
    rec = next(r for r in jsonio.read(path)["initiatives"] if r["title"].startswith("Käpylinnan"))
    assert len(rec["signers"]) == 2
    assert "%PDF" not in json.dumps(jsonio.read(path))


def test_signers_need_text():
    assert signers_in("Allekirjoitukset\n(scanned signatures)", ROSTER) == []
    assert [
        s["name"] for s in signers_in("Espoossa 17.2.2026 Otso Kivekäs\nKohonen Olli\nAalto Anna", ROSTER)
    ] == ["Otso Kivekäs", "Olli Kohonen", "Anna Aalto"]
