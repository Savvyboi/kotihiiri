"""Parsers for M-Files Kokoukset (meeting publishing), PLAN.md §23.3. Pure functions.

Ported from Terveyshamsteri's adapters/mfiles.py (Etelä-Karjala, mfiles.ekhva.fi; Imatra and
Lappeenranta use the same product, §18.1 M16). Structure:

- `/Kokoukset/{site}/`: one row per body, link `/Kokoukset/{site}/{body}`;
- `/Kokoukset/{site}/{body}`: rows `date | Esityslista or Pöytäkirja → /Kokoukset/{site}/{body}/{meeting}
  | attachments`, grouped by year;
- `/Kokoukset/{site}/{body}/{meeting}`: rows `§21 Title` (minutes) or `1 Title` (agenda) linking
  `…/{meeting}/{case}/view/{doc}`, with the item's attachments in the second cell, and
  `…/{meeting}/0/download/{doc}`, the whole document as one PDF;
- items are only published as PDF (`…/view/{doc}` shows it as positioned HTML, `…/download/{doc}`
  is the file): the text is read from the PDF in memory, never stored. The whole-meeting PDF
  opens with the time, the place and who attended.
"""

from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field
from urllib.parse import urljoin, urlsplit

from selectolax.lexbor import LexborHTMLParser as HTMLParser

from ..htmlblocks import clean
from ..models import Attachment, Section, SectionType, Stage
from ..pdf import join_lines
from ..text import strip_pii

DATE = re.compile(r"(\d{1,2})\.(\d{1,2})\.(\d{4})")


def parse_date(text: str) -> dt.date | None:
    m = DATE.search(text or "")
    return dt.date(int(m.group(3)), int(m.group(2)), int(m.group(1))) if m else None


def stage_of(text: str) -> Stage:
    t = text.lower()
    return Stage.agenda if ("esityslista" in t or "föredragningslista" in t) else Stage.minutes


def root_of(entry_url: str) -> str:
    """`https://host/Kokoukset/{site}` from the entry URL (links on the site use that case)."""
    parts = urlsplit(entry_url)
    segs = [s for s in parts.path.split("/") if s]
    site = segs[1] if len(segs) > 1 else ""
    return f"{parts.scheme}://{parts.netloc}/Kokoukset/{site}"


def segments(href: str, page: str, root: str) -> list[str]:
    """Path segments after the site root, or [] for a link elsewhere."""
    path = urlsplit(urljoin(page, href)).path
    base = urlsplit(root).path
    if not path.lower().startswith(base.lower() + "/"):
        return []
    return [s for s in path[len(base) + 1 :].split("/") if s]


def download_url(view_url: str) -> str:
    return re.sub(r"/view/(\d+)$", r"/download/\1", view_url)


# -- listings -----------------------------------------------------------------------------


def parse_bodies(html: str, page: str, root: str) -> dict[str, str]:
    """M-Files body id → name."""
    out: dict[str, str] = {}
    for a in HTMLParser(html).css("a"):
        segs = segments(a.attributes.get("href") or "", page, root)
        name = clean(a.text(deep=True))
        if len(segs) == 1 and segs[0].isdigit() and name:
            out.setdefault(segs[0], name)
    return out


@dataclass
class MeetingRow:
    meeting: str  # the M-Files meeting id
    date: dt.date
    stage: Stage
    url: str


def parse_meetings(html: str, page: str, root: str) -> list[MeetingRow]:
    rows: list[MeetingRow] = []
    seen: set[str] = set()
    for tr in HTMLParser(html).css("tr"):
        cells = tr.css("td")
        if len(cells) < 2:
            continue
        date = parse_date(clean(cells[0].text(deep=True)))
        a = cells[1].css_first("a")
        if date is None or a is None:
            continue
        href = a.attributes.get("href") or ""
        segs = segments(href, page, root)
        if len(segs) != 2 or segs[1] in seen:
            continue
        seen.add(segs[1])
        rows.append(MeetingRow(segs[1], date, stage_of(clean(a.text(deep=True))), urljoin(page, href)))
    return rows


@dataclass
class ItemRow:
    ordinal: int
    pykala: int | None
    title: str
    url: str  # the view page, linked from the site
    doc: str  # the M-Files document id
    attachments: list[Attachment] = field(default_factory=list)


@dataclass
class MeetingPage:
    whole_pdf: str | None = None
    rows: list[ItemRow] = field(default_factory=list)


