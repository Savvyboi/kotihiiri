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
from .config import DATA_DIR, load_place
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
    r"\b(?:alue)?(?:valtuusto|ryhmä)?aloit(?:e|teen|teeseen|eeseen|teesta|teessa|teessaan|teet|teiden|teisiin)?\b",
    re.I,
)
# Bureaucratic tails on titles: "(Kv-asia)", "(Pöydälle 8.6.2026)", "(Palautettu 13.5.2024)".
_TAIL_NOTE = re.compile(
    r"\s*\((?:kv|kh|kh-kv)(?:-asia)?\)|\s*\((?:pöydälle|palautettu|jatkokäsittely|yhteis)[^)]*\)", re.I
)
_V_PREFIX = re.compile(r"^V\s+\d{1,2}\.\d{1,2}\.\d{4},?\s*")
_OTHERS = (
    re.compile(
        r"(\d+)\s+muu(?:ta|n|lle|t)?\s+(?:aloitteen\s+allekirjoittanee\w*\s+)?(?:kaupungin|alue)?(?:vara)?valtuutet",
        re.I,
    ),
    re.compile(r"\bsekä\s+(\d+)\s+(?:kaupungin|alue)?valtuutet", re.I),
    re.compile(r"allekirjoittanee\w*\s+(\d+)\s+muu", re.I),
)
_GROUP_ADJ = {"vihreän": "Vihreä", "vihreiden": "Vihreiden"}
# The words that start a council group's name: a party, in any case form or abbreviation.
_PARTY_WORD = re.compile(
    r"(?:keskust|kokoomu|vasemmisto|vasemmist|sdp|sd\b|sd:n|sosiaalidem|sosialidem|demar|perussuom|ps\b|"
    r"kristilli|kd\b|kd:n|kd-|vihre|vihr\b|rkp|ruotsalai|svenska|liike|vapauden|sitoutumat|kesk\b|kok\b|"
    r"vas\b|suomen|yhteis|kansallis|kansanpuolu|liberaali|piraatt|kokoomus-|kunnallis)",
    re.I,
)
# Party abbreviations before the word: "Hanna Holma, kesk valtuustoryhmän puolesta" (Pirkanmaa).
_GROUP_ABBR = {
    "kesk": "Keskustan",
    "kok": "Kokoomuksen",
    "vas": "Vasemmistoliiton",
    "sd": "SDP:n",
    "sdp": "SDP:n",
    "ps": "Perussuomalaisten",
    "kd": "Kristillisdemokraattien",
    "vihr": "Vihreä",
    "rkp": "RKP:n",
}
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

# --- wellbeing services counties (PLAN.md §23.5) ----------------------------------------------------
# Regional councils file aluevaltuustoaloitteet the same way, but every county words its minutes
# differently. These rules apply to places of kind `region` only, so the six cities' output stays.

