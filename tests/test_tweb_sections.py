"""Tweb installs that serve UTF-16 HTML and an HTML "Läsnäolijat" cover (Hämeenlinna, 2026-11-20)."""

import datetime as dt
from pathlib import Path

from kunta.models import Choice, MotionKind, Outcome, SectionType
from kunta.parsers import tweb as tp
from kunta.parsers.votes_cloudmeeting import VOTE_LIST_TITLE

COVER = """<html><body><h1>Kaupunginvaltuusto</h1>
<h2>Aika</h2><p>9.6.2025 18:00 - 20:27</p>
<h2>Paikka</h2><p>Raatihuone, valtuustosali</p>
<h2>Kokouksen asiat</h2><p>§:t 72-101</p>
<h2>Päätöksentekijät</h2><p>Aaltonen Satu<br />Lehtonen Terhi § 72-86 klo 18.00-19.02<br />
Keränen Anne-Mari (kokoomuksen 1. varavaltuutettu)<br />
Taavela Irma (sosialidemokraattien 1. varavaltuutettu) § 86-101 klo 19.02-20.27<br />
Lehto Kirsi, 1. varapuheenjohtaja</p>
<h2>Muut osallistujat</h2><p>Parviainen Olli-Poika, kaupunginjohtaja<br />
Oksa Jussi, talousjohtaja § 86-92 klo 13.07-13.32</p>
<h2>Poissa</h2><p>Rantanen Emmi<br />Silpola Veli-Antti</p>
<h2>Puheenjohtaja</h2><p>Juha Tuomi § 72-76<br />Jari Koskinen § 77-101</p>
</body></html>"""

MEETING = """<html><body><table>
<tr><td></td><td><a href="/ktwebscr/fileshow?doctype=7&docid=999307">Läsnäolijat</a>&nbsp;
<a href="/ktwebscr/fileshow?doctype=3&docid=999307">(PDF)</a></td></tr>
<tr><td>72</td><td><a href="/ktwebscr/fileshow?doctype=3&docid=999310">Nimenhuuto</a></td><td></td></tr>
<tr><td></td><td><a href="/ktwebscr/fileshow?doctype=3&docid=999299">Kunnallisvalitus, KV</a></td></tr>
</table></body></html>"""


def test_utf16_without_bom_decodes():
    assert tp.decode(COVER.encode("utf-16-le")) == COVER
    assert tp.decode(COVER.encode("utf-16")) == COVER
    assert tp.decode("Läsnä".encode()) == "Läsnä"
    assert tp.decode("Läsnä".encode("cp1252")) == "Läsnä"


def test_utf16_item_gives_lines():
    lines = tp.html_lines(
        tp.decode("<html><body><p>Päätös</p><p>Hyväksyttiin.</p></body></html>".encode("utf-16-le"))
    )
    assert lines == ["Päätös", "Hyväksyttiin."]


def test_lasnaolijat_row_is_the_cover():
    page = tp.parse_meeting(MEETING, "https://hameenlinna.tweb.fi")
    assert page.cover_pdf == "https://hameenlinna.tweb.fi/ktwebscr/fileshow?doctype=7&docid=999307"
    assert [r.pykala for r in page.rows] == [72]


def test_section_cover():
    assert tp.is_section_cover(COVER)
    cover = tp.parse_cover_sections(COVER)
    assert (cover.date.isoformat(), cover.start_time, cover.end_time) == ("2025-06-09", "18:00", "20:27")
    assert cover.location == "Raatihuone, valtuustosali"
    got = {p.name: (p.role, p.present, p.note) for p in cover.participants}
    assert len(got) == 9  # the chair and the minute-taker are not attendance
    assert got["Aaltonen Satu"] == ("jäsen", True, None)
    assert got["Lehtonen Terhi"] == ("jäsen", True, "§ 72-86 klo 18.00-19.02")
    assert got["Taavela Irma"] == (
        "sosialidemokraattien 1. varavaltuutettu",
        True,
        "§ 86-101 klo 19.02-20.27",
    )
    assert got["Lehto Kirsi"] == ("1. varapuheenjohtaja", True, None)
    assert got["Oksa Jussi"] == ("talousjohtaja", True, "§ 86-92 klo 13.07-13.32")
    assert got["Silpola Veli-Antti"] == ("jäsen", False, None)


# -- items served as HTML (<header> + <h2> parts) -------------------------------------------

FIXTURES = Path(__file__).parent / "fixtures" / "tweb_html"


def item(name: str) -> tp.ItemDoc:
    raw = (FIXTURES / name).read_text(encoding="utf-8").encode("utf-16-le")  # as served
    html = tp.decode(raw)
    assert tp.is_html_item(html)
    return tp.parse_item_html(html)


def kinds(doc: tp.ItemDoc) -> list[tuple[SectionType, str | None]]:
    return [(s.type, s.heading) for s in tp.item_sections(doc)[0]]


def test_hameenlinna_item_own_handling_first_earlier_after():
    doc = item("hml_kv_2025-02-17_11.html")
    assert doc.case_number == "HML/550/00.01.01/2025"
    assert [b.header for b in doc.blocks] == [
        "Kaupunginhallitus 3.2.2025 § 32",
        "Kaupunginvaltuusto 17.2.2025 § 11",
    ]
    tp.end_at_meeting(doc, dt.date(2025, 2, 17), 11)
    assert kinds(doc) == [
        (SectionType.history, "Kaupunginhallitus 3.2.2025 § 32"),
        (SectionType.decision, "Päätös"),
        (SectionType.proposal, "Päätösehdotus"),
        (SectionType.deliberation, "Käsittely"),
    ]
    assert doc.attachment_titles[0] == "Äänestykset 11 § 17.2.2025 KV"
    assert VOTE_LIST_TITLE.search(doc.attachment_titles[0])