ITEM_TITLE = re.compile(r"^(§)?\s*(\d+)[a-z]?\.?\s+(.*)$")
APPEAL = re.compile(r"muutoksenhaku|oikaisuvaatimusohje|besvärsanvisning", re.IGNORECASE)


def parse_meeting(html: str, page: str, root: str) -> MeetingPage:
    out = MeetingPage()
    tree = HTMLParser(html)
    for a in tree.css("a"):
        segs = segments(a.attributes.get("href") or "", page, root)
        if len(segs) == 5 and segs[2] == "0" and segs[3] == "download":
            out.whole_pdf = urljoin(page, a.attributes.get("href") or "")
    ordinal = 0
    for tr in tree.css("tr"):
        cells = tr.css("td")
        if len(cells) < 2:
            continue
        link = cells[0].css_first("a")
        href = link.attributes.get("href") or "" if link else ""
        segs = segments(href, page, root)
        if len(segs) != 5:
            continue
        text = clean(link.text(deep=True))
        m = ITEM_TITLE.match(text)
        title = m.group(3).strip() if m else text
        if APPEAL.search(title):
            continue  # the appeal instructions, the same for every meeting
        ordinal += 1
        row = ItemRow(
            ordinal=ordinal,
            pykala=int(m.group(2)) if m and m.group(1) else None,
            title=title,
            url=urljoin(page, href),
            doc=segs[4],
        )
        for att in cells[1].css("a"):
            ahref = att.attributes.get("href") or ""
            if len(segments(ahref, page, root)) == 5 and (atitle := clean(att.text(deep=True))):
                row.attachments.append(Attachment(title=atitle, url=download_url(urljoin(page, ahref))))
        out.rows.append(row)
    return out


# -- item text ----------------------------------------------------------------------------

PAGE_HEADER = re.compile(
    r"^\S.{0,60}\s(?:Pöytäkirja|Esityslista|Protokoll|Föredragningslista)(?:\s+(?:Julkinen|Offentlig))?$"
    r"|^(?:Sivu|Sida)\s+\d+\s*/\s*\d+$|^\d{2}\.\d{2}\.\d{4}$"
)
CONTACT = re.compile(r"^\(Yhteydenotot\b.*\)$|^(?:puh|tfn)\.?$", re.IGNORECASE)
DIARY = re.compile(r"^[A-ZÅÄÖ]{2,}[\w-]*/\d+/[\d.]+/\d{4}$")
EARLIER = re.compile(r"^Aiempi käsittely:\s*(.*)$")
CURRENT = re.compile(r"^Tämän kokouksen käsittely:?$")
HISTORY_LIST = re.compile(r"^Käsittelyhistoria$")
HEADINGS = {
    "esitys": SectionType.proposal,
    "ehdotus": SectionType.proposal,
    "päätösehdotus": SectionType.proposal,
    "förslag": SectionType.proposal,
    "päätös": SectionType.decision,
    "beslut": SectionType.decision,
    "käsittely": SectionType.deliberation,
    "kokouskäsittely": SectionType.deliberation,
}
SKIP = re.compile(
    r"^(?:Valmistelijat?|Beredare|Liitteet|Liite|Bilagor|Oheismateriaali)(?:\s+(?:puh|tfn)\.?)?$"
)
PRESENTER = re.compile(
    r"^(?=[A-ZÅÄÖ])(?:\w+(?:-\w+)?\s){0,2}\w*(?:johtaja|hal+it+us|lautakunta|valtuusto|päällikkö|"
    r"ylilääkäri|jaosto|direktör|styrelse|nämnd)$",
    re.IGNORECASE,
)


@dataclass
class ItemText:
    case_number: str | None = None
    presenter: str | None = None
    sections: list[Section] = field(default_factory=list)
    # the meeting's own Päätös and Käsittely lines, where the votes are told
    decision_lines: list[str] = field(default_factory=list)