# Residents' and members' initiatives (hyvinvointialuealoite, jäsenaloite), questions to the board,
# and the yearly reports and summaries of open initiatives.
_SKIP_REGION = re.compile(
    r"hyvinvointialuealoit|jäsenaloit|jäsenen aloit|toimenpidealoit|asukasaloit|kaavoitusaloit|"
    r"kysymy|ry:n aloite|saamelaiskäräj|neuvoston aloit|raportti|raportoint|käsittelemättä|keskeneräi|"
    r"selonteko|tilannekatsaus|vastaamatta|tehdyt toimenpiteet|tarkastuslautakunnan arvio|koonti|"
    r"aloitteita koskeva|aloitteiden käsittely|aloitteet\s+(?:vuo|\d{4}|\d{1,2}/\d{4})|"
    r"aloitteisiin|aloitteet\s+-|tehdyt aloitteet",
    re.I,
)
# The council's list of initiatives left at a meeting, as the counties title it.
_LIST_REGION = re.compile(
    r"^(?:hyvinvointialueen\s+)?(?:alue)?valtuutettujen\s+(?:(?:alue)?valtuusto)?aloitteet$|"
    r"^(?:saapuneet|uudet)\s+(?:(?:alue)?valtuusto)?aloitteet$|"
    r"^(?:alue)?valtuustoaloitteet(?:\s+ja muut asiat)?"
    r"(?:\s+\d{1,2}\.\d{1,2}\.\d{4})?$|^aloitteet$|muut asiat\s*/\s*aloitteet$|"
    r"kysymyksiä, aloitteita|aloitteita, kysymyksiä",
    re.I,
)
# Lines of a list item that explain the rules rather than name an initiative.
_BOILERPLATE = re.compile(
    r"hallint\w*säänn|oikeus tehdä|sähköisesti|lähetekeskustelu|on lähetettävä|lähetettävä aluehall|"
    r"liitetään pöytäkirjaan|^liite\s*\d|poistui|saapui kokoukseen|^merkittiin|merkitsi\w* .*tiedoksi|"
    r"päätti lähettää|talousarvio\w* aloitteet|annetaan puheenjohtajalle|kokouskutsussa",
    re.I,
)
_INITIAL_NAME = re.compile(r"(?<![\w.])([A-ZÅÄÖ])\.?\s*([A-ZÅÄÖ][a-zåäöéü]+(?:-[A-ZÅÄÖ][a-zåäöéü]+)?)\b")
_NUMBERED = re.compile(r"^(?:(?:\d{1,3}[.)]|[-–•])\s*)+")
# Total signers, author included: "ja yhteensä 31 aluevaltuutetun", "allekirjoittanut 41 aluevaltuutettua".
_TOTAL = (
    re.compile(r"\byhteensä\s+(\d+)\s+(?:alue)?valtuutet", re.I),
    re.compile(r"\ballekirjoittanut\s+(\d+)\s+(?:alue)?valtuutet", re.I),
)
_OTHERS_REGION = re.compile(
    r"\bja\s+(\d+)\s+(?:muun\s+)?(?:alue)?valtuutetun\b|\b(\d+)\s+muuta\s+allekirjoitta", re.I
)
# The sentence of a county's item text that introduces the initiative.
_LEAD_REGION = re.compile(
    r"[^\n.]*?(?:valtuutet\w*|valtuustoryhm\w*)[^\n]*?(?:valtuustoaloit\w*|aloit\w*|esittä\w*|jättä\w*)[^\n]*",
    re.I,
)
# A sentence on who filed the initiative, the authors after the word: "… jätettiin … valtuustoaloite
# … (Keskustan aluevaltuustoryhmä ja allekirjoittaneet)".
_LEAD_FILED = re.compile(r"[^\n]*?(?:jätet\w*|jätti\w*|tehnyt|tekemä\w*)[^\n]*?aloit[^\n]*", re.I)
_MAKER = re.compile(
    r"aloitteen\s+(?:tekijä|tekijät|tekijänä\s+oli|jättäjä|jättäjät|jätti)\s*:?\s*([^\n]{3,300})", re.I
)
_SIGNED = re.compile(r"(?:aloitteen\s+)?(?:ovat\s+)?allekirjoittaneet\s*:?\s*([^\n]+)", re.I)
# Bureaucratic tails on county titles: "(lisäpykälä)", ", annettu AV 3.11.2025 § 57",
# ", hyte-lautakunta 7.10.2026", case numbers, ", liitteenä;".
_TAIL_REGION = re.compile(
    r"\s*\((?:lisäpykälä|päätös korvattu)[^)]*\)?|,?\s*annettu\s+AV\b.*$|"
    r",\s*(?:alue)?valtuustoaloitteen lähettäminen valmisteltavaksi$|"
    r",\s*[\w-]*(?:lautakunta|hallitus|valtuusto)\s+\d{1,2}\.\d{1,2}\.\d{4}$|"
    r",?\s*\d{1,2}\.\d{1,2}\.\d{4}(?:\s*§\s*\d+)?$|,?\s*[A-ZÄÖ]{3,}[/-]\d+[/-]\d{4}$|"
    r"[.,;]?\s*(?:liitteenä|\(liite\s*\d+\))[;.]?(?:\s+ja)?$|\s*[-–]\s*vastine$|,?\s*ja\s+(?:viisi|\d+)\s+muuta.*$|"
    r"\s*\+\s*muut allekirj.*$|\s*\(\d+\)$|:\s*esittelijä poisti asian.*$",
    re.I,
)
_TOPIC_HEAD_REGION = re.compile(
    r"^(?:[-–:,]\s*|\d{1,2}\.\d{1,2}\.\d{4}\s*[-–,:]?\s*|(?:alue)?(?:valtuusto)?aloite\b\s*[:,;-]?\s*|"
    r"tehtyyn\s+|koskien\s+|lähettäminen\s+valmisteltavaksi\s*[,:]?\s*)+",
    re.I,
)
# A separator before the authors that follow a topic: "Topic, Name, group", "Topic / Name", "Topic - Name".
_TAIL_SEP = re.compile(r"\s*(?:,|/|;|\s[-–]\s|\()\s*")
# Party names as authors: "Vasemmistoliiton valtuustoaloite", "SDP:n ja Vasemmistoliiton valtuustoaloitteen".
_PARTY_AUTHORS = re.compile(r"^(?:[A-ZÅÄÖ][\w:-]*n)(?:\s*(?:,|ja)\s*[A-ZÅÄÖ][\w:-]*n)*$")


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

    def find_initials(self, text: str) -> list[Member]:
        """Members printed as an initial and a surname: "Å Stenbacka", "P.Karppi", "S. Ala-Heikkilä"
        (Pohjanmaa). A surname alone, or one that several members with that initial share, is no match."""
        out: list[Member] = []
        for m in _INITIAL_NAME.finditer(text):
            initial, sur = m.group(1).casefold(), m.group(2).casefold()
            cands = [mem for mem in self.by_surname.get(sur, []) if any(f[:1] == initial for f in mem.firsts)]
            if len({c.person_id for c in cands}) == 1 and cands[0] not in out:
                out.append(cands[0])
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
    signers: list[Member] = field(default_factory=list)  # all signers, where the minutes list them