def test_hameenlinna_votes_and_motions():
    doc = item("hml_kv_2025-02-17_11.html")
    motions, prose = tp.parse_case(tp.item_sections(doc)[2])
    assert [(p.a, p.b, p.tyhja) for p in prose] == [(36, 13, 2), (41, 10, 0), (44, 7, 0), (37, 12, 2)]
    assert [p.ei_label for p in prose] == [
        "Laitisen muutosehdotus",
        "Frankin muutosehdotus",
        "Frankin muutosehdotus",
        "Reiman muutosehdotus",
    ]
    assert [m.proposer_ref.raw for m in motions] == [
        "Tiera Laitinen",
        "Karoliina Frank",
        "Karoliina Frank",
        "Aapo Reima",
    ]
    assert all(m.outcome == Outcome.rejected for m in motions)


def test_hameenlinna_short_item():
    doc = item("hml_kv_2025-06-09_72.html")
    assert kinds(doc) == [
        (SectionType.background, None),
        (SectionType.decision, "Päätös"),
        (SectionType.proposal, "Päätösehdotus"),
    ]


def test_kerava_item_list_stays_in_its_part():
    doc = item("kerava_kh_2025-01-13_2.html")
    assert [b.header for b in doc.blocks] == [
        "Kaupunginhallitus 13.1.2025 § 2"
    ]  # the repeated line is skipped
    sections = tp.item_sections(doc)[0]
    assert [s.type for s in sections] == [SectionType.background, SectionType.proposal, SectionType.decision]
    assert sections[2].text.endswith("strategiapäällikkö Emmi Kolis")


def test_raasepori_swedish_item():
    doc = item("raasepori_fullmaktige_2025-01-20_5.html")
    assert doc.case_number == "RBG/1303/01.01.01.01/2024"
    assert [b.header for b in doc.blocks] == ["Stadsstyrelsen 13.1.2025 § 6", "Fullmäktige 20.1.2025 § 5"]
    assert [t for t, _ in kinds(doc)] == [
        SectionType.background,
        SectionType.history,
        SectionType.proposal,
        SectionType.deliberation,
        SectionType.decision,
    ]
    empty = item("raasepori_fm_2025-01-20_1.html")  # "{Ärendenummer}:" with nothing under it
    assert empty.case_number is None
    assert [t for t, _ in kinds(empty)] == [SectionType.proposal, SectionType.decision]


def test_raasepori_swedish_motions_and_votes():
    doc = item("raasepori_fullmaktige_2025-01-20_5.html")
    motions, prose = tp.parse_case(tp.item_sections(doc)[2])
    assert [(p.a, p.b, p.tyhja, p.jaa_label, p.ei_label) for p in prose] == [
        (9, 34, 0, "Remittering", "Fortsatt behandling"),
        (34, 6, 3, "Stadsstyrelsens förslag", "Orres förslag"),
    ]
    got = [(m.kind, m.proposer_ref.raw, [s.raw for s in m.seconder_refs], m.outcome) for m in motions]
    assert got == [
        (MotionKind.send_back, "Werner Orre", ["Mikael Borgman"], Outcome.rejected),
        (MotionKind.counter_proposal, "Werner Orre", ["Sven Holmberg", "Roger Hafström"], Outcome.rejected),
    ]


# -- covers in other layouts (2026-11-24) ---------------------------------------------------


def test_raasepori_swedish_section_cover():
    html = (FIXTURES / "raasepori_fm_2025-01-20_cover.html").read_text(encoding="utf-8")
    assert tp.is_section_cover(html)
    cover = tp.parse_cover_sections(html)
    assert (cover.date.isoformat(), cover.start_time, cover.end_time) == ("2025-01-20", "18:08", "19:27")
    assert cover.location == "Karjaan yhteiskoulu, Ekenäsvägen 62"  # under "{Sammanträdesplats}"
    got = {p.name: (p.role, p.present) for p in cover.participants}
    assert len(got) == 53
    assert got["Walls Anders"] == ("ordförande", True)
    assert got["Kajander Petri"] == ("I viceordförande", True)
    assert got["Ahomaa Petteri"] == ("jäsen", True)
    assert got["Hellén Roy"] == ("varajäsen", True)
    assert got["Alén Bella"] == ("jäsen", False)
    assert got["Theman Petra"] == ("stadsdirektör", True)
    assert sum(1 for p in cover.participants if p.present and p.role != "varajäsen") == 43


def test_ilmajoki_table_in_section():
    html = """<h1>Läsnäolijat</h1><h2>Aika</h2><p>12.12.2025 klo 18.00 - 19.30</p>
<h2>Päätöksentekijät</h2><p><table border="0"><tbody>
<tr><td>Niemistö Esa</td><td>puheenjohtaja</td></tr>
<tr><td>Pöytälaakso Niclas</td><td>I varapuheenjohtaja</td></tr>
<tr><td>Koski Matti</td><td></td></tr></tbody></table></p>
<h2>Poissa</h2><p>Aho Ville</p>"""
    cover = tp.parse_cover_sections(html)
    got = [(p.name, p.role, p.present) for p in cover.participants]
    assert got == [
        ("Niemistö Esa", "puheenjohtaja", True),
        ("Pöytälaakso Niclas", "I varapuheenjohtaja", True),
        ("Koski Matti", "jäsen", True),
        ("Aho Ville", "jäsen", False),
    ]


def test_rauma_osallistujat_pdf_cover():
    lines = (FIXTURES.parent / "tweb_pdf" / "rauma_kh_2025-01-20_cover.txt").read_text(encoding="utf-8")
    cover = tp.parse_cover(lines.splitlines())
    assert (cover.date.isoformat(), cover.start_time, cover.end_time) == ("2025-01-20", "15:30", "19:23")
    assert cover.location == "KH:n kokoushuone"
    got = {p.name: (p.role, p.present, p.note) for p in cover.participants}
    assert len(got) == 30
    assert got["Leppikorpi Kalle"] == ("puheenjohtaja", True, None)
    assert got["Vahteristo Samu"] == (
        "I varapuheenjohtaja",
        True,
        "poistui esteellisenä §:n 9 käsittelyn ajaksi",
    )
    assert got["Hiljanen Heidi"] == ("jäsen", True, None)  # the footnote column is not hers
    assert got["Kallio Reijo"] == ("KV:n I vpj", True, None)
    assert got["Hyvärinen Atte"] == ("teknisen toimialan vs. toimialajohtaja", False, None)
    assert got["Kumpula Olli-Pekka"] == ("tilapalvelujohtaja", True, "paikalla kokouksessa klo 17.24-17.45")


