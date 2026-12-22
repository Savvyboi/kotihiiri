"""Bootstrap import of the wellbeing services counties from Terveyshamsteri (PLAN.md §23.3)."""

from pathlib import Path

from kunta import jsonio
from kunta.models import Body, MeetingFile, PeopleFile
from kunta.people_sources import aluevaalit
from kunta.region_people import build, load_regions
from kunta.validate import validate_city
from scripts.import_terveyshamsteri import convert_item, convert_sections, import_region

SRC = Path(__file__).parent / "fixtures" / "regions-import"


def _import(tmp_path: Path) -> Path:
    regions = load_regions()
    for r in ("pirkanmaa", "satakunta"):
        import_region(SRC, tmp_path, r, regions[r])
    return tmp_path


def _files(root: Path) -> dict[str, bytes]:
    return {str(p.relative_to(root)): p.read_bytes() for p in sorted(root.rglob("*.json"))}


def test_ids_kinds_and_scope(tmp_path):
    out = _import(tmp_path)
    bodies = [Body.model_validate(b) for b in jsonio.read(out / "pirkanmaa" / "bodies.json")]
    kinds = {b.id: (b.kind, b.included) for b in bodies}
    assert kinds["pirkanmaa/aluevaltuusto"] == ("council", True)
    assert kinds["pirkanmaa/aluehallitus"] == ("board", True)
    assert kinds["pirkanmaa/nuorisovaltuusto"][1] is False  # influence body (§1)
    files = sorted(p.name for p in (out / "pirkanmaa" / "meetings").rglob("*.json"))
    assert files == ["aluevaltuusto--2025-09-15.json"]  # the youth council's meeting is left out
    mf = MeetingFile.model_validate(
        jsonio.read(out / "pirkanmaa" / "meetings" / "2025" / "aluevaltuusto--2025-09-15.json")
    )
    assert mf.meeting.id == "pirkanmaa/aluevaltuusto/2025-09-15"
    assert mf.meeting.stage == "minutes"
    assert mf.meeting.source_ids["import"] == "terveyshamsteri"
    assert mf.meeting.items == [f"pirkanmaa/aluevaltuusto/2025-09-15/{i}" for i in (1, 2, 3)]
    item = mf.items[1]
    assert item.pykala == 86 and item.case_number == "11395/2025"
    assert item.preparers == ["Pasi Virtanen", "Mikko Hannola", "Leena Gabrielsson"]
    types = [s.type for s in item.sections]
    assert types == ["history", "background", "proposal", "decision", "deliberation"]
    assert item.sections[0].heading == "Aluehallitus, 25.8.2025"
    # attendance printed "Etunimi Sukunimi" is turned around as Kotihiiri prints it
    assert mf.meeting.attendance[0].person_ref.raw == "Andersson Jari"
    assert mf.meeting.attendance[0].role_text == "Puheenjohtaja"
    assert validate_city("pirkanmaa", out).ok
    assert validate_city("satakunta", out).ok


def test_vote(tmp_path):
    out = _import(tmp_path)
    mf = MeetingFile.model_validate(
        jsonio.read(out / "satakunta" / "meetings" / "2026" / "aluevaltuusto--2026-06-08.json")
    )
    votes = [v for it in mf.items for v in it.votes]
    assert len(votes) == 1
    v = votes[0]
    assert (v.counts.jaa, v.counts.ei) == (55, 14)
    assert (v.jaa_label, v.ei_label) == ("Aluehallituksen ehdotus", "Immosen ehdotus")
    assert len(v.ballots) == 69 and not v.needs_review
    assert v.ballots[0].person_ref.raw == "Aalto Pauliina" and v.ballots[0].choice == "jaa"
    assert {b.choice for b in v.ballots[-14:]} == {"ei"}


def test_deterministic(tmp_path):
    a = _files(_import(tmp_path / "a"))
    b = _files(_import(tmp_path / "b"))
    assert a == b
    again = _import(tmp_path / "a")  # a second run over its own output changes nothing
    assert _files(again) == a


def test_crawled_file_wins(tmp_path):
    out = _import(tmp_path)
    path = out / "satakunta" / "meetings" / "2026" / "aluevaltuusto--2026-06-08.json"
    doc = jsonio.read(path)
    doc["meeting"]["source_ids"] = {"meeting": "crawled"}
    jsonio.write(path, doc)
    _import(tmp_path)
    assert jsonio.read(path)["meeting"]["source_ids"] == {"meeting": "crawled"}


