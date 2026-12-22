"""AI briefs of meetings, agenda items and votes (PLAN.md §20).

A free language model on OpenRouter reads each meeting's minutes and writes, in Finnish, Swedish and
English (one request returns all three, so the languages can't drift apart):

- a 70–200 word summary of the meeting and up to four highlights;
- a one-to-two sentence brief per substantive agenda item;
- one sentence per vote saying what Jaa and Ei meant and which side won.

Every text is stored as {lang: text}; `lang` on the entry is the minutes' own language, which the site
falls back to when a translation is missing.

Storage keeps the site's file count flat: one file per municipality and year,
`data/{city}/briefs/{yyyy}.json`, keyed by meeting id. Each entry records the hash of what the model
read (`input_sha256`), so a run only sends meetings that are new or whose minutes changed, and the
site hides an item brief whose item has changed since (`sha`). Model output is never regenerated
for unchanged input, which keeps the data deterministic run to run (§2.2 rule 10).

Free models are rate limited (OpenRouter: 20 requests a minute; 50 a day, or 1,000 a day once the
account has bought at least $10 of credits; Savvas's runs use 475 a day), so one request covers a
whole meeting, procedural items (opening, quorum, minute checkers) are never sent, and a run stops at
`max_requests` or at the first daily-limit answer and picks up where it left off next time. A request
takes a minute or two, so a few run at once (`workers`), still spaced to the per-minute limit.
Newest meetings of the six cities go first.

The key comes from the OPENROUTER_API_KEY environment variable and is never written anywhere.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import logging
import os
import re
import threading
import time
from collections.abc import Callable, Iterable
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx

from . import jsonio
from .config import DATA_DIR, CityConfig, load_cities, load_places
from .text import collapse_ws, is_confidential, strip_pii

log = logging.getLogger("kunta.briefs")

API_URL = "https://openrouter.ai/api/v1/chat/completions"
MODELS_URL = "https://openrouter.ai/api/v1/models"
# Tried in order: OpenRouter falls through to the next one when a model is down or rate limited.
# Free model ids change; `kunta briefs --list-models` prints the current free ones. Only `:free` models
# are accepted, so a paid model is never billed by mistake (Savvas, 2026-11-27).
DEFAULT_MODELS = ("nvidia/nemotron-3.5-super-vl:free",)
# 3: fi/sv/en in one answer, stricter rules on names and who decided (2026-11-27)
# 4: formalities left out, no "what it means" claims of the model's own, official place names (same day)
# 6: readability: lead with the main decision, short paragraphs and sentences, no "kokoontui"
#    openers or noted-for-information filler; digest points get a headline (Savvas, 2026-12-15)
# 7: wellbeing services counties get their own wording and official sv/en names (PLAN.md §23.5)
# 8: proposers by "First Last" from people.json, inflected on the surname; Jaa/Ei spelled out
#    (site audit 2026-12-22: "Yrttiaho Johannesin", "Ja tarkoitti")
PROMPT_VERSION = 8
# The prompt is not part of input_sha256 from v5 on: briefs written with an earlier prompt are kept
# and only new or changed meetings get the new one (Savvas, 2026-11-30).
INPUT_VERSION = 4
LANGS = ("fi", "sv", "en")
DAILY_REQUESTS = 475  # Savvas, 2026-11-27 (was 700 earlier that day)
WORKERS = 4

# Characters of source text per request and per part of an item. Finnish runs about 3 characters a
# token, so a full request stays near 15k tokens: far inside free models' context, and few enough
# requests that the six cities' backlog since 2025 is about 2,800 requests.
CHUNK_CHARS = 30_000
# Three languages per item triple the answer, so fewer items per request than the source size allows.
CHUNK_ITEMS = 10  # 15 cut answers short on the first Actions run (2026-11-27)
ITEM_PART_CHARS = 1_800
MOTION_CHARS = 400
# Output limits; longer answers are cut at a sentence.
# Meeting summaries and the city digest: about 70–200 words (Savvas, 2026-11-27), asked for in the
# prompt; Finnish averages about 8 characters a word with spaces, so this cap only stops run-ons.
SUMMARY_CHARS = 1_800
MIN_WORDS = 70  # a shorter summary of a meeting with two or more items is asked for once more
HIGHLIGHT_CHARS = 220
BRIEF_CHARS = 420
VOTE_CHARS = 320
MAX_HIGHLIGHTS = 4

# Opening formalities. Case forms vary ("Kokouksen laillisuuden ja päätösvaltaisuuden toteaminen",
# Helsinki and Espoo), and a body name can come first ("Konsernijaoston pöytäkirjan tarkastaminen").
# Swedish bodies have their own titles ("Konstaterande av sammanträdets laglighet och beslutsförhet").
_PROCEDURAL = re.compile(
    r"^\s*(?:kokouksen\s+(?:avaaminen|avaus|laillisuu|päätösvaltaisuu|järjestäytyminen)|"
    r"laillisuu(?:s|den)\s+ja\s+päätösvaltaisuu|läsnäolo|nimenhuuto|(?:[\w-]+\s+)?pöytäkirjan\s+tarkast|pöytäkirjantarkast|"
    r"työjärjestyksen|esityslistan\s+hyväksy|asioiden\s+käsittelyjärjestys|ilmoitusasiat|tiedoksi\s+merkittävät|"
    r"tiedoksi\s+saatetut|kokouksen\s+päättäminen|"
    r"(?:konstaterande\s+av\s+)?(?:mötets|sammanträdets)\s+(?:öppnande|laglighet|arbetsordning)|"
    r"laglighet\s+och\s+besluts?förhet|protokolljusterar|val\s+av\s+protokolljusterare|"
    r"justering\s+(?:och\s+framläggande\s+)?av\s+protokoll|anmälningsärenden|meddelanden\s*$|"
    r"ärenden\s+som\s+antecknas\s+för\s+kännedom|närvaro)",
    re.IGNORECASE,
)


# The same formalities in the wellbeing services counties' minutes (PLAN.md §23), whole titles only,
# with an optional date ("Tiedoksiantoasiat 9.12.2026"): a body's name before "kokouksen", committees'
# "muistio" for minutes, notices under many spellings, the next meeting's date, Pirkanmaa's
# "Ei julkinen" placeholder, Vakka-Suomi style "Vakiopykälät". Counted on the 2,327 imported county
# meetings on 2026-12-21; "Muut asiat" stays, as it often carries a decision.
_PROCEDURAL_WHOLE = re.compile(
    r"^\s*(?:(?:[\w-]+\s+)?kokouksen\s+(?:avaus|avaaminen|työjärjestyksen\s+hyväksyminen.*|"
    r"pöytäkirjantarkastajat|pöytäkirjan\s*tarkastajien\s+valinta|päättäminen)|"
    r"läsnäolijoiden,?\s+laillisuuden\s+ja\s+päätösvaltaisuuden\s+toteaminen|"
    r"(?:valiokunta)?muistion\s+tarkast(?:us|aminen)|"
    r"tiedoksi|tiedoksi\s*(?:saatettavat|annettavat|saatetut|merkittävät)\s+asiat|tiedoksi(?:anto|saatettavat|annettavat)\s*asiat|"
    r"seuraava\s+kokous|seuraavat\s+kokoukset|seuraavan\s+kokouksen\s+(?:ajankohta|valmistelu)|"
    r"muut\s+asiat\s+ja\s+kokouksen\s+päättäminen|vakiopykälät.*|ei\s+julkinen|"
    r"godkännande\s+av\s+arbetsordning(?:en)?.*|utseende\s+av\s+protokolljusterare|"
    r"avslutande\s+av\s+sammanträdet|nästa\s+möte)"
    r"(?:\s+\d{1,2}\.\d{1,2}\.\d{4})?\s*$",
    re.IGNORECASE,
)


def is_procedural(title: str) -> bool:
    return bool(_PROCEDURAL.match(title) or _PROCEDURAL_WHOLE.match(title)) or is_confidential(title)


# ---------------------------------------------------------------------------------------------- input


def _clip(text: str, limit: int) -> str:
    text = collapse_ws(text)
    if len(text) <= limit:
        return text
    cut = text[:limit]
    dot = cut.rfind(". ")
    return (cut[: dot + 1] if dot > limit * 0.6 else cut.rstrip()) + " […]"


def _section(item: dict[str, Any], *types: str) -> str:
    return "\n".join(s["text"] for s in item.get("sections", []) if s.get("type") in types)


def item_block(item: dict[str, Any]) -> str:
    """What the model reads about one agenda item."""
    lines = [f"### Asia {item['ordinal']}: {item['title']}"]
    decision = _section(item, "decision") or item.get("decision_summary") or ""
    proposal = _section(item, "proposal")
    background = _section(item, "background", "deliberation", "other")
    if decision:
        lines.append("Päätös: " + _clip(decision, ITEM_PART_CHARS))
    if proposal and proposal != decision:
        lines.append("Päätösehdotus: " + _clip(proposal, ITEM_PART_CHARS))
    if background:
        lines.append("Perustelut: " + _clip(background, ITEM_PART_CHARS))
    for m in item.get("motions", []):
        who = m.get("proposer_ref", {}).get("raw", "")
        outcome = f" ({m['outcome']})" if m.get("outcome") else ""
        text = _clip(m.get("text", ""), MOTION_CHARS)
        lines.append(f"Ehdotus ({m.get('kind', 'other')}, {who}){outcome}: {text}")
    for v in item.get("votes", []):
        c = v.get("counts", {})
        lines.append(
            f"Äänestys {v['ordinal']}: Jaa = {_clip(v.get('jaa_label') or '-', 300)}; "
            f"Ei = {_clip(v.get('ei_label') or '-', 300)}; tulos jaa {c.get('jaa', 0)}, ei {c.get('ei', 0)}, "
            f"tyhjä {c.get('tyhja', 0)}, poissa {c.get('poissa', 0)}"
            + (f"; {_clip(v['result_text'], 200)}" if v.get("result_text") else "")
        )
    return "\n".join(lines)


def substantive_items(file: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        i for i in file["items"] if i.get("status", "active") != "tombstone" and not is_procedural(i["title"])
    ]


def input_sha256(file: dict[str, Any]) -> str:
    """Changes when anything the model would read changes (and when the prompt changes)."""
    h = hashlib.sha256(f"v{INPUT_VERSION}\x00{file['meeting'].get('stage', '')}".encode())
    for i in substantive_items(file):
        h.update(f"\x00{i['ordinal']}:{i.get('content_sha256', '')}:{len(i.get('votes', []))}".encode())
    return h.hexdigest()


def chunks(items: list[dict[str, Any]], limit: int | None = None) -> list[list[dict[str, Any]]]:
    limit = limit or CHUNK_CHARS
    out: list[list[dict[str, Any]]] = []
    size = 0
    for it in items:
        n = len(item_block(it))
        if out and size + n <= limit and len(out[-1]) < CHUNK_ITEMS:
            out[-1].append(it)
            size += n
        else:
            out.append([it])
            size = n
    return out


# --------------------------------------------------------------------------------------------- prompt

SYSTEM = """Olet kunnallispolitiikkaa seuraavan kansalaispalvelun toimittaja. Kirjoitat lyhyitä, \
selkeitä ja puolueettomia tiivistelmiä kuntien ja hyvinvointialueiden toimielinten pöytäkirjoista \
tavalliselle lukijalle.

