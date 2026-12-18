"""Council initiatives (valtuustoaloitteet) of the six cities: who made each one, how many councillors
signed it, and where it has been handled since (PLAN.md §21).

Everything here is read from minutes the weekly crawl has already stored, so this makes no requests.
A council initiative shows up in several places, never with an id that ties them together:

- the list of initiatives left at a council meeting ("Kokouksessa jätetyt aloitteet", Oulu's
  "Valtuustoaloitteet", or one item per initiative in Turku and Vantaa);
- statements from committees, the city board's answer, and the council's own item when it takes
  note of the answer, each titled after the initiative ("Vastaus Minna Räsäsen ja 38 muun valtuutetun
  aloitteeseen …", "Valtuustoaloite … – Saana Kuusipalo ym.", "Valtuutettu Otso Kivekkään aloite …").

Each mention is reduced to a topic (the initiative's own title), the councillors it names as authors
(matched against the city's roster by first name and surname, the surname in any case form), council
groups it names, and the number of other signers. Mentions with the same topic and no conflicting
authors are joined into one initiative. Full signer lists are only in the initiative documents
attached to some items; `signers.py` adds them where those are text.

Output: data/{city}/council_initiatives.json, deterministic (§2.2 rule 10).
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from rapidfuzz import fuzz

from . import jsonio
from .config import DATA_DIR
from .ids import slugify
from .roster import council_body_id
from .text import collapse_ws, nfc

SIX = ("helsinki", "espoo", "tampere", "vantaa", "oulu", "turku")

# Initiatives by others than councillors, and summaries of many initiatives at once.
_SKIP = re.compile(
    r"kuntalais|nuor(?:ten|en|ison|isoval|ille)|vammaisneuv|vanhusneuv|eläkeläis|vaikuttajatoimielim|"
    r"yhteenveto|luettelo|vireillä olev|talousarvioaloit|raha-asia|aloittamis|aloituspaik",
    re.I,
)
# One initiative named in an item title.
_SINGLE = re.compile(
    r"valtuustoaloit|ryhmäaloit|valtuutet\w*\b.*\baloit|\bmuun valtuutetun\b|^jäsen\b.*\baloit", re.I
)
# An item that lists the initiatives left at a meeting.
_LIST = re.compile(r"jätety[tn]?\b.*aloitteet|^valtuustoaloitteet$|aloitteet ja kysymykset$", re.I)
_INITIATIVE_WORD = re.compile(
    r"\b(?:valtuusto|ryhmä)?aloit(?:e|teen|teeseen|teesta|teessa|teessaan|teet|teiden|teisiin)?\b", re.I
)
# Bureaucratic tails on titles: "(Kv-asia)", "(Pöydälle 8.6.2026)", "(Palautettu 13.5.2024)".
_TAIL_NOTE = re.compile(
    r"\s*\((?:kv|kh|kh-kv)(?:-asia)?\)|\s*\((?:pöydälle|palautettu|jatkokäsittely|yhteis)[^)]*\)", re.I
)
_V_PREFIX = re.compile(r"^V\s+\d{1,2}\.\d{1,2}\.\d{4},?\s*")
_OTHERS = (
    re.compile(
        r"(\d+)\s+muu(?:ta|n|lle|t)?\s+(?:aloitteen\s+allekirjoittanee\w*\s+)?(?:kaupungin)?(?:vara)?valtuutet",
        re.I,
    ),
    re.compile(r"\bsekä\s+(\d+)\s+(?:kaupungin)?valtuutet", re.I),
    re.compile(r"allekirjoittanee\w*\s+(\d+)\s+muu", re.I),
)
_GROUP_ADJ = {"vihreän": "Vihreä", "vihreiden": "Vihreiden"}
# The sentence of an item's text that names the authors.
_LEAD = re.compile(
    r"[^\n.]*?(?:valtuutet\w*|valtuustoryhm\w*)[^\n]*?"
    r"(?:\d+\s+muu|ym\.|muut allekirjoitt|allekirjoittanee|jättä|jätti|esittä|aloitteessa|aloitteeseen|"
    r"aloitteesta)[^\n]*",
    re.I,
)
# Where the authors of a lead sentence end.
_LEAD_END = re.compile(
    r"\b(?:ja\s+\d+|sekä\s+\d+|\d+\s+muu|ym\.|ja muut|ja aloitteen|ovat|on jättä|jättivät|esittä|"
    r"aloit\w*|valtuustoaloit\w*)",
    re.I,
)
_TOPIC_LEAD = re.compile(
    r"^(?:kaupunginhallitukselle\s+)?(?:koskien\s+|joka koskee\s+)?(?:talousarvion valmistelua\s*[:,]\s*)?",
    re.I,
)
_LIST_HEADER = re.compile(
    r"kokouksessa .*(?:jätetty|jätettiin)|seuraavat (?:valtuusto)?aloitteet|^\w+ (?:ryhmä)?aloitteet$", re.I
)
_LIST_LINE = re.compile(
    r"(?i:valtuutettu|varavaltuutettu|valtuustoaloite)|[A-ZÅÄÖ][\w-]+\s.*\b(?:ryhmä)?aloite\s"
)
_ANSWERED = re.compile(r"loppuun käsitellyksi", re.I)
_TO_COUNCIL = re.compile(r"valtuustolle", re.I)
_SENT_ON = re.compile(r"valmist\w*vaksi|lähett\w+ (?:valtuusto)?aloitte", re.I)
_DATE_FI = re.compile(r"(\d{1,2})\.(\d{1,2})\.(\d{4})")
_WORD = re.compile(r"[A-Za-zÅÄÖåäöÀ-ÿ][\wÀ-ÿ'’:-]*")
_STOP = {
    "valtuustoaloite",
    "aloite",
    "koskien",
    "kaupunginhallitukselle",
    "selvittämiseksi",
    "selvittämisestä",
    "ja",
    "sekä",
    "tai",
    "että",
    "on",
    "the",
    "x",
}


# --- names -----------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Member:
    person_id: str
    name: str
    first: str  # casefolded first given name
    firsts: tuple[str, ...]  # casefolded given names
    surname: str  # casefolded


def _surname_matches(token: str, surname: str) -> int:
    """How well a printed word stands for the surname in some case form: Kivekäs → Kivekkään,
    Muttilainen → Muttilaisen, Vanhanen → Vanhaselle, Aalto → Aallon. 0 is no match; longer shared
    beginnings score higher."""
    t = token.casefold().rstrip(":'’")
    if t == surname:
        return 100
    stem = max(2 if len(surname) <= 4 else 3, len(surname) - 3)  # Mäki → Mäen
    if len(t) > len(surname) + (2 if len(surname) <= 4 else 5) or len(t) < stem or t[:stem] != surname[:stem]:
        return 0
    n = 0
    while n < min(len(t), len(surname)) and t[n] == surname[n]:
        n += 1
    return n


class Roster:
    """The council members and deputies of one city, for finding names in initiative texts."""

    def __init__(self, members: Iterable[Member]):
        self.members = sorted(members, key=lambda m: m.person_id)
        self.by_first: dict[str, list[Member]] = {}
        self.by_surname: dict[str, list[Member]] = {}
        for m in self.members:
            for f in m.firsts:
                self.by_first.setdefault(f, []).append(m)
            self.by_surname.setdefault(m.surname, []).append(m)

    @classmethod
    def load(cls, city: str, data_dir: Path = DATA_DIR) -> Roster:
        path = data_dir / city / "people.json"
        if not path.exists():
            return cls([])
        people = jsonio.read(path)
        council = council_body_id(city, data_dir)
        in_council = {m["person_id"] for m in people.get("memberships", []) if m.get("body_id") == council}
        out = []
        for p in people.get("persons", []):
            elected = (p.get("election") or {}).get("result") in ("elected", "deputy")
            if p["id"] not in in_council and not elected:
                continue
            sort = p.get("sort_name") or p["name"]
            parts = sort.split()
            name_parts = p["name"].split()
            # sort_name is "Surname Given names"; the display name ends with the surname.
            n_sur = max(1, len(name_parts) - (len(parts) - 1)) if len(parts) == len(name_parts) else 1
            surname = " ".join(parts[:n_sur])
            firsts = tuple(x.casefold() for x in parts[n_sur:]) or (name_parts[0].casefold(),)
            if " " in surname:  # "af Hällström": match by its last word
                surname = surname.split()[-1]
            out.append(Member(p["id"], p["name"], firsts[0], firsts, surname.casefold()))
        return cls(out)

    def find(self, text: str, *, surname_only_after: str | None = None) -> list[Member]:
        """Members named in `text`, in the order they appear: "Etunimi Sukunimen" (any case form of
        the surname) or "Sukunimi Etunimi". With `surname_only_after` (a regex), a lone surname right
        after it ("valtuutettu Takatalon") counts too when exactly one member has it."""
        words = [(m.start(), m.group()) for m in _WORD.finditer(text)]
        found: list[tuple[int, Member]] = []
        used: set[int] = set()
        for i in range(len(words) - 1):
            a, b = words[i][1], words[i + 1][1]
            hit = self._pair(a, b)
            if hit is not None and i not in used:
                found.append((words[i][0], hit))
                used.update((i, i + 1))
        if surname_only_after:
            for m in re.finditer(surname_only_after + r"\s+(" + _WORD.pattern + ")", text, re.I):
                pos = m.start(1)
                if any(p <= pos <= p + 40 for p, _ in found):
                    continue
                cands = [
                    mem
                    for sur, mems in self.by_surname.items()
                    if _surname_matches(m.group(1), sur) >= max(4, len(sur) - 2)
                    for mem in mems
                ]
                if len(cands) == 1:
                    found.append((pos, cands[0]))
        out: list[Member] = []
        for _, m in sorted(found, key=lambda x: x[0]):
            if m not in out:
                out.append(m)
        return out

    def _pair(self, a: str, b: str) -> Member | None:
        best: list[tuple[int, Member]] = []
        # Given name, then the surname in any case.
        for m in self.by_first.get(a.casefold(), []):
            score = _surname_matches(b, m.surname)
            if score:
                best.append((score, m))
        # Surname, then the given name ("Saarentaus Elina", as Espoo lists them).
        for m in self.by_first.get(b.casefold().rstrip(":"), []):
            if a.casefold() == m.surname:
                best.append((100, m))
        if not best:
            return None
        best.sort(key=lambda x: (-x[0], x[1].person_id))
        if len(best) > 1 and best[0][0] == best[1][0] and best[0][1] != best[1][1]:
            return None
        return best[0][1]


# --- parsing one mention ---------------------------------------------------------------------------


@dataclass
class Mention:
    item_id: str
    body_id: str
    date: str
    kind: str  # filed | statement | board | answer
    stage: str
    topic: str
    authors: list[Member] = field(default_factory=list)
    groups: list[str] = field(default_factory=list)
    others: int | None = None
    author_text: str = ""
    source_url: str | None = None
    attachments: list[dict[str, str]] = field(default_factory=list)


def _group_name(prefix: str) -> str:
    words = prefix.split()
    if words and words[-1].casefold() in _GROUP_ADJ:
        words[-1] = _GROUP_ADJ[words[-1].casefold()]
    elif words and words[-1].endswith("isen"):
        words[-1] = words[-1][:-4] + "inen"
    name = " ".join(words + ["valtuustoryhmä"])
    return name[:1].upper() + name[1:]


def groups_in(text: str) -> list[str]:
    """Council groups named as authors: "Vasemmistoliiton valtuustoryhmän", "Kokoomuksen ja RKP:n
    Tampereen valtuustoryhmä". A councillor named before the group ("Olli Kohosen ja Vasemmiston
    valtuustoryhmä") is left out of its name."""
    out: list[str] = []
    for m in re.finditer(r"valtuustoryhm", text, re.I):
        words = text[: m.start()].split()
        take: list[str] = []
        while words:
            w = words[-1]
            if not take or w[:1].isupper() or (w == "ja" and len(words) > 1 and words[-2][:1].isupper()):
                take.insert(0, words.pop())
                if len(take) >= 5:
                    break
            else:
                break
        while take and take[0] in _INTRO:
            take.pop(0)
        if "ja" in take:
            i = take.index("ja")
            if i >= 2:  # a person's name before "ja"
                take = take[i + 1 :]
        while take and take[0] in _INTRO:
            take.pop(0)
        if not take or take[-1] == "ja":
            continue
        g = _group_name(" ".join(take))
        if g not in out:
            out.append(g)
    return out


