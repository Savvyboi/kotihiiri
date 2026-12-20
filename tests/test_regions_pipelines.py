"""The six-city pipelines run for the wellbeing services counties too (PLAN.md §23.7): council
initiatives from the counties' minutes (§21), AI briefs queued after the six cities (§20), and the
roster's remote-attendance names. Titles and texts are shaped after the counties' own minutes
(Kainuu, Pohjanmaa, Päijät-Häme, Pirkanmaa, Pohjois-Pohjanmaa, Keski-Uusimaa, Keski-Suomi,
Pohjois-Savo); the people are fictional."""

import json

import httpx

from kunta import briefs as b
from kunta import jsonio
from kunta.council_initiatives import (
    Member,
    Roster,
    build_city,
    groups_in,
    list_entries_region,
    split_title_region,
)
from kunta.council_signers import run_city
from kunta.region_people import clean_name


def member(pid, first, surname):
    return Member(f"r/{pid}", f"{first} {surname}", first.casefold(), (first.casefold(),), surname.casefold())


ROSTER = Roster(
    [
        member("stenbacka-asa", "Åsa", "Stenbacka"),
        member("ala-heikkila-sari", "Sari", "Ala-Heikkilä"),
        member("holma-hanna", "Hanna", "Holma"),
        member("laine-sanna", "Sanna", "Laine"),
        member("flojt-mika", "Mika", "Flöjt"),
        member("launiala-mimmi", "Mimmi", "Launiala"),
        member("bystedt-rainer", "Rainer", "Bystedt"),
        member("bystedt-rolf", "Rolf", "Bystedt"),
    ]
)


def test_county_titles():
    cases = {
        # Kainuu: the word, a colon, and a "(lisäpykälä)" or agenda-removal tail.
        "Valtuustoaloite: Kela-kyytien siirron pilotointi Kainuuseen (lisäpykälä)": (
            "",
            "Kela-kyytien siirron pilotointi Kainuuseen",
        ),
        "Valtuustoaloite: Maksuvapaus synnyttäneille äideille: Esittelijä poisti asian esityslistalta": (
            "",
            "Maksuvapaus synnyttäneille äideille",
        ),
        # Päijät-Häme: dated "lähettäminen valmisteltavaksi" before the topic.
        "Aluevaltuustoaloitteen 22.6.2026 lähettäminen valmisteltavaksi, Digitaalinen itsenäisyys": (
            "",
            "Digitaalinen itsenäisyys",
        ),
        # Pohjanmaa: authors as initial and surname after the topic.
        "Vastaus valtuustoaloitteeseen; Sairaalaopetus toisella asteella, Å Stenbacka": (
            "Å Stenbacka",
            "Sairaalaopetus toisella asteella",
        ),
    }
    for title, (author, topic) in cases.items():
        got = split_title_region(title, ROSTER)
        assert got[1] == topic, title
        assert author in got[0], title


def test_initials_and_groups():
    assert [m.name for m in ROSTER.find_initials("SDP:n valtuustoryhmä / S. Ala-Heikkilä")] == [
        "Sari Ala-Heikkilä"
    ]
    assert [m.name for m in ROSTER.find_initials("P.Karppi, Å Stenbacka")] == ["Åsa Stenbacka"]
    assert ROSTER.find_initials("R Bystedt") == []  # two members with that initial and surname
    assert groups_in("Hanna Holma, kesk valtuustoryhmän puolesta") == ["Keskustan valtuustoryhmä"]
    assert groups_in("Linda Lähdeniemi, keskustan valtuustoryhmä") == ["Keskustan valtuustoryhmä"]
    assert groups_in("valtuustoaloite (Keskustan aluevaltuustoryhmä ja allekirjoittaneet)") == [
        "Keskustan aluevaltuustoryhmä"
    ]
    # The rules on who may file are no group.
    assert groups_in("Kokouskutsussa mainittujen asioiden käsittelyn jälkeen valtuustoryhmällä") == []