def _group_name(prefix: str, word: str = "valtuustoryhmä") -> str:
    words = prefix.split()
    if words and words[-1].casefold() in _GROUP_ADJ:
        words[-1] = _GROUP_ADJ[words[-1].casefold()]
    elif words and words[-1].casefold().strip(".") in _GROUP_ABBR:
        words[-1] = _GROUP_ABBR[words[-1].casefold().strip(".")]
    elif words and words[-1].endswith("isen"):
        words[-1] = words[-1][:-4] + "inen"
    if words and words[-1].endswith("-"):  # "RKP-valtuustoryhmä"
        name = " ".join(words[:-1] + [words[-1] + word])
    else:
        name = " ".join(words + [word])
    return name[:1].upper() + name[1:]


def groups_in(text: str) -> list[str]:
    """Council groups named as authors: "Vasemmistoliiton valtuustoryhmän", "Kokoomuksen ja RKP:n
    Tampereen valtuustoryhmä". A councillor named before the group ("Olli Kohosen ja Vasemmiston
    valtuustoryhmä") is left out of its name."""
    out: list[str] = []
    for m in re.finditer(r"((?:\w+-)?)(alue)?valtuustoryhm", text, re.I):
        words = [w.lstrip("(/") for w in text[: m.start()].split()] + ([m.group(1)] if m.group(1) else [])
        word = "aluevaltuustoryhmä" if m.group(2) else "valtuustoryhmä"
        take: list[str] = []
        while words:
            w = words[-1]
            if take and w.endswith(","):  # "Linda Lähdeniemi, keskustan valtuustoryhmä"
                break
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
        # Start at the first party word: drops a name or place before it ("Hanna Holma Keskustan",
        # "Kymenlaakson Vihreiden") and skips words that are no party ("käsittelyn jälkeen
        # valtuustoryhmällä", "Tämän valtuustoryhmän").
        start = next((i for i, w in enumerate(take) if _PARTY_WORD.match(w)), None)
        if start is None:
            continue
        take = take[start:]
        if not take or take[-1] == "ja":
            continue
        g = _group_name(" ".join(take), word)
        if g not in out:
            out.append(g)
    return out