def _clean_lines(lines: list[str], title: str | None) -> list[str]:
    out = [ln.replace("\xa0", " ").strip() for ln in lines]
    out = [ln for ln in out if ln and not PAGE_HEADER.match(ln) and not CONTACT.match(ln)]
    joined: list[str] = []
    for ln in out:
        # "EI-" / "ääniä 2" wrapped over two lines: one word, hyphen kept
        if joined and re.search(r"[A-ZÅÄÖ]-$", joined[-1]) and ln[:1].islower():
            joined[-1] += ln
        else:
            joined.append(ln)
    out = joined
    # the PDF opens with the item's title, possibly over two lines
    want = re.sub(r"\W", "", (title or "").lower())
    got = ""
    while out and want and len(got) < len(want):
        nxt = got + re.sub(r"\W", "", out[0].lower())
        if not want.startswith(nxt[: len(want)]) or not nxt:
            break
        got = nxt
        out.pop(0)
    # "Aluehallitus 23.3.2026 § 78" lines of the handling history are not text
    return [ln for ln in out if not re.match(r"^\S.{0,60}\s\d{1,2}\.\d{1,2}\.\d{4}\s*§\s*\d+$", ln)]


def _mark_proposals(lines: list[str]) -> list[str]:
    """M-Files prints a proposal under the presenter's title alone ("Hyvinvointialuejohtaja"), with
    no "Esitys" heading: put the headings back so the proposal is found."""
    out = list(lines)
    decisions = [i for i, ln in enumerate(out) if HEADINGS.get(ln.lower()) == SectionType.decision]
    for p in reversed(decisions):
        for k in range(p - 1, -1, -1):
            if out[k].lower() in HEADINGS or SKIP.match(out[k]):
                break
            if PRESENTER.match(out[k]) and k + 1 < p:
                out[k : k + 1] = ["Esittelijä", out[k], "Esitys"]
                break
    return out


def _text(lines: list[str]) -> str:
    return strip_pii(join_lines(lines).strip())


def _split(lines: list[str]) -> tuple[list[tuple[SectionType, str | None, list[str]]], str | None]:
    """(type, heading, lines) parts of one handling, and the presenter."""
    parts: list[tuple[SectionType, str | None, list[str]]] = [(SectionType.background, None, [])]
    presenter = None
    skipping = False
    lines = _mark_proposals(lines)
    i = 0
    while i < len(lines):
        ln = lines[i]
        kind = HEADINGS.get(ln.lower())
        if ln == "Esittelijä" and i + 1 < len(lines):
            presenter = lines[i + 1]
            i += 2
            continue
        if kind is not None:
            parts.append((kind, ln, []))
            skipping = False
        elif SKIP.match(ln):
            skipping = True
        elif not skipping:
            parts[-1][2].append(ln)
        i += 1
    return [p for p in parts if p[2]], presenter


def parse_item_text(lines: list[str], title: str | None = None) -> ItemText:
    """Sections of one item from its PDF text. Earlier bodies' handlings ("Aiempi käsittely:
    Aluehallitus §325") become history; "Tämän kokouksen käsittely:" opens the meeting's own."""
    out = ItemText()
    lines = _clean_lines(lines, title)
    for ln in lines[:4]:
        if DIARY.match(ln):
            out.case_number = ln
            lines.remove(ln)
            break
    intro: list[str] = []
    blocks: list[tuple[str, list[str]]] = []  # (heading, lines) of earlier handlings
    own: list[str] | None = None
    cur = intro
    in_history_list = False
    i = 0
    while i < len(lines):
        ln = lines[i]
        if m := EARLIER.match(ln):
            blocks.append((m.group(1).strip(), []))
            cur, in_history_list = blocks[-1][1], False
        elif CURRENT.match(ln):
            own, in_history_list = [], False
            cur = own
            i += 1  # the body's name follows
        elif HISTORY_LIST.match(ln):
            in_history_list = True  # earlier bodies and their preparers' phone numbers
        elif not in_history_list:
            cur.append(ln)
        i += 1
    if own is None:
        own = intro if not blocks else blocks.pop()[1]
        if intro is not own:
            out.sections += [Section(type=SectionType.background, text=t) for t in [_text(intro)] if t]
    elif intro:
        out.sections += [Section(type=SectionType.background, text=t) for t in [_text(intro)] if t]
    for heading, blines in blocks:
        if text := _text(blines):
            out.sections.append(Section(type=SectionType.history, heading=heading or None, text=text))
    parts, out.presenter = _split(own)
    for kind, heading, plines in parts:
        if text := _text(plines):
            out.sections.append(Section(type=kind, heading=heading, text=text))
        if kind in (SectionType.decision, SectionType.deliberation):
            out.decision_lines += plines
    if out.presenter:
        out.presenter = strip_pii(out.presenter).strip(" ,") or None
    return out