def _cover(body: str) -> list[tuple[str, str, bool, str | None]]:
    html = "<html><body><h1>Läsnäolijat</h1>" + body + "</body></html>"
    assert tp.is_section_cover(html)
    return [(p.name, p.role, p.present, p.note) for p in tp.parse_cover_sections(html).participants]


def test_kerava_party_first():
    got = _cover(
        "<h2>Aika</h2><p>9.11.2026 klo 18:00 - 20:00</p><h2>Osallistujat</h2>"
        "<p>(KOK) Enjala Terhi, puheenjohtaja<br>(KESK) Laaninen Timo, 2. varapuheenjohtaja<br>"
        "(VAS) Alam Shamsul, jäsen</p>"
    )
    assert got == [
        ("Enjala Terhi", "puheenjohtaja", True, None),
        ("Laaninen Timo", "2. varapuheenjohtaja", True, None),
        ("Alam Shamsul", "jäsen", True, None),
    ]


def test_nokia_bare_names_and_kuusamo_attachment():
    assert _cover("<h2>Jäsenet</h2><p>Aarne Jukka-Pekka<br>Ahvenvaara Johanna</p>") == [
        ("Aarne Jukka-Pekka", "jäsen", True, None),
        ("Ahvenvaara Johanna", "jäsen", True, None),
    ]
    assert _cover("<h2>Jäsenet</h2><p>Liite: Nimenhuutoluettelo</p>") == []


def test_muurame_brackets_tails_and_tabs():
    html = (
        "<html><body><h2>Kokousaika</h2><p>16.11.2026 kello 17:01</p>"
        "<h2>Osallistujat</h2><p>Lauri Leskinen (pj.)<br>Ville Väyrynen (2. vpj), poissa<br>"
        "Jani Kokko, poissa<br>Mikko Holmberg, varajäsen</p>"
        "<h2>Muut läsnäolijat</h2><p>Jarkko Määttänen\t\tkunnanjohtaja<br>"
        "Jukka Kaistinen\t\t\ttalousjohtaja, kello 17.19-18.34 § 97-98</p></body></html>"
    )
    cover = tp.parse_cover_sections(html)
    assert (cover.date.isoformat(), cover.start_time) == ("2026-11-16", "17:01")
    got = [(p.name, p.role, p.present) for p in cover.participants]
    assert got[:4] == [
        ("Lauri Leskinen", "pj.", True),
        ("Ville Väyrynen", "2. vpj", False),
        ("Jani Kokko", "jäsen", False),
        ("Mikko Holmberg", "varajäsen", True),
    ]
    assert got[4] == ("Jarkko Määttänen", "kunnanjohtaja", True)
    assert got[5][0] == "Jukka Kaistinen"


def test_kauhajoki_role_first_and_lists():
    got = _cover(
        "<h2>Saapuvilla olleet jäsenet</h2><p>Puheenjohtaja, Hautala Lasse<br>"
        "I varapuheenjohtaja, Kuusisto Jaana<br>Valtuutettu, Björkman Petri</p>"
        "<h2>Varavaltuutetut</h2><p>Kiukkonen Olli, Mäki Erkki, Soini Pekka</p>"
        "<h2>Poissa olleet</h2><p>Aho Ville</p>"
    )
    assert got == [
        ("Hautala Lasse", "puheenjohtaja", True, None),
        ("Kuusisto Jaana", "I varapuheenjohtaja", True, None),
        ("Björkman Petri", "valtuutettu", True, None),
        ("Kiukkonen Olli", "varajäsen", True, None),
        ("Mäki Erkki", "varajäsen", True, None),
        ("Soini Pekka", "varajäsen", True, None),
        ("Aho Ville", "jäsen", False, None),
    ]


def test_pirkkala_table_cells():
    got = _cover(
        "<h2>Läsnäolijat</h2><p><table><tr><td>Tolvanen Taru</td><td>puheenjohtaja</td><td>Poissa</td></tr>"
        "<tr><td>Ahtiainen Veli-Matti</td><td>17.12 alkaen (§ 117)</td></tr>"
        "<tr><td>Alanne Noora</td><td></td></tr></table></p>"
    )
    assert got == [
        ("Tolvanen Taru", "puheenjohtaja", False, None),
        ("Ahtiainen Veli-Matti", "jäsen", True, "17.12 alkaen (§ 117)"),
        ("Alanne Noora", "jäsen", True, None),
    ]


def test_lieto_osallistujat_row_is_the_cover():
    page = tp.parse_meeting(
        MEETING.replace(">Läsnäolijat<", ">Osallistujat -<"), "https://lieto-julkaisu.triplancloud.fi"
    )
    assert page.cover_pdf.endswith("docid=999307")


def _pdf_cover(name: str) -> tp.Cover:
    text = (FIXTURES.parent / "tweb_pdf" / f"{name}_cover.txt").read_text(encoding="utf-8")
    return tp.parse_cover(text.splitlines())


def test_akaa_block_cover():
    got = {p.name: (p.role, p.present, p.note) for p in _pdf_cover("akaa_kh_2026-11-17").participants}
    assert len(got) == 17
    assert got["Einola-Virtanen Heli"] == ("I varapuheenjohtaja", True, None)
    assert got["Piirainen Heli"] == ("varajäsen", True, "18.07-20.41")
    assert got["Ahola Sami"] == ("valtuuston I varapuheenjohtaja", True, "18.00-21.22, 21.23-21.37")
    assert got["Pulkkinen Mervi"] == ("II varapuheenjohtaja", False, None)
    assert got["Lohi Mika"] == ("jäsen", False, None)  # its role sits on the line above