_INTRO = {
    "Vastaus",
    "Aluevaltuutettu",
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


def _clean_tails_region(text: str) -> str:
    prev = None
    while prev != text:
        prev, text = text, _TAIL_REGION.sub("", text).strip(" ,;")
    return text


def split_title_region(title: str, roster: Roster) -> tuple[str, str]:
    """(author part, topic) of a county's initiative title or list entry. Besides the cities' forms:
    "Names: Topic" (Etelä-Savo, Pohjois-Pohjanmaa, Satakunta), "Valtuustoaloite: Topic, Name, group"
    and "Topic / Name" with the authors after the topic (Pirkanmaa, Lappi, Pohjanmaa), quoted topics
    (Etelä-Savo, Vantaa-Kerava), and dated or numbered prefixes and tails (Päijät-Häme, Keski-Pohjanmaa)."""
    t = _clean_tails_region(_NUMBERED.sub("", collapse_ws(nfc(title))))
    # "Valtuustoaloite - Topic / Name": the dash after the word is not Tampere's dash before authors.
    t = re.sub(r"^(?:alue)?valtuusto(?:aloite|laoite)\s*[-–:_]\s*", "", t, flags=re.I)
    colon = re.match(r"^(.{3,600}?):\s+(\S.*)$", t)
    quoted = re.search(_INITIATIVE_WORD.pattern + r"\s*:?\s*[„\"“”]([^\"“”„]{4,300})[”\"“]", t, re.I)
    if (
        colon
        and not _INITIATIVE_WORD.fullmatch(colon.group(1).strip())
        and (roster.find(colon.group(1)[:40]) or groups_in(colon.group(1)[:60]))
    ):  # the prefix starts with the authors, not a topic that ends with them
        author, topic = colon.group(1), colon.group(2)
    elif quoted:
        author, topic = (t[: quoted.start()] + " " + t[quoted.end() :]).strip(), quoted.group(1)
    else:
        author, topic = split_title(t)
        if not topic and author:  # "Topic, Group, valtuustoaloite"
            author, topic = "", author
    prev = None
    while prev != topic:
        prev = topic
        topic = _clean_tails_region(_TOPIC_HEAD_REGION.sub("", topic).strip(" \"”“'"))
    if not roster.find(author) and not groups_in(author):
        for sep in _TAIL_SEP.finditer(topic):
            tail, head = topic[sep.start() :], topic[sep.end() :]
            if sep.start() >= 8 and (
                roster.find(head[:40]) or groups_in(head[:70]) or roster.find_initials(head[:40])
            ):
                author, topic = (author + " " + tail).strip(), topic[: sep.start()]
                break
    topic = topic.strip(" .,;:-–")
    return author.strip(" :,;"), (topic[:1].upper() + topic[1:]) if topic else ""


def others_in_region(text: str) -> int | None:
    n = others_in(text)
    if n is not None:
        return n
    for rx in _TOTAL:
        m = rx.search(text)
        if m and int(m.group(1)) > 1:
            return int(m.group(1)) - 1
    m = _OTHERS_REGION.search(text)
    return int(m.group(1) or m.group(2)) if m else None


def _lead_region(text: str, roster: Roster) -> str:
    m = _MAKER.search(text)
    if m:  # "Aloitteen tekijä: Tommi Lepojärvi ym." (Lappi)
        return "Aloitteen tekijä: " + m.group(1)
    leads = [
        m.group(0)[:400]
        for rx in (_LEAD_REGION, _LEAD_FILED)
        for m in rx.finditer(text[:4000])
        if not _BOILERPLATE.search(m.group(0))
    ]
    # The first sentence that names someone: "… jätettiin liitteenä oleva valtuustoaloite …
    # (Keskustan aluevaltuustoryhmä ja allekirjoittaneet)" (Keski-Suomi).
    return next((t for t in leads if roster.find(t) or groups_in(t)), leads[0] if leads else "")


def signers_in_text(text: str, roster: Roster) -> list[Member]:
    """Councillors listed as signers in a county's item text: "Aloitteen ovat allekirjoittaneet A, B
    ja C" (Kanta-Häme), or a line of names alone at the start (Kymenlaakso)."""
    m = _SIGNED.search(text)
    if m:
        found = roster.find(m.group(1))
        if len(found) >= 2:
            return found
    for line in text.splitlines()[:6]:
        found = roster.find(line)
        if len(found) >= 3 and len(line) < 45 * len(found) + 40:
            return found
    return []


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
    region: bool = False,
) -> Mention | None:
    author_part, topic = split_title_region(title, roster) if region else split_title(title)
    if len(topic) < 4:
        return None
    after_title = r"(?:valtuutettu|varavaltuutettu|valtuutettujen|jäsen)"
    if region:
        after_title = r"(?:aluevaltuutettu|valtuutettu|varavaltuutettu|valtuutettujen|jäsen)"
    count = others_in_region if region else others_in
    authors = roster.find(author_part, surname_only_after=after_title)
    if region and not authors:
        authors = roster.find_initials(author_part)
    groups = groups_in(author_part)
    others = count(author_part) if region else others_in(author_part)
    if region and others is None:
        others = count(title)
    if not authors and not groups:
        lead = _lead(lead_text)
        if region and not (roster.find(lead) or groups_in(lead)):
            lead = _lead_region(lead_text, roster)
        authors = roster.find(lead, surname_only_after=after_title)
        groups = groups_in(lead)
        if others is None:
            others = count(lead)
        if authors or groups or (region and lead.startswith("Aloitteen tekijä")):
            author_part = lead
    elif others is None:
        others = count(_lead(lead_text))
    signers: list[Member] = []
    if region:
        if not authors and not groups and _PARTY_AUTHORS.match(author_part.strip()):
            # "Vasemmistoliiton valtuustoaloitteen …" (Keski-Pohjanmaa): the party's council group.
            parts = [p.strip() for p in re.split(r",|\bja\b", author_part) if p.strip()]
            if all(_PARTY_WORD.match(p) for p in parts):
                groups = [_group_name(p) for p in parts]
        if not authors and not groups:
            # The initiative attached to the item, titled after its author (Satakunta, Pirkanmaa).
            for a in item.get("attachments", []):
                if _INITIATIVE_WORD.search(a.get("title", "")) and not re.search(
                    r"vastau|vastine|lausun", a.get("title", ""), re.I
                ):
                    authors = roster.find(a["title"].replace("_", " "))
                    if authors:
                        author_part = a["title"]
                        break
        signers = signers_in_text(lead_text, roster)
        if signers and not authors and not groups:
            authors = signers[:1]
        if signers and others is None:
            others = len(signers) - 1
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
        signers=signers if len(signers) >= 2 else [],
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