Oikeellisuus ennen kaikkea:
- Kerro vain se, mikä lähteessä lukee. Älä arvaa, älä lisää taustatietoa äläkä arvioi päätöksiä. \
Jos jokin ei käy lähteestä ilmi, jätä se pois.
- Nimeä asiat. Kirjoita yhtiöiden, yhdistysten, hankkeiden, paikkojen, katujen, alueiden ja \
asemakaavojen nimet ja numerot sellaisina kuin ne lähteessä lukevat. Älä koskaan kirjoita \
"yksi yhtiö", "eräs hanke" tai "tietty alue", jos lähteessä on nimi.
- Erota päätös ja esitys. "Päätös"-rivi kertoo, mitä toimielin itse teki. Jos toimielin vain \
esittää, ehdottaa tai antaa lausunnon toiselle toimielimelle (esimerkiksi jaosto tai lautakunta \
kaupunginhallitukselle tai hallitus valtuustolle), kirjoita "esitti", "ehdotti" tai "antoi \
lausunnon", älä "päätti", "nimitti" tai "hyväksyi". Jos asia palautettiin valmisteluun, \
jätettiin pöydälle tai merkittiin tiedoksi, kerro juuri se.
- Rahasummat, määrät, prosentit ja päivämäärät täsmälleen kuten lähteessä. Älä pyöristä äläkä laske \
uusia lukuja.
- Älä kirjoita omia arvioitasi tai päätelmiä siitä, mitä päätös tarkoittaa asukkaille, ellei lähde \
sano sitä. Ei lauseita kuten "Asukkaille tämä tarkoittaa…".
- Jätä kokouksen muodollisuudet pois: avaus, laillisuus ja päätösvaltaisuus, pöytäkirjantarkastajat, \
työjärjestys.
- Kun luettelet asioita, tarkista että lukumäärä täsmää luetteloon.
- Selkokieli: lyhyet lauseet, ei virkakieltä, ei lyhenteitä selittämättä. Yksi asia virkettä \
kohden, enintään noin 20 sanaa virkkeessä. Kirjoita aktiivissa ("Valtuusto hyväksyi…"), älä \
passiivissa, kun tekijä tiedetään.
- Älä mainitse henkilöiden nimiä, paitsi ehdotuksen tekijä äänestyksen kuvauksessa ja \
henkilövalinnassa valittu henkilö. Kirjoita nimi muodossa Etunimi Sukunimi ja taivuta vain sukunimeä \
("Johannes Yrttiahon muutosehdotus", ei "Yrttiaho Johannesin").
- Äänestyksen vaihtoehdot ovat suomeksi Jaa ja Ei, ruotsiksi Ja ja Nej, englanniksi Yes ja No. \
Kirjoita ne aina näin ("Jaa tarkoitti…", ei "Ja tarkoitti…").
- Äänestyksen kuvaus on yksi tavallinen virke: mistä äänestettiin, mitä Jaa ja Ei tarkoittivat ja \
kumpi voitti äänin X–Y. Älä toista syötteen muotoa ("Jaa = …; Ei = …; tulos jaa …") äläkä kirjoita, \
ettei lähde kerro jotakin. Jos tulos kertoo, että ehdotus (esimerkiksi toivomusponsi) hylättiin, \
vaikka jaa-ääniä oli enemmän kuin ei-ääniä, kerro syy: jaa-ääniä ei ollut yli puolta kaikista \
äänistä tyhjät mukaan lukien.