def test_county_list_entries_keep_authors_before_the_colon():
    text = (
        "Aluevaltuuston kokouksessa jätettiin seuraavat aloitteet: Aloite tilapäisen asumisen turvaamisesta, "
        "SDP:n valtuustoryhmä / S. Ala-Heikkilä. Aloite sairaalaopetuksesta, Å Stenbacka.\n"
        "- 3. Sanna Laine (sd.), Mika Flöjt (vihr.): Aloite maksuttomasta influenssarokotuksesta\n"
        "Mimmi Launiala jätti aluevaltuustolle seuraavan valtuustoaloitteen: Aloite puhtaiden "
        "käyttövälineiden jakelusta.\n"
        "Aloite annetaan puheenjohtajalle kirjallisesti tai sähköisesti."
    )
    entries = [e for e, _ in list_entries_region(text)]
    assert entries[0].startswith("Aloite tilapäisen asumisen")
    assert entries[1] == "Aloite sairaalaopetuksesta, Å Stenbacka."
    assert entries[2].startswith("- 3. Sanna Laine (sd.), Mika Flöjt (vihr.): Aloite maksuttomasta")
    assert entries[3].startswith("Mimmi Launiala jätti") and "puhtaiden" in entries[3]
    assert len(entries) == 4  # the rule on how to file is no initiative


def _region(tmp_path):
    root = tmp_path / "data" / "kainuu"
    (root / "meetings" / "2026").mkdir(parents=True)
    jsonio.write(
        root / "bodies.json",
        [
            {"id": "kainuu/aluevaltuusto", "kind": "council", "included": True},
            {"id": "kainuu/aluehallitus", "kind": "board", "included": True},
        ],
    )
    persons = [
        {"id": "kainuu/mikkola-jaakko", "name": "Jaakko Mikkola", "sort_name": "Mikkola Jaakko"},
        {"id": "kainuu/heikkinen-tea", "name": "Tea Heikkinen", "sort_name": "Heikkinen Tea"},
        {"id": "kainuu/kortelainen-miikka", "name": "Miikka Kortelainen", "sort_name": "Kortelainen Miikka"},
    ]
    for p in persons:
        p["election"] = {"result": "elected"}
    jsonio.write(root / "people.json", {"persons": persons, "memberships": []})

    def meeting(body, date, items):
        mid = f"kainuu/{body}/{date}"
        jsonio.write(
            root / "meetings" / "2026" / f"{body}--{date}.json",
            {
                "meeting": {"id": mid, "body_id": f"kainuu/{body}", "date": date, "stage": "minutes"},
                "items": [{"id": f"{mid}/{i + 1}", **it} for i, it in enumerate(items)],
            },
        )

    def sec(kind, text):
        return {"type": kind, "text": text}

    meeting(
        "aluevaltuusto",
        "2026-02-23",
        [
            {
                "title": "Valtuustoaloite: Sairaanhoitopalvelujen parantaminen Kuhmossa (lisäpykälä)",
                "sections": [
                    sec(
                        "background",
                        "Aluevaltuutettu Jaakko Mikkolan (KD) valtuustoaloite 23.2.2026:\n\nAloitteeni",
                    ),
                    sec("proposal", "Valtuustoaloite lähetetään aluehallitukselle valmisteltavaksi."),
                ],
                "attachments": [{"title": "Valtuustoaloite Kuhmo", "url": "https://example.org/kuhmo.pdf"}],
            },
            {
                "title": "Valtuustoaloite: Kela-kyytien siirron pilotointi Kainuuseen (lisäpykälä)",
                "sections": [
                    sec(
                        "background",
                        "Keskustan aluevaltuustoryhmä 23.2.2026:\n\nKeskustan aluevaltuustoryhmä jättää",
                    ),
                    sec("proposal", "Valtuustoaloite lähetetään aluehallitukselle valmisteltavaksi."),
                ],
            },
            {
                "title": "Valtuusto- ja jäsenaloitteiden koonti 2025-2029",
                "sections": [sec("proposal", "Aluevaltuusto merkitsee koonnin tiedoksi.")],
            },
        ],
    )
    meeting(
        "aluehallitus",
        "2026-04-13",
        [
            {
                # Kainuu: the board's answer goes to the council only in the yearly list.
                "title": "Vastaus valtuustoaloitteeseen: Kela-kyytien siirron pilotointi Kainuuseen",
                "sections": [
                    sec(
                        "proposal",
                        "Aluehallitus päättää antaa aloitteeseen annetun vastauksen tiedoksi "
                        "aluevaltuustolle vuosittaisessa koontiluettelossa ja esittää, että "
                        "aluevaltuusto toteaa aloitteen loppuun käsitellyksi.",
                    )
                ],
            },
            {
                "title": "Valtuustoaloite: Sairaanhoitopalvelujen parantaminen Kuhmossa: Esittelijä poisti "
                "asian esityslistalta",
                "sections": [],
            },
            {
                "title": "Vastaus valtuustoaloitteeseen: Sairaanhoitopalvelujen parantaminen Kuhmossa",
                "sections": [
                    sec(
                        "proposal",
                        "Aluehallitus hyväksyy vastauksen ja vie sen aluevaltuustolle hyväksyttäväksi.",
                    )
                ],
            },
        ],
    )
    meeting(
        "aluevaltuusto",
        "2026-06-08",
        [
            {
                # Pohjois-Savo's wording of the council taking the answer.
                "title": "Valtuustoaloite, Sairaanhoitopalvelujen parantaminen Kuhmossa",
                "sections": [sec("proposal", "Aluevaltuusto hyväksyy aloitteeseen annetun vastauksen.")],
            }
        ],
    )
    return tmp_path / "data"


