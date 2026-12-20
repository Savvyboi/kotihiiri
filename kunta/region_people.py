"""People of a wellbeing services county: data/{region}/people.json (PLAN.md §8, §23.4).

Built like a municipality's roster (kunta.roster): attendance lists of the minutes, then party and
result from the 2025 regional election. Regions add two sources:

* the election's elected councillors and deputies, who are the regional council (aluevaltuusto) by
  law: one not printed in any attendance list yet becomes a person of their own, with a council
  membership (member or deputy) from the start of the term, source `statfin-alvaa-2025`;
* roll-call ballots, whose voters are members of that body that day: a voter not in any attendance
  list becomes a person with a membership seen on that date. Only full names ("Sukunimi Etunimi")
  count; a bare surname never creates a person.

Matching stays as in roster.add_parties: order-insensitive name keys, never fuzzy (§8).
"""

from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from . import jsonio
from .config import CONFIG_DIR, DATA_DIR
from .people import name_key
from .roster import TERM_START, PartyRow, Roster, _fold, council_body_id, load_overrides

# "aluevaltuuston puheenjohtaja", "aluevaltuutettu": the regional forms of the council's roles.
_REGION_ROLE = [
    (re.compile(r"^(?:alue|hyvinvointialue)valtuuston\s+", re.I), ""),
    (re.compile(r"^(?:alue|hyvinvointialue)?varavaltuutettu", re.I), "varavaltuutettu"),
    (re.compile(r"^(?:alue|hyvinvointialue)valtuutettu", re.I), "valtuutettu"),
]
_FULL_NAME = re.compile(r"^[A-ZÅÄÖÉÜ][\w'’-]+(?: [A-ZÅÄÖÉÜa-z][\w'’-]+){1,3}$")


def load_regions(config_dir: Path = CONFIG_DIR) -> dict[str, dict]:
    """config/regions.yaml (PLAN.md §23.2) as plain dicts. kunta.config may grow a typed loader;
    this one only needs the file."""
    path = config_dir / "regions.yaml"
    if not path.exists():
        return {}
    return (yaml.safe_load(path.read_text(encoding="utf-8")) or {}).get("regions") or {}


def is_region(place: str, config_dir: Path = CONFIG_DIR) -> bool:
    return place in load_regions(config_dir)


# Remote attendance printed into the name: "Mikkola/etänä Jaakko", "etänä Hannu Suutari /",
# "(etäyhteydellä) Mari Valve", "Kim Ahonen/ Teams" (Kainuu, Pohjois-Pohjanmaa, Keski-Uusimaa).
_REMOTE = re.compile(r"(?:^|(?<=[\s/]))\(?(?:etänä|etä|etäyhteydellä|teams)\)?(?=[\s/]|$)", re.I)


def clean_name(raw: str) -> str:
    """An attendee's name without a remote-attendance note or the slash around it."""
    if not _REMOTE.search(raw):
        return raw
    return " ".join(_REMOTE.sub(" ", raw).replace("/", " ").split())


def _region_roles(mf: dict) -> dict:
    rows = []
    for a in mf["meeting"].get("attendance", []):
        role = a.get("role_text", "")
        for rx, repl in _REGION_ROLE:
            role = rx.sub(repl, role)
        ref = a.get("person_ref") or {}
        if ref.get("raw") and clean_name(ref["raw"]) != ref["raw"]:
            a = {**a, "person_ref": {**ref, "raw": clean_name(ref["raw"])}}
        rows.append({**a, "role_text": role.strip()})
    return {**mf, "meeting": {**mf["meeting"], "attendance": rows}}


@dataclass
class Result:
    people: dict
    persons: int
    with_party: int
    elected: int  # elected councillors in the election data
    elected_in_minutes: int  # of them, printed in an attendance list or a ballot
    deputies: int
    deputies_in_minutes: int
    missing: list[str] = field(default_factory=list)  # council attendees without an election match