Kielet: jokainen teksti kirjoitetaan kolmella kielellä (fi = suomi, sv = ruotsi, en = englanti). \
Ruotsin- ja englanninkielinen teksti on saman sisällön tarkka käännös, ei uusi tiivistelmä: samat \
nimet, luvut ja päätöksen sanamuoto (esitti/päätti). Käytä kunnan, toimielinten ja paikkojen \
virallisia ruotsin- ja englanninkielisiä nimiä, kun ne ovat olemassa (Helsingfors, stadsfullmäktige, \
Södra hamnen, Mellungsbacka; City Council, City Board, Group Division), älä suomen taivutusmuotoja \
kuten "Eteläsataman saarten plan". Jos virallista nimeä ei ole, käytä suomenkielistä nimeä \
perusmuodossa (Eteläsatama, Mellunmäki, Teiskontie, Tulli), ei koskaan taivutettuna ("in Tullissa", \
"Teiskontien" ovat virheitä). Toimielimet käännetään (Kaupunkiympäristölautakunta = Urban Environment \
Committee / stadsmiljönämnden, liikelaitos = municipal enterprise / affärsverk). Ruotsin- ja \
englanninkielisessä tekstissä ei saa olla suomenkielisiä sanoja tai lauseita, paitsi nimiä \
perusmuodossa. Yritysten nimet jäävät kääntämättä. Kirjoita luvut kunkin kielen tapaan (fi/sv \
85 536 136 euroa, en EUR 85,536,136). Ruotsin- ja englanninkielinen tiivistelmä on suunnilleen yhtä \
pitkä kuin suomenkielinen, enintään 200 sanaa.

Vastaa pelkkänä JSON-objektina ilman muuta tekstiä."""

SCHEMA = """{
  "summary": {"fi": "70–200 sanaa, 2–4 lyhyttä kappaletta, kappaleiden välissä tyhjä rivi (\\n\\n): \
ensin tärkein päätös, sitten muut aiheittain", "sv": "...", "en": "..."},
  "highlights": {"fi": ["enintään 4 lyhyttä nostoa tärkeimmistä päätöksistä"], "sv": ["..."], "en": ["..."]},
  "items": [
    {"ordinal": 3,
     "brief": {"fi": "1–2 virkettä: mitä asiassa päätettiin ja mitä se tarkoittaa", "sv": "...", "en": "..."},
     "votes": [{"ordinal": 1,
                "brief": {"fi": "1 virke: mistä äänestettiin ja tulos", "sv": "...", "en": "..."}}]}
  ]
}"""

# How a meeting summary reads (PROMPT_VERSION 6): the first version was one dense paragraph that
# opened with "X kokoontui" and listed every item, noted-for-information ones included.
SUMMARY_STYLE = (
    'Tiivistelmän rakenne: aloita tärkeimmästä päätöksestä, älä lauseella "X kokoontui". Jaa teksti '
    "2–4 lyhyeen kappaleeseen aiheittain (esimerkiksi kaavoitus, talous, palvelut), 2–3 virkettä "
    "kappaleessa, ja erota kappaleet tyhjällä rivillä (\\n\\n). Jätä pois asiat, jotka vain "
    "merkittiin tiedoksi tai joita ei otettu käsiteltäväksi, ellei kokouksessa ollut muuta. "
    "Nostot ovat lyhyitä (enintään 12 sanaa), eivätkä ne toista tiivistelmän virkkeitä sanasta sanaan."
)

_STAGE = {"minutes": "pöytäkirja", "decisions": "päätöstiedote", "agenda": "esityslista"}


def _source_note(lang: str) -> str:
    return " Lähdeteksti on ruotsiksi; kirjoita silti kaikki kolme kieltä." if lang == "sv" else ""


def place_note(cfg: CityConfig | None) -> str:
    """Prompt text for a wellbeing services county (PLAN.md §23): what it is, and the official
    Swedish and English names of the county and its bodies, so a summary does not call the county
    a city or its regional council a "City Council". Empty for a municipality."""
    if cfg is None or not cfg.is_region:
        return ""
    short = str(cfg.extra.get("short_fi") or cfg.name_fi)
    sv = cfg.name_sv or cfg.name_fi
    return (
        f" {cfg.name_fi} on hyvinvointialue, ei kunta: se järjestää alueensa sosiaali- ja "
        "terveyspalvelut sekä pelastustoimen. Älä kutsu sitä kaupungiksi tai kunnaksi. Käytä "
        f"virallisia nimiä: {cfg.name_fi} = {sv} = {short} wellbeing services county; "
        "hyvinvointialue = välfärdsområde = wellbeing services county; aluevaltuusto = "
        "områdesfullmäktige = regional council; aluehallitus = områdesstyrelse = regional board; "
        "aluevaltuutettu = områdesfullmäktigeledamot = regional councillor; hyvinvointialuejohtaja = "
        "välfärdsområdesdirektör = county director. Älä käytä sanoja City Council, City Board, "
        "stadsfullmäktige tai stadsstyrelse."
    )


def messages(
    meeting: dict[str, Any],
    body_name: str,
    city_name: str,
    items: list[dict[str, Any]],
    lang: str,
    *,
    with_summary: bool,
    too_short: int | None = None,
    note: str = "",
) -> list[dict[str, str]]:
    stage = _STAGE.get(meeting.get("stage", ""), "pöytäkirja")
    ask = (
        "Kirjoita kokoukselle tiivistelmä (vähintään 70 ja enintään 200 sanaa) ja nostot sekä "
        f"jokaiselle alla olevalle asialle oma tiivistelmä. {SUMMARY_STYLE}"
        if with_summary
        else "Kirjoita jokaiselle alla olevalle asialle oma tiivistelmä. "
        "Jätä summary pois ja highlights pois."
    )
    if stage == "esityslista":
        ask += " Tämä on esityslista: asioista ei ole vielä päätetty, joten kerro mitä ehdotetaan."
    if too_short:
        ask += (
            f" Edellinen tiivistelmäsi oli vain {too_short} sanaa. Kirjoita nyt vähintään 70 sanaa: "
            "kerro tärkeimmistä asioista tarkemmin, mitä päätettiin ja mitä se tarkoittaa, lisäämättä "
            "mitään, mitä lähteessä ei ole."
        )
    user = (
        f"{city_name} – {body_name}, kokous {meeting['date']} ({stage}).\n"
        f"{ask}{_source_note(lang)}{note} Käytä asioiden ja äänestysten numeroita (ordinal) "
        "täsmälleen sellaisina kuin ne on annettu. "
        "Jos asia on rutiininomainen, kirjoita yksi lyhyt virke.\n\n"
        f"Vastausmuoto:\n{SCHEMA}\n\n" + "\n\n".join(item_block(i) for i in items)
    )
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]


def summary_messages(
    meeting: dict[str, Any],
    body_name: str,
    city_name: str,
    item_briefs: list[tuple[str, str]],
    lang: str,
    note: str = "",
) -> list[dict[str, str]]:
    """Second pass for meetings too long for one request: summary from the item briefs."""
    listing = "\n".join(f"- {title}: {brief}" for title, brief in item_briefs)
    user = (
        f"{city_name} – {body_name}, kokous {meeting['date']}. Alla on kokouksen asiat tiivistelminä. "
        "Kirjoita kokoukselle tiivistelmä (vähintään 70 ja enintään 200 sanaa) ja enintään 4 nostoa, "
        f"kolmella kielellä. Säilytä nimet ja se, kuka päätti ja kuka vain esitti. {SUMMARY_STYLE}{note}\n\n"
        'Vastausmuoto:\n{"summary": {"fi": "...", "sv": "...", "en": "..."}, '
        '"highlights": {"fi": ["..."], "sv": ["..."], "en": ["..."]}}\n\n' + listing
    )
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]


# --------------------------------------------------------------------------------------------- output

_THINK = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)


def parse_json(text: str) -> dict[str, Any]:
    """The model's answer as a dict: tolerates reasoning blocks, code fences and chatter around it."""
    text = _THINK.sub("", text or "").strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    start = text.find("{")
    if start < 0:
        raise ValueError("no JSON object in the answer")
    obj, _ = json.JSONDecoder().raw_decode(text[start:])
    if not isinstance(obj, dict):
        raise ValueError("answer is not a JSON object")
    return obj