_INTRO = {
    "Vastaus",
    "Valtuutettu",
    "Varavaltuutettu",
    "Oulun",
    "Tampereen",
    "Vantaan",
    "Espoon",
    "Turun",
    "Ryhmäaloite:",
    "-",
    "–",
    "Ryhmäaloite",
}


def others_in(text: str) -> int | None:
    for rx in _OTHERS:
        m = rx.search(text)
        if m:
            return int(m.group(1))
    return None


def split_title(title: str) -> tuple[str, str]:
    """(author part, topic) of an initiative's title as printed in an item title or a list entry."""
    t = collapse_ws(nfc(title))
    t = _V_PREFIX.sub("", t)
    t = _TAIL_NOTE.sub("", t).strip()
    author = ""
    # Espoo's lists: "Valtuustoaloite … (Saarentaus Elina, Hopsu Inka)".
    m = re.search(r"\s*\(([^()]{3,160})\)$", t)
    if m and not re.search(r"\d", m.group(1)):
        author, t = m.group(1), t[: m.start()].strip()
    # Tampere: "Valtuustoaloite … – Saana Kuusipalo ym." (the last dash before a name).
    m = re.search(r"\s[–-]\s+([^–]{3,200})$", t)
    if (
        m
        and re.match(r"^valtuustoaloit", t, re.I)
        and ("ym." in m.group(1) or "valtuustoryhm" in m.group(1) or len(m.group(1).split()) <= 8)
    ):
        author, t = (author + " " + m.group(1)).strip(), t[: m.start()].strip()
    m = _INITIATIVE_WORD.search(t)
    if m and not t[: m.start()].strip():  # "Ryhmäaloite: X:n ja 7 muun valtuutetun aloite …"
        later = _INITIATIVE_WORD.search(t, m.end())
        if later and t[m.end() : later.start()].strip(" :"):
            t = t[m.end() :].strip(" :")
            m = _INITIATIVE_WORD.search(t)
    if m:
        before, after = t[: m.start()], t[m.end() :]
        author = (before + " " + author).strip()
        after = re.sub(r"^[\s:,;]+", "", after)
        after = _TOPIC_LEAD.sub("", after)
        t = after.strip(" :,;")
    t = t.strip(" \"”“'")
    return author.strip(" :,;"), (t[:1].upper() + t[1:]) if t else ""


