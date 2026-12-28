"""Text normalization, section classification and PII stripping (PLAN.md §9)."""

from __future__ import annotations

import hashlib
import re
import unicodedata

from .models import SectionType

# Heading prefix (lowercase) → section type. Longest prefix wins. None = drop the section.
_HEADINGS: list[tuple[str, SectionType | None]] = [
    ("päätösehdotus", SectionType.proposal),
    ("esitys", SectionType.proposal),
    ("käsittely", SectionType.deliberation),
    ("päätöshistoria", SectionType.history),
    ("aikaisempi käsittely", SectionType.history),
    ("päätös", SectionType.decision),
    ("esittelijän perustelut", SectionType.background),
    ("perustelut", SectionType.background),
    ("selostus", SectionType.background),
    ("pöytäkirjalausuma", SectionType.statement),
    ("eriävä mielipide", SectionType.dissent),
    ("muutoksenhaku", None),
    ("muutoksenhakuohje", None),
    ("valitusosoitus", None),
    ("oikaisuvaatimusohje", None),
    ("lisätiedot", None),
    ("lisätietojen antaja", None),
    ("lisätietoja antaa", None),
    ("yhteystiedot", None),
]
_HEADINGS.sort(key=lambda h: len(h[0]), reverse=True)


def nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text)


def classify_heading(heading: str) -> SectionType | None:
    """Map a heading to a section type. Returns None for sections to drop (appeal, contact)."""
    h = nfc(heading).strip().lower()
    for prefix, kind in _HEADINGS:
        if h.startswith(prefix):
            return kind
    return SectionType.other


_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_PHONE = re.compile(
    r"""
    (?<![\w-])              # not inside a code like KASKO-01-1029-25
    (?!0\d\d-(?:19|20)\d\d-\d)  # nor a permit number like 049-2019-881 (municipality-year-n)
    (?!0[1-9]-(?:0[1-9]|1[0-2])\s(?:19|20)\d\d(?!\d))  # nor a period "01-03 2026" (Jan–Mar)
    (?:\+358|0)              # international prefix or trunk 0
    [\s-]?\(?\d{1,3}\)?      # area / operator code
    (?:[\s-]?\d){5,9}        # subscriber number with optional separators
    \b
    """,
    re.VERBOSE,
)
# Numbers that have a phone number's shape but are public ids, kept when the words just before
# them say so: a post number (virkanumero, vakanssinumero) or a diary number in any shape, and a
# property id (kiinteistötunnus, municipality-village-block-parcel, e.g. 098-416-12-34) after a
# word naming a property.
_ID_WORDS = re.compile(
    r"\b(?:virkanumero|vakanssinumero|vakanssi|tehtävänumero|diaarinumero|dnro|asianumero)\w*[\s:(]{1,4}$",
    re.IGNORECASE,
)
_PROPERTY_ID = re.compile(r"\d{1,3}-\d{1,3}-\d{1,4}-\d{1,4}")
_PROPERTY_WORDS = re.compile(
    r"\b(?:kiinteist\w*|kiint\.|tila(?:n|sta|lle|t)?|rn:o|määräal\w*|fastighet\w*)"
    r"[\s:(]{1,4}(?:rn:o|nro|tunnus)?[\s:]{0,3}$",
    re.IGNORECASE,
)
_UNBROKEN = re.compile(r"\+?\d+")
_REDACTED = "[poistettu]"


def _is_id(text: str, m: re.Match) -> bool:
    before = text[max(0, m.start() - 60) : m.start()]
    if _ID_WORDS.search(before):
        return True
    return bool(_PROPERTY_ID.match(text, m.start()) and _PROPERTY_WORDS.search(before))


def _phones(text: str, title: bool = False) -> list[re.Match]:
    """Phone-number matches that are not ids. In an item title an unbroken run of digits is an id
    (a post or case number): titles are agenda headings and never carry a person's number, and
    one written as such would have a label or separators."""
    return [
        m
        for m in _PHONE.finditer(text)
        if not _is_id(text, m) and not (title and _UNBROKEN.fullmatch(m.group(0)))
    ]