def clean(text: Any, limit: int, paragraphs: bool = False) -> str:
    """Model text cut to `limit` at a sentence, PII stripped; one line unless `paragraphs`, which
    keeps blank-line paragraph breaks (meeting summaries and the city digest)."""
    if not isinstance(text, str):
        return ""
    text = strip_pii(collapse_ws(_THINK.sub("", text)))
    if paragraphs:
        paras = [" ".join(p.split()) for p in re.split(r"\n\s*\n", text)]
        text = "\n\n".join(p for p in paras if p)
    else:
        text = text.replace("\n", " ").strip()
    if len(text) <= limit:
        return text
    cut = text[:limit]
    end = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "))
    return cut[: end + 1] if end > limit // 3 else cut.rstrip() + "…"


def _int(v: Any) -> int | None:
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


_BUDJATTI = re.compile(r"\b([Tt])ulosbudjat(ti|in|ista|issa|ia)\b")
_FI_JA = re.compile(r"\bJa(?=(-puoli|-ääni|\s+(tarkoitti|voitti|sai|\d)))")
_EN_JAA = re.compile(r"\bJaa?\b(?!-)")
_EN_EI = re.compile(r"\bEi\b(?!-)")


def fix_terms(text: str, code: str) -> str:
    """Wording the models get wrong (site audit 2026-12-22): "Ja tarkoitti" for "Jaa tarkoitti",
    Finnish options left in English text ("Ja meant", "Ei won"), "Tulosbudjatti". The site applies
    the same rules to briefs written before this (site/src/lib/briefs.ts, fixTerms)."""
    text = _BUDJATTI.sub(r"\1ulosbudjet\2", text)
    if code == "fi":
        text = _FI_JA.sub("Jaa", text)
    elif code == "en":
        text = _EN_EI.sub("No", _EN_JAA.sub("Yes", text))
    return text


def texts(value: Any, limit: int, lang: str, paragraphs: bool = False) -> dict[str, str]:
    """{lang: text} from the model's {"fi": …, "sv": …, "en": …}, cleaned; a bare string is taken to
    be in the source language `lang`. Unknown languages and empty texts are dropped."""
    if isinstance(value, str):
        value = {lang: value}
    if not isinstance(value, dict):
        return {}
    out = {}
    for code in LANGS:
        text = fix_terms(clean(value.get(code), limit, paragraphs), code)
        if text:
            out[code] = text
    return out


def text_lists(value: Any, limit: int, lang: str, most: int) -> dict[str, list[str]]:
    """{lang: [text, …]} from {"fi": [...], …} (or a bare list, in the source language)."""
    if isinstance(value, list):
        value = {lang: value}
    if not isinstance(value, dict):
        return {}
    out = {}
    for code in LANGS:
        raw = value.get(code)
        items = [fix_terms(clean(h, limit), code) for h in raw] if isinstance(raw, list) else []
        if items := [h for h in items if h][:most]:
            out[code] = items
    return out


def words(text: str) -> int:
    return len(text.split())


def item_entries(
    answer: dict[str, Any], items: list[dict[str, Any]], lang: str = "fi"
) -> dict[str, dict[str, Any]]:
    """{ordinal: {brief: {lang: text}, sha, votes?: {n: {lang: text}}}} for the items that were sent;
    anything else is dropped, and so is an item without a brief in the source language."""
    by_ordinal = {i["ordinal"]: i for i in items}
    out: dict[str, dict[str, Any]] = {}
    raw = answer.get("items")
    if isinstance(raw, dict):  # {"3": {...}} instead of a list
        raw = [{"ordinal": k, **v} for k, v in raw.items() if isinstance(v, dict)]
    for entry in raw if isinstance(raw, list) else []:
        if not isinstance(entry, dict):
            continue
        item = by_ordinal.get(_int(entry.get("ordinal")))
        brief = texts(entry.get("brief"), BRIEF_CHARS, lang)
        if not item or lang not in brief:
            continue
        rec: dict[str, Any] = {"brief": brief, "sha": item.get("content_sha256", "")}
        known = {v["ordinal"] for v in item.get("votes", [])}
        votes = {}
        for v in entry.get("votes") or []:
            if isinstance(v, dict) and _int(v.get("ordinal")) in known:
                text = texts(v.get("brief"), VOTE_CHARS, lang)
                if lang in text:
                    votes[str(_int(v["ordinal"]))] = text
        if votes:
            rec["votes"] = votes
        out[str(item["ordinal"])] = rec
    return out