def list_entries_region(text: str) -> Iterator[tuple[str, str | None]]:
    """(entry, date if the list says) for a county council's list of initiatives left at a meeting.
    One initiative per line or numbered paragraph; lines that explain the rules are skipped, and a
    line of several "Aloite …" entries (Pohjanmaa) is split. Whether an entry names its authors is
    checked by the caller against the roster."""
    date: str | None = None
    for raw in text.splitlines():
        pieces = re.split(r"(?<=[.:;])\s+(?=(?:alue|valtuusto)*aloite\b)", raw.strip(), flags=re.I)
        carry = ""
        for i, ln in enumerate(pieces):
            ln = (carry + " " + ln).strip()
            carry = ""
            if not ln or len(ln) > 600 or _BOILERPLATE.search(ln):
                continue
            if ln.endswith(":") and i + 1 < len(pieces) and not _LIST_HEADER.search(ln):
                # The authors before "Aloite …" on the same line: "Sanna Laine (sd.), Mika Flöjt
                # (vihr.): Aloite …", "Mimmi Launiala jätti … seuraavan valtuustoaloitteen: Aloite …".
                carry = ln
                continue
            if ln.endswith(":") or _LIST_HEADER.search(ln):
                d = _DATE_FI.search(ln)
                if d:
                    date = f"{d.group(3)}-{int(d.group(2)):02d}-{int(d.group(1)):02d}"
                continue
            yield ln, date


