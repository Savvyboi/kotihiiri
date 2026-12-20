"""One place, several publishing systems over time (PLAN.md §23.2).

A wellbeing services county that moved host keeps its older meetings on the old one: Lappi published
on lapha-julkaisu.tweb.fi until 2025-12-31 and on lapinhva-julkaisu.triplancloud.fi from 2026-01-01.
`MultiSourceAdapter` holds one adapter per source and gives each the part of the time window it
covers. Bodies are merged by id (the current source's ids are the ones written out); meetings and
items go back to the adapter that listed them. Adapters still only parse (§6).
"""

from __future__ import annotations

import datetime as dt
import logging
from dataclasses import dataclass
from urllib.parse import urlsplit

from ..http import FetchFailed, RobotsDisallowed
from ..models import AgendaItem, Body, ItemRef, Meeting, MeetingRef, Speech, VoteEvent
from .base import Adapter

log = logging.getLogger(__name__)


@dataclass
class Source:
    adapter: Adapter
    base_url: str
    valid_from: dt.date | None = None
    valid_to: dt.date | None = None

    def window(self, since: dt.date, until: dt.date | None) -> tuple[dt.date, dt.date | None] | None:
        """The part of [since, until] this source covers, or None."""
        start = max(since, self.valid_from) if self.valid_from else since
        end = self.valid_to if until is None else (min(until, self.valid_to) if self.valid_to else until)
        if end is not None and start > end:
            return None
        return start, end


class MultiSourceAdapter:
    """Sources in config order; the first is the current one. A retired source that fails is logged
    and skipped, so a host taken down later does not stop the crawl of the current one."""

    def __init__(self, city: str, sources: list[Source]) -> None:
        if not sources:
            raise ValueError(f"{city}: no sources")
        self.city = city
        self.sources = sources
        self.has_attendance = all(getattr(s.adapter, "has_attendance", True) for s in sources)
        self._bodies: dict[tuple[int, str], Body] = {}
        self._owner: dict[str, Adapter] = {}

    def _retired(self, i: int) -> bool:
        return self.sources[i].valid_to is not None

    def discover_bodies(self) -> list[Body]:
        merged: dict[str, Body] = {}
        for i, src in enumerate(self.sources):
            try:
                bodies = src.adapter.discover_bodies()
            except (FetchFailed, RobotsDisallowed) as exc:
                if not self._retired(i):
                    raise
                log.warning("%s: retired source %s unavailable: %s", self.city, src.base_url, exc)
                continue
            for b in bodies:
                self._bodies[(i, b.id)] = b
                merged.setdefault(b.id, b)
        return sorted(merged.values(), key=lambda b: b.id)

    def list_meetings(self, body: Body, since: dt.date, until: dt.date | None) -> list[MeetingRef]:
        refs: list[MeetingRef] = []
        for i, src in enumerate(self.sources):
            own = self._bodies.get((i, body.id))
            window = src.window(since, until)
            if own is None or window is None:
                continue
            try:
                refs += src.adapter.list_meetings(own, *window)
            except (FetchFailed, RobotsDisallowed) as exc:
                if not self._retired(i):
                    raise
                log.warning("%s: %s on retired source %s: %s", self.city, body.id, src.base_url, exc)
        # The windows do not overlap, so a day's same_day_index comes from one source only.
        return sorted(refs, key=lambda r: (r.date, r.same_day_index))

    def _by_url(self, url: str) -> Adapter:
        host = urlsplit(url).netloc
        for src in self.sources:
            if urlsplit(src.base_url).netloc == host:
                return src.adapter
        return self.sources[0].adapter

    def fetch_meeting(self, ref: MeetingRef) -> Meeting:
        adapter = self._by_url(ref.source_url)
        meeting = adapter.fetch_meeting(ref)
        self._owner[meeting.id] = adapter
        return meeting

    def item_refs(self, meeting: Meeting) -> list[ItemRef]:
        return self._owner.get(meeting.id, self.sources[0].adapter).item_refs(meeting)

    def fetch_item(self, ref: ItemRef) -> AgendaItem:
        return (self._owner.get(ref.meeting_id) or self._by_url(ref.source_url)).fetch_item(ref)

    def fetch_votes(self, item: AgendaItem) -> list[VoteEvent]:
        return (self._owner.get(item.meeting_id) or self._by_url(item.source_url)).fetch_votes(item)

    def fetch_speeches(self, meeting: Meeting) -> list[Speech]:
        return self._owner.get(meeting.id, self.sources[0].adapter).fetch_speeches(meeting)
