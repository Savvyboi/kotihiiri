"""Bootstrap import of the wellbeing services counties from Terveyshamsteri (PLAN.md §23.3).

Reads a checkout of Terveyshamsteri's `data` branch (regions.json, {region}/bodies.json,
{region}/meetings/{body}/{yyyy-mm-dd}.json, elections/2025/{region}.json) and writes Kotihiiri's
own format for every region in config/regions.yaml:

    {out}/{region}/bodies.json
    {out}/{region}/meetings/{yyyy}/{body_slug}--{date}.json     (kunta.models.MeetingFile)
    {out}/{region}/aluevaalit-2025.json                          (kunta.people_sources.aluevaalit)
    {out}/{region}/people.json                                   (unless --no-people)

Same body rules as the crawl (kunta.bodies, plus Terveyshamsteri's DEFAULT_EXCLUDE_BODIES and the
region's exclude_bodies), same ids (§5.1), sections typed by heading (§5.2), PII stripped (§2.2),
deterministic JSON (kunta.jsonio). Meeting files carry `source_ids.import = "terveyshamsteri"`;
a meeting file without it was written by the crawler and is never overwritten (the crawl wins).

    python scripts/import_terveyshamsteri.py --src ../th-data --out data [--regions pirkanmaa,lappi]
"""

from __future__ import annotations

import argparse
import datetime as dt
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from kunta import jsonio  # noqa: E402
from kunta.bodies import default_included, guess_kind, overrides  # noqa: E402
from kunta.ids import item_id, meeting_file_path, meeting_id, slugify  # noqa: E402
from kunta.imported import prune_imported  # noqa: E402
from kunta.models import (  # noqa: E402
    AgendaItem,
    Attachment,
    Attendance,
    Ballot,
    Body,
    BodyKind,
    Choice,
    Counts,
    Meeting,
    MeetingFile,
    PersonRef,
    Section,
    SectionType,
    Stage,
    VoteEvent,
    VoteSource,
)
from kunta.parsers import votes_prose  # noqa: E402
from kunta.people_sources import aluevaalit  # noqa: E402
from kunta.region_people import load_regions  # noqa: E402
from kunta.text import (  # noqa: E402
    classify_heading,
    collapse_ws,
    contains_pii,
    content_sha256,
    is_youth_role,
    strip_pii,
)

MARK = "terveyshamsteri"

# Terveyshamsteri's scraper/terveyshamsteri/text.py DEFAULT_EXCLUDE_BODIES: individual-case and
# personnel sections, employer bodies, test bodies.
TH_EXCLUDE_BODIES = [
    r"yksilö",
    r"henkilöstöjaosto",
    r"individ",
    r"personalsektion",
    r"testi",
    r"salainen",
    r"työsuojelu",
    r"yhteistoiminta",
]
# Swedish duplicates of a Finnish-language region's council and board (Kymenlaakso, Länsi-Uusimaa,
# Keski-Pohjanmaa), as kunta.bodies drops "Stadsfullmäktige" in Finnish-language municipalities.
_SWEDISH_DUPLICATE = re.compile(r"välfärdsområdes(?:fullmäktige|styrelse)", re.I)
_KINDS = {k.value for k in BodyKind}

# -- text -------------------------------------------------------------------------------------

# Personal identity code (henkilötunnus): ddmmyy, century sign, 3 digits, check character.
_HETU = re.compile(r"\b[0-3]\d[01]\d\d\d[-+A-FU-Y]\d{3}[0-9A-Y]\b")
# Obfuscated addresses kunta.text does not know: "etunimi.sukunimi(at)ekhva.fi"
_AT_EMAIL = re.compile(r"[\w.+-]+\s?[(\[]\s?(?:at|ät|a)\s?[)\]]\s?[\w-]+(?:\.[\w-]+)+", re.I)