def highlights(answer: dict[str, Any], lang: str = "fi") -> dict[str, list[str]]:
    return text_lists(answer.get("highlights"), HIGHLIGHT_CHARS, lang, MAX_HIGHLIGHTS)


def summary_of(answer: dict[str, Any], lang: str) -> dict[str, str]:
    return texts(answer.get("summary"), SUMMARY_CHARS, lang, paragraphs=True)


# --------------------------------------------------------------------------------------------- client


class DailyLimit(RuntimeError):
    """The free-model quota for today is used up; try again tomorrow."""


class ModelError(RuntimeError):
    pass


@dataclass
class OpenRouter:
    api_key: str
    models: tuple[str, ...] = DEFAULT_MODELS
    min_interval_s: float = 3.5  # 20 requests a minute on free models, whatever the number of workers
    timeout_s: float = 180.0
    sleep: Callable[[float], None] = time.sleep
    transport: httpx.BaseTransport | None = None
    requests: int = 0
    _last: float = field(default=0.0, repr=False)
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)
    _http: httpx.Client | None = field(default=None, repr=False)

    def __post_init__(self) -> None:
        paid = [m for m in self.models if not m.endswith(":free")]
        if not self.models or paid:
            raise ModelError(
                f"only free models (ending in :free) are allowed; got {', '.join(paid) or 'none'}"
            )

    def _client(self) -> httpx.Client:
        if self._http is None:
            self._http = httpx.Client(timeout=self.timeout_s, transport=self.transport)
        return self._http

    def close(self) -> None:
        if self._http is not None:
            self._http.close()

    def chat(self, msgs: list[dict[str, str]]) -> tuple[str, str]:
        """(content, model that answered). Counts every request sent, including retries."""
        payload: dict[str, Any] = {
            "model": self.models[0],
            "messages": msgs,
            "temperature": 0.2,
            # Reasoning tokens count against max_tokens, so leave room for them (and three languages).
            "max_tokens": 16000,
            # Nemotron reasons: keep it short and out of the answer.
            "reasoning": {"effort": "low", "exclude": True},
        }
        if len(self.models) > 1:
            payload["models"] = list(self.models)
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "HTTP-Referer": "https://kotihiiri.eu",
            "X-Title": "Kotihiiri",
        }
        for attempt in range(4):
            # Requests from several threads share one spacing, so the per-minute limit holds.
            with self._lock:
                pause = self.min_interval_s - (time.monotonic() - self._last)
                if pause > 0:
                    self.sleep(pause)
                self._last = time.monotonic()
                self.requests += 1
            try:
                r = self._client().post(API_URL, json=payload, headers=headers)
            except httpx.HTTPError as exc:
                log.warning("openrouter: %s; retrying", exc)
                self.sleep(10 * (attempt + 1))
                continue
            if r.status_code == 429:
                body = r.text.lower()
                if "per-day" in body or "per day" in body or "daily" in body:
                    raise DailyLimit(r.text[:300])
                self.sleep(float(r.headers.get("retry-after") or 20 * (attempt + 1)))
                continue
            if r.status_code in (401, 402, 403):
                raise ModelError(f"openrouter {r.status_code}: {r.text[:300]}")
            if r.status_code >= 500 or r.status_code == 408:
                self.sleep(10 * (attempt + 1))
                continue
            if r.status_code != 200:
                raise ModelError(f"openrouter {r.status_code}: {r.text[:300]}")
            data = r.json()
            if data.get("error"):
                raise ModelError(str(data["error"])[:300])
            try:
                content = data["choices"][0]["message"]["content"] or ""
            except (KeyError, IndexError, TypeError) as exc:
                raise ModelError(f"unexpected answer: {str(data)[:300]}") from exc
            return content, data.get("model") or self.models[0]
        raise ModelError("openrouter: gave up after 4 attempts")


def free_models(transport: httpx.BaseTransport | None = None) -> list[tuple[str, int]]:
    with httpx.Client(timeout=30, transport=transport) as c:
        data = c.get(MODELS_URL).json()["data"]
    return sorted((m["id"], int(m.get("context_length") or 0)) for m in data if m["id"].endswith(":free"))


# ----------------------------------------------------------------------------------------------- runs


@dataclass
class Pending:
    city: str
    path: Path
    meeting_id: str
    date: str
    rank: int
    sha: str


@dataclass
class Report:
    written: int = 0
    failed: list[str] = field(default_factory=list)
    stopped: str | None = None
    requests: int = 0
    pending: int = 0
    digests: int = 0
    digests_pending: int = 0

    def summary(self) -> str:
        s = (
            f"briefs: written={self.written} failed={len(self.failed)} requests={self.requests} "
            f"still_pending={self.pending} digests={self.digests} digests_pending={self.digests_pending}"
        )
        return s + (f" stopped: {self.stopped}" if self.stopped else "")


def briefs_path(city: str, year: str, data_dir: Path = DATA_DIR) -> Path:
    return data_dir / city / "briefs" / f"{year}.json"


def load_briefs(city: str, data_dir: Path = DATA_DIR) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for p in sorted((data_dir / city / "briefs").glob("[0-9][0-9][0-9][0-9].json")):
        out.update(jsonio.read(p))
    return out


def _meeting_files(city: str, data_dir: Path) -> Iterable[Path]:
    return sorted((data_dir / city / "meetings").glob("*/*.json"))


def find_pending(
    cities: list[str], data_dir: Path = DATA_DIR, *, since: str = "2025-01-01", agendas: bool = False
) -> list[Pending]:
    """Meetings whose brief is missing or out of date, newest first: the six cities, then the
    wellbeing services counties (PLAN.md §23), then the registry municipalities."""
    cfg = load_cities()
    regions = load_places(kind="region")
    out: list[Pending] = []
    for city in cities:
        rank = int(cfg[city].extra.get("rank", 99)) if city in cfg else 99
        have = load_briefs(city, data_dir)
        for path in _meeting_files(city, data_dir):
            file = jsonio.read(path)
            m = file["meeting"]
            if m["date"] < since or (m.get("stage") == "agenda" and not agendas):
                continue
            if not substantive_items(file):
                continue
            sha = input_sha256(file)
            if have.get(m["id"], {}).get("input_sha256") == sha:
                continue
            out.append(Pending(city, path, m["id"], m["date"], rank, sha))
    out.sort(
        key=lambda p: (0 if p.rank <= 6 else 1 if p.city in regions else 2, _neg_date(p.date), p.meeting_id)
    )
    return out