def test_county_initiatives_from_minutes(tmp_path):
    data_dir = _region(tmp_path)
    out = build_city("kainuu", data_dir, region=True)
    by_title = {r["title"]: r for r in out["initiatives"]}
    assert set(by_title) == {
        "Sairaanhoitopalvelujen parantaminen Kuhmossa",
        "Kela-kyytien siirron pilotointi Kainuuseen",
    }
    kuhmo = by_title["Sairaanhoitopalvelujen parantaminen Kuhmossa"]
    assert kuhmo["authors"] == [{"name": "Jaakko Mikkola", "person_id": "kainuu/mikkola-jaakko"}]
    # The item taken off the agenda is no event.
    assert [e["kind"] for e in kuhmo["events"]] == ["filed", "board", "answer"]
    assert kuhmo["status"] == "answered" and kuhmo["answered"] == "2026-06-08"
    kela = by_title["Kela-kyytien siirron pilotointi Kainuuseen"]
    assert kela["groups"] == ["Keskustan aluevaltuustoryhmä"]
    assert [e["kind"] for e in kela["events"]] == ["filed", "board_answer"]
    assert kela["status"] == "answered" and kela["answered"] == "2026-04-13"


def test_county_signers_from_documents(tmp_path):
    data_dir = _region(tmp_path)
    jsonio.write(
        data_dir / "kainuu" / "council_initiatives.json", build_city("kainuu", data_dir, region=True)
    )
    text = "VALTUUSTOALOITE\nAllekirjoittajat\nJaakko Mikkola\nTea Heikkinen\nMiikka Kortelainen"
    stats = run_city("kainuu", lambda url: b"%PDF-1.7 fake", data_dir=data_dir, to_text=lambda _b: text)
    assert (stats.checked, stats.found) == (1, 1)
    rec = jsonio.read(data_dir / "kainuu" / "council_initiatives.json")["initiatives"]
    kuhmo = next(r for r in rec if r["title"].startswith("Sairaanhoito"))
    assert [s["name"] for s in kuhmo["signers"]] == ["Jaakko Mikkola", "Tea Heikkinen", "Miikka Kortelainen"]