def test_people(tmp_path):
    out = _import(tmp_path)
    cache = jsonio.read(aluevaalit.cache_path(out, "satakunta"))
    assert not cache["complete"]
    rows = aluevaalit.load("satakunta", out)
    assert sum(r.result == "elected" for r in rows) == 69
    res = build("satakunta", rows, out)
    pf = PeopleFile.model_validate(res.people)
    assert res.elected == 69 and res.elected_in_minutes > 60
    aalto = next(p for p in pf.persons if p.sort_name == "Aalto Pauliina")
    assert aalto.party and aalto.election and aalto.election.result == "elected"
    council = [m for m in pf.memberships if (m.person_id, m.body_id) == (aalto.id, "satakunta/aluevaltuusto")]
    assert council and {m.role for m in council} == {"member"}
    # every elected councillor is a person with a council membership, printed in the minutes or not
    members = {m.person_id for m in pf.memberships if m.body_id == "satakunta/aluevaltuusto"}
    elected = [p for p in pf.persons if p.election and p.election.result == "elected"]
    assert len(elected) == 69 and all(p.id in members for p in elected)


def test_sections_drop_contacts_and_appeal():
    sections, case = convert_sections(
        [
            {"heading": "", "text": "Diaarinumero\n\nPPHVADno-2025-1"},
            {"heading": "Valmistelija", "text": "Matti Meikäläinen, puh. 040 123 4567"},
            {"heading": "Päätösesitys", "text": "Aluehallitus päättää hyväksyä."},
            {"heading": "Päätös", "text": "Hyväksyttiin."},
            {"heading": "Muutoksenhaku", "text": "Oikaisuvaatimusohje"},
        ]
    )
    assert case == "PPHVADno-2025-1"
    assert [(s.type, s.heading) for s in sections] == [("proposal", "Päätösesitys"), ("decision", "Päätös")]


def test_earlier_handlings_vote_is_not_the_councils():
    # Etelä-Karjala, aluevaltuusto 11.11.2025 § 110: the aluehallitus's roll call (10–2–1) is printed
    # above the council's own handling, which only says "Hyväksyttiin".
    th = {
        "number": "110",
        "title": "Ensihoidon palvelutasopäätös vuosille 2026-2027",
        "sections": [
            {
                "heading": "Asian tausta",
                "text": "Aiempi käsittely: Aluehallitus §285\nEnsihoidon palvelutaso.",
            },
            {"heading": "Esitys", "text": "Aluehallitus päättää esittää aluevaltuustolle."},
            {
                "heading": "Päätös",
                "text": "Puheenjohtaja ilmoitti, että äänestyksessä esitys = JAA ja vastaesitys = EI.\n"
                "Järjestettiin nimenhuutoäänestys.\nJaa-ääniä 10, ei-ääniä 2, tyhjä 1.",
            },
            {"heading": "Esitys", "text": "Aluevaltuusto päättää hyväksyä palvelutasopäätöksen."},
            {"heading": "Päätös", "text": "Hyväksyttiin."},
        ],
    }
    item = convert_item("m", 1, th, "minutes", "https://example.invalid/m")
    assert item.votes == []


def test_text_gives_labels_and_names_to_counts_from_terveyshamsteri():
    th = {
        "number": "285",
        "title": "Ensihoidon palvelutasopäätös",
        "sections": [
            {
                "heading": "Päätös",
                "text": "Puheenjohtaja ilmoitti, että äänestyksessä esitys = JAA ja vastaesitys = EI.\n"
                "Järjestettiin nimenhuutoäänestys.\nJAA äänen antoivat:\nJani Naskali\nEI äänen antoivat:\n"
                "Vesa Örmark\nJaa-ääniä 1, ei-ääniä 1.",
            }
        ],
        "votes": [{"counts": {"jaa": 1, "ei": 1, "tyhja": 0}}],
    }
    (v,) = convert_item("m", 1, th, "minutes", "https://example.invalid/m").votes
    assert (v.jaa_label, v.ei_label) == ("Esitys", "Vastaesitys")
    assert [b.person_ref.raw for b in v.ballots] == ["Jani Naskali", "Vesa Örmark"]