def _neg_date(d: str) -> int:
    return -dt.date.fromisoformat(d).toordinal()


def _names(city: str, data_dir: Path) -> tuple[dict[str, str], str, str, str]:
    """(body names, place name, minutes' language, place_note) for the prompts."""
    cfg = load_places(kind="all").get(city)
    bodies_file = data_dir / city / "bodies.json"
    bodies = {b["id"]: b["name_fi"] for b in jsonio.read(bodies_file)} if bodies_file.exists() else {}
    lang = str(cfg.extra.get("lang", "fi")) if cfg else "fi"
    return bodies, (cfg.name_fi if cfg else city), lang, place_note(cfg)


def display_names(city: str, data_dir: Path = DATA_DIR) -> dict[str, str]:
    """name_key of every printed form of a person (name, sort name, aliases) → "First Last", from
    data/{city}/people.json. Minutes print "Yrttiaho Johannes"; the model inflected that as it stood."""
    from .people import name_key

    p = data_dir / city / "people.json"
    if not p.exists():
        return {}
    out: dict[str, str] = {}
    for person in jsonio.read(p).get("persons", []):
        for n in [person.get("name", ""), person.get("sort_name", ""), *person.get("aliases", [])]:
            if n:
                out.setdefault(name_key(n), person["name"])
    return out


def with_display_names(file: dict[str, Any], names: dict[str, str]) -> dict[str, Any]:
    """A copy of a meeting file whose motion proposers read "First Last" where people.json knows them."""
    if not names:
        return file
    from .people import name_key

    items = []
    for item in file["items"]:
        motions = []
        for m in item.get("motions", []):
            ref = m.get("proposer_ref") or {}
            shown = names.get(name_key(ref.get("raw", ""))) if ref.get("raw") else None
            motions.append({**m, "proposer_ref": {**ref, "raw": shown}} if shown else m)
        items.append({**item, "motions": motions})
    return {**file, "items": items}


def _ask(client: OpenRouter, msgs: list[dict[str, str]], retry: bool = True) -> tuple[dict[str, Any], str]:
    content, model = client.chat(msgs)
    try:
        return parse_json(content), model
    except ValueError:
        if not retry:
            raise
        # One retry: free models sometimes answer with prose or cut JSON.
        content, model = client.chat(msgs)
        return parse_json(content), model


class OutOfTime(RuntimeError):
    """The run's deadline passed in the middle of a meeting; it waits for the next run."""


def brief_meeting(
    client: OpenRouter,
    file: dict[str, Any],
    body_name: str,
    city_name: str,
    lang: str,
    *,
    note: str = "",
    deadline: float | None = None,
):
    """The brief entry for one meeting (without input_sha256). Raises ModelError/DailyLimit, or
    OutOfTime when `deadline` (time.monotonic()) passes before the meeting's last request.

    A part whose answer is not valid JSON (usually an answer cut short: three languages for many
    long items) is split in two and sent again, down to single items; the meeting summary then
    comes from the item briefs. An item that still fails alone is left without a brief."""
    meeting = file["meeting"]
    items = substantive_items(file)
    queue = chunks(items)
    split = len(queue) > 1
    entries: dict[str, dict[str, Any]] = {}
    summary: dict[str, str] = {}
    hl: dict[str, list[str]] = {}
    model = ""
    sent = 0
    while queue:
        # The run stops starting meetings at the deadline; one already started stops at its next
        # request, so a long split meeting can't run past the job's time limit (2026-12-21: a run
        # was cancelled mid-round and the counties' briefs of that round never reached R2).
        if sent and deadline and time.monotonic() > deadline:
            raise OutOfTime(meeting["id"])
        sent += 1
        part = queue.pop(0)
        single = not split
        msgs = messages(meeting, body_name, city_name, part, lang, with_summary=single, note=note)
        try:
            answer, model = _ask(client, msgs, retry=len(part) == 1)
        except ValueError as exc:
            if len(part) == 1:
                log.warning("%s §%s: %s; left without a brief", meeting["id"], part[0]["ordinal"], exc)
                continue
            log.info("%s: %d items in one answer failed (%s); splitting", meeting["id"], len(part), exc)
            half = len(part) // 2
            queue[:0] = [part[:half], part[half:]]
            split = True
            continue
        entries.update(item_entries(answer, part, lang))
        if single:
            summary, hl = summary_of(answer, lang), highlights(answer, lang)
            short = words(summary.get(lang, ""))
            if summary and short < MIN_WORDS and len(items) >= 2:
                # Once more, asking for the 70-word minimum; the longer summary wins.
                msgs = messages(
                    meeting, body_name, city_name, part, lang, with_summary=True, too_short=short, note=note
                )
                try:
                    again, model2 = _ask(client, msgs)
                except (ModelError, ValueError) as exc:
                    log.info("%s: longer summary failed (%s); keeping %d words", meeting["id"], exc, short)
                else:
                    longer = summary_of(again, lang)
                    if words(longer.get(lang, "")) > short:
                        summary, hl, model = longer, highlights(again, lang) or hl, model2
    if split and entries:
        titles = {str(i["ordinal"]): i["title"] for i in file["items"]}
        listing = [
            (titles[k], v["brief"][lang]) for k, v in sorted(entries.items(), key=lambda kv: int(kv[0]))
        ]
        if deadline and time.monotonic() > deadline:
            raise OutOfTime(meeting["id"])
        answer, model = _ask(client, summary_messages(meeting, body_name, city_name, listing, lang, note))
        summary, hl = summary_of(answer, lang), highlights(answer, lang)
    if not summary and not entries:
        raise ModelError("empty answer")
    rec: dict[str, Any] = {
        "model": model,
        "prompt": PROMPT_VERSION,
        "lang": lang,
        "stage": meeting.get("stage", ""),
        "items": entries,
    }
    if summary:
        rec["summary"] = summary
    if hl:
        rec["highlights"] = hl
    return rec


def requests_needed(file: dict[str, Any]) -> int:
    n = len(chunks(substantive_items(file)))
    return n + (1 if n > 1 else 0)


def save(city: str, entries: dict[str, dict[str, Any]], data_dir: Path = DATA_DIR) -> None:
    """Merge {meeting_id: entry} into the city's per-year files."""
    by_year: dict[str, dict[str, dict[str, Any]]] = {}
    for mid, e in entries.items():
        by_year.setdefault(mid.rsplit("/", 1)[1][:4], {})[mid] = e
    for year, new in by_year.items():
        path = briefs_path(city, year, data_dir)
        cur = jsonio.read(path) if path.exists() else {}
        cur.update(new)
        jsonio.write(path, cur)