def clean(text: str | None) -> str:
    if not text:
        return ""
    text = _AT_EMAIL.sub("[poistettu]", text)
    text = _HETU.sub("[poistettu]", text)
    return collapse_ws(strip_pii(text))


def one_line(text: str | None) -> str:
    return " ".join(clean(text).split())


# -- sections ---------------------------------------------------------------------------------

_DROP = re.compile(
    r"^(?:valmistelij|esittelijä|föredragande|lisätie|asian valmistelija|beredare|beredning och upplysn"
    r"|upplysningar|liitteet|bilagor|oheismateriaali|oheisaineisto|sökande av ändring|anvisningar om hur"
    r"|besvärsförbud|muutoksenhaku|oikaisuvaatimusohje|valitusosoitus|julkinen$|navigointi$)",
    re.I,
)
_HEADING_TYPES: list[tuple[re.Pattern[str], SectionType]] = [
    (
        re.compile(r"^(?:aikaisempi|aiempi) käsittely|^päätöshistoria|^tidigare behandling", re.I),
        SectionType.history,
    ),
    (
        re.compile(r"^(?:pöytäkirjamerkintä|pöytäkirjalausuma|protokollsanteckning)", re.I),
        SectionType.statement,
    ),
    (re.compile(r"^(?:eriävä mielipide|avvikande åsikt|reservation)", re.I), SectionType.dissent),
    (re.compile(r"ehdotus|esitys|förslag", re.I), SectionType.proposal),
    (re.compile(r"^(?:kokous)?käsittely|^behandling", re.I), SectionType.deliberation),
    (re.compile(r"^(?:päätös|beslut)\b", re.I), SectionType.decision),
    (
        re.compile(
            r"^(?:perustelu|selostus|asiaselostus|tiivistelmä|redogörelse|motivering|asian tausta|tausta"
            r"|beredningen?$)",
            re.I,
        ),
        SectionType.background,
    ),
]
# An earlier handling: "Aluehallitus, 25.8.2025", "Aluehallitus 20.05.2025 § 166"
_EARLIER = re.compile(
    r"^[A-ZÅÄÖ][^\n.]{0,80}?(?:hallitus|valtuusto|lautakunta|jaosto|johtokunta|valiokunta|toimikunta"
    r"|neuvosto|styrelse|fullmäktige|nämnd|sektion|toimielin)\w*,?\s+\d{1,2}\.\d{1,2}\.\d{4}(?:\s*§\s*\d+)?$",
    re.I,
)
_CASE_LINE = re.compile(r"^(?:[A-ZÅÄÖ]{2,10}Dno-\d{4}-\d+|[A-ZÅÄÖ]{2,10}/\d+/[\d.]+/\d{4})$")
_CASE_LABEL = re.compile(r"^(?:diaarinumero|diarienummer|dnro)$", re.I)

DROP = "drop"
_PROPOSAL = re.compile(r"ehdotus|esitys|förslag", re.I)


def heading_type(heading: str) -> SectionType | str:
    h = heading.strip()
    if _DROP.search(h) and not _PROPOSAL.search(h):  # "Valmistelijan ehdotus" is a proposal
        return DROP
    for rx, kind in _HEADING_TYPES:
        if rx.search(h):
            return kind
    kind = classify_heading(h)
    return DROP if kind is None else kind


class _Piece:
    __slots__ = ("type", "heading", "text", "earlier")

    def __init__(self, type_: SectionType | str, heading: str | None, text: str, earlier: bool = False):
        self.type, self.heading, self.text, self.earlier = type_, heading, text, earlier


_DATE = re.compile(r"(\d{1,2})\.(\d{1,2})\.(\d{4})")
_INNER = (SectionType.background, SectionType.proposal, SectionType.decision, SectionType.deliberation)


def _same_day(marker: str, date: dt.date | None) -> bool:
    """A marker dated the meeting's own day heads the current handling (Lappi's Tweb pages)."""
    m = _DATE.search(marker)
    try:
        return bool(m and date and dt.date(int(m[3]), int(m[2]), int(m[1])) == date)
    except ValueError:
        return False