def test_valkeakoski_block_cover_with_lists():
    cover = _pdf_cover("valkeakoski_kv_2026-11-16")
    assert (cover.date.isoformat(), cover.start_time, cover.end_time) == ("2026-11-16", "10:00", "12:21")
    got = {p.name: (p.role, p.present, p.note) for p in cover.participants}
    assert len(got) == 50
    assert got["Franssila Mikko"] == ("puheenjohtaja", True, None)
    assert got["Eerola-Nieminen Riikka-Leena"] == ("jäsen", True, None)  # wrapped across lines
    assert got["Järvinen Pekka"] == ("jäsen", True, "saapui klo. 11.48")
    assert got["Rautanen Ramona"] == ("varajäsen", True, "klo 10.00 – 11.48")
    assert got["Nyrhilä Aapeli"] == ("nuorisovaltuuston varaedustaja", True, "saapui klo. 11.33")
    assert got["Salminen Kari"] == ("jäsen", False, None)
    assert sum(1 for r, p, _ in got.values() if p and r in ("jäsen", "puheenjohtaja")) == 40


def test_lieto_table_cover():
    cover = _pdf_cover("lieto_kv_2026-11-16")
    assert (cover.start_time, cover.end_time) == ("17:30", "19:02")
    got = {p.name: (p.role, p.present) for p in cover.participants}
    assert got["Kolkkala Riina"] == ("puheenjohtaja", True)
    assert got["Kuokkanen Jukka-Pekka"] == ("III varapuheenjohtaja", True)
    assert got["Ala-Nissilä Simo"] == ("jäsen", True)
    assert got["Ruuskanen Päivi"] == ("varajäsen", True)
    assert got["Esimerkki Erkki"] == ("kaupunginjohtaja", True)
    assert len(got) == 9  # the repeated page header is not a person


# -- votes and motions in other layouts (2026-11-25) ----------------------------------------


def _case(name: str) -> tuple[list[tp.ItemDoc], list, list]:
    lines = (FIXTURES.parent / "tweb_pdf" / f"{name}.txt").read_text(encoding="utf-8").splitlines()
    doc = tp.parse_item_lines(lines, lines[0])
    sections, _, deliberation = tp.item_sections(doc)
    motions, prose = tp.parse_case(deliberation)
    return sections, motions, prose


def test_rauma_inline_headings_and_named_sides():
    sections, motions, prose = _case("rauma_kv_2026-10-26_74")
    assert [(s.type, s.heading) for s in sections][1:] == [
        (SectionType.proposal, "Päätösehdotus"),
        (SectionType.deliberation, "Kokouskäsittely"),
        (SectionType.decision, "Päätös"),
    ]
    assert sections[0].heading == "Kaupunginhallitus 5.10.2026 § 290"  # "273 § 22.6.2026" order
    assert sections[-1].text == "Hyväksyttiin."
    assert "RAUMAN KAUPUNKI" not in sections[2].text  # the running page header is dropped
    [mo] = motions
    assert (mo.kind, mo.proposer_ref.raw, mo.outcome) == (
        MotionKind.send_back,
        "Leppikorpi",
        Outcome.rejected,
    )
    assert [s.raw for s in mo.seconder_refs] == ["Virtanen"]
    [pv] = prose
    assert (pv.a, pv.b, pv.tyhja) == (25, 18, 0)
    assert pv.jaa_label == "asian asiallisen käsittelyn jatkaminen"


def test_rauma_sai_first_and_dash_rule():
    sections, motions, prose = _case("rauma_kv_2026-08-31_46")
    assert sections[0].type == SectionType.history
    [mo] = motions
    assert (mo.proposer_ref.raw, mo.outcome) == ("Toivonen", Outcome.rejected)
    [pv] = prose
    assert (pv.a, pv.b) == (37, 6)
    assert pv.ei_label.startswith("Toivosen ym. ehdottama")


def test_kangasala_prose_without_kasittely_heading():
    sections, motions, prose = _case("kangasala_kv_2026-11-09_75")
    assert sections[0].heading == "Kaupunginhallitus 2.11.2026 § 300"  # "Valtuusto …" is its own block
    [mo] = motions
    assert (mo.proposer_ref.raw, mo.outcome) == ("Marika Uusi-Illikainen", Outcome.rejected)
    [pv] = prose
    assert (pv.a, pv.b) == (36, 15)
    assert pv.jaa_label == "kaupunginhallituksen esitys"


def test_pirkkala_jaa_ei_blocks():
    lines = (FIXTURES.parent / "tweb_pdf" / "pirkkala_kv_2026-11-16_120.txt").read_text(encoding="utf-8")
    motions, prose = tp.parse_case(lines.splitlines())
    assert [(p.a, p.b, p.jaa_label, p.ei_label) for p in prose] == [
        (34, 9, "Kh - pohjaehdotus", "Palinin ehdotus"),
        (29, 14, "asian käsittelyä jatketaan", "palautetaan"),
    ]
    assert [(m.kind, m.proposer_ref.raw, m.outcome) for m in motions] == [
        (MotionKind.counter_proposal, "Henna Palini", Outcome.rejected),
        (MotionKind.send_back, "Hietalahti", Outcome.rejected),
    ]


def test_nominative_and_page_header():
    assert tp._nominative("Raili Naskalin") == "Raili Naskali"
    assert tp._nominative("Veli-Matti Ahtiaisen") == "Veli-Matti Ahtiainen"
    doc = tp.parse_item_lines(
        [
            "Asia",
            "Valtuusto 11.5.2026 § 33",
            "Ne, jotka kannattavat asian",
            "Kangasalan kaupunki",
            "______________",
            "palauttamista, äänestävät ei.",
        ],
        "Asia",
    )
    assert tp._flat(doc.blocks[0].lines) == "Ne, jotka kannattavat asian palauttamista, äänestävät ei."