# Personal identity code (henkilötunnus): ddmmyy, century sign, three digits, check character. Only
# codes whose check character and date are right count, so that notice numbers like "123456-2025"
# (TED) stay. Bank accounts: Finnish IBANs (FI + 16 digits, spaced or not) with a valid mod-97 check.
_HETU = re.compile(r"(?<![\w-])([0-3]\d)([01]\d)(\d\d)[-+A-FU-Y](\d{3})([0-9A-Y])(?![\w-])")
_HETU_CHECK = "0123456789ABCDEFHJKLMNPRSTUVWXY"
_IBAN = re.compile(r"(?<![\w-])FI\s?\d{2}(?:\s?\d{4}){3}\s?\d{2}(?![\w-])", re.IGNORECASE)


def _hetus(text: str) -> list[re.Match]:
    out = []
    for m in _HETU.finditer(text):
        dd, mm, yy, n, check = m.groups()
        if 1 <= int(dd) <= 31 and 1 <= int(mm) <= 12 and _HETU_CHECK[int(dd + mm + yy + n) % 31] == check:
            out.append(m)
    return out


def _ibans(text: str) -> list[re.Match]:
    out = []
    for m in _IBAN.finditer(text):
        compact = re.sub(r"\s", "", m.group(0)).upper()
        digits = compact[4:] + "1518" + compact[2:4]  # F=15, I=18
        if int(digits) % 97 == 1:
            out.append(m)
    return out


def _cut(text: str, matches: list[re.Match]) -> str:
    for m in sorted(matches, key=lambda m: m.start(), reverse=True):
        text = text[: m.start()] + _REDACTED + text[m.end() :]
    return text


_PHONE_LABEL = re.compile(r"\b(?:puh(?:elin)?\.?|p\.|tel\.?|gsm)\s*:?\s*(?=[\d+])", re.IGNORECASE)


def strip_codes(text: str) -> str:
    """Remove e-mail addresses, personal identity codes and Finnish bank accounts (IBAN), but not
    phone-shaped numbers: safe on item titles, where unbroken digit runs are case or post ids."""
    text = _EMAIL.sub(_REDACTED, text)
    text = _cut(text, _hetus(text))
    return _cut(text, _ibans(text))


def strip_pii(text: str) -> str:
    """Remove e-mail addresses, personal identity codes, Finnish bank accounts (IBAN), Finnish phone
    numbers and their "puhelin" labels. Accounts go before phones, so that a phone-shaped run of
    digits inside an account number does not leave the rest of the account behind."""
    text = strip_youth_names(strip_codes(text))
    text = _PHONE_LABEL.sub("", text)
    for m in reversed(_phones(text)):
        text = text[: m.start()] + _REDACTED + text[m.end() :]
    # "[poistettu], [poistettu]" → one marker
    text = re.sub(r"(\[poistettu\][ \t,;/]*){2,}", _REDACTED + " ", text)
    return text


# Youth and children's council representatives (nuorisovaltuusto, lapsivaltuusto, ungdomsfullmäktige,
# Oulu's "nuorisovaltuusto ONE") are mostly under 18: no children's data on the site at all (Savvas,
# 2026-12-28). Their attendance rows are dropped (`is_youth_role`) and a name that follows such a
# role in running text is replaced, e.g. "nuorisovaltuuston edustaja Emma Esimerkki saapui".
_YOUTH_BODY = (
    r"(?:nuorisovaltuu\w*|lapsivaltuusto(?:n)?|nuorisoneuvosto(?:n)?|nuva(?::n)?"
    r"|ungdomsfullmäktige(?:s)?|barnfullmäktige(?:s)?|youth council(?:'s)?|children's council(?:'s)?)"
)
_YOUTH_ROLE_TEXT = re.compile(rf"{_YOUTH_BODY}|representant för ungdomsfullmäktige", re.IGNORECASE)
_ONE_ROLE = re.compile(r"\bONE\b")  # Oulu's "nuorisovaltuusto ONE", capitals only
_NAME = r"[A-ZÅÄÖÜÉ][\w'’-]+(?:[ \t-][A-ZÅÄÖÜÉ][\w'’-]+){1,3}"
_YOUTH_LEAD = (
    rf"(?i:{_YOUTH_BODY})(?:\s+ONE)?(?::n)?\s+|\bONE:n\s+|(?i:representant(?:er)? för ungdomsfullmäktige)\s+"
)
_YOUTH_ROLE_WORD = (
    r"(?i:(?:vara)?edustaja(?:t|na|ksi|n|ina)?|(?:vara)?jäsen(?:et|enä|eksi|en)?|puheenjohtaja(?:na)?"
    r"|terveiset toi|terveisinä|terveiset|ledamot|ersättare|representant(?:er)?|representatives?|members?)"
)
_YOUTH_NAMED = re.compile(
    rf"({_YOUTH_LEAD})({_YOUTH_ROLE_WORD})?[ \t]*[(,]?[ \t]*"
    rf"({_NAME}(?:[ \t]*(?:,|\bja\b|\band\b|\boch\b)[ \t]*{_NAME})*)"
)
# the other order, as in lists: "Emma Esimerkki, nuorisovaltuuston edustaja"
_YOUTH_NAMED_BEFORE = re.compile(
    rf"(?<![\w-])({_NAME})([ \t]*,[ \t]*|[ \t]*\([ \t]*|[ \t]+(?=N))"
    rf"(?=(?i:{_YOUTH_BODY})(?:\s+ONE)?(?::n)?\s+"
    r"(?i:(?:vara)?edustaja|(?:vara)?jäsen|representant|representative|member)\w*"
    r"(?![ \t]*[(,]?[ \t]*\[poistettu\]))"  # "…, nuorisovaltuuston edustaja Emma E": the name is hers
)