def _rescue(text: str, date: dt.date | None) -> list[_Piece]:
    """Sections a dropped heading swallowed: "Valmistelija" whose text goes on with "Asiaselostus"."""
    paras = text.split("\n\n")
    for i, para in enumerate(paras[1:], 1):
        if len(para) <= 40 and "\n" not in para and heading_type(para) in _INNER:
            return _split("", "\n\n".join(paras[i:]), date)[0]
    return []


def _split(heading: str, text: str, date: dt.date | None = None) -> tuple[list[_Piece], str | None]:
    """One Terveyshamsteri section → typed pieces, plus a case number it carried."""
    heading = " ".join(heading.split())
    if heading:
        if _EARLIER.match(heading) and not _same_day(heading, date):
            return [_Piece(SectionType.history, heading, text, earlier=True)], None
        kind = heading_type(heading)
        if kind == DROP:
            return _rescue(text, date), None
        return [_Piece(kind, heading, text)], None
    lines = text.strip().split("\n")
    first = lines[0].strip() if lines else ""
    rest = "\n".join(lines[1:]).strip()
    if _CASE_LABEL.match(first):
        case = next((ln.strip() for ln in lines[1:] if ln.strip()), None)
        return [], case
    if _CASE_LINE.match(first) and not rest:
        return [], first
    if _EARLIER.match(first):
        if _same_day(first, date):
            return (_split("", rest, date)[0] if rest else []), None
        return [_Piece(SectionType.history, first, rest, earlier=True)], None
    if 0 < len(first) <= 80 and not first.endswith((".", ",", ":")):
        kind = heading_type(first)
        if kind == SectionType.history:  # "Aikaisempi käsittely\n\nAluehallitus, 25.8.2025"
            label = rest.split("\n")[0].strip() if rest else ""
            if _EARLIER.match(label):
                return [_Piece(SectionType.history, label, rest[len(label) :].strip(), earlier=True)], None
            return [_Piece(SectionType.history, first, rest, earlier=True)], None
        if kind == DROP:
            return _rescue(text, date), None
        if kind != SectionType.other:
            return [_Piece(kind, first, rest)], None
    return [_Piece(SectionType.other, None, text.strip())], None


def convert_sections(
    th_sections: list[dict], date: dt.date | None = None
) -> tuple[list[Section], str | None]:
    """Typed sections in source order. An earlier handling ("Aikaisempi käsittely", "Aluehallitus,
    25.8.2025") and the sections after it up to and including its decision (and the deliberation
    right after it) become one `history` section; if no decision closes it, only the marker does."""
    pieces: list[_Piece] = []
    case = None
    for s in th_sections:
        got, c = _split(s.get("heading") or "", clean(s.get("text")), date)
        case = case or c
        pieces += [p for p in got if p.type != DROP and (p.text or p.earlier)]
    out: list[Section] = []
    i = 0
    while i < len(pieces):
        p = pieces[i]
        if not p.earlier:
            out.append(Section(type=p.type, heading=p.heading, text=p.text))
            i += 1
            continue
        end = None
        for j in range(i + 1, len(pieces)):
            if pieces[j].earlier:
                break
            if pieces[j].type == SectionType.decision:
                end = j
                while end + 1 < len(pieces) and pieces[end + 1].type == SectionType.deliberation:
                    end += 1
                break
        block = [p] + (pieces[i + 1 : end + 1] if end is not None else [])
        parts = [p.text] + [f"{q.heading}\n\n{q.text}" if q.heading else q.text for q in block[1:]]
        text = "\n\n".join(t for t in parts if t)
        if text:
            out.append(Section(type=SectionType.history, heading=p.heading, text=text))
        i = (end if end is not None else i) + 1
    return out, case


# -- votes ------------------------------------------------------------------------------------