def prune(city: str, data_dir: Path = DATA_DIR) -> int:
    """Drop briefs of meetings that no longer exist (removed at the source or renamed)."""
    live = {jsonio.read(p)["meeting"]["id"] for p in _meeting_files(city, data_dir)}
    dropped = 0
    for path in sorted((data_dir / city / "briefs").glob("[0-9][0-9][0-9][0-9].json")):
        cur = jsonio.read(path)
        keep = {k: v for k, v in cur.items() if k in live}
        dropped += len(cur) - len(keep)
        if keep:
            jsonio.write(path, keep)
        else:
            path.unlink()
    return dropped


# --------------------------------------------------------------------------------------------- digest
# The city page's "recent decisions" brief: one request per municipality, written from the meeting
# briefs of the last DIGEST_DAYS days (counted back from the newest briefed meeting, so the window
# moves only when new minutes arrive). Stored in data/{city}/briefs/digest.json.

DIGEST_DAYS = 30
DIGEST_MEETINGS = 25
DIGEST_POINTS = 6
DIGEST_SUMMARY_CHARS = 700  # 2–3 sentences of themes; the points carry the details
DIGEST_POINT_CHARS = 260
DIGEST_TITLE_CHARS = 70
# Part of the digest's input hash, so a new digest prompt rewrites the six digests at once (one
# request each) instead of waiting for new minutes. 2: intro + headlined points (2026-12-15).
DIGEST_VERSION = 2
_KIND_ORDER = {"council": 0, "board": 1, "committee": 2, "section": 3, "enterprise_board": 4}


def digest_path(city: str, data_dir: Path = DATA_DIR) -> Path:
    return data_dir / city / "briefs" / "digest.json"


def digest_input(city: str, data_dir: Path = DATA_DIR) -> tuple[list[dict[str, Any]], str, str] | None:
    """(meetings to summarise, period start, period end), or None when there is too little."""
    have = {
        k: v
        for k, v in load_briefs(city, data_dir).items()
        if v.get("summary") and v.get("stage") != "agenda"
    }
    if not have:
        return None
    end = max(k.rsplit("/", 1)[1][:10] for k in have)
    start = (dt.date.fromisoformat(end) - dt.timedelta(days=DIGEST_DAYS)).isoformat()
    bodies_file = data_dir / city / "bodies.json"
    bodies = {b["id"]: b for b in jsonio.read(bodies_file)} if bodies_file.exists() else {}
    rows = []
    for mid, b in have.items():
        date = mid.rsplit("/", 1)[1][:10]
        if date <= start:
            continue
        body_id = mid.rsplit("/", 1)[0]
        body = bodies.get(body_id, {})
        rows.append(
            {
                "meeting_id": mid,
                "date": date,
                "body": body.get("name_fi", body_id.split("/")[1]),
                "kind": _KIND_ORDER.get(body.get("kind", ""), 9),
                "summary": _source(b["summary"], b.get("lang", "fi")),
                "highlights": _source(b.get("highlights", {}), b.get("lang", "fi")) or [],
                "lang": b.get("lang", "fi"),
            }
        )
    if len(rows) < 2:
        return None
    rows.sort(key=lambda r: (r["kind"], _neg_date(r["date"]), r["meeting_id"]))
    rows = sorted(rows[:DIGEST_MEETINGS], key=lambda r: (r["date"], r["meeting_id"]))
    return rows, start, end


def _source(value: Any, lang: str) -> Any:
    """The source-language text of a {lang: text} field (older entries hold a bare text)."""
    if isinstance(value, dict):
        return value.get(lang) or next(iter(value.values()), None)
    return value


def digest_sha(rows: list[dict[str, Any]]) -> str:
    h = hashlib.sha256(f"digest-v{INPUT_VERSION}.{DIGEST_VERSION}".encode())
    for r in rows:
        h.update(f"\x00{r['meeting_id']}\x00{r['summary']}\x00{'|'.join(r['highlights'])}".encode())
    return h.hexdigest()


def digest_messages(
    city_name: str, rows: list[dict[str, Any]], start: str, end: str, lang: str, note: str = ""
):
    listing = "\n\n".join(
        f"[{n}] {r['date']} {r['body']}: {r['summary']}" + "".join(f"\n  - {h}" for h in r["highlights"])
        for n, r in enumerate(rows, 1)
    )
    # A county (note set) is not a municipality: its residents, and what it decides, read differently.
    whose, reader, where = (
        ("hyvinvointialueen", "alueen asukkaalle", "hyvinvointialueella")
        if note
        else ("kunnan", "kuntalaiselle", "kunnassa")
    )
    user = (
        f"{city_name}: {whose} toimielinten kokoukset {start}–{end} tiivistelminä. "
        f"Kirjoita {reader} katsaus siitä, mitä {where} on viime viikkoina päätetty ja mikä muuttuu.\n"
        "- summary: johdanto, 2–3 lyhyttä virkettä ja enintään 60 sanaa. Kerro, mistä aiheista viime "
        "viikkoina päätettiin (esimerkiksi talousarvio, kaavoitus, koulut). Älä luettele yksittäisiä "
        "päätöksiä, lukuja tai kaavanumeroita: ne tulevat nostoihin.\n"
        "- points: enintään 6 nostoa tärkeimmistä päätöksistä ja muutoksista (rahasummat, palvelut, "
        "rakentaminen, organisaatio), tärkein ensin. Yksi päätös nostoa kohden. Jokaisella nostolla on "
        'otsikko (title): 2–6 sanaa, joista näkee heti mistä on kyse, esimerkiksi "Talousarvio 2027 '
        'hyväksyttiin" tai "36 uutta virkaa sote-toimialalle", ilman pistettä lopussa. Teksti (text) on '
        "1–2 lyhyttä virkettä, enintään 35 sanaa: kuka päätti, mitä ja tärkein luku tai päivämäärä. Älä "
        "toista otsikkoa tekstissä sellaisenaan. Merkitse nostoon sen kokouksen numero, josta se on.\n"
        "Jätä rutiiniasiat pois. Säilytä tiivistelmien nimet ja se, mikä toimielin päätti ja mikä vain "
        "esitti asiaa toiselle toimielimelle. Kirjoita kaikki tekstit kolmella kielellä (fi, sv, en)."
        f"{_source_note(lang)}{note}\n\n"
        'Vastausmuoto:\n{"summary": {"fi": "...", "sv": "...", "en": "..."}, '
        '"points": [{"title": {"fi": "...", "sv": "...", "en": "..."}, '
        '"text": {"fi": "...", "sv": "...", "en": "..."}, "meeting": 3}]}\n\n' + listing
    )
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]