OULU_ITEM = """Päivämäärä
Tuloveroprosentin ja kiinteistöveroprosenttien vahvistaminen
vuodelle 2027
Dno OUKA/13079/02.03.02/2026
Tiivistelmä Kuntien tulee ilmoittaa veroprosenttinsa verohallitukselle.
Kaupunginhallituksen
päätösehdotus Kaupunginvaltuusto vahvistaa vuoden 2027 veroprosenteiksi:
Tuloveroprosentti 8,10
Päätös Keskustelun aikana valtuutettu Jukka Huotari esitti valtuutettu
Pekka Aittakummun kannattamana, että Kaupunginvaltuusto vahvistaa
tuloveroprosentiksi 8,00 %.
Puheenjohtaja totesi, että on tehty kannatettu muutosesitys, joten
on suoritettava äänestys: KH JAA, muutosesitys EI, tyhjääkin saa
äänestää.
Suoritetussa äänestyksessä äänet jakautuivat seuraavasti: JAA 61,
EI 5, tyhjää 1.
Kaupunginhallituksen päätösehdotus hyväksyttiin.
Päivämäärä
Esittelyteksti
Kaupunginhallituksen käsittely:
Verotusmenettelystä annetun lain mukaan kunnan tulee ilmoittaa veroprosentit."""


def test_oulu_label_column_is_split_into_proposal_and_decision():
    doc = tp.parse_item_lines(
        OULU_ITEM.split("\n"), "Tuloveroprosentin ja kiinteistöveroprosenttien vahvistaminen vuodelle 2027"
    )
    sections, _, deliberation = tp.item_sections(doc)
    assert doc.case_number == "OUKA/13079/02.03.02/2026"
    assert [(s.type, s.heading) for s in sections] == [
        ("background", "Tiivistelmä"),
        ("background", None),
        ("proposal", "Päätösehdotus"),
        ("decision", "Päätös"),
    ]
    assert sections[1].text.startswith("Kaupunginhallituksen käsittely:")
    assert sections[2].text.startswith("Kaupunginvaltuusto vahvistaa")
    motions, prose = tp.parse_case(deliberation)
    assert [(m.proposer_ref.raw, m.outcome) for m in motions] == [("Jukka Huotari", "rejected")]
    assert [(p.a, p.b, p.tyhja, p.jaa_label, p.ei_label) for p in prose] == [(61, 5, 1, "KH", "muutosesitys")]


def test_items_without_the_label_column_keep_their_background():
    doc = tp.parse_item_lines(["Otsikko", "Tekstiä ilman päätöstä.", "Esittelyteksti", "Lisää."], "Otsikko")
    assert doc.blocks == [] and "Esittelyteksti" in doc.background


def test_agenda_moves_the_earlier_bodys_decision_to_history():
    lines = [
        "Asemakaavamuutos 002565",
        "VD/1234/10.02.03/2026",
        "Kaupunginhallitus 2.11.2026 § 300",
        "Kaupunkiympäristön toimialan apulaiskaupunginjohtajan esitys:",
        "Kaupunginhallitus esittää kaupunginvaltuustolle asemakaavamuutoksen hyväksymistä.",
        "Päätös:",
        "Hyväksyttiin esitys.",
        "Kaupunginvaltuusto 16.11.2026",
        "Kaupunginhallituksen esitys:",
        "Päätetään hyväksyä asemakaavamuutosehdotus 002565.",
    ]
    doc = tp.parse_item_lines(lines, "Asemakaavamuutos 002565")
    minutes, _, _ = tp.item_sections(doc)
    assert [s.type for s in minutes] == ["proposal", "decision", "proposal"]
    agenda, _, _ = tp.item_sections(doc, agenda=True)
    assert [(s.type, s.heading) for s in agenda] == [
        ("history", "Kaupunginhallitus 2.11.2026 § 300"),
        ("proposal", "Kaupunginhallituksen esitys"),
    ]
    assert "Hyväksyttiin esitys." in agenda[0].text and "16.11.2026" not in agenda[0].text


def test_seinajoki_seat_table():
    def row(left: str, right: str = " ") -> str:
        return f"<tr><td>{left}</td><td>{right}</td></tr>"

    html = (
        "<html><body><h1>Osallistujat</h1><h2>Kokousaika</h2><p>7.12.2026 kello 17:00 - 19:00</p>"
        "<h2>Päätöksentekijät</h2><table>"
        + row("<strong>Valtuutetut</strong>", "<strong>varavaltuutetut</strong>")
        + row("Ahonen, Anne")
        + row("Heinonen, Henna Helmi")
        + row("Julmala Juha")
        + row("Kivimäki, jari")
        + row("Karhu, Johannes, poissa § 111", "Kuivinen Mikko, 1.varajäsen, paikalla § 111 ajan")
        + row("Korpela, Bahria, poissa", "Lehtola Markku, 1.varajäsen")
        + row("Koskela, Pekka", "poistui klo 18.56 § 114 käsittelyn jälkeen")
        + row("Viita, Antti, poissa", "Ylisiurua-Hemminki Satu, 1.varajäsen.")
        + row("Ylinen, Aki, poissa § 106", "Kuivinen Mikko, 1.varajäsen, paikalla § 106 ajan")
        + "</table><h2>Muut osallistujat</h2><p>Kiiskilä Jaakko, kaupunginjohtaja</p>"
        "<h2>Poissa</h2><p>Korpela Bahria<br>Viita Antti<br>Perämäki Leena</p></body></html>"
    )
    assert tp.is_section_cover(html)
    got = [(p.name, p.role, p.present, p.note) for p in tp.parse_cover_sections(html).participants]
    assert got == [
        ("Ahonen Anne", "jäsen", True, None),
        ("Heinonen Henna Helmi", "jäsen", True, None),
        ("Julmala Juha", "jäsen", True, None),
        ("Kivimäki Jari", "jäsen", True, None),
        ("Karhu Johannes", "jäsen", True, "poissa § 111"),
        ("Korpela Bahria", "jäsen", False, None),
        ("Koskela Pekka", "jäsen", True, "poistui klo 18.56 § 114 käsittelyn jälkeen"),
        ("Viita Antti", "jäsen", False, None),
        ("Ylinen Aki", "jäsen", True, "poissa § 106"),
        ("Kuivinen Mikko", "varajäsen", True, "paikalla § 111 ajan; paikalla § 106 ajan"),
        ("Lehtola Markku", "varajäsen", True, None),
        ("Ylisiurua-Hemminki Satu", "varajäsen", True, None),
        ("Kiiskilä Jaakko", "kaupunginjohtaja", True, None),
        ("Perämäki Leena", "muu osallistuja", False, None),  # an official, not in the seat table
    ]