_CHOICES = ("jaa", "ei", "tyhja", "poissa")


def convert_vote(ordinal: int, v: dict, url: str) -> VoteEvent:
    counts = Counts(**{c: int(v.get("counts", {}).get(c) or 0) for c in _CHOICES})
    names = v.get("names") or {}
    ballots = [
        Ballot(person_ref=PersonRef(raw=" ".join(n.split())), choice=Choice(c))
        for c in _CHOICES
        for n in names.get(c) or []
        if n.strip()
    ]
    # as kunta.validate compares them: absentees only when some are named
    compared = _CHOICES if names.get("poissa") else _CHOICES[:3]
    mismatch = bool(ballots) and any(len(names.get(c) or []) != getattr(counts, c) for c in compared)
    question = v.get("question") or {}
    return VoteEvent(
        ordinal=ordinal,
        jaa_label=one_line(question.get("jaa")),
        ei_label=one_line(question.get("ei")),
        counts=counts,
        ballots=ballots,
        result_text=one_line(v.get("context")) or None,
        source=VoteSource.pdf if url.lower().endswith(".pdf") else VoteSource.html,
        source_url=url,
        needs_review=mismatch,
        review_reason="names in the minutes do not add up to the counts" if mismatch else None,
    )


# -- items and meetings -----------------------------------------------------------------------


def _preparers(raw: str | None) -> list[str]:
    out = []
    for part in (raw or "").split(";"):
        name = part.split(",")[0].strip()
        if name and not re.search(r"[\d@]", name):
            out.append(" ".join(name.split()))
    return out


def own_handling(sections: list[Section]) -> list[Section]:
    """The sections of the meeting's own handling. Some sites (Etelä-Karjala's M-Files) print the
    earlier bodies' handlings above it, each ending in its own Päätös, without marking them: a vote
    told in the aluehallitus's Päätös is not the council's. The own handling is the one ending in the
    last Päätös. Only items that say so ("Aiempi käsittely: Aluehallitus §285"): elsewhere several
    Päätös parts can all be the meeting's own."""
    if not any(s.text.startswith("Aiempi käsittely") for s in sections):
        return sections
    ends = [i for i, s in enumerate(sections) if s.type == SectionType.decision]
    return sections[ends[-2] + 1 :] if len(ends) > 1 else sections


def convert_item(
    mid: str, ordinal: int, th: dict, stage: Stage, meeting_url: str, date: dt.date | None = None
) -> AgendaItem:
    url = th.get("source_url") or meeting_url
    final = stage == Stage.minutes
    title = " ".join((th.get("title") or "").split()) or f"Pykälä {th.get('number') or ordinal}"
    if contains_pii(title, title=True):
        title = one_line(title)
    sections, case = convert_sections(th.get("sections") or [], date)
    current = [s for s in sections if s.type != SectionType.history]
    texts = {s.text for s in sections}
    for field, kind, heading in (
        ("proposal", SectionType.proposal, "Ehdotus"),
        ("discussion", SectionType.deliberation, "Käsittely"),
        ("decision", SectionType.decision, "Päätös"),
    ):
        text = clean(th.get(field))
        if text and text not in texts and not any(s.type == kind for s in current):
            sections.append(Section(type=kind, heading=heading, text=text))
    statements = [s for s in sections if s.type in (SectionType.statement, SectionType.dissent)]
    sections = [s for s in sections if s.type not in (SectionType.statement, SectionType.dissent)]
    votes: list[VoteEvent] = []
    if final:
        votes = [convert_vote(i, v, url) for i, v in enumerate(th.get("votes") or [], 1)]
        # Kotihiiri's own reading of the minutes text (§7.7)
        text = [
            s.text
            for s in own_handling(sections)
            if s.type in (SectionType.deliberation, SectionType.decision)
        ]
        prose = votes_prose.parse(text, item_url=url) if text else []
        if not votes:
            votes = prose
        # Terveyshamsteri gives the counts; the text may also say what Jaa and Ei were and who voted
        # how. Taken only from a reading with the very same counts.
        for v, p in zip(votes, prose, strict=False):
            if v is not p and v.counts == p.counts and not (v.jaa_label or v.ei_label or v.ballots):
                v.jaa_label, v.ei_label, v.ballots = p.jaa_label, p.ei_label, p.ballots
    number = (th.get("number") or "").strip()
    source_ids = {"pdf": th["pdf_url"]} if th.get("pdf_url") else {}
    return AgendaItem(
        id=item_id(mid, ordinal),
        meeting_id=mid,
        ordinal=ordinal,
        pykala=int(number) if final and number.isdigit() else None,
        title=title,
        case_number=one_line(th.get("diary_number")) or case or None,
        presenter=one_line(th.get("presenter")) or None,
        preparers=_preparers(clean(th.get("preparer"))),
        sections=sections,
        votes=votes,
        statements=statements,
        attachments=[
            Attachment(title=one_line(a.get("title")) or "Liite", url=a["url"])
            for a in th.get("attachments") or []
            if a.get("url")
        ],
        source_url=url,
        source_ids=source_ids,
        content_sha256=content_sha256(title, *(s.text for s in sections + statements)),
    )


