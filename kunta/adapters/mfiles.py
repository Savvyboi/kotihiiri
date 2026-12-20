"""M-Files Kokoukset at mfiles.ekhva.fi (Etelä-Karjala), PLAN.md §23.3. Ported from Terveyshamsteri.

Imatra and Lappeenranta publish on the same product (§18.1, M16); they are not switched on here.
Item and meeting texts are PDFs, read in memory through the polite client and never stored (§2.2).
"""

from __future__ import annotations

import datetime as dt
import logging

from ..bodies import guess_kind, is_included
from ..http import FetchFailed, NotFound, PoliteClient, RobotsDisallowed
from ..ids import item_id, meeting_id, slugify
from ..models import (
    AgendaItem,
    Attendance,
    Body,
    ItemRef,
    Meeting,
    MeetingRef,
    PersonRef,
    Speech,
    Stage,
    VoteEvent,
)
from ..parsers import dynasty as dp
from ..parsers import mfiles as mp
from ..parsers import votes_prose
from ..pdf import pdf_pages
from ..text import content_sha256
from .base import TransientItemError

log = logging.getLogger(__name__)


class MFilesAdapter:
    city = "etela-karjala"
    has_attendance = True

    def __init__(self, client: PoliteClient, base_url: str) -> None:
        self.client = client
        self.base_url = base_url.rstrip("/")
        self.root = mp.root_of(self.base_url + "/Kokoukset/")
        self._rows: dict[str, list[mp.ItemRow]] = {}

    def configure(self, extra: dict) -> None:
        # `entry_url` names the site: https://mfiles.ekhva.fi/Kokoukset/ekhva/
        if extra.get("entry_url"):
            self.root = mp.root_of(str(extra["entry_url"]))

    def _fetch(self, url: str):
        resp = self.client.get(url)
        if resp.status in (404, 410):
            raise NotFound(url)
        if resp.status >= 400:
            raise FetchFailed(f"{url}: HTTP {resp.status}")
        return resp

    def _get(self, url: str) -> str:
        resp = self._fetch(url)
        ct = resp.content_type.lower()
        declared = ct.split("charset=", 1)[1].split(";")[0].strip(" \"'") if "charset=" in ct else None
        return dp.decode(resp.content, declared)

    def _lines(self, url: str, max_pages: int | None = None) -> list[str]:
        """A document's text lines: a PDF read in memory, or a plain-text rendering of it."""
        resp = self._fetch(url)
        if resp.content[:5] == b"%PDF-":
            return [ln for page in pdf_pages(resp.content, max_pages) for ln in page]
        return dp.decode(resp.content).splitlines()

    # -- bodies -------------------------------------------------------------------------------

    def discover_bodies(self) -> list[Body]:
        page = self.root + "/"
        bodies = []
        for mid, name in mp.parse_bodies(self._get(page), page, self.root).items():
            slug = slugify(name)
            bodies.append(
                Body(
                    id=f"{self.city}/{slug}",
                    city=self.city,
                    name_fi=name,
                    kind=guess_kind(name),
                    source_ids={"mfiles_id": mid},
                    included=is_included(self.city, slug, name),
                )
            )
        return sorted(bodies, key=lambda b: b.id)

    # -- meetings -------------------------------------------------------------------------------

    def list_meetings(self, body: Body, since: dt.date, until: dt.date | None) -> list[MeetingRef]:
        page = f"{self.root}/{body.source_ids['mfiles_id']}"
        rows = mp.parse_meetings(self._get(page), page, self.root)
        kept = sorted(
            (r for r in rows if r.date >= since and (until is None or r.date <= until)),
            key=lambda r: (r.date, int(r.meeting) if r.meeting.isdigit() else 0, r.meeting),
        )
        refs: list[MeetingRef] = []
        per_day: dict[dt.date, int] = {}
        for r in kept:
            per_day[r.date] = per_day.get(r.date, 0) + 1
            refs.append(
                MeetingRef(
                    body_id=body.id,
                    date=r.date,
                    stage=r.stage,
                    source_url=r.url,
                    source_ids={"meeting": r.meeting},
                    same_day_index=per_day[r.date],
                )
            )
        return refs

    def fetch_meeting(self, ref: MeetingRef) -> Meeting:
        page = mp.parse_meeting(self._get(ref.source_url), ref.source_url, self.root)
        mid = meeting_id(ref.body_id, ref.date, ref.same_day_index)
        stage = Stage(ref.stage)
        self._rows[mid] = page.rows
        fm = mp.FrontMatter()
        # Agendas list only the invited, so the front matter is read for minutes only.
        if stage == Stage.minutes and page.whole_pdf:
            try:
                fm = mp.parse_front_matter(self._lines(page.whole_pdf, max_pages=4))
            except (NotFound, RobotsDisallowed) as exc:
                log.warning("%s: meeting document: %s", mid, exc)
        source_ids = dict(ref.source_ids)
        if page.whole_pdf:
            source_ids["pdf"] = page.whole_pdf
        return Meeting(
            id=mid,
            body_id=ref.body_id,
            date=ref.date,
            start_time=fm.start_time,
            end_time=fm.end_time,
            location=fm.location,
            stage=stage,
            source_url=ref.source_url,
            source_ids=source_ids,
            minutes_pdf_url=page.whole_pdf if stage == Stage.minutes else None,
            attendance=[
                Attendance(person_ref=PersonRef(raw=p.name), role_text=p.role, present=p.present, note=p.note)
                for p in fm.participants
            ],
            items=[item_id(mid, r.ordinal) for r in page.rows],
        )

    def item_refs(self, meeting: Meeting) -> list[ItemRef]:
        return [
            ItemRef(
                meeting_id=meeting.id,
                ordinal=r.ordinal,
                source_url=r.url,
                source_ids={"doc": r.doc},
                stage=meeting.stage,
                title=r.title,
                pykala=r.pykala if meeting.stage == Stage.minutes else None,
            )
            for r in self._rows.get(meeting.id, [])
        ]

    # -- items ----------------------------------------------------------------------------------

    def fetch_item(self, ref: ItemRef) -> AgendaItem:
        try:
            lines = self._lines(mp.download_url(ref.source_url))
        except NotFound:
            raise
        except FetchFailed as exc:
            raise TransientItemError(f"{ref.source_url}: {exc}") from exc
        row = next((r for r in self._rows.get(ref.meeting_id, []) if r.ordinal == ref.ordinal), None)
        return build_item(ref, mp.parse_item_text(lines, ref.title), row.attachments if row else [])

    def fetch_votes(self, item: AgendaItem) -> list[VoteEvent]:
        return item.votes  # parsed with the item

    def fetch_speeches(self, meeting: Meeting) -> list[Speech]:
        return []


def build_item(ref: ItemRef, doc: mp.ItemText, attachments) -> AgendaItem:
    final = ref.stage == Stage.minutes  # votes only count once minutes are out (§6)
    title = ref.title or ""
    sections = doc.sections
    if not final:
        # an agenda's decision text, if any, is an earlier body's
        sections = [s for s in sections if s.type != "decision"]
    item_votes = votes_prose.parse(doc.decision_lines, item_url=ref.source_url) if final else []
    return AgendaItem(
        id=item_id(ref.meeting_id, ref.ordinal),
        meeting_id=ref.meeting_id,
        ordinal=ref.ordinal,
        pykala=ref.pykala if final else None,
        title=title,
        case_number=doc.case_number,
        presenter=doc.presenter,
        sections=sections,
        votes=item_votes,
        attachments=list(attachments),
        source_url=ref.source_url,
        source_ids=dict(ref.source_ids),
        content_sha256=content_sha256(title, *(s.text for s in sections)),
    )