# --- one city ----------------------------------------------------------------------------------------


def _meeting_files(city: str, data_dir: Path) -> list[Path]:
    return sorted((data_dir / city / "meetings").glob("*/*.json"))


def _kind_region(title: str, item: dict[str, Any], kind_of_body: str | None, council: bool) -> str:
    """How a county item handles an initiative. The council's own items are either the filing
    ("lähetetään aluehallituksen valmisteltavaksi", often decided as "Hyväksyi.") or the answer; the
    board's "Vastaus …" items are its proposed answer to the council, not the answer itself."""
    low = title.lower()
    answer_title = low.startswith(("vastaus", "vastine", "vastauksen")) or " vastine " in f" {low} "
    proposal = "\n".join(
        sec.get("text", "") for sec in item.get("sections", []) if sec.get("type") in ("proposal", "decision")
    )
    if council:
        if answer_title or re.search(
            r"vastau\w*\s+tiedoksi|loppuun|(?:annetun|antaman)\s+vastauksen|hyväksy\w*\s+vastauksen",
            proposal,
            re.I,
        ):
            return "answer"
        return "filed"
    if kind_of_body == "board":
        # Some counties' boards answer an initiative themselves (Lappi), or report the answer to the
        # council only in a yearly list of initiatives (Kainuu's koontiluettelo): that is the answer.
        if answer_title and (
            re.search(r"koontiluettelo", proposal, re.I)
            or not re.search(
                r"valtuustolle|valtuuston\s+(?:käsitel|hyväksy)|esittää\s+aluevaltuust", proposal, re.I
            )
        ):
            return "board_answer"
        return "board"
    if answer_title and re.search(r"loppuun käsitel", proposal, re.I):
        return "answer"
    return "statement"


def mentions(city: str, roster: Roster, data_dir: Path = DATA_DIR, *, region: bool = False) -> list[Mention]:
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
            is_list = body_id == council and (
                _LIST.search(title) or (region and _LIST_REGION.search(_clean_tails_region(title)))
            )
            if region and re.search(r"poisti asian esityslistalta", title, re.I):
                continue  # taken off the agenda: not handled at this meeting
            if (
                region
                and not is_list
                and (_SKIP_REGION.search(title) or _LIST_REGION.search(_clean_tails_region(title)))
            ):
                continue  # a summary of open initiatives on the board's list, not one initiative
            if is_list:
                entries = list_entries_region(text) if region else list_entries(text)
                for entry, filed_on in entries:
                    if _SKIP.search(entry) or (region and _SKIP_REGION.search(entry)):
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
                        region=region,
                    )
                    if m is not None and region and not (m.authors or m.groups):
                        m = None  # a line of the item's text that is not an initiative
                    if m is not None:
                        m.attachments = []
                        out.append(m)
                continue
            if not _SINGLE.search(title):
                continue
            decision = _decision_text(item)
            if region:
                kind = _kind_region(title, item, kind_of_body, body_id == council)
            elif body_id == council:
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
                region=region,
            )
            if m is None:
                continue
            if kind == "board" and _ANSWERED.search(decision) and not _TO_COUNCIL.search(decision):
                m.kind = "board_answer"
            out.append(m)
    return out