# -- whole-meeting PDF: time, place, attendance -------------------------------------------


@dataclass
class Participant:
    name: str
    role: str
    present: bool
    note: str | None = None


@dataclass
class FrontMatter:
    start_time: str | None = None
    end_time: str | None = None
    location: str | None = None
    participants: list[Participant] = field(default_factory=list)


GROUPS = [
    (re.compile(r"^(?:Päätöksentekijät|Jäsenet|Läsnä)\b\s*"), "member"),
    (re.compile(r"^(?:Poissaolevat|Poissa)\b\s*"), "absent"),
    (re.compile(r"^(?:Muut osallistujat|Muut läsnäolijat|Asiantuntijat)\b\s*"), "other"),
]
FRONT_END = re.compile(
    r"^(?:Käsitellyt asiat\s+§|Pöytäkirja on nähtävillä|Allekirjoitukset|Pöytäkirjan tarkastus|§\s*\d)"
)
NAME = r"[A-ZÅÄÖÉ][\wåäöéü'-]+"
PERSON = re.compile(rf"^({NAME}\s+{NAME})(?:\s+(.*))?$")
TIME = re.compile(
    r"^Aika\s+\d{1,2}\.\d{1,2}\.\d{4}\s+(?:kello|klo)\s+(\d{1,2})[.:](\d{2})(?:\s*[-–]\s*(\d{1,2})[.:](\d{2}))?"
)
NOTE = re.compile(r"\s*\b((?:Saapui|Poistui|Teams|Etänä|Etäyhteydellä)\b.*)$", re.IGNORECASE)
STAFF = re.compile(
    r"edustaja|sihteeri|esittelijä|pöytäkirjanpitäjä|johtaja|assistentti|asiantuntija", re.IGNORECASE
)


def parse_front_matter(lines: list[str]) -> FrontMatter:
    """From the first pages of the whole-meeting PDF:

    Aika 21.4.2026 kello 18.00 - 19.08
    Paikka Lappeenrannan kaupungintalo, valtuustosali
    Nimi Tehtävä Lisätieto
    Päätöksentekijät Ikävalko Johanna Puheenjohtaja
    Paananen Taina Jäsen Saapui kokoukseen: 18.05
    Poissaolevat Helminen Anna Jäsen
    Muut osallistujat Heino Kaisa Strategia- ja
    hallintojohtaja,
    """
    fm = FrontMatter()
    rows = [ln.replace("\xa0", " ").strip() for ln in lines]
    rows = [ln for ln in rows if ln and not PAGE_HEADER.match(ln)]
    found: list[tuple[str, str, str]] = []  # (name, role, group)
    notes: dict[int, str] = {}
    group = None
    for ln in rows[:600]:
        if (m := TIME.match(ln)) and fm.start_time is None:
            fm.start_time = f"{int(m.group(1)):02d}:{m.group(2)}"
            fm.end_time = f"{int(m.group(3)):02d}:{m.group(4)}" if m.group(3) else None
            continue
        if (m := re.match(r"^Paikka\s+(\S.{2,150})$", ln)) and fm.location is None:
            fm.location = m.group(1).strip()
            continue
        if FRONT_END.match(ln):
            if found:
                break
            continue
        for pat, grp in GROUPS:
            if m := pat.match(ln):
                group, ln = grp, ln[m.end() :]
                break
        if group is None or not ln:
            continue
        p = PERSON.match(ln)
        if p and (p.group(2) is None or p.group(2)[:1].isupper() or p.group(2)[:1].isdigit()):
            role = p.group(2) or ""
            if n := NOTE.search(role):
                notes[len(found)] = n.group(1).strip()
                role = role[: n.start()]
            found.append((p.group(1), role.strip(" ,"), group))
        elif found and ln[:1].islower():  # a role wrapped onto the next line
            name, role, grp = found[-1]
            found[-1] = (name, f"{role} {ln}".strip(" ,"), grp)
    for i, (name, role, grp) in enumerate(found):
        # Officials listed as absent are not members who missed the meeting.
        if grp == "absent" and STAFF.search(role) and not re.search(r"jäsen", role, re.IGNORECASE):
            continue
        fm.participants.append(
            Participant(name=name, role=role.lower() or "jäsen", present=grp != "absent", note=notes.get(i))
        )
    return fm