def test_janakkala_board_cover_first_name_first():
    html = (
        "<html><body><h1>Läsnäolijat</h1><h2>Kokousaika</h2><p>14.12.2026 16:50 - 14.12.2026 19:05</p>"
        "<h2>Kokouspaikka</h2><p>Kokoushuone Päivärinne</p>"
        "<h2>Läsnäolevat jäsenet</h2><p>Reijo Löytynoja, pj.<br>Helena Halinen, vpj.<br>"
        "Petri Hakamäki, jäsen (poistui klo 17.01- 17.05)<br>Rita Kannisto, jäsen<br>"
        "Jouni Huusko, varajäsen klo 17.01 - 17.05</p>"
        "<h2>Poissaolevat jäsenet</h2><p>-</p>"
        "<h2>Muut läsnäolevat</h2><p>Rauno Kurki,\tvaltuuston I varapuheenjohtaja<br>"
        "Pirjo Alijärvi, pöytäkirjanpitäjä, hallintosihteeri</p>"
        "<h2>Muut poissaolevat</h2><p>Marko Ahtiainen,\tvaltuuston puheenjohtaja</p>"
        "<h2>Pykälät</h2><p>301-325</p></body></html>"
    )
    assert tp.is_section_cover(html)
    cover = tp.parse_cover_sections(html)
    assert (cover.date.isoformat(), cover.start_time, cover.end_time) == ("2026-12-14", "16:50", "19:05")
    assert cover.location == "Kokoushuone Päivärinne"
    got = {p.name: (p.role, p.present, p.note) for p in cover.participants}
    assert got == {
        "Reijo Löytynoja": ("pj.", True, None),
        "Helena Halinen": ("vpj.", True, None),
        "Petri Hakamäki": ("jäsen", True, "poistui klo 17.01- 17.05"),
        "Rita Kannisto": ("jäsen", True, None),
        "Jouni Huusko": ("varajäsen", True, "klo 17.01 - 17.05"),
        "Rauno Kurki": ("valtuuston I varapuheenjohtaja", True, None),
        "Pirjo Alijärvi": ("pöytäkirjanpitäjä, hallintosihteeri", True, None),
        "Marko Ahtiainen": ("valtuuston puheenjohtaja", False, None),
    }


def test_janakkala_council_cover_points_at_the_roll_call():
    ref = (
        "Kokouksen osallistujaluettelo on &sect; 87 laillisuus ja "
        "p&auml;&auml;t&ouml;svaltaisuus liitteen&auml;"
    )
    html = (
        "<html><body><h2>Kokousaika</h2><p>7.12.2026 17:00 - 7.12.2026 19:09</p>"
        + "".join(
            f"<h2>{h}</h2><p>{ref}</p>"
            for h in ("Läsnäolevat jäsenet", "Poissaolevat jäsenet", "Muut läsnäolevat", "Muut poissaolevat")
        )
        + "</body></html>"
    )
    cover = tp.parse_cover_sections(html)
    assert cover.participants == []
    assert cover.roll_call_pykala == 87
    assert (cover.start_time, cover.end_time) == ("17:00", "19:09")


def test_janakkala_roll_call_attachment():
    lines = (FIXTURES.parent / "tweb_pdf" / "janakkala_kv_2026-12-07_roll_call.txt").read_text(
        encoding="utf-8"
    )
    assert tp.is_roll_call(lines.splitlines())
    ps = tp.parse_roll_call(lines.splitlines())
    got = {p.name: (p.role, p.present, p.note) for p in ps}
    members = [p for p in ps if p.role == "jäsen"]
    assert (len(members), sum(not p.present for p in members)) == (33, 4)
    assert got["Ahtiainen Marko"] == ("jäsen", True, "poistui klo 18.21")
    assert got["Kannisto Rita"] == ("jäsen", False, None)
    assert got["Jaatinen Ari-Pekka"] == ("jäsen", True, None)
    assert got["Heikkinen Anne"] == ("varajäsen", True, None)
    assert got["Huusko Iida"] == ("nuorisovaltuutettu", False, None)
    assert got["Moilanen Riikka"] == ("muu osallistuja", True, None)
    assert "Yhteensä" not in str(got)


def test_janakkala_older_roll_call_formats():
    head = ["kello 17.00 - 20.49", "VARSINAISET JÄSENET L klo klo P jaa ei tyhjä jaa ei tyhjä"]
    rows = [
        "1 Ahtiainen Marko L 17:00:00 ######",  # 1.9.2025: "L", colons, a cell too narrow
        "2 Aitto-oja Piia 1 17:00:00 20:49:00",  # 27.4. and 1.6.2026: "1"
        "3 Anttila Satu x 17:30:00 19:58:00",  # 16.11.2026: "x" with colons
        "4 Elo Irmeli P",
    ]
    got = {p.name: (p.present, p.note) for p in tp.parse_roll_call(head + rows)}
    assert got == {
        "Ahtiainen Marko": (True, None),
        "Aitto-oja Piia": (True, None),
        "Anttila Satu": (True, "saapui klo 17.30; poistui klo 19.58"),
        "Elo Irmeli": (False, None),
    }


def test_janakkala_bare_liite_cover_points_at_the_roll_call():
    def cover(value: str) -> tp.Cover:
        return tp.parse_cover_sections(
            "<html><body>"
            + "".join(f"<h2>{h}</h2><p>{value}</p>" for h in ("Läsnäolevat jäsenet", "Muut läsnäolevat"))
            + "</body></html>"
        )

    c = cover("Liite § 55")  # 31.8.2026
    assert (c.participants, c.roll_call_pykala) == ([], 55)
    c = cover("Liite")  # 2.6.2025: the quorum item, found by its title
    assert (c.participants, c.roll_call_pykala) == ([], 0)


