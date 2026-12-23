from kunta.bodies import default_included, guess_kind
from kunta.models import SectionType
from kunta.pdf import drop_repeated_lines, join_lines
from kunta.people import Candidate, name_key, normalize_name, resolve
from kunta.text import classify_heading, contains_pii, strip_pii


def test_strip_pii():
    s = (
        "Lisätietoja: matti.virtanen@hel.fi, puhelin 09 310 12345 tai +358 40 123 4567. "
        "Päätös tehtiin 23.9.2026 äänin 36–34, § 261, HEL 2026-008342."
    )
    out = strip_pii(s)
    assert "@" not in out and "310 12345" not in out and "123 4567" not in out
    assert "23.9.2026" in out and "36–34" in out and "HEL 2026-008342" in out
    assert not contains_pii(out)
    assert contains_pii(s)


def test_case_codes_are_not_phone_numbers():
    for code in (
        "työavain KASKO-01-1029-25",
        "sotepe-02-207-25",
        "HEL 2026-008342 T 08 00 02",
        "päätöksestä, 049-2019-881, Koronakatu 1",
    ):
        assert not contains_pii(code), code
    assert contains_pii("puh. 09 310 12345")
    assert contains_pii("040-123 4567") and contains_pii("049-201 9881")


def test_classify_heading():
    assert classify_heading("Päätösehdotus") == SectionType.proposal
    assert classify_heading("Päätös") == SectionType.decision
    assert classify_heading("Päätöshistoria") == SectionType.history
    assert classify_heading("Esittelijän perustelut") == SectionType.background
    assert classify_heading("Muutoksenhaku") is None
    assert classify_heading("Jotain muuta") == SectionType.other


def test_body_rules():
    assert default_included("Kaupunkiympäristölautakunta")
    assert default_included("Tarkastuslautakunta")
    for name in [
        "Sosiaali-, terveys- ja pelastuslautakunnan yksilöasioiden jaosto",
        "Keskusvaalilautakunta",
        "Nuorisoneuvosto",
        "Testitoimielin",
        "Rakennuslupajaosto",
        "Stadsfullmäktige",
        "Tikkurilan aluetoimikunta",
    ]:
        assert not default_included(name), name
    assert guess_kind("Kaupunginvaltuusto") == "council"
    assert guess_kind("Kaupunginhallituksen konsernijaosto") == "section"


def test_name_normalization():
    assert normalize_name("Valtuutettu Siri Ahokas (vastauspuheenvuoro)") == "Siri Ahokas"
    assert name_key("Virtanen, Matti") == name_key("Matti Virtanen") == name_key("Virtanen Matti")


def test_resolve_exact_fuzzy_and_ambiguous():
    cands = [
        Candidate("espoo/virtanen-matti", ("Matti Virtanen",)),
        Candidate("espoo/makinen-juha", ("Juha J. Mäkinen",)),
    ]
    assert resolve("Virtanen Matti", cands).person_id == "espoo/virtanen-matti"
    typo = resolve("Valtuutettu Matti Virttanen", cands)
    assert typo.person_id == "espoo/virtanen-matti" and typo.confidence < 1
    assert resolve("Liisa Korhonen", cands).person_id is None
    twins = [Candidate("x/a", ("Anna Laine",)), Candidate("x/b", ("Anna Laine",))]
    assert resolve("Anna Laine", twins).person_id is None


def test_pdf_helpers():
    pages = [["Helsingin kaupunki", f"{i} / 3", "text " + str(i)] for i in range(1, 4)]
    assert drop_repeated_lines(pages) == [["text 1"], ["text 2"], ["text 3"]]
    assert (
        join_lines(["kaupun-", "ginvaltuusto", "Uusi-", "Kaupunki"]) == "kaupunginvaltuusto\nUusi-\nKaupunki"
    )


def test_is_confidential():
    from kunta.text import is_confidential

    assert is_confidential("Salassa pidettävä (JulkL (621/1999) 24.1 § 25 k)")
    assert is_confidential("Sekretessbelagd (OffL 24.1 § 25 p)")
    assert not is_confidential("Salassa pidettävien tietojen käsittely, ohje")
    # Oulu and Vantaa: the marker and its legal basis after the title
    assert is_confidential(
        "Oppilasasia, Salassapidettävä (Laki viranomaisten toiminnan julkisuudesta 621/1999 § 24.1 kohta 30)"
    )
    assert is_confidential("Suostumuksen antaminen (salassa pidettävä julkisuuslain 24 §:n 1 mom. 20 kohta)")
    assert is_confidential("Oikaisuvaatimus asiakasmaksuasiassa (Salassa pidettävä asia, JulkL 24 §)")
    assert not is_confidential("Ohje salassa pidettävien asiakirjojen käsittelystä kunnassa")
    assert not is_confidential(None)


def test_pii_shapes_hide_the_data():
    from kunta.text import pii_shapes

    shapes = pii_shapes("Matti Meikäläinen 040 123 4567, puh. 09 310 12345, matti.m@kunta.fi")
    assert shapes == ["«xxxxx.x@xxxxx.xx»", "«999 999 9999»", "puh. «99 999 99999»"]


def test_property_ids_are_not_phone_numbers():
    title = "Maanvuokrasopimus kiinteistöstä 098-416-12-34 ja tilan 098-401-3-15 osalta"
    assert not contains_pii(title) and strip_pii(title) == title
    assert contains_pii("Lisätietoja tilaisuudesta 040-123-45-67")
    assert contains_pii("kiinteistöasiat, puh. 040 123 4567")
    assert contains_pii("Kiinteistöpäällikkö Etu Suku, 040-123-45-67")


def test_post_numbers_and_title_ids_are_not_phone_numbers():
    assert not contains_pii("Hallintojohtajan viran täyttäminen (virkanumero 0123456789)")
    assert not contains_pii("Vakanssinumero: 01234567")
    title = "Sopimus 0123456789 hyväksyminen"
    assert contains_pii(title) and not contains_pii(title, title=True)
    assert contains_pii("Sopimus, puh. 040 123 4567", title=True)
    assert contains_pii("Lisätiedot: puhelinnumero 0401234567")


def test_period_in_title_is_not_a_phone_number():
    assert not contains_pii("Osavuosikatsaus 01-03 2026 (PDF)", title=True)
    assert not contains_pii("Osavuosikatsaus 01-06 2026")
    assert contains_pii("puh. 040 123 4567")


def test_strip_pii_identity_codes_and_bank_accounts():
    s = "Hakija 131052-308T, tili FI49 5000 9420 0287 30 tai FI4950009420028730."
    out = strip_pii(s)
    assert "131052" not in out and "FI49" not in out and "FI4950" not in out
    assert contains_pii(s) and not contains_pii(out)
    # wrong check character or IBAN checksum, and notice numbers of the same shape, stay
    for keep in ["131052-308A", "FI49 5000 9420 0287 31", "ilmoitusnumerolla 123456-2025", "Dnro 010203-123"]:
        assert strip_pii(keep) == keep, keep
    # new-style century signs (2023 reform)
    assert strip_pii("010594Y9032") == "[poistettu]"