_TIME = re.compile(r"(\d{1,2})[:.](\d{2})")


def _times(raw: str | None) -> tuple[str | None, str | None]:
    found = [f"{int(h):02d}:{m}" for h, m in _TIME.findall(raw or "") if int(h) < 24 and int(m) < 60]
    return (found[0] if found else None), (found[1] if len(found) > 1 else None)


def surname_first(name: str) -> str:
    """ "Jari Andersson" → "Andersson Jari", the order Kotihiiri's adapters print attendance in."""
    tokens = name.split()
    return " ".join([tokens[-1], *tokens[:-1]]) if len(tokens) > 1 else name


def scan_names(src: Path, region: str) -> tuple[bool, set[str]]:
    """Two facts about a region's attendance lists:
    * whether they print "Etunimi Sukunimi": more names match an elected councillor's official name
      ("Sukunimi Etunimi") turned around than as they are;
    * the officials: names listed outside the members with a role somewhere. Terveyshamsteri lost
      the role column on a few pages and put everyone among the members; an official there is not
      made a member."""
    epath = src / "elections" / "2025" / f"{region}.json"
    official = (
        {p.get("official_name") for p in jsonio.read(epath).get("people", [])} if epath.exists() else set()
    )
    as_is = turned = 0
    officials: set[str] = set()
    for path in sorted((src / region / "meetings").glob("*/*.json")):
        for p in jsonio.read(path).get("participants") or []:
            name = " ".join((p.get("name") or "").split())
            as_is += name in official
            turned += surname_first(name) in official
            if p.get("group") == "other" and (p.get("role") or "").strip():
                officials.add(name)
    return turned > as_is, officials


