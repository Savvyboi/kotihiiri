"""No children's data on the site (Savvas, 2026-12-28): youth council representatives' names, rows
and speeches are removed. Names here are fictional."""

from kunta.text import is_youth_role, strip_pii, strip_youth_names

R = "[poistettu]"


def test_names_after_a_youth_role_are_removed():
    cases = {
        "Merkittiin, että nuorisovaltuuston edustaja Emma Esimerkki saapui klo 17.23.": (
            f"Merkittiin, että nuorisovaltuuston edustaja {R} saapui klo 17.23."
        ),
        "Merkittiin, että Oulun nuorisovaltuusto ONE:n terveiset toi Emma Esimerkki.": (
            f"Merkittiin, että Oulun nuorisovaltuusto ONE:n terveiset toi {R}."
        ),
        "Nuorisovaltuuston edustajat Anna Aalto ja Bertta Björk poistuivat.": (
            f"Nuorisovaltuuston edustajat {R} poistuivat."
        ),
        "representant för ungdomsfullmäktige Ella Ek var närvarande": (
            f"representant för ungdomsfullmäktige {R} var närvarande"
        ),
        "Kiitos nuorisoneuvoston edustaja Olli Oppilas puheenvuorosta.": (
            f"Kiitos nuorisoneuvoston edustaja {R} puheenvuorosta."
        ),
        "Youth council representative Emma Esimerkki arrived.": f"Youth council representative {R} arrived.",
        "Stina Saari, nuorisovaltuuston edustaja": f"{R}, nuorisovaltuuston edustaja",
    }
    for text, want in cases.items():
        assert strip_pii(text) == want, text


def test_adults_and_bodies_are_left_alone():
    for text in (
        "Tampereen nuorisovaltuusto antoi lausunnon valtuustoaloitteeseen.",
        "lausunnot (Espoon vammaisneuvosto, nuorisovaltuusto, Kasvun ja oppimisen lautakunta)",
        "Nuorisovaltuusto ONE:n edustaja kertoo kokouksessa kuulumisista.",
        "määrääminen Espoon nuorisovaltuuston edustajalle",
        "Liikunta- ja nuorisojohtaja Pekka Puu esitteli asian.",
    ):
        assert strip_youth_names(text) == text
    # a list: the name on the next line belongs to an adult member
    assert strip_pii("Vida Väinö Nuorisovaltuuston edustaja\nPekka Puu jäsen") == (
        f"{R} Nuorisovaltuuston edustaja\nPekka Puu jäsen"
    )
    # the adult before the youth representative keeps her name
    assert strip_pii("Kaupunginhallituksen edustaja Anna Aalto, nuorisovaltuuston edustaja Bo Bäck") == (
        f"Kaupunginhallituksen edustaja Anna Aalto, nuorisovaltuuston edustaja {R}"
    )


def test_youth_roles():
    for role in ("nuorisovaltuuston edustaja", "nuorisovaltuuston varaedustaja", "nuorisovaltuusto ONE",
                 "Nuorisovaltuuston jäsen", "nuorisovaltuuson edustaja", "Nuorisoneuvoston edustaja",
                 "representant för ungdomsfullmäktige"):  # fmt: skip
        assert is_youth_role(role), role
    for role in ("nuorisojohtaja", "liikunta- ja nuorisojohtaja", "perusopetus- ja nuorisojohtaja",
                 "nuorisoasiainjaoston puheenjohtaja", "skolungdomsarbetare", "jäsen", ""):  # fmt: skip
        assert not is_youth_role(role), role