def topic_key(topic: str) -> str:
    words = [w.casefold() for w in re.findall(r"[\wÀ-ÿ]+", topic)]
    return " ".join(w for w in words if w not in _STOP and len(w) > 1)


def _lead(text: str) -> str:
    """The author names at the start of the sentence that introduces the initiative."""
    m = _LEAD.search(text)
    if not m:
        return ""
    sent = m.group(0)
    end = _LEAD_END.search(sent)
    # Keep the count ("ja 24 muuta valtuutettua") with the names.
    tail = sent[end.start() : end.start() + 80] if end else ""
    return (sent[: end.start()] if end else sent) + (" " + tail if tail else "")


def _item_text(item: dict[str, Any]) -> str:
    return "\n".join(s.get("text", "") for s in item.get("sections", []))


def _decision_text(item: dict[str, Any]) -> str:
    return "\n".join(s.get("text", "") for s in item.get("sections", []) if s.get("type") == "decision")


def _mention(
    roster: Roster,
    *,
    title: str,
    lead_text: str,
    item: dict[str, Any],
    body_id: str,
    date: str,
    kind: str,
    stage: str,
) -> Mention | None:
    author_part, topic = split_title(title)
    if len(topic) < 4:
        return None
    after_title = r"(?:valtuutettu|varavaltuutettu|valtuutettujen|jäsen)"
    authors = roster.find(author_part, surname_only_after=after_title)
    groups = groups_in(author_part)
    others = others_in(author_part)
    if not authors and not groups:
        lead = _lead(lead_text)
        authors = roster.find(lead, surname_only_after=after_title)
        groups = groups_in(lead)
        if others is None:
            others = others_in(lead)
        if authors or groups:
            author_part = lead
    elif others is None:
        others = others_in(_lead(lead_text))
    atts = [
        {"title": collapse_ws(a["title"]), "url": a["url"]}
        for a in item.get("attachments", [])
        if a.get("url")
        and re.search(r"aloite\b|aloite[^t]|aloitteen\b", a.get("title", ""), re.I)
        and not re.search(r"yhteenveto|vastaus|lausun", a.get("title", ""), re.I)
    ]
    return Mention(
        item_id=item["id"],
        body_id=body_id,
        date=date,
        kind=kind,
        stage=stage,
        topic=topic,
        authors=authors,
        groups=groups,
        others=others,
        author_text=collapse_ws(author_part)[:200],
        source_url=item.get("source_url"),
        attachments=atts,
    )


