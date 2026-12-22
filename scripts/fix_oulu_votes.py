"""Read Oulu's votes from the committed minutes text (one-off, 2026-12-22).

Oulu prints its votes in the decision text ("Kaupunginjohtajan päätösesitystä kannatti yksitoista
(11) jäsentä (Kisner, …) ja Mimmi Jakolan muutosesitystä kannatti kaksi (2) jäsentä (…)"). The Tweb
adapter only read votes from a deliberation section, which Oulu's items do not have, so the site
showed 393 meetings and no votes (site audit 2026-12-22). The adapter now falls back to the
general prose reader (kunta/parsers/votes_prose.py); this applies the same reading to the items
already in data/, without fetching anything.

    python scripts/fix_oulu_votes.py [--dry-run]
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from kunta import jsonio
from kunta.parsers import votes_prose

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    dry = "--dry-run" in sys.argv
    items = votes = 0
    for path in sorted((ROOT / "data" / "oulu" / "meetings").glob("*/*.json")):
        doc = json.loads(path.read_text(encoding="utf-8"))
        if doc["meeting"]["stage"] != "minutes":
            continue
        touched = False
        for item in doc["items"]:
            if item.get("status") == "tombstone" or any(v["ballots"] for v in item["votes"]):
                continue
            lines = [s["text"] for s in item["sections"] if s["type"] in ("deliberation", "decision")]
            found = votes_prose.flag_partial(votes_prose.parse(lines, item_url=item["source_url"]))
            if not found or (item["votes"] and not any(v.ballots for v in found)):
                continue
            item["votes"] = [json.loads(jsonio.dumps(v)) for v in found]
            touched = True
            items += 1
            votes += len(found)
        if touched and not dry:
            jsonio.write(path, doc)
    print(f"{votes} votes in {items} items")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
