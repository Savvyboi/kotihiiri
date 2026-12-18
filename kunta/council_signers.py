"""Signers of council initiatives, from the initiative documents attached to their items (PLAN.md §21).

The minutes name an initiative's first signers and say how many others signed. The full list is only
in the initiative itself, which some cities attach to the items that handle it: Espoo ("Oheismateriaali
… Valtuustoaloite"), Tampere ("Valtuustoaloite – Liimola.pdf") and Vantaa ("Antero Eerolan ja 24 muun
valtuutetun aloite …"). Espoo and Vantaa type the names; Tampere's are often scanned signatures,
which have no text and give nothing.

The document is fetched once with the city's own polite client (same hosts, robots rules and pace as
the crawl), its text is read in memory, and only the council members whose names appear in it are
kept, matched against the city's roster (`council_initiatives.Roster`). Nothing of the document is
stored except that list and its URL (§2.2 rules 6 and 7). A document is not fetched again once
checked; `--recheck` does that.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import jsonio
from .config import DATA_DIR
from .council_initiatives import Roster, apply_signers

log = logging.getLogger(__name__)

# Text before the signatures that can name other councillors (the answer, quotes of earlier
# initiatives); where the document marks its signatures, only the part after the mark is read.
_SIGN_MARK = re.compile(r"allekirjoitukset|allekirjoittaneet|allekirjoittajat|aloitteen tekijä|"
                        r"me allekirjoittaneet|underteckn", re.I)


@dataclass
class SignerStats:
    checked: int = 0
    found: int = 0
    skipped: int = 0
    failed: int = 0


def signers_in(text: str, roster: Roster) -> list[dict[str, str]]:
    """Council members named in an initiative document, in the order they appear. The authors named
    before the signatures count too, so the text from the first signature mark on is read, plus
    the opening lines where the document names its authors."""
    m = _SIGN_MARK.search(text)
    part = text[m.start():] if m else text
    head = text[: m.start()] if m else ""
    found = roster.find(head[:400]) + roster.find(part)
    out: list[dict[str, str]] = []
    for mem in found:
        rec = {"name": mem.name, "person_id": mem.person_id}
        if rec not in out:
            out.append(rec)
    return out


def _pdf_text(data: bytes) -> str:
    from .pdf import pdf_pages

    # Lines as printed: joining them into paragraphs could pair one signer's surname with the next
    # one's given name.
    return "\n".join(ln for page in pdf_pages(data, max_pages=12) for ln in page)


def run_city(
    city: str,
    fetch: Callable[[str], bytes],
    *,
    data_dir: Path = DATA_DIR,
    max_docs: int = 200,
    recheck: bool = False,
    to_text: Callable[[bytes], str] = _pdf_text,
) -> SignerStats:
    """Read the signers of this city's initiative documents not checked yet, newest first."""
    path = data_dir / city / "council_initiatives.json"
    stats = SignerStats()
    if not path.exists():
        return stats
    data: dict[str, Any] = jsonio.read(path)
    roster = Roster.load(city, data_dir)
    for rec in data["initiatives"]:  # stored newest first
        for doc in rec.get("documents", []):
            if doc.get("signers_checked") and not recheck:
                continue
            if stats.checked + stats.failed >= max_docs:
                stats.skipped += 1
                continue
            try:
                body = fetch(doc["url"])
            except Exception as exc:  # noqa: BLE001 - one bad document must not stop the run
                log.warning("%s: %s", doc["url"], exc)
                stats.failed += 1
                continue
            stats.checked += 1
            if not body.startswith(b"%PDF"):
                doc["signers_checked"] = True
                doc.pop("signers", None)
                continue
            try:
                text = to_text(body)
            except Exception as exc:  # noqa: BLE001
                log.warning("%s: unreadable PDF (%s)", doc["url"], exc)
                text = ""
            names = signers_in(text, roster)
            doc["signers_checked"] = True
            # One name is the author the minutes already give; a list needs at least two.
            if len(names) >= 2:
                doc["signers"] = names
                stats.found += 1
            else:
                doc.pop("signers", None)
        apply_signers(rec)
    jsonio.write(path, data)
    return stats