def convert_meeting(
    region: str,
    body: Body,
    th: dict,
    first_last: bool = False,
    officials: frozenset[str] | set[str] = frozenset(),
) -> MeetingFile:
    date = dt.date.fromisoformat(th["date"])
    suffix = re.search(r"-(\d+)$", th["id"].rsplit("/", 1)[-1][10:])
    mid = meeting_id(body.id, date, int(suffix.group(1)) if suffix else 1)
    stage = Stage.minutes if th.get("stage", "").startswith("minutes") else Stage(th["stage"])
    url = th["source_url"]
    items = [convert_item(mid, i, it, stage, url, date) for i, it in enumerate(th.get("items") or [], 1)]
    attendance = []
    if stage == Stage.minutes:
        for p in th.get("participants") or []:
            name = " ".join((p.get("name") or "").split())
            if not name or (name.isupper() and " " in name):  # a list heading ("PAIKALLA OLLEET …")
                continue
            role = " ".join((p.get("role") or "").split())
            if is_youth_role(role):  # no children's data on the site
                continue
            if not role and p.get("group") == "member" and name not in officials:
                role = "jäsen"  # listed among the members, role not printed
            if first_last:
                name = surname_first(name)
            attendance.append(
                Attendance(person_ref=PersonRef(raw=name), role_text=role, present=p.get("group") != "absent")
            )
    start, end = _times(th.get("time"))
    source_ids = {"import": MARK}
    if th.get("pdf_url"):
        source_ids["pdf"] = th["pdf_url"]
    meeting = Meeting(
        id=mid,
        body_id=body.id,
        date=date,
        start_time=start,
        end_time=end,
        location=one_line(th.get("place")) or None,
        stage=stage,
        source_url=url,
        source_ids=source_ids,
        minutes_pdf_url=th.get("pdf_url") if stage == Stage.minutes else None,
        attendance=attendance,
        items=[it.id for it in items],
    )
    return MeetingFile(meeting=meeting, items=items)


# -- bodies -----------------------------------------------------------------------------------


def body_included(region: str, name: str, th_type: str, cfg: dict) -> bool:
    slug = slugify(name)
    flag = overrides(region).get(slug, {}).get("included")
    if flag is not None:
        return bool(flag)
    lname = name.lower()
    if th_type == "advisory":  # influence bodies (§1)
        return False
    if any(re.search(p, lname) for p in TH_EXCLUDE_BODIES + list(cfg.get("exclude_bodies") or [])):
        return False
    if cfg.get("lang", "fi") != "sv" and _SWEDISH_DUPLICATE.search(name):
        return False
    return default_included(name, region)


def convert_body(region: str, th: dict, cfg: dict) -> Body:
    name = " ".join(th["name"].split())
    kind = th.get("type") if th.get("type") in _KINDS else guess_kind(name)
    return Body(
        id=f"{region}/{slugify(name)}",
        city=region,
        name_fi=name,
        kind=BodyKind(kind),
        source_ids={"import": MARK, **({"url": th["url"]} if th.get("url") else {})},
        included=body_included(region, name, th.get("type", ""), cfg),
    )


# -- region -----------------------------------------------------------------------------------


def import_region(src: Path, out: Path, region: str, cfg: dict) -> dict[str, Any]:
    stats: Counter[str] = Counter()
    th_bodies = jsonio.read(src / region / "bodies.json") if (src / region / "bodies.json").exists() else []
    bodies = {b["id"]: convert_body(region, b, cfg) for b in th_bodies}
    since = dt.date.fromisoformat(str(cfg.get("since") or "2025-06-01"))
    written: set[str] = set()
    seen: dict[str, list[dt.date]] = {}
    first_last, officials = scan_names(src, region)
    for path in sorted((src / region / "meetings").glob("*/*.json")):
        th = jsonio.read(path)
        body = bodies.get(th["body_id"])
        if body is None:  # a body missing from bodies.json
            body = bodies[th["body_id"]] = convert_body(
                region, {"id": th["body_id"], "name": th.get("body_name") or th["body_id"]}, cfg
            )
        if not body.included or dt.date.fromisoformat(th["date"]) < since:
            stats["skipped"] += 1
            continue
        mf = convert_meeting(region, body, th, first_last, officials)
        if mf.meeting.id in written:
            stats["duplicate"] += 1
            continue
        written.add(mf.meeting.id)
        seen.setdefault(body.id, []).append(mf.meeting.date)
        target = out / meeting_file_path(mf.meeting.id)
        if target.exists() and jsonio.read(target)["meeting"].get("source_ids", {}).get("import") != MARK:
            stats["kept_crawled"] += 1
            continue
        stats["files_changed"] += jsonio.write(target, mf)
        stats["meetings"] += 1
        stats["items"] += len(mf.items)
        for it in mf.items:
            stats["votes"] += len(it.votes)
            stats["ballots"] += sum(len(v.ballots) for v in it.votes)
        stats["attendance"] += len(mf.meeting.attendance)
    _link_renamed(bodies, seen)
    # bodies.json: the crawler's entries (no import mark) win, ours fill in the rest
    bpath = out / region / "bodies.json"
    merged = {b.id: b.model_dump(mode="json", exclude_none=True) for b in bodies.values()}
    if bpath.exists():
        merged.update(
            {b["id"]: b for b in jsonio.read(bpath) if b.get("source_ids", {}).get("import") != MARK}
        )
    jsonio.write(bpath, [merged[k] for k in sorted(merged)])
    stats["dropped_duplicates"] = len(prune_imported(region, out))
    stats["bodies"] = sum(1 for b in merged.values() if b.get("included", True))
    # election data for `kunta people`
    epath = src / "elections" / "2025" / f"{region}.json"
    cache = aluevaalit.cache_path(out, region)
    if epath.exists() and region in aluevaalit.TABLES and not _complete(cache):
        jsonio.write(cache, aluevaalit.from_terveyshamsteri(region, jsonio.read(epath)))
    stats["names_turned"] = int(first_last)
    return dict(stats)