def list_entries(text: str) -> Iterator[tuple[str, str | None]]:
    """(entry, date it was left if the list says) for each initiative in a list item's text. Bullets
    may wrap over several lines (Oulu); unbulleted lists have one initiative per line."""
    lines = [ln.strip() for ln in text.splitlines()]
    bullet = re.compile(r"^[-–•]\s*")
    bulleted = sum(bool(bullet.match(ln)) for ln in lines) >= 1
    date: str | None = None
    cur: list[str] = []

    def flush() -> Iterator[tuple[str, str | None]]:
        if cur:
            entry = collapse_ws(" ".join(cur))
            if _INITIATIVE_WORD.search(entry) or re.search(r"aloit", entry, re.I):
                yield entry, date
            cur.clear()

    for ln in lines:
        if not ln:
            yield from flush()
            continue
        header = _LIST_HEADER.search(ln)
        if header:
            yield from flush()
            d = _DATE_FI.search(ln)
            if d:
                date = f"{d.group(3)}-{int(d.group(2)):02d}-{int(d.group(1)):02d}"
            continue
        if bulleted:
            if bullet.match(ln):
                rest = bullet.sub("", ln)
                # "- Toimintamallin pilotointi" goes on with the previous entry's title.
                goes_on = cur and not re.search(r"aloit|valtuut|ryhmä", rest, re.I) and not rest.endswith(":")
                if not goes_on:
                    yield from flush()
                cur.append(rest)
            elif cur:
                cur.append(ln)
        else:
            yield from flush()
            if _LIST_LINE.match(ln):
                cur.append(ln)
                yield from flush()
    yield from flush()