def is_youth_role(role_text: str | None) -> bool:
    """An attendance role of a youth or children's council representative (never a youth-services
    official such as "nuorisojohtaja")."""
    return bool(role_text and (_YOUTH_ROLE_TEXT.search(role_text) or _ONE_ROLE.search(role_text)))


def strip_youth_names(text: str) -> str:
    """Replace the names that follow a youth or children's council role in running text."""

    def repl(m: re.Match) -> str:
        lead = m.group(1).rstrip()
        if not m.group(2) and not lead.endswith((":n", "ONE")) and not lead.startswith("representant"):
            return m.group(0)  # "nuorisovaltuusto Anna …" without a role word: not a person's role
        return m.group(0)[: m.start(3) - m.start(0)] + _REDACTED

    text = _YOUTH_NAMED.sub(repl, text)
    return _YOUTH_NAMED_BEFORE.sub(lambda m: _REDACTED + m.group(2), text)


def contains_pii(text: str, title: bool = False) -> bool:
    return bool(_EMAIL.search(text) or _hetus(text) or _ibans(text) or _phones(text, title))


def pii_shapes(text: str, title: bool = False) -> list[str]:
    """What matched, without the personal data: digits as 9, letters as x, plus the word before it
    when that word is lowercase (a label like "puh" or "kiinteistö", never a name). For logs."""
    out = []
    for m in [*_EMAIL.finditer(text), *_hetus(text), *_ibans(text), *_phones(text, title)]:
        shape = re.sub(r"\d", "9", re.sub(r"[^\W\d_]", "x", m.group(0)))
        before = text[: m.start()].split()[-1:] or [""]
        word = before[0] if before[0].islower() else ""
        out.append(f"{word} «{shape}»".strip())
    return out


def apply_takedown_strings(text: str, strings: list[str]) -> str:
    for s in strings:
        if s:
            text = text.replace(s, _REDACTED)
    return text


def collapse_ws(text: str) -> str:
    lines = [re.sub(r"[ \t ]+", " ", ln).strip() for ln in nfc(text).splitlines()]
    out: list[str] = []
    for ln in lines:
        if ln or (out and out[-1]):
            out.append(ln)
    return "\n".join(out).strip()


def content_sha256(*parts: str) -> str:
    h = hashlib.sha256()
    for p in parts:
        h.update(nfc(p).encode())
        h.update(b"\x00")
    return h.hexdigest()


# "Salassa pidettävä" as the title (Helsinki) or "{title} (Salassa pidettävä)" (Tampere); Oulu writes
# "{title}, Salassapidettävä (Laki … § 24.1 kohta 23)" and Vantaa "{title} (salassa pidettävä
# julkisuuslain 24 §:n …)": the marker followed by its legal basis, at the end of the title.
_CONFIDENTIAL = re.compile(
    r"^\s*(?:salassa ?pidettävä|sekretessbelagd)\b"
    r"|\(salassa ?pidettävä\)\s*$"
    r"|[,(]\s*(?:salassa ?pidettävä|sekretessbelagd)\b[^()]*(?:\([^()]*\)[^()]*)*\)?\s*$",
    re.IGNORECASE,
)


def is_confidential(title: str | None) -> bool:
    """Items withheld under the Publicity Act are listed with this as their title and never get a
    public decision text, so an empty page is the final state, not a failed load."""
    return bool(title and _CONFIDENTIAL.search(title))