def _link_renamed(bodies: dict[str, Body], seen: dict[str, list[dt.date]]) -> None:
    """Lappi's move to a new host renamed "Lapin hyvinvointialueen aluevaltuusto" to "Aluevaltuusto":
    the body that stopped meeting before the other began gets `successor` (§5.1)."""
    keys = {b.id: k for k, b in bodies.items()}
    for a in list(bodies.values()):
        for b in list(bodies.values()):
            short, long_ = a.name_fi.lower(), b.name_fi.lower()
            if a is b or not (long_.endswith(" " + short) and "hyvinvointialueen " in long_):
                continue
            if not (seen.get(a.id) and seen.get(b.id)):
                continue
            old, new = (a, b) if max(seen[a.id]) < min(seen[b.id]) else (b, a)
            if max(seen[old.id]) < min(seen[new.id]):
                last = max(seen[old.id])
                bodies[keys[old.id]] = old.model_copy(update={"successor": new.id, "active_to": last})


def _complete(path: Path) -> bool:
    """A cache fetched from Statistics Finland (all candidates) is better than Terveyshamsteri's."""
    return path.exists() and bool(jsonio.read(path).get("complete"))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--src", type=Path, default=Path("/home/user/th-data"))
    ap.add_argument("--out", type=Path, default=Path("data"))
    ap.add_argument("--regions", default="", help="comma-separated region ids; default all")
    ap.add_argument("--no-people", action="store_true", help="skip people.json")
    args = ap.parse_args(argv)
    regions = load_regions()
    wanted = [r for r in args.regions.split(",") if r] or list(regions)
    unknown = [r for r in wanted if r not in regions]
    if unknown:
        ap.error(f"not in config/regions.yaml: {', '.join(unknown)}")
    from kunta.region_people import run

    for region in wanted:
        s = import_region(args.src, args.out, region, regions[region])
        line = (
            f"{region}: bodies={s.get('bodies', 0)} meetings={s.get('meetings', 0)} "
            f"items={s.get('items', 0)} "
            f"votes={s.get('votes', 0)} ballots={s.get('ballots', 0)} attendance={s.get('attendance', 0)} "
            f"skipped={s.get('skipped', 0)} kept_crawled={s.get('kept_crawled', 0)} "
            f"changed={s.get('files_changed', 0)} names_turned={s.get('names_turned', 0)}"
        )
        if not args.no_people:
            r, _ = run(region, args.out)
            line += (
                f" persons={r.persons} elected_in_minutes={r.elected_in_minutes}/{r.elected}"
                f" deputies_in_minutes={r.deputies_in_minutes}/{r.deputies}"
            )
        print(line, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