# --- one city ----------------------------------------------------------------------------------------


def _meeting_files(city: str, data_dir: Path) -> list[Path]:
    return sorted((data_dir / city / "meetings").glob("*/*.json"))


def mentions(city: str, roster: Roster, data_dir: Path = DATA_DIR) -> list[Mention]:
    council = council_body_id(city, data_dir)
    bodies = {b["id"]: b for b in jsonio.read(data_dir / city / "bodies.json")}
    out: list[Mention] = []
    for path in _meeting_files(city, data_dir):
        mf = jsonio.read(path)
        meeting = mf["meeting"]
        body_id = meeting["body_id"]
        kind_of_body = bodies.get(body_id, {}).get("kind")
        if kind_of_body == "council" and body_id != council:
            continue  # youth and pensioners' councils, Vantaa's Swedish twin
        stage = meeting.get("stage") or "minutes"
        for item in mf["items"]:
            title = collapse_ws(item.get("title", ""))
            if _SKIP.search(title):
                continue
            text = _item_text(item)
            if body_id == council and _LIST.search(title):
                for entry, filed_on in list_entries(text):
                    if _SKIP.search(entry):
                        continue
                    m = _mention(
                        roster,
                        title=entry,
                        lead_text="",
                        item=item,
                        body_id=body_id,
                        date=filed_on or meeting["date"],
                        kind="filed",
                        stage=stage,
                    )
                    if m is not None:
                        m.attachments = []
                        out.append(m)
                continue
            if not _SINGLE.search(title):
                continue
            decision = _decision_text(item)
            if body_id == council:
                answer = (
                    not title.lower().startswith(("valtuutettu", "varavaltuutettu"))
                    or "vastaus" in title.lower()
                )
                answered = re.search(r"vastau|tiedoksi|loppuun", decision, re.I)
                filed = _SENT_ON.search(decision) and not answered
                kind = "filed" if filed or (not answer and not decision) else "answer"
            elif re.match(r"^vastaus\b|^\S+(?:\s\S+){0,5}n vastaus\b", title, re.I):
                kind = "answer"
            elif kind_of_body == "board":
                kind = "board"
            else:
                kind = "statement"
            m = _mention(
                roster,
                title=title,
                lead_text=text,
                item=item,
                body_id=body_id,
                date=meeting["date"],
                kind=kind,
                stage=stage,
            )
            if m is None:
                continue
            if kind == "board" and _ANSWERED.search(decision) and not _TO_COUNCIL.search(decision):
                m.kind = "board_answer"
            out.append(m)
    return out