def build(region: str, rows: list[PartyRow], data_dir: Path = DATA_DIR) -> Result:
    council = council_body_id(region, data_dir)
    roster = Roster(region, council)
    files = [jsonio.read(p) for p in sorted((data_dir / region / "meetings").glob("*/*.json"))]
    in_minutes: set[str] = set()  # every name printed in an attendance list or a ballot
    for mf in files:
        mf = _region_roles(mf)
        roster.add_meeting(mf)
        in_minutes |= {_fold(name_key(a["person_ref"]["raw"])) for a in mf["meeting"].get("attendance", [])}
    # Roll-call voters
    deputies = {name_key(r.name) for r in rows if r.result == "deputy"}
    for mf in files:
        m = mf["meeting"]
        if m["stage"] != "minutes":
            continue
        date = dt.date.fromisoformat(m["date"])
        for item in mf["items"]:
            for v in item.get("votes", []):
                for b in v.get("ballots", []):
                    raw = " ".join(b["person_ref"]["raw"].split())
                    key = _fold(name_key(raw))
                    if key not in roster.people and not _FULL_NAME.match(raw):
                        continue
                    p = roster._get(raw)
                    if not any(s.body_id == m["body_id"] for s in p.seen.values()):
                        deputy = m["body_id"] == council and name_key(raw) in deputies
                        p.see(m["body_id"], "deputy" if deputy else "member", date)
                    in_minutes.add(_fold(name_key(raw)))
    matched, missing = roster.add_parties(rows, load_overrides(region) if rows else None)
    # Elected councillors and deputies not printed in the minutes yet
    taken = {id(p.election) for p in roster.people.values() if p.election}
    seeded = 0
    for r in rows:
        if r.result in ("elected", "deputy") and id(r) not in taken:
            p = roster._get(r.name)
            if p.election is None:
                p.election = r
                seeded += 1
    out = roster.to_json()
    if council:
        have = {(m["person_id"], m["role"]) for m in out["memberships"] if m["body_id"] == council}
        for person in out["persons"]:
            e = person.get("election")
            role = {"elected": "member", "deputy": "deputy"}.get(e["result"]) if e else None
            if role and (person["id"], role) not in have:
                out["memberships"].append(
                    {
                        "person_id": person["id"],
                        "body_id": council,
                        "role": role,
                        "start": TERM_START,
                        "source": e["source"],
                    }
                )
        out["memberships"].sort(key=lambda m: (m["person_id"], m["body_id"], m["role"], m.get("start") or ""))

    def count(result: str) -> tuple[int, int]:
        total = sum(r.result == result for r in rows)
        found = len(
            {
                id(p.election)
                for k, p in roster.people.items()
                if p.election
                and p.election.result == result
                and (k in in_minutes or _fold(name_key(p.election.name)) in in_minutes)
            }
        )
        return total, found

    elected, elected_found = count("elected")
    dep, dep_found = count("deputy")
    return Result(
        people=out,
        persons=len(out["persons"]),
        with_party=matched + seeded,
        elected=elected,
        elected_in_minutes=elected_found,
        deputies=dep,
        deputies_in_minutes=dep_found,
        missing=missing,
    )


def run(region: str, data_dir: Path = DATA_DIR, user_agent: str | None = None) -> tuple[Result, bool]:
    """Write data/{region}/people.json. The election data comes from the cache next to it, else
    from Statistics Finland when a User-Agent is given; a failed fetch keeps the parties stored
    in the last people.json, as for municipalities."""
    from .http import FetchFailed, PoliteClient, RobotsDisallowed
    from .people_sources import aluevaalit, statfin

    out = data_dir / region / "people.json"
    try:
        if user_agent and not aluevaalit.cache_path(data_dir, region).exists():
            with PoliteClient(user_agent, allowed_hosts={aluevaalit.HOST}) as client:
                rows = aluevaalit.load(region, data_dir, client)
        else:
            rows = aluevaalit.load(region, data_dir)
    except (FetchFailed, RobotsDisallowed, ValueError, KeyError):
        rows = statfin.rows_from_people(jsonio.read(out)) if out.exists() else []
    result = build(region, rows, data_dir)
    return result, jsonio.write(out, result.people)