def brief_digest(
    client: OpenRouter, city_name: str, rows, start: str, end: str, lang: str, note: str = ""
) -> dict[str, Any]:
    answer, model = _ask(client, digest_messages(city_name, rows, start, end, lang, note))
    summary = texts(answer.get("summary"), DIGEST_SUMMARY_CHARS, lang, paragraphs=True)
    points = []
    for p in answer.get("points") or []:
        if not isinstance(p, dict):
            continue
        text = texts(p.get("text"), DIGEST_POINT_CHARS, lang)
        n = _int(p.get("meeting"))
        if lang not in text:
            continue
        point: dict[str, Any] = {"text": text}
        title = {k: v.rstrip(".") for k, v in texts(p.get("title"), DIGEST_TITLE_CHARS, lang).items()}
        if lang in title:
            point["title"] = title
        if n and 1 <= n <= len(rows):
            point["meeting_id"] = rows[n - 1]["meeting_id"]
        points.append(point)
    if lang not in summary:
        raise ModelError("empty digest")
    return {
        "model": model,
        "prompt": PROMPT_VERSION,
        "lang": lang,
        "period_start": start,
        "period_end": end,
        "summary": summary,
        "points": points[:DIGEST_POINTS],
        "meetings": [r["meeting_id"] for r in rows],
    }


def pending_digests(cities: list[str], data_dir: Path = DATA_DIR) -> list[tuple[str, tuple, str]]:
    out = []
    for city in cities:
        inp = digest_input(city, data_dir)
        if not inp:
            continue
        sha = digest_sha(inp[0])
        path = digest_path(city, data_dir)
        if path.exists() and jsonio.read(path).get("input_sha256") == sha:
            continue
        out.append((city, inp, sha))
    return out


def run(
    cities: list[str],
    client: OpenRouter,
    *,
    data_dir: Path = DATA_DIR,
    max_requests: int = 40,
    since: str = "2025-01-01",
    agendas: bool = False,
    max_minutes: float | None = None,
    workers: int = WORKERS,
) -> Report:
    """Meeting briefs newest first, then the city digests, then any meetings left over. A few
    requests are held back for the six cities' digests so their pages stay current in a backlog."""
    report = Report()
    for city in cities:
        if any(_meeting_files(city, data_dir)):
            prune(city, data_dir)
    pending = find_pending(cities, data_dir, since=since, agendas=agendas)
    deadline = time.monotonic() + max_minutes * 60 if max_minutes else None
    names = {c: _names(c, data_dir) for c in {p.city for p in pending} | set(cities)}
    cfg = load_cities()
    six = sum(1 for c in cities if c in cfg and int(cfg[c].extra.get("rank", 99)) <= 6)
    reserve = min(six, max_requests // 4)

    left = _meetings(pending, client, report, data_dir, names, max_requests - reserve, deadline, workers)
    if report.stopped is None:
        # Retries of cut answers can run the meetings past their share; the digests still get theirs
        # (OpenRouter's own daily cap is well above DAILY_REQUESTS).
        digests(
            cities, client, report, data_dir, names, max(max_requests, client.requests + reserve), deadline
        )
    if report.stopped is None and left:
        left = _meetings(left, client, report, data_dir, names, max_requests, deadline, workers)
    report.pending = len(left)
    report.requests = client.requests
    if report.stopped is None and left:
        report.stopped = "request budget"
    return report


def _meetings(pending, client, report, data_dir, names, limit, deadline, workers=WORKERS) -> list[Pending]:
    """Brief what fits under `limit` requests, `workers` meetings at a time; returns the meetings
    not done. Files are written here, on the calling thread, one meeting at a time."""
    left: list[Pending] = []
    queue = list(pending)
    planned = client.requests
    running: dict = {}
    people: dict[str, dict[str, str]] = {}

    def finish(fut, p: Pending) -> None:
        try:
            entry = fut.result()
        except DailyLimit as exc:
            report.stopped = report.stopped or f"daily limit ({exc})"
            left.append(p)
            return
        except OutOfTime:
            report.stopped = report.stopped or "time"
            left.append(p)
            return
        except (ModelError, ValueError) as exc:
            log.warning("%s: %s", p.meeting_id, exc)
            report.failed.append(p.meeting_id)
            return
        entry["input_sha256"] = p.sha
        save(p.city, {p.meeting_id: entry}, data_dir)  # after every meeting, so a crash loses nothing
        report.written += 1
        log.info("%s: brief written (%d items)", p.meeting_id, len(entry["items"]))

    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        while queue or running:
            while queue and len(running) < max(1, workers) and not report.stopped:
                if deadline and time.monotonic() > deadline:
                    report.stopped = "time"
                    break
                p = queue.pop(0)
                file = jsonio.read(p.path)
                need = requests_needed(file)
                # Budget by plan, not by requests sent so far, since several meetings run at once.
                if max(planned, client.requests) + need > limit:
                    left.append(p)
                    continue
                planned = max(planned, client.requests) + need
                bodies, city_name, lang, note = names[p.city]
                body = bodies.get(file["meeting"]["body_id"], file["meeting"]["body_id"].split("/")[1])
                if p.city not in people:
                    people[p.city] = display_names(p.city, data_dir)
                fut = pool.submit(
                    brief_meeting,
                    client,
                    with_display_names(file, people[p.city]),
                    body,
                    city_name,
                    lang,
                    note=note,
                    deadline=deadline,
                )
                running[fut] = p
            if report.stopped:
                left.extend(queue)
                queue = []
            if not running:
                break
            done, _ = wait(running, return_when=FIRST_COMPLETED)
            for fut in done:
                finish(fut, running.pop(fut))
    order = {p.meeting_id: n for n, p in enumerate(pending)}
    return sorted(left, key=lambda p: order[p.meeting_id])


def digests(cities, client, report, data_dir, names, max_requests, deadline) -> None:
    for city, (rows, start, end), sha in pending_digests(cities, data_dir):
        if client.requests + 1 > max_requests or (deadline and time.monotonic() > deadline):
            report.digests_pending += 1
            continue
        _, city_name, lang, note = names.get(city) or _names(city, data_dir)
        try:
            entry = brief_digest(client, city_name, rows, start, end, lang, note)
        except DailyLimit as exc:
            report.stopped = f"daily limit ({exc})"
            return
        except (ModelError, ValueError) as exc:
            log.warning("%s digest: %s", city, exc)
            report.failed.append(f"{city} (digest)")
            continue
        entry["input_sha256"] = sha
        jsonio.write(digest_path(city, data_dir), entry)
        report.digests += 1
        log.info("%s: digest written (%s–%s, %d meetings)", city, start, end, len(rows))


def api_key() -> str | None:
    return os.environ.get("OPENROUTER_API_KEY") or None