def test_janakkala_roll_call_absent_rows_and_votes():
    head = ["kello 17.00 - 19.31", "VARSINAISET JÄSENET L klo klo P jaa ei tyhjä jaa ei tyhjä"]
    rows = [
        "1 Ahtiainen Marko 17:00:00 19:31:00",  # 2.6.2025: no mark
        "13 Kivistö Marika",  # 1.9.2025: a bare row is absent
        "4 Elo Irmeli 00:00:00 00:00:00",  # 1.6.2026
        "5 Halinen Helena 00:00:00 00:00:00 P",  # 16.11.2026
        "2 Aitto-oja Piia L 17:04:00 ###### 1",  # 31.8.2026: a jaa vote at the end
        "6 Heinämäki Markus P",
        "24 9",  # the vote totals
    ]
    got = {p.name: (p.present, p.note) for p in tp.parse_roll_call(head + rows)}
    assert got == {
        "Ahtiainen Marko": (True, None),
        "Kivistö Marika": (False, None),
        "Elo Irmeli": (False, None),
        "Halinen Helena": (False, None),
        "Aitto-oja Piia": (True, "saapui klo 17.04"),
        "Heinämäki Markus": (False, None),
    }


# Janakkala 31.8.2026: the words of the council's roll-call sheet, as pdfplumber reads them
# (top, x0, x1, text), cut to the header, a few rows and the totals; page 2 has no header.
ROLL_SHEET = [
    [
        (93.4, 297.2, 315.1, "Liite"),
        (93.4, 374.1, 418.0, "31.8.2026"),
        (368.0, 378.4, 383.8, "1"),
        (368.0, 485.4, 490.7, "2"),
        (380.4, 371.6, 376.9, "§"),
        (380.4, 379.8, 390.7, "59"),
        (380.4, 485.4, 490.7, "§"),
        (392.8, 321.6, 343.4, "Khall"),
        (392.8, 443.8, 465.7, "Khall"),
        (405.1, 37.0, 100.0, "VARSINAISET"),
        (405.1, 104.0, 150.0, "JÄSENET"),
        (405.1, 210.0, 215.0, "L"),
        (405.1, 307.9, 314.6, "P"),
        (405.1, 351.7, 364.8, "jaa"),
        (405.1, 392.8, 400.5, "ei"),
        (405.1, 404.4, 424.9, "tyhjä"),
        (405.1, 443.8, 456.9, "jaa"),
        (405.1, 468.3, 476.0, "ei"),
        (405.1, 493.5, 514.1, "tyhjä"),
        (418.9, 27.6, 32.9, "1"),
        (418.9, 37.0, 80.0, "Ahtiainen"),
        (418.9, 83.0, 110.0, "Marko"),
        (418.9, 210.0, 215.0, "L"),
        (418.9, 230.0, 262.0, "17:04:00"),
        (418.9, 270.0, 300.0, "######"),
        (418.9, 359.5, 364.8, "1"),
        (433.5, 27.6, 32.9, "4"),
        (433.5, 37.0, 60.0, "Elo"),
        (433.5, 63.0, 90.0, "Irmeli"),
        (433.5, 308.0, 313.0, "P"),
        (448.0, 27.6, 32.9, "5"),
        (448.0, 37.0, 80.0, "Hakamäki"),
        (448.0, 83.0, 110.0, "Petri"),
        (448.0, 210.0, 215.0, "L"),
        (448.0, 230.0, 262.0, "17:04:00"),
        (448.0, 270.0, 300.0, "######"),
        (448.0, 395.0, 400.3, "1"),
    ],
    [
        (57.8, 37.0, 80.0, "Kautto"),
        (57.8, 83.0, 110.0, "Mikko"),
        (57.8, 210.0, 215.0, "L"),
        (57.8, 230.0, 262.0, "17:04:00"),
        (57.8, 359.5, 364.8, "1"),
        (72.3, 230.0, 262.0, "00:00:00"),
        (72.3, 270.0, 300.0, "######"),
        (313.4, 353.9, 364.8, "2"),
        (313.4, 395.0, 400.3, "1"),
    ],
]


def test_janakkala_roll_call_sheet_votes():
    (v,) = tp.parse_roll_call_votes(ROLL_SHEET)
    assert v.pykala == 59
    assert v.ballots == [
        ("Ahtiainen Marko", Choice.jaa),
        ("Hakamäki Petri", Choice.ei),
        ("Kautto Mikko", Choice.jaa),
    ]
    assert v.counts == {Choice.jaa: 2, Choice.ei: 1, Choice.tyhja: 0}


def test_janakkala_roll_call_sheet_pykala_above_the_sign():
    # 27.1.2025: "4" and "8" printed above bare "§" signs, "x" marks; the totals after "Yhteensä"
    # are not read (10.11.2025 § 103 prints "23 0" over ten marks under ei)
    page = [
        (371.0, 383.3, 388.8, "4"),
        (371.0, 490.1, 495.6, "8"),
        (383.0, 383.3, 388.8, "§"),
        (383.0, 490.1, 495.6, "§"),
        (410.0, 307.9, 314.6, "P"),
        (410.0, 342.0, 355.3, "jaa"),
        (410.0, 386.3, 394.1, "ei"),
        (410.0, 409.3, 430.4, "tyhjä"),
        (410.0, 452.6, 466.0, "jaa"),
        (410.0, 480.4, 488.2, "ei"),
        (410.0, 507.2, 528.3, "tyhjä"),
        (424.0, 27.6, 32.9, "1"),
        (424.0, 37.0, 80.0, "Ahtiainen"),
        (424.0, 83.0, 110.0, "Marko"),
        (424.0, 346.2, 351.2, "x"),
        (424.0, 515.2, 520.1, "x"),
        (593.0, 27.6, 32.9, "2"),
        (593.0, 37.0, 80.0, "Elo"),
        (593.0, 83.0, 110.0, "Eero"),
        (593.0, 308.6, 313.6, "x"),  # absent: a mark in the P column
        (600.0, 37.0, 81.4, "Yhteensä"),
        (600.0, 343.2, 354.3, "13"),
        (600.0, 384.6, 395.7, "20"),
        (600.0, 453.8, 464.9, "10"),
        (600.0, 478.7, 489.8, "21"),
        (600.0, 514.9, 520.5, "2"),
    ]
    a, b = tp.parse_roll_call_votes([page])
    assert (a.pykala, a.ballots, a.counts) == (
        4,
        [("Ahtiainen Marko", Choice.jaa)],
        {Choice.jaa: 1, Choice.ei: 0, Choice.tyhja: 0},
    )
    assert (b.pykala, b.ballots, b.counts) == (
        8,
        [("Ahtiainen Marko", Choice.tyhja)],
        {Choice.jaa: 0, Choice.ei: 0, Choice.tyhja: 1},
    )