def test_remote_attendance_is_not_part_of_the_name():
    assert clean_name("Mikkola/etänä Jaakko") == "Mikkola Jaakko"
    assert clean_name("etänä Hannu Suutari /") == "Hannu Suutari"
    assert clean_name("/etäyhteydellä Sami Kilpeläinen") == "Sami Kilpeläinen"
    assert clean_name("(etäyhteydellä) Mari Valve") == "Mari Valve"
    assert clean_name("Kim Ahonen/ Teams") == "Kim Ahonen"
    assert clean_name("Matti Aalto-Setälä") == "Matti Aalto-Setälä"


# --- AI briefs -------------------------------------------------------------------------------------


def _place_meeting(root, place, body, date, name_fi):
    mid = f"{place}/{body}/{date}"
    item = {
        "id": f"{mid}/2",
        "meeting_id": mid,
        "ordinal": 2,
        "title": "Talousarvion muuttaminen",
        "sections": [{"type": "decision", "text": "Päätetään hyväksyä muutos."}],
        "motions": [],
        "votes": [],
        "statements": [],
        "attachments": [],
        "disqualified": [],
        "source_url": "https://example.invalid/",
        "source_ids": {},
        "content_sha256": f"sha-{place}",
        "status": "active",
    }
    meeting = {
        "id": mid,
        "body_id": f"{place}/{body}",
        "date": date,
        "stage": "minutes",
        "source_url": "https://example.invalid/",
        "source_ids": {},
        "attendance": [],
        "items": [item["id"]],
    }
    jsonio.write(
        root / place / "meetings" / date[:4] / f"{body}--{date}.json", {"meeting": meeting, "items": [item]}
    )
    jsonio.write(
        root / place / "bodies.json", [{"id": f"{place}/{body}", "name_fi": name_fi, "kind": "council"}]
    )


ANSWER = {
    "summary": {
        "fi": "Valtuusto muutti talousarviota.",
        "sv": "Fullmäktige ändrade budgeten.",
        "en": "Budget.",
    },
    "highlights": {"fi": ["Talousarvio muuttui"]},
    "items": [{"ordinal": 2, "brief": {"fi": "Talousarvio muuttui."}}],
}


def test_counties_are_briefed_after_the_six_cities_and_before_registry_municipalities(tmp_path):
    # The county's meeting is the newest, the city's the oldest: the tier decides, then the date.
    _place_meeting(tmp_path, "jyvaskyla", "kaupunginvaltuusto", "2026-11-20", "Kaupunginvaltuusto")
    _place_meeting(tmp_path, "kainuu", "aluevaltuusto", "2026-11-30", "Aluevaltuusto")
    _place_meeting(tmp_path, "helsinki", "kaupunginvaltuusto", "2026-11-01", "Kaupunginvaltuusto")
    pending = b.find_pending(["jyvaskyla", "kainuu", "helsinki"], tmp_path)
    assert [p.city for p in pending] == ["helsinki", "kainuu", "jyvaskyla"]

    sent = []

    def api(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        sent.append(body)
        content = json.dumps(ANSWER, ensure_ascii=False)
        return httpx.Response(
            200, json={"model": body["model"], "choices": [{"message": {"content": content}}]}
        )

    client = b.OpenRouter(
        "key", models=("m1:free",), sleep=lambda s: None, transport=httpx.MockTransport(api)
    )
    # Two requests fit: the city's meeting and the county's; the registry municipality waits for
    # the next day's budget.
    report = b.run(["jyvaskyla", "kainuu", "helsinki"], client, data_dir=tmp_path, max_requests=2, workers=1)
    assert report.written == 2 and report.pending == 1
    assert (tmp_path / "kainuu" / "briefs" / "2026.json").exists()
    assert not (tmp_path / "jyvaskyla" / "briefs").exists()
    # The county is named as itself in the prompt, not by its slug.
    county_prompt = next(s for s in sent if "Aluevaltuusto" in s["messages"][1]["content"])
    assert "Kainuun hyvinvointialue" in county_prompt["messages"][1]["content"]