def _compatible(a: Mention, b: Mention) -> bool:
    ia, ib = {m.person_id for m in a.authors}, {m.person_id for m in b.authors}
    if ia and ib and not ia & ib:
        return False
    return not (a.groups and b.groups and not set(a.groups) & set(b.groups) and not ia & ib)


def _same_topic(ka: str, kb: str) -> bool:
    if not ka or not kb:
        return False
    if ka == kb:
        return True
    short, long_ = sorted((len(ka), len(kb)))
    if fuzz.token_sort_ratio(ka, kb) >= 88:
        return True
    return short / long_ >= 0.55 and fuzz.token_set_ratio(ka, kb) >= 95


def cluster(ms: list[Mention]) -> list[list[Mention]]:
    parent = list(range(len(ms)))

    def root(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    keys = [topic_key(m.topic) for m in ms]
    for i in range(len(ms)):
        for j in range(i + 1, len(ms)):
            if _same_topic(keys[i], keys[j]) and _compatible(ms[i], ms[j]):
                ri, rj = root(i), root(j)
                if ri != rj:
                    parent[max(ri, rj)] = min(ri, rj)
    groups: dict[int, list[Mention]] = {}
    for i, m in enumerate(ms):
        groups.setdefault(root(i), []).append(m)
    return list(groups.values())


_KIND_ORDER = {"filed": 0, "statement": 1, "board": 2, "board_answer": 3, "answer": 4}


def build_record(city: str, ms: list[Mention]) -> dict[str, Any]:
    ms = sorted(ms, key=lambda m: (m.date, _KIND_ORDER[m.kind], m.item_id))
    # The title as the list of filed initiatives or the council printed it, else the first one seen.
    pick = next((m for m in ms if m.kind == "filed"), None) or next(
        (m for m in ms if m.kind == "answer"), ms[0]
    )
    authors: list[Member] = []
    for m in ms:
        for a in m.authors:
            if a not in authors:
                authors.append(a)
    groups: list[str] = []
    for m in ms:
        for g in m.groups:
            if g not in groups:
                groups.append(g)
    counts = [m.others for m in ms if m.others is not None]
    events = []
    seen: set[str] = set()
    for m in ms:
        key = f"{m.item_id}|{m.kind}"
        if key in seen:
            continue
        seen.add(key)
        ev = {"date": m.date, "body_id": m.body_id, "item_id": m.item_id, "kind": m.kind}
        if m.stage != "minutes":
            ev["stage"] = m.stage
        events.append(ev)
    final = [e for e in events if e.get("stage") is None and e["kind"] in ("answer", "board_answer")]
    filed = next((m.date for m in ms if m.kind == "filed"), None)
    attachments: list[dict[str, str]] = []
    for m in ms:
        for a in m.attachments:
            if a not in attachments:
                attachments.append(a)
    rec: dict[str, Any] = {
        "title": pick.topic,
        "authors": [{"name": a.name, "person_id": a.person_id} for a in authors],
        "groups": groups,
        "others": max(counts) if counts else None,
        "filed": filed,
        "first_seen": ms[0].date,
        "status": "answered"
        if final
        else ("in_progress" if any(e["kind"] != "filed" for e in events) else "filed"),
        "answered": final[-1]["date"] if final else None,
        "events": events,
        "documents": attachments[:4],
    }
    if not authors and not groups:
        # Names the roster does not know (a deputy who never attended), as the minutes print them.
        texts = [m.author_text for m in [pick, *ms]]
        rec["author_text"] = next((t for t in texts if re.search(r"valtuut|ym\.", t, re.I)), "")
    rec["id"] = f"{city}/{ms[0].date[:4]}-{slugify(pick.topic)[:60].strip('-')}"
    return {k: v for k, v in rec.items() if v not in (None, "", [])}


def build_city(city: str, data_dir: Path = DATA_DIR) -> dict[str, Any]:
    roster = Roster.load(city, data_dir)
    ms = mentions(city, roster, data_dir)
    records = [build_record(city, c) for c in cluster(ms)]
    # Unique, stable ids: a second initiative with the same topic and year gets a suffix.
    records.sort(key=lambda r: (r["id"], r["first_seen"], r["events"][0]["item_id"]))
    seen: dict[str, int] = {}
    for r in records:
        n = seen.get(r["id"], 0)
        seen[r["id"]] = n + 1
        if n:
            r["id"] = f"{r['id']}-{n + 1}"
    records.sort(key=lambda r: (r.get("filed") or r["first_seen"], r["id"]), reverse=True)
    return {"city": city, "initiatives": records}


def merge_signers(new: dict[str, Any], old: dict[str, Any] | None) -> dict[str, Any]:
    """Carry signer lists read from initiative documents (`signers.py`) over to a rebuilt file."""
    if not old:
        return new
    kept = {
        d["url"]: d
        for r in old.get("initiatives", [])
        for d in r.get("documents", [])
        if "signers" in d or "signers_checked" in d
    }
    for r in new["initiatives"]:
        for i, d in enumerate(r.get("documents", [])):
            if d["url"] in kept:
                r["documents"][i] = {**kept[d["url"]], "title": d["title"]}
        apply_signers(r)
    return new


def apply_signers(rec: dict[str, Any]) -> None:
    """The initiative's `signers` from the first of its documents that listed any."""
    for d in rec.get("documents", []):
        if d.get("signers"):
            rec["signers"] = d["signers"]
            rec["signers_source"] = d["url"]
            return
    rec.pop("signers", None)
    rec.pop("signers_source", None)


def run(cities: Iterable[str], data_dir: Path = DATA_DIR) -> dict[str, tuple[int, bool]]:
    out: dict[str, tuple[int, bool]] = {}
    for city in cities:
        if not (data_dir / city / "meetings").exists():
            continue
        path = data_dir / city / "council_initiatives.json"
        old = jsonio.read(path) if path.exists() else None
        data = merge_signers(build_city(city, data_dir), old)
        out[city] = (len(data["initiatives"]), jsonio.write(path, data))
    return out