def test_janakkala_roll_call_sheet_without_votes():
    page = [
        (368.0, 378.4, 383.8, "1"),
        (368.0, 485.4, 490.7, "2"),
        (380.4, 371.6, 376.9, "§"),
        (380.4, 485.4, 490.7, "§"),
        (405.1, 351.7, 364.8, "jaa"),
        (405.1, 392.8, 400.5, "ei"),
        (405.1, 404.4, 424.9, "tyhjä"),
        (418.9, 27.6, 32.9, "1"),
        (418.9, 37.0, 80.0, "Ahtiainen"),
        (418.9, 83.0, 110.0, "Marko"),
        (418.9, 210.0, 215.0, "x"),
        (418.9, 230.0, 262.0, "17.00.00"),
    ]
    assert tp.parse_roll_call_votes([page]) == []


JANAKKALA_ITEM = """<html><body><main>
<header><p>VALTUUSTO<br>31.8.2026 § 59<br>JAN/1/00.01.04/2026</p></header>
<h2>Päätösehdotus</h2><p>Valtuusto päättää, että määräala myydään huutokaupalla.</p>
<h2>Käsittely kokouksessa</h2>
<p>Asiasta käydyn keskustelun aikana valtuutettu Eini Nurmi esitti kunnanhallituksen
päätösehdotuksesta poiketen, että, asia palautetaan valmisteluun. Tätä esitystä kannattivat
valtuutetut Petri Hakamäki, Jaana Kivistö, Hannu Riihimäki ja Kuura Helanen.</p>
<p>Valtuusto ei ollut asian valmisteluun palauttamisesta yksimielinen, joten oli suoritettava
äänestys. Puheenjohtaja esitti äänestystavaksi nimenhuutoäänestystä ja äänestysjärjestykseksi
seuraavaa: asian käsittelyn jatkamisen kannalla olevat äänestävät JAA, ja valtuutettu Nurmen
palautusehdotuksen kannalla olevat äänestävät EI. Valtuusto hyväksyi yksimielisesti äänestystavan ja
äänestysjärjestyksen.</p>
<p>Suoritettiin nimenhuutoäänestys, jossa annettiin 33 ääntä, jotka jakautuivat seuraavasti:<br>
JAA 24 ääntä<br>EI 9 ääntä</p><p>Puheenjohtaja totesi asian käsittelyn jatkuvan tässä kokouksessa.</p>
<h2>Päätös</h2><p>Valtuusto päätti, että määräala myydään huutokaupalla.</p>
</main></body></html>"""


def test_janakkala_meeting_handling_motion_and_vote():
    doc = tp.parse_item_html(JANAKKALA_ITEM)
    (motion,), (vote,) = tp.parse_case(tp.item_sections(doc)[2])
    assert motion.kind == MotionKind.send_back
    assert motion.proposer_ref.raw == "Eini Nurmi"
    assert [s.raw for s in motion.seconder_refs] == [
        "Petri Hakamäki",
        "Jaana Kivistö",
        "Hannu Riihimäki",
        "Kuura Helanen",
    ]
    assert motion.text == "asia palautetaan valmisteluun."
    assert motion.outcome == Outcome.rejected
    assert (vote.a, vote.b, vote.tyhja) == (24, 9, 0)
    assert (vote.jaa_label, vote.ei_label) == ("asian käsittelyn jatkaminen", "Nurmen palautusehdotus")
    assert vote.sentence.startswith("Suoritettiin nimenhuutoäänestys, jossa annettiin 33 ääntä")


def test_janakkala_vote_sentences():
    def counts(text: str) -> list[tuple[int, int, int]]:
        return [(p.a, p.b, p.tyhja) for p in tp.parse_prose([text])]

    assert counts(
        "Suoritettiin äänestys, jossa annettiin 33 ääntä. Äänet jakautuivat seuaavasti: JAA 10 ääntä, "
        "TYHJIÄ 2 ja EI 21 ääntä. Äänestyspöytäkirja on pöytäkirjan liitteenä."
    ) == [(10, 21, 2)]
    assert counts(
        "Suoritettiin nimenhuutoäänestys, jossa annettiin 33 ääntä, jotka jakautuivat seuraavasti: "
        "29 JAA ääntä, 4 EI ääntä. Äänestyspöytäkirja on pöytäkirjan liitteenä."
    ) == [(29, 4, 0)]
    # Oulu's sentence is still read once
    assert counts(
        "Suoritetussa äänestyksessä äänet jakautuivat seuraavasti: JAA 61, EI 5, tyhjää 1, poissa 0."
    ) == [(61, 5, 1)]
    (p,) = tp.parse_prose(
        [
            "Puheenjohtaja teki esityksen äänestystavasta ja äänestysjärjestyksestä seuraavasti: "
            "suoritetaan nimenhuutoäänestys ja kunnanhallituksen pohjaesityksen kannalla olevat "
            "äänestävät JAA ja Eini Nurmen muutosehdotuksen kannalla olevat äänestävät EI. "
            "Suoritettiin äänestys, jossa annettiin 33 ääntä. Äänet jakautuivat seuraavasti: "
            "JAA 25 ääntä, EI 8 ääntä."
        ]
    )
    assert (p.jaa_label, p.ei_label) == ("kunnanhallituksen pohjaesitys", "Eini Nurmen muutosehdotus")