# Party words to one id each, so spellings of one party's group share a key and two parties never do.
# Generic words ("Suomen", "yhteis-", "kansallis-") are left out on purpose.
_PARTY_CANON = [
    (re.compile(p, re.I), c)
    for p, c in [
        (r"keskust|kesk\b", "kesk"),
        (r"kokoomu|kok\b", "kok"),
        (r"vasemmist|vas\b", "vas"),
        (r"sdp|sd\b|sd:n|sosiaalidem|sosialidem|demar", "sdp"),
        (r"perussuom|ps\b", "ps"),
        (r"kristilli|kd\b|kd:n|kd-", "kd"),
        (r"vihre|vihr\b", "vihr"),
        (r"rkp|ruotsalai|svenska|kansanpuolu", "rkp"),
        (r"liike", "liik"),
        (r"vapauden", "vapaus"),
        (r"sitoutumat", "sit"),
        (r"liberaali", "lib"),
        (r"piraatt", "pir"),
    ]
]


def _group_key(group: str) -> str:
    """The party word of a group's name, so "Vihreä aluevaltuustoryhmä" and "Satakunnan Vihreiden
    aluevaltuustoryhmä", or "Keskustan" and "Suomen Keskustan", are the same group."""
    words = re.sub(r"(?:alue)?valtuustoryhmä$", "", group, flags=re.I).split()
    # The party word, not the last word: "Vasemmistoliiton Tampereen valtuustoryhmä" and
    # "Kokoomuksen ja RKP:n Tampereen valtuustoryhmä" must not share the key "tampe".
    party = sorted({c for w in words for pat, c in _PARTY_CANON if pat.match(w)})
    if party:
        return "+".join(party)
    return words[-1].casefold()[:5] if words else group.casefold()


def _compatible(a: Mention, b: Mention) -> bool:
    ia, ib = {m.person_id for m in a.authors}, {m.person_id for m in b.authors}
    if ia and ib and not ia & ib:
        return False
    ga, gb = {_group_key(g) for g in a.groups}, {_group_key(g) for g in b.groups}
    return not (ga and gb and not ga & gb and not ia & ib)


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
    # One name per group, the longest spelling seen ("Ruotsalaisen kansanpuolueen" over
    # "Kansanpuolueen" when a statement printed the first word in lower case).
    by_key: dict[str, str] = {}
    for m in ms:
        for g in m.groups:
            k = _group_key(g)
            if k not in by_key or len(g) > len(by_key[k]):
                by_key[k] = g
    groups = list(by_key.values())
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
    listed = next((m for m in ms if m.signers), None)
    if listed is not None:
        # Signers printed in the minutes themselves (some counties); a document's list wins.
        rec["minutes_signers"] = [{"name": a.name, "person_id": a.person_id} for a in listed.signers]
        rec["minutes_signers_source"] = listed.source_url
    if not authors and not groups:
        # Names the roster does not know (a deputy who never attended), as the minutes print them.
        texts = [m.author_text for m in [pick, *ms]]
        rec["author_text"] = next((t for t in texts if re.search(r"valtuut|ym\.|tekijä", t, re.I)), "")
    rec["id"] = f"{city}/{ms[0].date[:4]}-{slugify(pick.topic)[:60].strip('-')}"
    return {k: v for k, v in rec.items() if v not in (None, "", [])}


def is_region(city: str) -> bool:
    place = load_place(city)
    return bool(place and place.is_region)


def build_city(city: str, data_dir: Path = DATA_DIR, *, region: bool | None = None) -> dict[str, Any]:
    roster = Roster.load(city, data_dir)
    region = is_region(city) if region is None else region
    ms = mentions(city, roster, data_dir, region=region)
    records = [build_record(city, c) for c in cluster(ms)]
    for r in records:
        apply_signers(r)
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
    if rec.get("minutes_signers"):
        rec["signers"] = rec["minutes_signers"]
        if rec.get("minutes_signers_source"):
            rec["signers_source"] = rec["minutes_signers_source"]
        else:
            rec.pop("signers_source", None)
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
