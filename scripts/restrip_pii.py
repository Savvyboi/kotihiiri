"""Run the current PII filter over stored data again (one-off and repeatable, 2026-12-23).

`strip_pii` runs when an item is parsed, so text stored before the filter learned something new
keeps it until the source changes. PR 107 added personal identity codes and Finnish IBANs; the
people workflow then found account numbers in stored minutes of registry municipalities (the
municipalities' own accounts in decisions on signing rights). This rewrites meeting and speech
files in place: item titles get `strip_codes` (e-mail, identity code, IBAN: phone-shaped digit runs
in a title are case ids), every other text field gets `strip_pii`.

2026-12-28: youth council representatives (mostly under 18) too: their attendance rows are dropped
and a name that follows their role in text is replaced (`kunta.text.strip_youth_names`, run by
`strip_pii`). AI briefs (data/{place}/briefs/*.json) get `strip_pii` as well.

`content_sha256` is left as it is, so AI briefs are not redone; the next crawl that reads the
item from the source writes the hash of the filtered text.

Prints counts per municipality, never the removed text.

    python scripts/restrip_pii.py                  # every data/{place}/ with meetings
    python scripts/restrip_pii.py mikkeli raisio   # only these
    python scripts/restrip_pii.py --dry-run
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from kunta import jsonio
from kunta.text import is_youth_role, strip_codes, strip_pii

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"


def _clean(obj: dict, key: str, fn) -> int:
    v = obj.get(key)
    if isinstance(v, str) and v:
        new = fn(v)
        if new != v:
            obj[key] = new
            return 1
    return 0


def clean_meeting(doc: dict) -> int:
    n = 0
    att = doc["meeting"].get("attendance", [])
    kept = [a for a in att if not is_youth_role(a.get("role_text"))]
    if len(kept) != len(att):  # youth council representatives: no children's data on the site
        n += len(att) - len(kept)
        doc["meeting"]["attendance"] = kept
    for a in kept:
        n += _clean(a, "note", strip_pii)
    for item in doc["items"]:
        n += _clean(item, "title", strip_codes)
        n += _clean(item, "decision_summary", strip_pii)
        for s in [*item.get("sections", []), *item.get("statements", [])]:
            n += _clean(s, "text", strip_pii)
        for m in item.get("motions", []):
            n += _clean(m, "text", strip_pii)
        for v in item.get("votes", []):
            n += _clean(v, "result_text", strip_pii)
    return n


def clean_tree(obj) -> int:
    """`strip_pii` on every string in a nested dict/list (AI briefs), in place."""
    n = 0
    items = obj.items() if isinstance(obj, dict) else enumerate(obj) if isinstance(obj, list) else ()
    for k, v in items:
        if isinstance(v, str) and v:
            new = strip_pii(v)
            if new != v:
                obj[k] = new
                n += 1
        elif isinstance(v, dict | list):
            n += clean_tree(v)
    return n


def clean_speeches(doc: list) -> int:
    return sum(_clean(sp, "text", strip_pii) for sp in doc)


def main(argv: list[str]) -> int:
    dry = "--dry-run" in argv
    only = [a for a in argv if not a.startswith("-")]
    places = only or sorted(p.name for p in DATA.iterdir() if (p / "meetings").is_dir())
    total_fields = total_files = 0
    for place in places:
        fields = files = 0
        for path in sorted((DATA / place / "meetings").glob("*/*.json")):
            doc = json.loads(path.read_text(encoding="utf-8"))
            if n := clean_meeting(doc):
                fields += n
                files += 1
                if not dry:
                    jsonio.write(path, doc)
        for path in sorted((DATA / place / "briefs").glob("*.json")):
            doc = json.loads(path.read_text(encoding="utf-8"))
            if n := clean_tree(doc):
                fields += n
                files += 1
                if not dry:
                    jsonio.write(path, doc)
        for path in sorted((DATA / place / "speeches").glob("*.json")):
            doc = json.loads(path.read_text(encoding="utf-8"))
            kept = [sp for sp in doc if not is_youth_role(sp.get("speaker_title"))]
            dropped, doc = len(doc) - len(kept), kept  # youth council representatives' speeches
            if n := clean_speeches(doc) + dropped:
                fields += n
                files += 1
                if not dry:
                    jsonio.write(path, doc)
        if fields:
            print(f"{place}: {fields} fields in {files} files")
        total_fields += fields
        total_files += files
    print(f"total: {total_fields} fields in {total_files} files{' (dry run)' if dry else ''}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
